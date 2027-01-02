#!/usr/bin/env python3
"""Stream-process DANDI dandiset 000458 (Claar/Rembado 2023) — awake vs.
isoflurane-anesthetized head-fixed mouse EEG — one subject (NWB blob) at a time.

First DANDI/NWB dataset in this repo. Unlike the OpenNeuro/PhysioNet EEG
streamers (which `aws s3 sync` a whole subject dir to disk then delete it),
this reads NWB EEG windows LAZILY over HTTP via `data/dandi_nwb_ingest.py`
(HDF5 partial reads through `remfile`), so nothing is downloaded — even the
27 GB raw-Neuropixels files are handled by reading only the ~1-2 MB of EEG
samples each window needs. Manifest-resumable like the fMRI streamers.

State labels come from each recording's own NWB epochs table
(`isoflurane_anesthesia`; awake = pre-induction baseline) — see
`sciencer_d/btc_icft/level_m/dandi000458_windows_real.py`.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from dataclasses import asdict, dataclass
from contextlib import ExitStack
from pathlib import Path, PureWindowsPath

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.streaming import base_runner  # noqa: E402
from data.dandi_nwb_ingest import (  # noqa: E402
    MAX_WINDOW_BYTES,
    DandiAsset,
    IngestionContractError,
    require_output_root,
    resolve_asset_blobs,
    resolve_under_root,
)

_DANDISET = "000458"
_VERSION = "0.230317.0039"
_MANIFEST_SCHEMA = "NeuroTopology.DandiBoundedAccessManifest.v1"


@dataclass(frozen=True)
class BoundedDandiAccess:
    """The manifest admission record for one lazy DANDI NWB object.

    A published SHA-256 is a declaration, not a verification. This bounded
    reader does not read or hash the complete NWB object. The cache budget
    is the maximum in-memory window; release follows its final consumer.
    """

    dataset_id: str
    version: str
    object_identity: str
    source_uri: str
    expected_size_bytes: int
    checksum_status: str
    max_window_bytes: int
    cache_budget_bytes: int
    eviction_policy: str
    network_permission: bool
    expected_checksum: str | None = None

    def validate(self) -> None:
        if not self.dataset_id or not self.version or not self.object_identity:
            raise ValueError("DANDI manifest identity is required")
        if not self.source_uri:
            raise ValueError("DANDI source URI is required")
        if self.expected_size_bytes <= 0:
            raise ValueError("DANDI manifest content size is required and must be positive")
        if self.checksum_status not in {"declared_unverified", "unknown"}:
            raise ValueError("bounded access cannot verify the full NWB checksum")
        checksum = _declared_checksum(self.expected_checksum)
        if (self.checksum_status == "declared_unverified") != (checksum is not None):
            raise ValueError("checksum status must match the declared checksum")
        if self.max_window_bytes <= 0 or self.cache_budget_bytes < self.max_window_bytes:
            raise ValueError("DANDI window and cache bounds must be positive and compatible")
        if self.eviction_policy != "release_after_final_consumer":
            raise ValueError("unsupported DANDI eviction policy")

    def to_dict(self) -> dict:
        self.validate()
        return {
            "dataset_id": self.dataset_id,
            "version": self.version,
            "object_identity": self.object_identity,
            "source_uri": self.source_uri,
            "expected_size_bytes": self.expected_size_bytes,
            "checksum_status": self.checksum_status,
            "expected_checksum": _declared_checksum(self.expected_checksum),
            "max_window_bytes": self.max_window_bytes,
            "cache_budget_bytes": self.cache_budget_bytes,
            "eviction_policy": self.eviction_policy,
            "network_permission": self.network_permission,
        }


def _declared_checksum(value: str | None) -> str | None:
    """Validate metadata only; this does not read or verify any NWB bytes."""
    if value is None:
        return None
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-fA-F]{64}", value) is None:
        raise ValueError("declared checksum must be a SHA-256 hex digest")
    return value.lower()


def _access_contract(asset: DandiAsset, *, allow_network: bool) -> BoundedDandiAccess:
    checksum = _declared_checksum(asset.checksum_sha256)
    contract = BoundedDandiAccess(
        dataset_id=_DANDISET,
        version=_VERSION,
        object_identity=asset.path,
        source_uri=asset.blob_url,
        expected_size_bytes=asset.content_size,
        checksum_status="declared_unverified" if checksum is not None else "unknown",
        max_window_bytes=MAX_WINDOW_BYTES,
        cache_budget_bytes=MAX_WINDOW_BYTES,
        eviction_policy="release_after_final_consumer",
        network_permission=allow_network,
        expected_checksum=checksum,
    )
    contract.validate()
    return contract


def _refuse_foreign_manifest(manifest_path: Path) -> None:
    """Refuse to replace an access manifest that this dandiset and version did not write.

    A re-run of the same dandiset and version may replace its own manifest. A manifest for
    another dandiset or version, or one that cannot be parsed, is left in place and the caller
    fails before writing, so an earlier run's contract is not silently lost.
    """
    if manifest_path.is_symlink() or not manifest_path.exists():
        return  # _validate_access_manifest refuses symlinks; do not read through one here
    try:
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise IngestionContractError(
            f"refusing to overwrite {manifest_path}: it cannot be read ({exc}); remove it deliberately to proceed"
        ) from exc
    if not isinstance(existing, dict):
        raise IngestionContractError(f"refusing to overwrite {manifest_path}: it is not a JSON object")
    expected = {"schema_version": _MANIFEST_SCHEMA, "dataset_id": _DANDISET, "version": _VERSION}
    owner = {key: existing.get(key) for key in expected}
    if owner != expected:
        raise IngestionContractError(f"refusing to overwrite {manifest_path}: it was written for {owner}, not {expected}")


def _access_manifest_payload(contracts: list[BoundedDandiAccess], *, allow_network: bool) -> dict:
    return {
        "schema_version": "NeuroTopology.DandiBoundedAccessManifest.v1",
        "dataset_id": _DANDISET,
        "version": _VERSION,
        "manifest_first": True,
        "network_accessed": bool(allow_network),
        "network_permission_default": False,
        "data_materialization": "lazy_bounded_windows",
        "full_object_download": False,
        "resume_boundary": "asset_manifest",
        "checksum_policy": "declared_sha256_unverified_no_full_object_read",
        "assets": [c.to_dict() for c in contracts],
    }


def _validate_access_manifest(out_dir: Path, payload: dict) -> None:
    """An existing sidecar must match this request and have a bound run manifest."""
    path = out_dir / "access_manifest.json"
    if path.is_symlink():
        raise ValueError("unsafe DANDI access manifest symlink")
    if not path.exists():
        return
    run_manifest = base_runner._recover_json_manifest(out_dir / "manifest.json", promote=False)
    if not isinstance(run_manifest, dict) or not isinstance(run_manifest.get("run_request_binding"), dict):
        raise ValueError("unbound DANDI access manifest; use a fresh output directory")
    if not path.is_file() or base_runner._read_json_object(path) != payload:
        raise ValueError("run request differs from DANDI access manifest; use a fresh output directory")


def _write_manifest(out_dir: Path, contracts: list[BoundedDandiAccess], *, allow_network: bool) -> Path:
    payload = _access_manifest_payload(contracts, allow_network=allow_network)
    _refuse_foreign_manifest(out_dir / "access_manifest.json")
    _validate_access_manifest(out_dir, payload)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "access_manifest.json"
    try:
        # Never truncate an unrelated file, including one created after validation.
        with manifest_path.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n")
    except FileExistsError:
        _validate_access_manifest(out_dir, payload)
    return manifest_path


def _contained_output(out_dir: Path | str, relative_path: str) -> Path:
    try:
        return resolve_under_root(out_dir, relative_path)
    except IngestionContractError as exc:
        raise ValueError(str(exc)) from exc


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _output_names(asset: DandiAsset) -> tuple[str, str]:
    """Names used by the writer and resume validator must agree exactly."""
    path = asset.path
    if (not isinstance(path, str) or not path.endswith(".nwb") or "\\" in path
            or ":" in path or any(ord(c) < 32 for c in path)
            or any(part in {"", ".", ".."} for part in path.split("/"))):
        raise ValueError("unsafe DANDI asset path")
    stem = Path(path).name.replace("_behavior+ecephys.nwb", "")
    names = (f"{stem}_features_m.csv", f"{stem}_features_t.csv")
    if any(PureWindowsPath(name).is_reserved() or any(c in '<>:"|?*' for c in name)
           for name in names):
        raise ValueError("unsafe DANDI output name")
    return names


def _output_path(out_dir: Path, name: str) -> Path:
    # Do not follow an existing output symlink, even one pointing inside the root.
    if (out_dir / name).is_symlink():
        raise ValueError(f"unsafe DANDI output symlink: {name}")
    return _contained_output(out_dir, name)


def _validate_completed_asset(asset: DandiAsset, result: dict, out_dir: Path) -> None:
    """Fail closed before skipping a completed asset with missing/changed CSVs."""
    names = _output_names(asset)
    paths = result.get("output_paths")
    hashes = result.get("output_sha256")
    if paths != list(names) or not isinstance(hashes, dict) or set(hashes) != set(names):
        raise ValueError(f"invalid declared DANDI outputs for {asset.path}")
    for name in names:
        expected = _declared_checksum(hashes[name])
        if expected is None:
            raise ValueError(f"missing DANDI output checksum: {name}")
        path = _output_path(out_dir, name)
        try:
            if not path.is_file() or _sha256_file(path) != expected:
                raise ValueError(f"missing or corrupt DANDI output: {name}")
        except OSError as exc:
            raise ValueError(f"cannot verify DANDI output: {name}") from exc


def _validate_output_ownership(assets: list[DandiAsset], out_dir: Path) -> None:
    """Reject existing CSVs unless a bound completed entry owns them.

    The runner subsequently checks the request binding and verifies the
    completed entry's hashes before writing any checkpoint or access manifest.
    """
    existing = []
    for asset in assets:
        for name in _output_names(asset):
            path = out_dir / name
            if path.is_symlink():
                raise ValueError(f"unsafe DANDI output symlink: {name}")
            if path.exists():
                existing.append((asset, name))
    if not existing:
        return
    manifest = base_runner._recover_json_manifest(out_dir / "manifest.json", promote=False)
    processed = manifest.get("processed") if isinstance(manifest, dict) else None
    if not isinstance(processed, dict) or not isinstance(manifest.get("run_request_binding"), dict):
        raise ValueError("existing DANDI outputs are unbound; use a fresh output directory")
    for asset, name in existing:
        previous = processed.get(asset.path)
        if base_runner._has_error(previous):
            raise ValueError(f"existing DANDI output is unbound: {name}")


def _write_new_csvs(paths: list[Path], rows_by_path: list[list[dict]]) -> None:
    """Create outputs exclusively; never truncate an existing file on a race."""
    with ExitStack() as stack:
        handles = [stack.enter_context(path.open("x", newline="", encoding="utf-8")) for path in paths]
        for handle, rows in zip(handles, rows_by_path):
            if not rows:
                continue  # An empty marker still records a completed zero-row result.
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            for row in rows:
                row = dict(row)
                if isinstance(row.get("warnings"), list):
                    row["warnings"] = "; ".join(row["warnings"])
                writer.writerow(row)


def process_asset(
    asset,
    out_dir: Path,
    window_seconds: float,
    max_windows_per_state: int,
    max_channels: int,
    *,
    network_permission: bool = False,
    allow_network: bool | None = None,
) -> dict:
    if allow_network is not None:
        network_permission = allow_network
    if not network_permission:
        raise IngestionContractError(
            "Remote DANDI reads require explicit network permission (--allow-network / allow_network)"
        )
    names = _output_names(asset)
    checksum = _declared_checksum(asset.checksum_sha256)
    output_paths = [_output_path(out_dir, name) for name in names]
    if any(path.exists() for path in output_paths):
        raise ValueError("existing DANDI output is unbound; use a fresh output directory")
    import sciencer_d.btc_icft.level_m.dandi000458_windows_real as dandi_windows

    m_rows, t_rows = dandi_windows.build_and_extract_real_windows(
        asset.blob_url,
        asset.subject_id,
        window_seconds=window_seconds,
        max_windows_per_state=max_windows_per_state,
        max_channels=max_channels,
        network_permission=network_permission,
        source_checksum_sha256=checksum,
    )
    _write_new_csvs(output_paths, [[asdict(r) for r in m_rows], [asdict(r) for r in t_rows]])
    states = {}
    for r in m_rows:
        states[r.state_label] = states.get(r.state_label, 0) + 1
    return {
        "n_m_rows": len(m_rows),
        "n_t_rows": len(t_rows),
        "states": states,
        "source_checksum_sha256": checksum,
        "source_checksum_status": "declared_unverified" if checksum is not None else "unknown",
        "output_paths": [path.name for path in output_paths],
        "output_sha256": {path.name: _sha256_file(path) for path in output_paths},
    }


def _contained_output_dir(out_dir: str, output_root: str | None) -> Path:
    return require_output_root(output_root, out_dir)


def run(
    out_dir: str,
    window_seconds: float,
    max_windows_per_state: int,
    max_channels: int,
    limit: int | None,
    subjects: list[str] | None,
    *,
    network_permission: bool = False,
    allow_network: bool | None = None,
    output_root: str | None = None,
) -> int:
    if allow_network is not None:
        network_permission = allow_network
    if not network_permission:
        raise IngestionContractError(
            "Remote DANDI reads require explicit network permission (--allow-network / allow_network)"
        )
    if not math.isfinite(window_seconds) or window_seconds <= 0:
        raise IngestionContractError("window_seconds must be finite and positive")
    if max_windows_per_state <= 0 or max_channels <= 0:
        raise IngestionContractError("window and channel bounds must be positive")
    if limit is not None and limit < 0:
        raise IngestionContractError("limit must be non-negative")
    out_path = _contained_output_dir(out_dir, output_root)

    assets = resolve_asset_blobs(
        _DANDISET,
        _VERSION,
        network_permission=network_permission,
        offline=not network_permission,
    )
    if subjects is not None:
        assets = [a for a in assets if a.subject_id in subjects]
    assets = sorted(assets, key=lambda a: a.content_size)  # smallest first (fastest to smoke-test)
    output_names = [name.casefold() for asset in assets for name in _output_names(asset)]
    if len(output_names) != len(set(output_names)):
        raise ValueError("DANDI assets have colliding output names")
    contracts = [_access_contract(asset, allow_network=network_permission) for asset in assets]
    # Check before the runner writes its checkpoint or run record.
    _validate_access_manifest(out_path, _access_manifest_payload(contracts, allow_network=network_permission))
    _validate_output_ownership(assets, out_path)
    manifest = base_runner.run_manifest_loop(
        assets,
        out_path,
        key_fn=lambda a: a.path,
        process_fn=lambda a: process_asset(
            a,
            out_path,
            window_seconds,
            max_windows_per_state,
            max_channels,
            network_permission=network_permission,
            allow_network=network_permission,
        ),
        limit=limit,
        on_validated=lambda: _write_manifest(out_path, contracts, allow_network=network_permission),
        validate_completed=_validate_completed_asset,
        label_fn=lambda a: f"{a.path} ({a.content_size/1e6:.0f} MB, lazy-read)",
        record={
            "source": "tools/stream_process_dandi000458.py", "dataset_id": _DANDISET,
            "data_mode": "dandi",
            "params": {"version": _VERSION, "window_seconds": window_seconds,
                       "max_windows_per_state": max_windows_per_state, "max_channels": max_channels,
                       "limit": limit, "subjects": subjects,
                       "asset_descriptors": {
                           a.path: {"subject_id": a.subject_id, "size_bytes": a.content_size,
                                    "source_uri_sha256": hashlib.sha256(a.blob_url.encode("utf-8")).hexdigest(),
                                    "declared_checksum_sha256": getattr(a, "checksum_sha256", None)}
                           for a in assets
                       }},
        },
    )
    # A bounded run may leave unattempted items, but recorded failures must
    # remain visible until a successful retry replaces their entries.
    return 1 if any(base_runner._has_error(value) for value in manifest["processed"].values()) else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default="outputs/btc_icft/dandi000458/stream")
    p.add_argument("--window-seconds", type=float, default=10.0)
    p.add_argument("--max-windows-per-state", type=int, default=10)
    p.add_argument("--max-channels", type=int, default=16)
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--subjects", nargs="*", default=None)
    p.add_argument(
        "--allow-network",
        action="store_true",
        default=False,
        help="Explicit opt-in for bounded DANDI metadata and lazy window reads (default: offline)",
    )
    p.add_argument(
        "--output-root",
        required=True,
        help="Approved output root; --out must be a child path inside this root",
    )
    a = p.parse_args()
    try:
        return run(
            a.out,
            a.window_seconds,
            a.max_windows_per_state,
            a.max_channels,
            a.limit,
            a.subjects,
            network_permission=a.allow_network,
            output_root=a.output_root,
        )
    except (IngestionContractError, PermissionError, ValueError) as exc:
        print(f"DANDI access blocked: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
