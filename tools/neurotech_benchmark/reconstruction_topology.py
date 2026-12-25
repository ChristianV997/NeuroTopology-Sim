"""Check whether channel reconstruction creates or removes sensor-space winding.

A reconstructed channel is model output, not a measurement. This audit withholds
measured channels, fills them with a reconstruction (MNE spherical splines, or an
array produced elsewhere, for example by ZUNA), and compares each filled channel
and each triangle that touches one against the measured recording. A defect that
appears only after reconstruction is not an observed defect.

Sensor-space triangle winding is a proxy on a projected montage; it is not a
source-level or physical charge. No model is loaded and nothing is downloaded.

    python -m tools.neurotech_benchmark.reconstruction_topology measured.npz \
        --held-out C3 Pz --reconstruction zuna=zuna.npz

``.npz`` files hold ``data`` (channel, sample); the measured file also holds
``channels``, ``positions`` (channel, 3; metres, head frame) and ``sfreq``.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from typing import Sequence

import numpy as np


@dataclass(frozen=True)
class ChannelError:
    rmse: float
    correlation: float | None
    mean_abs_phase_error_rad: float
    power_ratio: float | None


@dataclass(frozen=True)
class WindingComparison:
    triangles_checked: int
    samples: int
    measured_defects: int
    reconstructed_defects: int
    introduced: int          # nonzero only after reconstruction
    lost: int                # nonzero only in the measurement
    sign_flipped: int


@dataclass(frozen=True)
class TopologyAudit:
    source: str
    held_out: tuple[str, ...]
    band_hz: tuple[float, float]
    channel_errors: dict[str, ChannelError]
    retained_channel_rmse: float
    winding: WindingComparison
    scientific_pass: bool = False


def analytic_band(data: np.ndarray, sfreq: float, band: tuple[float, float]) -> np.ndarray:
    """Band-limited analytic signal per channel, from an ideal FFT band mask."""
    low, high = band
    if not 0 < low < high < sfreq / 2:
        raise ValueError("band must lie between zero and the Nyquist frequency")
    n = data.shape[-1]
    frequency = np.fft.fftfreq(n, 1.0 / sfreq)
    keep = (frequency >= low) & (frequency <= high)
    if not keep.any():
        raise ValueError("recording too short for this band")
    return np.fft.ifft(np.fft.fft(data, axis=-1) * np.where(keep, 2.0, 0.0), axis=-1)


def sensor_triangles(positions: np.ndarray) -> np.ndarray:
    """Delaunay triangles of the montage seen from above."""
    from scipy.spatial import Delaunay

    return np.asarray(Delaunay(np.asarray(positions, dtype=float)[:, :2]).simplices, dtype=int)


def _counterclockwise(triangles: np.ndarray, xy: np.ndarray) -> np.ndarray:
    a, b, c = (xy[triangles[:, i]] for i in range(3))
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    if np.any(area == 0):
        raise ValueError("degenerate triangle")
    out = triangles.copy()
    out[area < 0] = out[area < 0][:, [0, 2, 1]]
    return out


def triangle_winding(phase: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    """Integer winding (triangle, sample) of wrapped phase around each triangle."""
    total = 0.0
    for start, stop in ((0, 1), (1, 2), (2, 0)):
        step = phase[triangles[:, stop]] - phase[triangles[:, start]]
        total = total + np.angle(np.exp(1j * step))
    return np.rint(total / (2 * np.pi)).astype(int)


def _matrix(value, shape, name):
    array = np.asarray(value)
    if array.dtype.kind not in "fiu" or (shape is not None and array.shape != shape) or array.ndim != 2:
        raise ValueError(f"{name} must be a real channel-by-sample array")
    array = array.astype(np.float64)
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must be finite")
    return array


def audit_reconstruction(measured, reconstructed, *, channel_names: Sequence[str], positions,
                         held_out: Sequence[str], sfreq: float, source: str,
                         band: tuple[float, float] = (8.0, 12.0), triangles=None,
                         edge_fraction: float = 0.1) -> TopologyAudit:
    """Compare a reconstruction with the measurement it was not allowed to see.

    Winding uses the measured signal everywhere except the held-out channels, so
    any change comes from the filled channels. ``retained_channel_rmse`` reports
    separately how much the reconstructor altered channels it was given.
    """
    measured = _matrix(measured, None, "measured")
    reconstructed = _matrix(reconstructed, measured.shape, "reconstructed")
    names, held = list(channel_names), tuple(held_out)
    xy = np.asarray(positions, dtype=float)
    if len(names) != len(measured) or len(set(names)) != len(names):
        raise ValueError("one unique name per channel required")
    if xy.ndim != 2 or len(xy) != len(names) or xy.shape[1] < 2 or not np.isfinite(xy).all():
        raise ValueError("one finite position per channel required")
    if not held or len(set(held)) != len(held) or any(h not in names for h in held):
        raise ValueError("held-out channels must be unique known names")
    if len(names) - len(held) < 3:
        raise ValueError("at least three retained channels required")
    if not source:
        raise ValueError("name the reconstruction source")
    if (isinstance(edge_fraction, bool)
            or not isinstance(edge_fraction, (int, float, np.integer, np.floating))
            or not np.isfinite(edge_fraction)
            or not 0 <= edge_fraction < 0.5):
        raise ValueError("edge_fraction must be a finite number in [0, 0.5)")
    index = [names.index(h) for h in held]
    retained = [i for i in range(len(names)) if i not in index]
    filled = measured.copy()
    filled[index] = reconstructed[index]

    edge = int(round(edge_fraction * measured.shape[1]))
    keep = slice(edge, measured.shape[1] - edge)
    truth = analytic_band(measured, sfreq, band)[:, keep]
    model = analytic_band(filled, sfreq, band)[:, keep]

    errors = {}
    for name, i in zip(held, index):
        a, b = measured[i, keep], reconstructed[i, keep]
        power = float(np.mean(np.abs(truth[i]) ** 2))
        errors[name] = ChannelError(
            rmse=float(np.sqrt(np.mean((a - b) ** 2))),
            correlation=None if a.std() == 0 or b.std() == 0 else float(np.corrcoef(a, b)[0, 1]),
            mean_abs_phase_error_rad=float(np.mean(np.abs(np.angle(model[i] * np.conj(truth[i]))))),
            power_ratio=None if power == 0 else float(np.mean(np.abs(model[i]) ** 2) / power),
        )

    if triangles is None:
        mesh = sensor_triangles(xy)
    else:
        raw_mesh = np.asarray(triangles)
        if (raw_mesh.ndim != 2 or raw_mesh.shape[1] != 3 or raw_mesh.size == 0
                or raw_mesh.dtype.kind not in "iu"):
            raise ValueError("triangles must index channels in threes")
        mesh = raw_mesh.astype(int, copy=False)
    if mesh.ndim != 2 or mesh.shape[1] != 3 or mesh.size == 0 or mesh.min() < 0 or mesh.max() >= len(names):
        raise ValueError("triangles must index channels in threes")
    mesh = _counterclockwise(mesh, xy[:, :2])
    mesh = mesh[np.isin(mesh, index).any(axis=1)]
    if not len(mesh):
        raise ValueError("no triangle touches a held-out channel")
    before = triangle_winding(np.angle(truth), mesh)
    after = triangle_winding(np.angle(model), mesh)
    winding = WindingComparison(
        triangles_checked=len(mesh), samples=before.shape[1],
        measured_defects=int(np.count_nonzero(before)),
        reconstructed_defects=int(np.count_nonzero(after)),
        introduced=int(np.count_nonzero((before == 0) & (after != 0))),
        lost=int(np.count_nonzero((before != 0) & (after == 0))),
        sign_flipped=int(np.count_nonzero(before * after < 0)),
    )
    return TopologyAudit(
        source=source, held_out=held, band_hz=(float(band[0]), float(band[1])),
        channel_errors=errors,
        retained_channel_rmse=float(np.sqrt(np.mean((measured[retained] - reconstructed[retained]) ** 2))),
        winding=winding,
    )


def mne_spline_reconstruction(data, channel_names: Sequence[str], positions, held_out: Sequence[str],
                              sfreq: float) -> np.ndarray:
    """Fill ``held_out`` with MNE's spherical-spline interpolation.

    The held-out samples are zeroed first, so they cannot reach the result.
    Units are whatever the caller supplies; interpolation is linear.
    """
    import mne

    names, held = list(channel_names), list(held_out)
    values = _matrix(data, None, "data")
    values[[names.index(h) for h in held]] = 0.0
    info = mne.create_info(names, sfreq, "eeg")
    raw = mne.io.RawArray(values, info, verbose="ERROR")
    raw.set_montage(mne.channels.make_dig_montage(
        ch_pos={n: np.asarray(p, dtype=float) for n, p in zip(names, positions)}, coord_frame="head"),
        verbose="ERROR")
    raw.info["bads"] = held
    raw.interpolate_bads(reset_bads=True, method={"eeg": "spline"}, verbose="ERROR")
    return raw.get_data()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("measured")
    parser.add_argument("--held-out", nargs="+", required=True)
    parser.add_argument("--reconstruction", action="append", default=[], metavar="NAME=FILE.npz")
    parser.add_argument("--band", nargs=2, type=float, default=(8.0, 12.0))
    args = parser.parse_args(argv)
    with np.load(args.measured, allow_pickle=False) as file:
        data, positions = file["data"], file["positions"]
        names, sfreq = [str(n) for n in file["channels"]], float(file["sfreq"])
    candidates = {"mne_spherical_spline": mne_spline_reconstruction(
        data, names, positions, args.held_out, sfreq)}
    for item in args.reconstruction:
        name, _, path = item.partition("=")
        if not name or not path or name in candidates:
            parser.error("--reconstruction needs a unique NAME=FILE.npz")
        with np.load(path, allow_pickle=False) as file:
            candidates[name] = file["data"]
    audits = [asdict(audit_reconstruction(
        data, values, channel_names=names, positions=positions, held_out=args.held_out,
        sfreq=sfreq, source=name, band=tuple(args.band))) for name, values in candidates.items()]
    print(json.dumps(audits, indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
