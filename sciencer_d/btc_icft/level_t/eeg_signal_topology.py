"""DS005620 Level T signal topology extraction scaffold.

Consumes P8.2 signal-block window inventory and emits operational topology
telemetry candidates for future M+T signal residual testing.

Does NOT:
- download data
- add hard dependencies (stdlib-only)
- extract Level M features
- run residual promotion
- implement Level O/C/Q
- claim EEG/topology/Q/Q_abs/f_dress/BTC/ICFT proves consciousness, self,
  soul, liberation, afterlife, enlightenment, ultimate reality, or ontology
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Optional

from sciencer_d.btc_icft.io.eeg_signal_blocks import parse_fixture_signal_file
from sciencer_d.btc_icft.io.canonical_signal_reader import load_canonical_windows, copy_window_evidence, summarize_window_evidence


_BANNED_PHRASES = (
    "proves consciousness",
    "consciousness proven",
    "soul proven",
    "afterlife proven",
    "liberation detected",
    "ontology solved",
    "ultimate reality",
    "q equals self",
    "q equals soul",
    "q_abs equals suffering",
    "f_dress equals karma",
)

_SAFE_CLAIM = (
    "Readable local EEG-like signal windows were mapped into operational "
    "Level T topology telemetry candidates for future residual testing."
)

_REQUIRED_WINDOW_COLUMNS = {
    "file_path",
    "row_id",
    "window_id",
    "window_start_s",
    "window_end_s",
    "sample_start",
    "sample_end",
    "n_channels",
    "n_samples",
    "sample_rate_hz",
    "status",
}

_SIMILARITY_THRESHOLD = 0.1

# Channel-mean / correlation proxies are NOT spatial winding / Skyrme charge.
# CSV still emits legacy q_* aliases for validators; metric_kind must be checked.
_METRIC_KIND = "channel_mean_correlation_proxy"
_LEGACY_Q_ALIAS_WARNING = (
    "Legacy columns q_net/q_abs/f_dress are aliases of mean_diff_proxy_* "
    "channel-mean correlation proxies, not spatial winding charges."
)


def signal_topology_semantics() -> dict:
    """Describe operational proxies emitted under legacy column names."""
    return {
        "version": "level_t_signal_semantics_v2",
        "metric_kind": _METRIC_KIND,
        "mean_diff_proxy_net": "alternating cyclic differences of sorted channel means, divided by channel count",
        "mean_diff_proxy_abs": "mean absolute difference over unordered pairs of channel means",
        "mean_diff_proxy_excess": "max(mean_diff_proxy_abs - abs(mean_diff_proxy_net), 0)",
        "legacy_aliases": {"q_net": "mean_diff_proxy_net", "q_abs": "mean_diff_proxy_abs", "f_dress": "mean_diff_proxy_excess"},
        "mean_difference_units": "input_units",
        "valid_triangle": "mean absolute pairwise Pearson correlation exceeds 0.1",
        "undefined_pair_correlation": "zero for constant or fewer than two samples",
        "topology_quality": "valid triangle count divided by all channel triples",
        "defect_density": "mean_diff_proxy_abs divided by max(valid triangle count, 1)",
        "spatial_winding_or_topological_invariant": False,
    }


def _validate_safe_text(text: str) -> None:
    """Raise ValueError if text contains any banned phrase."""
    lower = text.lower()
    for phrase in _BANNED_PHRASES:
        if phrase in lower:
            raise ValueError(f"Banned phrase detected: {phrase!r}")


@dataclass
class EEGLevelTSignalTopologyRow:
    """Topology telemetry for a single signal window.

    Metric fields may be ``None`` when the window is skipped or non-finite.
    Never treat skipped nulls as observed zero charge.
    """
    dataset_id: str
    row_id: str
    source_file: str
    window_id: str
    window_start_s: float
    window_end_s: float
    sample_start: int
    sample_end: int
    n_channels: int
    n_samples: int
    sample_rate_hz: float
    # Preferred proxy names (channel-mean / correlation scaffold).
    mean_diff_proxy_net: float | None
    mean_diff_proxy_abs: float | None
    mean_diff_proxy_excess: float | None
    defect_density: float | None
    n_triangles: int
    n_valid_triangles: int
    topology_quality: float | None
    topology_status: str
    metric_kind: str = _METRIC_KIND
    # Legacy aliases kept for artifact validators; equal to mean_diff_proxy_* when set.
    q_net: float | None = None
    q_abs: float | None = None
    f_dress: float | None = None
    warnings: list[str] = field(default_factory=list)
    is_valid: bool = True
    evidence_class: str | None = None
    run_mode: str | None = None
    metrics_are_empirical: bool | None = None
    scientific_pass: bool | None = None
    source_evidence: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        # Keep legacy aliases synchronized with proxy fields when not explicitly set.
        if self.q_net is None and self.mean_diff_proxy_net is not None:
            self.q_net = self.mean_diff_proxy_net
        if self.q_abs is None and self.mean_diff_proxy_abs is not None:
            self.q_abs = self.mean_diff_proxy_abs
        if self.f_dress is None and self.mean_diff_proxy_excess is not None:
            self.f_dress = self.mean_diff_proxy_excess
        if self.topology_status.startswith("skipped_") or self.topology_status == "skipped":
            self.is_valid = False


_LEVEL_T_EVIDENCE_CLASS = "level_t_signal_proxy_scaffold"
_LEVEL_T_RUN_MODE = "offline_fixture"


@dataclass
class EEGLevelTSignalTopologyResult:
    """Aggregate Level T signal topology extraction result."""
    dataset_id: str
    n_windows: int
    n_topology_rows: int
    n_skipped_windows: int
    topology_rows: list[dict] = field(default_factory=list)
    skipped_windows: list[dict] = field(default_factory=list)
    topology_quality_report: dict = field(default_factory=dict)
    artifact_report: dict = field(default_factory=dict)
    omega_event: dict = field(default_factory=dict)
    safe_claim: str = _SAFE_CLAIM
    forbidden_claims: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    evidence_class: str = _LEVEL_T_EVIDENCE_CLASS
    run_mode: str = _LEVEL_T_RUN_MODE
    scientific_pass: bool = False
    metric_kind: str = _METRIC_KIND
    metrics_are_empirical: bool = False
    source_evidence: dict = field(default_factory=dict)

    def __post_init__(self):
        marks = summarize_window_evidence(self.topology_rows)
        if marks:
            for key, value in marks.items():
                setattr(self, key, value)


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load_signal_window_inventory(signal_blocks_dir: str) -> list[dict]:
    """Load window_inventory.csv from a signal blocks output directory.

    Args:
        signal_blocks_dir: Path to directory containing window_inventory.csv.

    Returns:
        List of window dicts parsed from CSV.

    Raises:
        FileNotFoundError: If window_inventory.csv is missing.
        ValueError: If required columns are absent.
    """
    inv_path = Path(signal_blocks_dir) / "window_inventory.csv"
    if not inv_path.exists():
        raise FileNotFoundError(
            f"Signal block window inventory is required. "
            f"Run probe_eeg_signal_blocks first or use --mock-fixture. "
            f"(looked for: {inv_path})"
        )

    canonical = load_canonical_windows(signal_blocks_dir)
    if canonical is not None:
        return canonical

    with open(inv_path, newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        header = set(reader.fieldnames or [])

    missing = _REQUIRED_WINDOW_COLUMNS - header
    if missing:
        raise ValueError(
            f"window_inventory.csv is missing required columns: {sorted(missing)}"
        )

    return rows


# ---------------------------------------------------------------------------
# Topology computation (stdlib-only)
# ---------------------------------------------------------------------------

def _channel_mean(channel: list[float]) -> float:
    if not channel:
        return 0.0
    return sum(channel) / len(channel)


def _centered_unit_channel(channel: list[float]) -> list[float] | None:
    """Center and normalize a channel without a signal-unit-dependent cutoff.

    Remove a nearby reference before rescaling so a large DC offset cannot
    erase representable variation. The midpoint avoids overflowing differences
    for opposite-sign extremes. Constant or short channels are undefined.
    """
    if len(channel) < 2 or not all(math.isfinite(x) for x in channel):
        return None
    if all(x == channel[0] for x in channel):
        return None
    lo, hi = min(channel), max(channel)
    reference = lo / 2.0 + hi / 2.0
    shifted = [x - reference for x in channel]
    scale = max(abs(x) for x in shifted)
    if scale == 0.0:
        return None
    scaled = [x / scale for x in shifted]
    mean = math.fsum(scaled) / len(scaled)
    centered = [x - mean for x in scaled]
    norm = math.sqrt(math.fsum(x * x for x in centered))
    if norm == 0.0:
        return None
    return [x / norm for x in centered]


def _normalized_correlation(a: list[float] | None, b: list[float] | None) -> float:
    """Dot centered unit vectors; undefined correlations count as zero here."""
    if a is None or b is None:
        return 0.0
    if len(a) != len(b):
        raise ValueError("correlation requires equal-length channels")
    corr = math.fsum(x * y for x, y in zip(a, b))
    return max(-1.0, min(1.0, corr))


def _pearson_proxy(a: list[float], b: list[float]) -> float:
    """Pearson correlation, with zero for constant or short channels."""
    if len(a) != len(b):
        raise ValueError("correlation requires equal-length channels")
    return _normalized_correlation(_centered_unit_channel(a), _centered_unit_channel(b))


def _compute_topology_from_channels(
    channel_data: list[list[float]],
) -> tuple[
    float | None,
    float | None,
    float | None,
    float | None,
    int,
    int,
    float | None,
]:
    """Compute deterministic channel-mean / correlation proxies.

    Args:
        channel_data: List of per-channel sample lists (equal length).

    Returns:
        (mean_diff_proxy_net, mean_diff_proxy_abs, mean_diff_proxy_excess,
         defect_density, n_triangles, n_valid_triangles, topology_quality)

    These are **not** spatial winding / Skyrme charges. Empty or non-finite
    inputs return ``None`` metric fields (never fabricated zeros).
    """
    n_ch = len(channel_data)
    if n_ch == 0:
        return None, None, None, None, 0, 0, None

    # Channel means → proxy scalars (not conserved charges)
    means = [_channel_mean(ch) for ch in channel_data]

    # mean_diff_proxy_net: signed sum of alternating mean differences
    sorted_means = sorted(means)
    n = len(sorted_means)
    proxy_net = 0.0
    for i in range(n):
        diff = sorted_means[(i + 1) % n] - sorted_means[i]
        proxy_net += diff if i % 2 == 0 else -diff

    # mean_diff_proxy_abs: mean absolute pairwise mean differences
    proxy_abs = 0.0
    for i in range(n_ch):
        for j in range(i + 1, n_ch):
            proxy_abs += abs(means[i] - means[j])
    n_pairs = n_ch * (n_ch - 1) / 2
    proxy_abs = proxy_abs / n_pairs if n_pairs > 0 else 0.0

    proxy_net_norm = proxy_net / max(n_ch, 1)
    proxy_excess = max(proxy_abs - abs(proxy_net_norm), 0.0)

    # Triangles: n choose 3
    n_triangles = (n_ch * (n_ch - 1) * (n_ch - 2)) // 6 if n_ch >= 3 else 0

    # Valid triangles: triples where mean pairwise correlation > threshold
    n_valid_triangles = 0
    if n_ch >= 3:
        n_samples = len(channel_data[0]) if channel_data else 0
        if n_samples >= 2:
            # Normalize each channel once and reuse it for all pairs. This
            # avoids both repeated centering and a unit-dependent cutoff.
            normalized = [_centered_unit_channel(ch) for ch in channel_data]
            abs_corr = [[0.0] * n_ch for _ in range(n_ch)]
            for i in range(n_ch):
                for j in range(i + 1, n_ch):
                    c = abs(_normalized_correlation(normalized[i], normalized[j]))
                    abs_corr[i][j] = c
                    abs_corr[j][i] = c
            for i in range(n_ch):
                for j in range(i + 1, n_ch):
                    for k in range(j + 1, n_ch):
                        avg_corr = (abs_corr[i][j] + abs_corr[i][k] + abs_corr[j][k]) / 3.0
                        if avg_corr > _SIMILARITY_THRESHOLD:
                            n_valid_triangles += 1

    defect_density = proxy_abs / max(n_valid_triangles, 1)
    topology_quality = n_valid_triangles / max(n_triangles, 1) if n_triangles > 0 else 0.0

    # Non-finite → null metrics (align with base_real_topology missingness contract)
    for v in (proxy_net_norm, proxy_abs, proxy_excess, defect_density, topology_quality):
        if not math.isfinite(v):
            return None, None, None, None, n_triangles, 0, None

    return (
        proxy_net_norm,
        proxy_abs,
        proxy_excess,
        defect_density,
        n_triangles,
        n_valid_triangles,
        topology_quality,
    )


# Public alias: signal-derived channel-mean / correlation proxies (not spatial winding).
# Reused by other Level T implementations instead of hash-fabricated fixtures.
compute_topology_from_channels = _compute_topology_from_channels


def observed_proxy_metrics(row: "EEGLevelTSignalTopologyRow") -> dict[str, float] | None:
    """Return proxy metrics only when observed under the missingness contract.

    Requires ``is_valid``, known ``metric_kind``, and non-null proxy fields.
    Never coerces skipped/null zeros into observed winding charge.
    Legacy ``q_*`` aliases are returned only as named ``*_alias`` keys when valid.
    Consumers that need topology charge must not read ``q_net``/``q_abs``/``f_dress``
    directly after validators — use this helper or the ``mean_diff_proxy_*`` fields.
    """
    if not getattr(row, "is_valid", False):
        return None
    if getattr(row, "metric_kind", None) != _METRIC_KIND:
        return None
    net = row.mean_diff_proxy_net
    abs_v = row.mean_diff_proxy_abs
    excess = row.mean_diff_proxy_excess
    if net is None or abs_v is None or excess is None:
        return None
    # Guard against treating missingness-as-zero via legacy aliases alone.
    if row.q_net is None or row.q_abs is None or row.f_dress is None:
        return None
    return {
        "metric_kind": _METRIC_KIND,
        "mean_diff_proxy_net": float(net),
        "mean_diff_proxy_abs": float(abs_v),
        "mean_diff_proxy_excess": float(excess),
        # Legacy aliases mirror proxies; not spatial winding charges.
        "q_net_alias": float(row.q_net),
        "q_abs_alias": float(row.q_abs),
        "f_dress_alias": float(row.f_dress),
    }


def legacy_q_aliases_are_quarantined(row: "EEGLevelTSignalTopologyRow") -> bool:
    """True when legacy q_* columns must not be treated as winding charge.

    Retirement path after artifact validators: prefer ``mean_diff_proxy_*`` /
    ``observed_proxy_metrics``; treat raw ``q_*`` as validator-compat dual-write only.
    For ``channel_mean_correlation_proxy`` rows this is always True.
    """
    kind = getattr(row, "metric_kind", None)
    return kind != "phase_grid_topology"


# ---------------------------------------------------------------------------
# Per-window topology extraction
# ---------------------------------------------------------------------------

def compute_signal_topology_for_window(
    dataset_id: str,
    window: dict,
) -> EEGLevelTSignalTopologyRow:
    """Compute topology telemetry for a single signal window.

    Loads the source file, slices the specified sample range, and computes
    deterministic topology proxies.

    Args:
        dataset_id: Dataset identifier string.
        window: Dict with window metadata (from window_inventory.csv).

    Returns:
        EEGLevelTSignalTopologyRow with computed topology metrics.
    """
    row_id = window.get("row_id", "")
    source_file = window.get("file_path", "")
    window_id = window.get("window_id", "")
    warnings: list[str] = []

    def _make_skipped(status: str, reason: str) -> EEGLevelTSignalTopologyRow:
        # Missingness contract: never write 0.0 for unobserved / skipped metrics.
        return EEGLevelTSignalTopologyRow(
            dataset_id=dataset_id,
            row_id=row_id,
            source_file=source_file,
            window_id=window_id,
            window_start_s=float(window.get("window_start_s", 0.0) or 0.0),
            window_end_s=float(window.get("window_end_s", 0.0) or 0.0),
            sample_start=int(window.get("sample_start", 0) or 0),
            sample_end=int(window.get("sample_end", 0) or 0),
            n_channels=int(window.get("n_channels", 0) or 0),
            n_samples=int(window.get("n_samples", 0) or 0),
            sample_rate_hz=float(window.get("sample_rate_hz", 0.0) or 0.0),
            mean_diff_proxy_net=None,
            mean_diff_proxy_abs=None,
            mean_diff_proxy_excess=None,
            defect_density=None,
            n_triangles=0,
            n_valid_triangles=0,
            topology_quality=None,
            topology_status=status,
            metric_kind=_METRIC_KIND,
            q_net=None,
            q_abs=None,
            f_dress=None,
            warnings=[reason, _LEGACY_Q_ALIAS_WARNING],
            is_valid=False,
        )

    if window.get("canonical_signal") and window.get("dataset_id") != dataset_id:
        return _make_skipped("skipped_invalid_window", "canonical dataset mismatch")

    # Validate sample range
    try:
        sample_start = int(window.get("sample_start", 0) or 0)
        sample_end = int(window.get("sample_end", 0) or 0)
        n_channels = int(window.get("n_channels", 0) or 0)
        n_samples_w = int(window.get("n_samples", 0) or 0)
        sample_rate_hz = float(window.get("sample_rate_hz", 0.0) or 0.0)
        window_start_s = float(window.get("window_start_s", 0.0) or 0.0)
        window_end_s = float(window.get("window_end_s", 0.0) or 0.0)
    except (ValueError, TypeError) as e:
        return _make_skipped("skipped_invalid_window", f"Invalid window fields: {e}")

    if sample_end <= sample_start:
        return _make_skipped("skipped_invalid_window", f"sample_end ({sample_end}) <= sample_start ({sample_start})")

    if n_channels < 1:
        return _make_skipped("insufficient_channels", f"n_channels={n_channels} < 1")

    if n_channels < 3:
        warnings.append(f"n_channels={n_channels} < 3; n_triangles will be 0")

    # Canonical values are already windowed; never reopen the acquisition path.
    if window.get("canonical_signal"):
        channel_data = window["signal_values"]
        actual_channels = len(channel_data)
        n_actual_samples = len(channel_data[0])
    else:
        if not source_file or not Path(source_file).exists():
            return _make_skipped("skipped_unreadable_source", f"Source file not found: {source_file!r}")

        try:
            parse_rate = sample_rate_hz if sample_rate_hz and sample_rate_hz > 0 else None
            sig = parse_fixture_signal_file(source_file, sample_rate_hz=parse_rate)
        except Exception as e:
            return _make_skipped("skipped_parse_error", f"Parse error: {e}")

        if not sig.readable or not sig.samples:
            reason = "skipped_unreadable_source"
            detail = f"Source file not readable: {source_file!r}"
            if sig.errors and any("missing_sample_rate_hz" in e for e in sig.errors):
                reason = "skipped_missing_sample_rate"
                detail = f"Missing sample_rate_hz for source: {source_file!r}"
            return _make_skipped(reason, detail)
        if sig.sample_rate_source == "caller_explicit":
            warnings.append("sample_rate_source=caller_explicit; treat as non-scientific rate provenance")

        actual_end = min(sample_end, sig.n_samples or 0)
        actual_start = min(sample_start, actual_end)
        sliced_rows = sig.samples[actual_start:actual_end]

        if not sliced_rows:
            return _make_skipped("skipped_no_samples", "No samples in specified range")

        n_actual_samples = len(sliced_rows)
        if n_actual_samples < n_samples_w // 2:
            warnings.append(f"Window has {n_actual_samples} samples; expected {n_samples_w}")

        row_width = len(sliced_rows[0]) if sliced_rows else 0
        if row_width == 0:
            return _make_skipped("skipped_no_samples", "Zero-width sample rows")

        actual_channels = min(n_channels, row_width)
        channel_data = [[row[ch_idx] for row in sliced_rows] for ch_idx in range(actual_channels)]

    if actual_channels < n_channels:
        warnings.append(f"Source has {actual_channels} channels; window expected {n_channels}")

    # Determine topology status
    window_status = window.get("status", "ok")
    if window_status == "short_window":
        topo_status = "short_window"
    elif actual_channels < 3:
        topo_status = "insufficient_channels"
    else:
        topo_status = "ok"

    (
        proxy_net, proxy_abs, proxy_excess, defect_density,
        n_triangles, n_valid_triangles, topology_quality,
    ) = _compute_topology_from_channels(channel_data)

    if proxy_net is None:
        warnings.append("non_finite_or_empty_proxy_metrics")
        is_valid = False
    else:
        is_valid = True
    warnings.append(_LEGACY_Q_ALIAS_WARNING)

    return EEGLevelTSignalTopologyRow(
        dataset_id=dataset_id,
        row_id=row_id,
        source_file=source_file,
        window_id=window_id,
        window_start_s=window_start_s,
        window_end_s=window_end_s,
        sample_start=sample_start,
        sample_end=sample_end,
        n_channels=actual_channels,
        n_samples=n_actual_samples,
        sample_rate_hz=sample_rate_hz,
        mean_diff_proxy_net=proxy_net,
        mean_diff_proxy_abs=proxy_abs,
        mean_diff_proxy_excess=proxy_excess,
        defect_density=defect_density,
        n_triangles=n_triangles,
        n_valid_triangles=n_valid_triangles,
        topology_quality=topology_quality,
        topology_status=topo_status,
        metric_kind=_METRIC_KIND,
        q_net=proxy_net,
        q_abs=proxy_abs,
        f_dress=proxy_excess,
        warnings=warnings,
        is_valid=is_valid,
    )


def compute_signal_topology_rows(
    dataset_id: str,
    windows: list[dict],
) -> tuple[list[EEGLevelTSignalTopologyRow], list[dict]]:
    """Compute topology rows for all windows; collect skipped records separately.

    Args:
        dataset_id: Dataset identifier.
        windows: List of window dicts from window_inventory.csv.

    Returns:
        (topology_rows, skipped_windows) tuple.
    """
    rows: list[EEGLevelTSignalTopologyRow] = []
    skipped: list[dict] = []

    _SKIPPED_STATUSES = {
        "skipped_no_samples",
        "skipped_invalid_window",
        "skipped_unreadable_source",
        "skipped_parse_error",
        "skipped_missing_sample_rate",
    }

    for w in windows:
        row = compute_signal_topology_for_window(dataset_id, w)
        copy_window_evidence(row, w)
        if row.topology_status in _SKIPPED_STATUSES:
            skipped.append({
                "row_id": row.row_id,
                "source_file": row.source_file,
                "window_id": row.window_id,
                "reason": row.topology_status,
                "warnings": row.warnings,
            })
        else:
            rows.append(row)

    return rows, skipped


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

def build_topology_quality_report(
    rows: list[EEGLevelTSignalTopologyRow],
    skipped_windows: list[dict],
) -> dict:
    """Build topology quality report.

    Args:
        rows: Topology rows.
        skipped_windows: Skipped window records.

    Returns:
        Dict with quality statistics.
    """
    n_rows = len(rows)
    n_skipped = len(skipped_windows)
    n_windows = n_rows + n_skipped

    finite_rows = [
        r for r in rows
        if r.topology_quality is not None and math.isfinite(r.topology_quality)
    ]
    n_finite = len(finite_rows)

    mean_quality = (
        sum(float(r.topology_quality) for r in finite_rows) / n_finite if n_finite > 0 else 0.0
    )
    low_quality = sum(1 for r in finite_rows if float(r.topology_quality) < 0.25)

    # artifact dominance: mean_quality < 0.25 OR >half rows have quality < 0.25
    artifact_dominance = (
        mean_quality < 0.25 or
        (n_finite > 0 and low_quality > n_finite / 2)
    )

    quality_passed = (
        n_rows > 0 and
        n_finite == n_rows and
        not artifact_dominance
    )

    return {
        "dataset_id": rows[0].dataset_id if rows else "",
        "n_windows": n_windows,
        "n_topology_rows": n_rows,
        "n_skipped_windows": n_skipped,
        "mean_topology_quality": round(mean_quality, 6),
        "low_quality_windows": low_quality,
        "finite_topology_rows": n_finite,
        "feature_semantics": signal_topology_semantics(),
        "quality_passed": quality_passed,
    }


def build_signal_topology_artifact_report(
    rows: list[EEGLevelTSignalTopologyRow],
) -> dict:
    """Build artifact report for topology extraction run.

    Args:
        rows: Topology rows.

    Returns:
        Dict with artifact statistics.
    """
    dataset_id = rows[0].dataset_id if rows else ""
    n_rows = len(rows)

    qualities = [
        float(r.topology_quality)
        for r in rows
        if r.topology_quality is not None and math.isfinite(r.topology_quality)
    ]
    mean_q = sum(qualities) / len(qualities) if qualities else 0.0
    min_q = min(qualities) if qualities else 0.0
    low_quality = sum(1 for q in qualities if q < 0.25)
    insuff_ch = sum(1 for r in rows if r.topology_status == "insufficient_channels")

    artifact_dominance = (
        mean_q < 0.25 or
        (len(qualities) > 0 and low_quality > len(qualities) / 2)
    )

    return {
        "dataset_id": dataset_id,
        "n_topology_rows": n_rows,
        "mean_topology_quality": round(mean_q, 6),
        "min_topology_quality": round(min_q, 6),
        "low_quality_windows": low_quality,
        "insufficient_channel_windows": insuff_ch,
        "topology_artifact_dominance": artifact_dominance,
    }


def build_level_t_signal_omega_event(result: EEGLevelTSignalTopologyResult) -> dict:
    """Build omega event record for the topology extraction run."""
    _validate_safe_text(result.safe_claim)
    payload = (
        f"level_t_signal:{result.dataset_id}:{result.n_topology_rows}:"
        f"{result.n_windows}:{result.safe_claim}"
    )
    event_id = hashlib.sha256(payload.encode()).hexdigest()[:16]
    return {
        "event_id": event_id,
        "event_type": "level_t_signal_topology",
        "dataset_id": result.dataset_id,
        "n_windows": result.n_windows,
        "n_topology_rows": result.n_topology_rows,
        "n_skipped_windows": result.n_skipped_windows,
        "safe_claim": result.safe_claim,
        "forbidden_claims": result.forbidden_claims,
        "warnings": result.warnings[:20],
        "evidence_class": result.evidence_class,
        "run_mode": result.run_mode,
        "scientific_pass": result.scientific_pass,
        "metrics_are_empirical": result.metrics_are_empirical,
        "source_evidence": result.source_evidence,
        "metric_kind": result.metric_kind,
        "legacy_q_alias_warning": _LEGACY_Q_ALIAS_WARNING,
    }


# ---------------------------------------------------------------------------
# Output writing
# ---------------------------------------------------------------------------

def write_level_t_signal_outputs(
    result: EEGLevelTSignalTopologyResult,
    out_dir: str,
) -> dict[str, str]:
    """Write Level T signal topology outputs.

    Artifacts:
        features_t_signal.csv
        topology_quality_report.json
        artifact_report.json
        skipped_windows.json
        omega_event.json
        report.md

    Args:
        result: Aggregate topology extraction result.
        out_dir: Output directory path.

    Returns:
        Dict mapping artifact names to file paths written.
    """
    _validate_safe_text(result.safe_claim)
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, str] = {}

    # 1. features_t_signal.csv
    feat_file = out_path / "features_t_signal.csv"
    def _csv_cell(value: object) -> object:
        return "" if value is None else value

    _FEAT_COLS = [
        "dataset_id", "row_id", "source_file", "window_id",
        "window_start_s", "window_end_s", "sample_start", "sample_end",
        "n_channels", "n_samples", "sample_rate_hz",
        "metric_kind",
        "mean_diff_proxy_net", "mean_diff_proxy_abs", "mean_diff_proxy_excess",
        # Legacy aliases (same values when valid; empty when skipped/null).
        "q_net", "q_abs", "f_dress", "defect_density",
        "n_triangles", "n_valid_triangles", "topology_quality",
        "topology_status", "is_valid", "warnings", "evidence_class", "run_mode",
        "metrics_are_empirical", "scientific_pass", "source_evidence",
    ]
    import csv as _csv
    with open(feat_file, "w", newline="", encoding="utf-8") as f:
        writer = _csv.writer(f)
        writer.writerow(_FEAT_COLS)
        for row_dict in result.topology_rows:
            writer.writerow([
                row_dict.get("dataset_id", ""),
                row_dict.get("row_id", ""),
                row_dict.get("source_file", ""),
                row_dict.get("window_id", ""),
                row_dict.get("window_start_s", ""),
                row_dict.get("window_end_s", ""),
                row_dict.get("sample_start", ""),
                row_dict.get("sample_end", ""),
                row_dict.get("n_channels", ""),
                row_dict.get("n_samples", ""),
                row_dict.get("sample_rate_hz", ""),
                row_dict.get("metric_kind", _METRIC_KIND),
                _csv_cell(row_dict.get("mean_diff_proxy_net")),
                _csv_cell(row_dict.get("mean_diff_proxy_abs")),
                _csv_cell(row_dict.get("mean_diff_proxy_excess")),
                _csv_cell(row_dict.get("q_net")),
                _csv_cell(row_dict.get("q_abs")),
                _csv_cell(row_dict.get("f_dress")),
                _csv_cell(row_dict.get("defect_density")),
                row_dict.get("n_triangles", ""),
                row_dict.get("n_valid_triangles", ""),
                _csv_cell(row_dict.get("topology_quality")),
                row_dict.get("topology_status", ""),
                row_dict.get("is_valid", ""),
                "|".join(row_dict.get("warnings", [])),
                row_dict.get("evidence_class", ""), row_dict.get("run_mode", ""),
                row_dict.get("metrics_are_empirical", ""), row_dict.get("scientific_pass", ""),
                json.dumps(row_dict.get("source_evidence", {}), sort_keys=True),
            ])
    outputs["features_t_signal"] = str(feat_file)

    # 2. topology_quality_report.json
    tqr_file = out_path / "topology_quality_report.json"
    with open(tqr_file, "w", encoding="utf-8") as f:
        json.dump(result.topology_quality_report, f, indent=2)
    outputs["topology_quality_report"] = str(tqr_file)

    # 3. artifact_report.json
    ar_file = out_path / "artifact_report.json"
    with open(ar_file, "w", encoding="utf-8") as f:
        json.dump(result.artifact_report, f, indent=2)
    outputs["artifact_report"] = str(ar_file)

    # 4. skipped_windows.json
    sw_file = out_path / "skipped_windows.json"
    with open(sw_file, "w", encoding="utf-8") as f:
        json.dump({"skipped": result.skipped_windows}, f, indent=2)
    outputs["skipped_windows"] = str(sw_file)

    # 5. omega_event.json
    omega_file = out_path / "omega_event.json"
    with open(omega_file, "w", encoding="utf-8") as f:
        json.dump(result.omega_event, f, indent=2)
    outputs["omega_event"] = str(omega_file)

    # 6. report.md
    md = _build_markdown_report(result)
    md_file = out_path / "report.md"
    with open(md_file, "w", encoding="utf-8") as f:
        f.write(md)
    outputs["report"] = str(md_file)

    return outputs


def _build_markdown_report(result: EEGLevelTSignalTopologyResult) -> str:
    """Build Markdown summary report."""
    _validate_safe_text(result.safe_claim)

    md = "# EEG Level T Signal Topology Extraction\n\n"

    md += "## Stage\n\n"
    md += (
        "P10 — Level T signal topology scaffold. Consumes P8.2 signal-block "
        "window inventory and emits operational Level T topology telemetry "
        "candidates. Does NOT extract Level M features, run residual promotion, "
        "or implement Level O/C/Q.\n\n"
    )

    md += f"## Dataset\n\n`{result.dataset_id}`\n\n"

    md += "## Evidence watermark\n\n"
    md += f"- evidence_class: {result.evidence_class}\n"
    md += f"- run_mode: {result.run_mode}\n"
    md += f"- scientific_pass: {result.scientific_pass}\n"
    md += f"- metric_kind: {result.metric_kind}\n"
    md += f"- legacy_q_alias_note: {_LEGACY_Q_ALIAS_WARNING}\n\n"

    md += "## Input Signal Windows\n\n"
    md += f"- Total windows: {result.n_windows}\n"
    md += f"- Topology rows computed: {result.n_topology_rows}\n"
    md += f"- Skipped windows: {result.n_skipped_windows}\n\n"

    tqr = result.topology_quality_report
    md += "## Topology Quality\n\n"
    md += f"- Mean topology quality: {tqr.get('mean_topology_quality', 0.0):.4f}\n"
    md += f"- Low quality windows: {tqr.get('low_quality_windows', 0)}\n"
    md += f"- Finite topology rows: {tqr.get('finite_topology_rows', 0)}\n"
    md += f"- Quality passed: {tqr.get('quality_passed', False)}\n\n"

    ar = result.artifact_report
    md += "## Artifact Report\n\n"
    md += f"- Mean topology quality: {ar.get('mean_topology_quality', 0.0):.4f}\n"
    md += f"- Min topology quality: {ar.get('min_topology_quality', 0.0):.4f}\n"
    md += f"- Insufficient channel windows: {ar.get('insufficient_channel_windows', 0)}\n"
    md += f"- Topology artifact dominance: {ar.get('topology_artifact_dominance', False)}\n\n"

    md += "## Skipped Windows\n\n"
    if result.skipped_windows:
        for sw in result.skipped_windows[:10]:
            md += f"- {sw.get('row_id', '')}: {sw.get('reason', '')}\n"
    else:
        md += "_No windows skipped._\n"
    md += "\n"

    md += "## Safe Claim\n\n"
    md += f"{result.safe_claim}\n\n"

    md += "## Forbidden Claims\n\n"
    if result.forbidden_claims:
        for fc in result.forbidden_claims:
            md += f"- {fc}\n"
    else:
        md += (
            "_None. No consciousness, self, soul, liberation, afterlife, "
            "enlightenment, or ontology proof claims._\n"
        )
    md += "\n"

    if result.warnings:
        md += f"## Warnings ({len(result.warnings)})\n\n"
        for w in result.warnings[:10]:
            md += f"- {w}\n"
        md += "\n"

    md += "## Next Required Step\n\n"
    md += (
        "Join Level M signal features and Level T signal topology telemetry "
        "in a future signal-level residual benchmark.\n\n"
    )

    md += "---\n"
    md += (
        "**Guardrail:** This signal topology telemetry does not validate "
        "cognition, affect, physiology, or any metaphysical property.\n"
    )
    return md
