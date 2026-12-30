"""Hypothesis pipeline — runs a sim spec, writes summary.json + RunRecord.json.

Usage:
  python -m pipelines.hypothesis --spec governance/specs/HYP-20260506-002.yaml \
                                  --output artifacts

Outputs (in --output dir):
  summary.json    — metrics + verdict (existing format)
  RunRecord.json  — v0.1 run artifact contract
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple


# ── Evidence watermarks ───────────────────────────────────────────────────────

_EVIDENCE_SYNTHETIC = "synthetic_hypothesis_demonstration"
_EVIDENCE_SCAFFOLD = "governance_hypothesis_scaffold"
_METRIC_KIND_CGL = "cgl_topology_metrics"
_METRIC_KIND_BLOCKED = "scaffold_metrics_unavailable"
_EMPIRICAL_DATA_MODES = frozenset(
    {"empirical", "openneuro", "external", "real", "descriptive_empirical"}
)
_MOCK_DATA_MODES = frozenset({"mock", "dry_run", "offline_fixture", "scaffold"})


def _normalize_data_mode(raw: Optional[str]) -> str:
    if raw is None or str(raw).strip() == "":
        return "synthetic"
    return str(raw).strip().lower()


def _watermarks_for(
    data_mode: str,
    *,
    seed_imputed: bool,
    metrics_finite: bool,
    metric_kind: str,
) -> Dict[str, Any]:
    """Fail-closed provenance stamps for hypothesis artifacts.

    This pipeline only integrates synthetic CGL fields. Declaring
    ``data_mode=openneuro`` / ``empirical`` without an empirical adapter still
    yields non-empirical metrics — never flip ``metrics_are_empirical`` or
    ``scientific_pass`` true from CGL-only output.
    """
    del metrics_finite  # reserved for future non-CGL adapters; CGL path already gates NaNs
    mode = _normalize_data_mode(data_mode)
    is_mock = mode in _MOCK_DATA_MODES
    is_empirical_claim = mode in _EMPIRICAL_DATA_MODES
    # CGL / blocked scaffold metrics are never empirical evidence.
    metrics_are_empirical = False
    scientific_pass = False
    if is_mock or metric_kind == _METRIC_KIND_BLOCKED or is_empirical_claim:
        # Empirical claim without empirical adapter → scaffold watermark.
        evidence_class = _EVIDENCE_SCAFFOLD
    else:
        evidence_class = _EVIDENCE_SYNTHETIC
    if is_mock:
        run_mode = "mock"
    elif is_empirical_claim:
        # Actual compute mode remains synthetic CGL despite the claimed data_mode.
        run_mode = "synthetic"
    else:
        run_mode = "synthetic"
    _ = seed_imputed  # surfaced on metrics; blocks any future empirical promotion
    return {
        "evidence_class": evidence_class,
        "run_mode": run_mode,
        "metrics_are_empirical": metrics_are_empirical,
        "scientific_pass": scientific_pass,
        "metric_kind": metric_kind,
    }


def _coerce_sim_params(raw: Optional[Dict[str, Any]]) -> Tuple[Dict[str, Any], bool, bool, bool]:
    """Return (sim_params, seed_imputed, n_imputed, steps_imputed)."""
    src = dict(raw or {})
    seed_imputed = "seed" not in src
    n_imputed = "N" not in src
    steps_imputed = "n_steps" not in src
    return (
        {
            "N": int(src.get("N", 32)),
            "n_steps": int(src.get("n_steps", 20)),
            "seed": int(src.get("seed", 0)),
        },
        seed_imputed,
        n_imputed,
        steps_imputed,
    )


def _run_cgl_topology(sim_params: Dict[str, Any]) -> Dict[str, Any]:
    """Integrate complex Ginzburg-Landau and compute real topology metrics.

    Raises ValueError on non-finite divergence. Never fabricates Q/Qabs/f_dress.
    """
    import numpy as np
    from core.topology import compute_Qz, compute_f_dress

    N = int(sim_params["N"])
    n_steps = int(sim_params["n_steps"])
    seed = int(sim_params["seed"])

    rng = np.random.default_rng(seed)
    psi = 0.1 * (rng.standard_normal((N, N)) + 1j * rng.standard_normal((N, N)))

    c1, c2, dt = 0.5, -0.5, 0.05
    intensities = []
    for _ in range(n_steps):
        lap = (
            np.roll(psi, 1, 0) + np.roll(psi, -1, 0) +
            np.roll(psi, 1, 1) + np.roll(psi, -1, 1) - 4 * psi
        )
        psi = psi + dt * (psi + (1 + 1j * c1) * lap - (1 + 1j * c2) * np.abs(psi) ** 2 * psi)
        intensities.append(float(np.abs(psi).mean()))

    if not np.all(np.isfinite(psi)):
        raise ValueError(f"CGL integration diverged (N={N}, n_steps={n_steps}, seed={seed})")

    I = np.array(intensities)
    # compute_Qz returns (Qz_array, Qabs_array); use axis=2 convention.
    Qz_arr, Qabs_arr = compute_Qz(psi[:, :, np.newaxis])
    Qz = float(Qz_arr[0])
    Qabs = float(Qabs_arr[0])
    f_dress = float(compute_f_dress(Qz_arr, Qabs_arr))
    if not all(np.isfinite([Qz, Qabs, f_dress, float(I.mean())])):
        raise ValueError("Non-finite topology metrics after CGL integration")

    return {
        "I_mean": round(float(I.mean()), 6),
        "I_std": round(float(I.std()), 6),
        "I_final": round(float(I[-1]), 6),
        "n_steps": n_steps,
        "Qz": round(Qz, 6),
        "Qabs": round(Qabs, 6),
        "f_dress": round(f_dress, 6),
        # Governance threshold aliases (Q_mean / Qabs_mean / f_dress_mean).
        "Q_mean": round(Qz, 6),
        "Qabs_mean": round(Qabs, 6),
        "f_dress_mean": round(f_dress, 6),
        "n_samples": n_steps,
        "N": N,
        "seed": seed,
        "metric_kind": _METRIC_KIND_CGL,
    }


# ── YAML loader (stdlib only) ─────────────────────────────────────────────────

def _load_yaml_simple(path: Path) -> Dict[str, Any]:
    """Minimal YAML parser sufficient for flat + one-level-nested spec files.
    No external deps required.
    """
    try:
        import yaml  # type: ignore
        with open(path) as fh:
            return yaml.safe_load(fh) or {}
    except ImportError:
        pass

    result: Dict[str, Any] = {}
    current_key: Optional[str] = None
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.rstrip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if stripped.endswith(">"):
            key = stripped.rstrip(">:").strip().rstrip(":")
            parts = []
            i += 1
            while i < len(lines) and (lines[i].startswith("  ") or lines[i].strip() == ""):
                parts.append(lines[i].strip())
                i += 1
            result[key] = " ".join(p for p in parts if p)
            continue
        if ":" in stripped and not stripped.startswith(" "):
            key, _, val = stripped.partition(":")
            key = key.strip()
            val = val.strip()
            if val:
                result[key] = _coerce(val)
                current_key = None
            else:
                current_key = key
                result[key] = {}
            i += 1
        elif current_key and stripped.startswith("  "):
            sub = stripped.strip()
            if ":" in sub:
                k2, _, v2 = sub.partition(":")
                result[current_key][k2.strip()] = _coerce(v2.strip())
            i += 1
        else:
            i += 1
    return result


def _coerce(val: str) -> Any:
    if val.lower() in ("true", "yes"):
        return True
    if val.lower() in ("false", "no"):
        return False
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        pass
    return val


# ── Hypothesis runner ─────────────────────────────────────────────────────────

# ── canonical spec and threshold evaluation ───────────────────────────────────

_CANONICAL_THRESHOLD_KEYS = frozenset({"I_mean_min", "Qabs_max", "I_std_max", "auc_min", "p_max", "n_shuffles"})
_SYNTHETIC_THRESHOLDS = {"I_mean_min": ("I_mean", "min"), "Qabs_max": ("Qabs", "max"), "I_std_max": ("I_std", "max")}
_OPENNEURO_THRESHOLDS = {"auc_min": ("heldout_auc", "min"), "p_max": ("p_value", "max")}
_DATA_MODES = frozenset({"synthetic", "openneuro"})


def _canonical_spec(raw: Any, default_id: str) -> Dict[str, Any]:
    """Map the governance schema and the documented flat schema onto one canonical record.

    Governance form (what ``governance/specs`` uses): ``id``, ``claim_type``, ``layer``,
    ``data{mode, dataset_id, params}``, ``discriminator{mode, config}``,
    ``pass_fail{criteria, thresholds}``. Documented flat form (legacy aliases): ``spec_id``,
    ``data_mode``, ``dataset_id``, ``sim_params``, ``threshold``. A field declared in both forms
    must agree; a conflict is an error, never a silent choice.
    """
    if not isinstance(raw, Mapping):
        raise ValueError("hypothesis spec must be a mapping")
    data = raw.get("data") if isinstance(raw.get("data"), Mapping) else {}
    pass_fail = raw.get("pass_fail") if isinstance(raw.get("pass_fail"), Mapping) else {}
    discriminator = raw.get("discriminator") if isinstance(raw.get("discriminator"), Mapping) else {}
    params = data.get("params") if isinstance(data.get("params"), Mapping) else {}

    def _pick(name: str, *candidates: Tuple[str, Any]) -> Any:
        present = [(label, value) for label, value in candidates if value is not None and value != ""]
        if not present:
            return None
        label0, first = present[0]
        for label, value in present[1:]:
            if value != first:
                raise ValueError(f"Conflicting {name}: {label0}={first!r} vs {label}={value!r}")
        return first

    spec_id = _pick("spec id", ("spec_id", raw.get("spec_id")), ("id", raw.get("id"))) or default_id
    data_mode = _pick("data mode", ("data.mode", data.get("mode")), ("data_mode", raw.get("data_mode"))) or "synthetic"
    if data_mode not in _DATA_MODES:
        raise ValueError(f"unsupported data mode {data_mode!r}")
    dataset_id = _pick("dataset id", ("data.dataset_id", data.get("dataset_id")), ("dataset_id", raw.get("dataset_id")))

    flat_sim = raw.get("sim_params") if isinstance(raw.get("sim_params"), Mapping) else {}
    sim_params = dict(flat_sim) if flat_sim else {k: params[k] for k in ("N", "n_steps", "seed") if k in params}

    flat_thresholds = raw.get("threshold") if raw.get("threshold") is not None else {}
    governed_thresholds = pass_fail.get("thresholds") if pass_fail.get("thresholds") is not None else {}
    if not isinstance(flat_thresholds, Mapping) or not isinstance(governed_thresholds, Mapping):
        raise ValueError("threshold blocks must be mappings")
    thresholds: Dict[str, Any] = {}
    for key in sorted(set(flat_thresholds) | set(governed_thresholds)):
        thresholds[key] = _pick(
            f"threshold {key}",
            (f"threshold.{key}", flat_thresholds.get(key)),
            (f"pass_fail.thresholds.{key}", governed_thresholds.get(key)),
        )
    unknown = set(thresholds) - _CANONICAL_THRESHOLD_KEYS
    if unknown:
        raise ValueError(f"Unknown threshold key(s): {sorted(unknown)}")

    return {
        "spec_id": str(spec_id),
        "claim_type": raw.get("claim_type"),
        "layer": raw.get("layer"),
        "data_mode": str(data_mode),
        "dataset_id": dataset_id,
        "data_params": dict(params),
        "sim_params": sim_params,
        "thresholds": thresholds,
        "discriminator": dict(discriminator),
        "criteria": pass_fail.get("criteria"),
    }


def _evaluate_thresholds(metrics: Mapping[str, Any], thresholds: Mapping[str, Any], mapping: Mapping[str, Any]) -> list:
    """Failures for thresholds that map onto a metric. Thresholds are inclusive (>= min, <= max)."""
    failures: list = []
    for key, (metric, kind) in mapping.items():
        if key not in thresholds or metric not in metrics:
            continue
        value = float(metrics[metric])
        limit = float(thresholds[key])
        if kind == "min" and value < limit:
            failures.append(f"{metric} {value:.6f} < {key} {limit}")
        if kind == "max" and value > limit:
            failures.append(f"{metric} {value:.6f} > {key} {limit}")
    return failures


def _run_declared_data(
    spec: Dict[str, Any],
    spec_path: Path,
    out_dir: Path,
    now: datetime,
    *,
    allow_network: bool,
    cache_root: Optional[Path],
    max_recordings: int,
    max_epochs_per_recording: int,
    source_base_url: Optional[str],
) -> Dict[str, Any]:
    """Run a spec whose declared data is not the synthetic simulation (OpenNeuro, chunked)."""
    from pipelines import openneuro_chunked as oc

    thresholds = spec["thresholds"]
    discriminator = spec["discriminator"]
    disc_mode = discriminator.get("mode")
    dataset_id = spec["dataset_id"]
    reason: Optional[str] = None
    metrics: Dict[str, Any] = {}
    scope: Dict[str, Any] = {}
    epoch_rows: list = []
    chunk_rows: list = []
    t0 = time.monotonic()

    if spec["data_mode"] != "openneuro":
        reason = f"data mode {spec['data_mode']!r} is not executable by this runner"
    elif disc_mode != "stimulus_sweep":
        reason = f"discriminator {disc_mode!r} is not implemented for openneuro data"
    elif not allow_network:
        reason = "network access to OpenNeuro was not approved for this run (pass --allow-network)"
    elif dataset_id not in oc.TASK_BY_DATASET:
        reason = f"no stimulus task is registered for {dataset_id!r}"
    else:
        from tools.data_access.approved_adapter import ApprovedAcquisitionAdapter

        config = discriminator.get("config") or {}
        cache = Path(cache_root) if cache_root else out_dir / "chunk_cache"
        declared_cap = int(spec["data_params"].get("max_files", max_recordings))
        result = oc.run_stimulus_sweep(
            adapter=ApprovedAcquisitionAdapter(cache_root=cache),
            dataset_id=str(dataset_id),
            task=oc.TASK_BY_DATASET[str(dataset_id)],
            base_url=source_base_url or oc.S3_BASE_URL,
            allow_network=True,
            max_recordings=min(int(max_recordings), declared_cap),
            max_epochs_per_recording=int(max_epochs_per_recording),
            n_shuffles=int(thresholds.get("n_shuffles", 200)),
            seed=int(spec["sim_params"].get("seed", 0)),
            sweep_range_ms=tuple(config.get("sweep_range_ms", (-200, 400))),
            step_ms=int(config.get("step_ms", 10)),
        )
        metrics = dict(result.metrics)
        scope = dict(result.scope, declared_max_files=declared_cap, max_recordings_requested=int(max_recordings))
        epoch_rows = result.epoch_rows
        chunk_rows = result.chunk_rows

    scalar_metrics = {k: v for k, v in metrics.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    if reason is None and scalar_metrics and not all(math.isfinite(float(v)) for v in scalar_metrics.values()):
        reason = "non-finite statistic; nothing can be concluded"
    threshold_failures = _evaluate_thresholds(scalar_metrics, thresholds, _OPENNEURO_THRESHOLDS) if scalar_metrics else []
    unevaluable = sorted(k for k in thresholds if k not in _OPENNEURO_THRESHOLDS and k != "n_shuffles")
    if reason is None and unevaluable:
        reason = f"threshold(s) {unevaluable} cannot be evaluated for openneuro stimulus_sweep"
    if reason is None and not any(k in _OPENNEURO_THRESHOLDS for k in thresholds):
        reason = "no thresholds declared; nothing was evaluated"
    verdict = "FAIL" if threshold_failures else ("ambiguous" if reason else "PASS")
    elapsed_s = round(time.monotonic() - t0, 3)
    # Real recordings were scored only when scalar metrics exist. Even then the verdict is an
    # operational-definition test, never a confirmation: scientific_pass stays False.
    executed = bool(scalar_metrics)
    marks = {
        "evidence_class": "bounded_empirical_operational_test" if executed else _EVIDENCE_SCAFFOLD,
        "run_mode": "openneuro_chunked" if executed else "scaffold",
        "metrics_are_empirical": executed,
        "scientific_pass": False,
        "metric_kind": "stimulus_sweep_heldout_auc" if executed else _METRIC_KIND_BLOCKED,
    }

    blob = json.dumps(
        {"spec_id": spec["spec_id"], "data_mode": "openneuro", "dataset_id": dataset_id,
         "discriminator": discriminator, "thresholds": thresholds,
         "max_recordings": int(max_recordings), "max_epochs": int(max_epochs_per_recording)},
        sort_keys=True, separators=(",", ":"),
    )
    run_id = hashlib.sha256(blob.encode()).hexdigest()[:16]

    metrics_csv = out_dir / "metrics.csv"
    with metrics_csv.open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["metric", "value"])
        for key, value in scalar_metrics.items():
            writer.writerow([key, value])
    summary_json = out_dir / "summary.json"
    executed_mode = "openneuro" if metrics else None  # None: nothing was executed on any data
    summary = {
        "spec_id": spec["spec_id"],
        "run_id": run_id,
        "verdict": verdict,
        "verdict_reason": reason,
        "threshold_failures": threshold_failures,
        "metrics_summary": scalar_metrics,
        "data_mode": executed_mode,
        "declared_data_mode": spec["data_mode"],
        "dataset_id": dataset_id,
        "scope": scope,
        "criteria": spec.get("criteria"),
        "elapsed_s": elapsed_s,
        "created_at": now.isoformat(),
        **marks,
    }
    summary_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    if epoch_rows:
        with (out_dir / "epochs.csv").open("w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(epoch_rows[0].keys()))
            writer.writeheader()
            writer.writerows(epoch_rows)
    manifest_json = out_dir / "acquisition_manifest.json"
    manifest_json.write_text(json.dumps({"scope": scope, "chunks": chunk_rows}, indent=2, default=str), encoding="utf-8")

    from runs.run_record import RunRecordV1

    run_record_json = out_dir / "RunRecord.json"
    record = RunRecordV1.make(
        run_id=run_id,
        run_kind="hypothesis",
        elapsed_s=elapsed_s,
        spec_id=spec["spec_id"],
        claim_type=spec.get("claim_type"),
        layer=spec.get("layer"),
        data_mode=executed_mode,
        dataset_id=dataset_id,
        verdict=verdict,
        metrics=scalar_metrics,
        artifacts={
            "metrics.csv": str(metrics_csv),
            "summary.json": str(summary_json),
            "acquisition_manifest.json": str(manifest_json),
            "RunRecord.json": str(run_record_json),
        },
        source=str(spec_path),
        _now=now,
        evidence_class=marks["evidence_class"],
        run_mode=marks["run_mode"],
        metrics_are_empirical=marks["metrics_are_empirical"],
        scientific_pass=marks["scientific_pass"],
        metric_kind=marks["metric_kind"],
    )
    record.write_json(run_record_json)
    return summary


def run(
    spec_path: Path,
    out_dir: Path,
    _now: Optional[datetime] = None,
    *,
    allow_network: bool = False,
    cache_root: Optional[Path] = None,
    max_recordings: int = 5,
    max_epochs_per_recording: int = 120,
    source_base_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute a hypothesis spec and write artifacts. Returns summary dict."""
    now = _now or datetime.now(timezone.utc)
    spec = _canonical_spec(_load_yaml_simple(Path(spec_path)), default_id=Path(spec_path).stem)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if spec["data_mode"] != "synthetic":
        return _run_declared_data(
            spec, Path(spec_path), out_dir, now,
            allow_network=allow_network, cache_root=Path(cache_root) if cache_root else None,
            max_recordings=max_recordings, max_epochs_per_recording=max_epochs_per_recording,
            source_base_url=source_base_url,
        )

    spec_id = spec["spec_id"]
    sim_params, seed_imputed, n_imputed, steps_imputed = _coerce_sim_params(spec["sim_params"])

    t0 = time.monotonic()
    metrics = _run_cgl_topology(sim_params)
    elapsed_s = time.monotonic() - t0
    metrics["seed_imputed"] = seed_imputed
    metrics["N_imputed"] = n_imputed
    metrics["n_steps_imputed"] = steps_imputed
    marks = _watermarks_for(
        "synthetic",
        seed_imputed=seed_imputed,
        metrics_finite=True,
        metric_kind=_METRIC_KIND_CGL,
    )

    # ── verdict ───────────────────────────────────────────────────────────────
    # PASS requires every declared threshold to be evaluated on the data this run used.
    # A failed threshold is a definitive FAIL; anything not evaluated is 'ambiguous'.
    thresholds = spec["thresholds"]
    metrics_for_thresholds = {"I_mean": metrics["I_mean"], "Qabs": metrics["Qabs"], "I_std": metrics["I_std"]}
    threshold_failures = _evaluate_thresholds(metrics_for_thresholds, thresholds, _SYNTHETIC_THRESHOLDS)
    declared_mode = spec["data_mode"]
    unevaluable = sorted(k for k in thresholds if k not in _SYNTHETIC_THRESHOLDS and k != "n_shuffles")
    verdict_reason = None
    if unevaluable:
        verdict_reason = f"threshold(s) {unevaluable} cannot be evaluated on synthetic data"
    elif not any(k in _SYNTHETIC_THRESHOLDS for k in thresholds):
        verdict_reason = "no thresholds declared; nothing was evaluated"
    if threshold_failures:
        verdict = "FAIL"
    elif verdict_reason is not None:
        verdict = "ambiguous"
    else:
        verdict = "PASS"

    # ── run_id ────────────────────────────────────────────────────────────────
    blob = json.dumps(
        {"spec_id": spec_id, "sim_params": sim_params},
        sort_keys=True, separators=(",", ":"),
    )
    run_id = hashlib.sha256(blob.encode()).hexdigest()[:16]

    # ── write metrics.csv ─────────────────────────────────────────────────────
    metrics_csv = out_dir / "metrics.csv"
    with metrics_csv.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["metric", "value"])
        for k, v in metrics.items():
            w.writerow([k, v])

    # ── write summary.json ────────────────────────────────────────────────────
    from core.topology import Q_SIGN_CONVENTION

    summary = {
        "spec_id": spec_id,
        "run_id": run_id,
        "verdict": verdict,
        "threshold_failures": threshold_failures,
        "metrics_summary": metrics,
        "elapsed_s": round(elapsed_s, 3),
        "created_at": now.isoformat(),
        "data_mode": "synthetic",
        "declared_data_mode": declared_mode,
        "verdict_reason": verdict_reason,
        "q_sign_convention": Q_SIGN_CONVENTION,
        **marks,
    }
    summary_json = out_dir / "summary.json"
    summary_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # ── write RunRecord.json ──────────────────────────────────────────────────
    from runs.run_record import RunRecordV1

    run_record_json = out_dir / "RunRecord.json"

    record = RunRecordV1.make(
        run_id=run_id,
        run_kind="hypothesis",
        elapsed_s=round(elapsed_s, 3),
        spec_id=spec_id,
        claim_type=spec["claim_type"],
        layer=spec["layer"],
        data_mode="synthetic",  # the only mode the synthetic path executes
        dataset_id=spec["dataset_id"],
        verdict=verdict,
        metrics=metrics,
        artifacts={
            "metrics.csv": str(metrics_csv),
            "summary.json": str(summary_json),
            "RunRecord.json": str(run_record_json),
        },
        source=str(spec_path),
        _now=now,
        evidence_class=marks["evidence_class"],
        run_mode=marks["run_mode"],
        metrics_are_empirical=marks["metrics_are_empirical"],
        scientific_pass=marks["scientific_pass"],
        metric_kind=marks["metric_kind"],
    )
    record.write_json(run_record_json)

    return summary


# ── Governance-module API (used by tests/test_governance.py) ─────────────────

def run_hypothesis(
    spec: Any,
    output_dir: Optional[Path] = None,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Execute a validated HypothesisSpec (governance module) and produce a summary.

    Args:
        spec: A fully validated HypothesisSpec from governance.spec.
        output_dir: Root output directory; run artifacts go in output_dir/<run_id>/.
        db_path: Optional SQLite DB path for run logging.

    Raises:
        governance.validate.ValidationError: if spec fails governance rules.

    Never fabricates Q/Qabs/f_dress from rng.normal. Metrics come from CGL
    topology (or are blocked as unavailable). Threshold "pass" is engineering-
    only; scientific_pass stays false for synthetic/scaffold/seed-imputed runs.
    """
    from governance.validate import validate_spec

    validate_spec(spec)

    data_mode = _normalize_data_mode(spec.data.mode if spec.data else "synthetic")
    raw_params = dict(spec.data.params) if spec.data and spec.data.params else {}
    sim_params, seed_imputed, n_imputed, steps_imputed = _coerce_sim_params(raw_params)

    blob = json.dumps(
        {
            "spec_id": spec.id,
            "claim_type": spec.claim_type,
            "sim_params": sim_params,
            "data_mode": data_mode,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    run_id = hashlib.sha256(blob.encode()).hexdigest()[:16]
    out_dir = Path(output_dir or "artifacts") / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.monotonic()

    _DB_AVAILABLE = True
    try:
        from database.database import add_artifact, add_metric, connect, finish_run, start_run
    except ImportError:
        _DB_AVAILABLE = False

    db_run_id: Optional[int] = None
    db_conn = None
    if db_path and _DB_AVAILABLE:
        db_conn = connect(db_path)
        db_run_id = start_run(
            db_conn,
            name=spec.id,
            kind=f"hypothesis/{spec.claim_type}",
            params={"spec_id": spec.id, "claim_type": spec.claim_type, "run_id": run_id},
        )

    from core.topology import Q_SIGN_CONVENTION

    metrics = _run_cgl_topology(sim_params)
    metrics["seed_imputed"] = seed_imputed
    metrics["N_imputed"] = n_imputed
    metrics["n_steps_imputed"] = steps_imputed

    marks = _watermarks_for(
        data_mode,
        seed_imputed=seed_imputed,
        metrics_finite=True,
        metric_kind=_METRIC_KIND_CGL,
    )

    thresholds = spec.pass_fail.thresholds if spec.pass_fail else {}
    if not thresholds:
        verdict = "ambiguous"
    else:
        results = []
        for key, min_val in thresholds.items():
            metric_key = f"{key}_mean" if f"{key}_mean" in metrics else key
            if metric_key in metrics:
                results.append(metrics[metric_key] >= min_val)
        engineering = "pass" if results and all(results) else ("fail" if results else "ambiguous")
        # Fail-closed: never emit engineering "pass" when metrics are not empirical
        # AND the caller asked for an empirical-sounding data mode without a real
        # empirical pipeline — synthetic pass is allowed as engineering-only.
        if engineering == "pass" and marks["metrics_are_empirical"] is False and data_mode in _EMPIRICAL_DATA_MODES:
            verdict = "blocked_non_empirical"
        else:
            verdict = engineering

    metrics_csv = out_dir / "metrics.csv"
    with open(metrics_csv, "w", newline="", encoding="utf-8") as fh:
        import csv as _csv
        writer = _csv.DictWriter(fh, fieldnames=["metric", "value"])
        writer.writeheader()
        for k, v in metrics.items():
            writer.writerow({"metric": k, "value": v})

    now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    summary: Dict[str, Any] = {
        "spec_id": spec.id,
        "title": spec.title,
        "claim_type": spec.claim_type,
        "layer": spec.layer,
        "validation_status": "valid",
        "run_id": run_id,
        "started_at": now_iso,
        "data_mode": data_mode,
        "metrics_summary": metrics,
        "q_sign_convention": Q_SIGN_CONVENTION,
        "verdict": verdict,
        "artifacts": {
            "metrics_csv": str(metrics_csv),
            "summary_json": str(out_dir / "summary.json"),
            "RunRecord.json": str(out_dir / "RunRecord.json"),
        },
        **marks,
    }

    summary_json = out_dir / "summary.json"
    with open(summary_json, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)

    from runs.run_record import RunRecordV1

    run_record_json = out_dir / "RunRecord.json"
    record = RunRecordV1.make(
        run_id=run_id,
        run_kind="hypothesis",
        elapsed_s=round(time.monotonic() - t0, 3),
        spec_id=spec.id,
        claim_type=spec.claim_type,
        layer=spec.layer,
        data_mode=data_mode,
        dataset_id=(spec.data.dataset_id if spec.data else None) or None,
        verdict=verdict,
        metrics=metrics,
        artifacts={
            "metrics.csv": str(metrics_csv),
            "summary.json": str(summary_json),
            "RunRecord.json": str(run_record_json),
        },
        source=f"governance:{spec.id}",
        evidence_class=marks["evidence_class"],
        run_mode=marks["run_mode"],
        metrics_are_empirical=marks["metrics_are_empirical"],
        scientific_pass=marks["scientific_pass"],
        metric_kind=marks["metric_kind"],
    )
    record.write_json(run_record_json)

    if db_conn and db_run_id is not None:
        for name, value in metrics.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                add_metric(db_conn, db_run_id, name, float(value), source=spec.id)
        add_artifact(db_conn, db_run_id, str(summary_json), kind="summary_json")
        add_artifact(db_conn, db_run_id, str(metrics_csv), kind="metrics_csv")
        finish_run(db_conn, db_run_id, status="finished")
        db_conn.close()

    return summary


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Run a hypothesis spec")
    parser.add_argument("--spec", required=True, help="Path to .yaml spec file")
    parser.add_argument("--output", required=True, help="Output directory")
    parser.add_argument("--allow-network", action="store_true",
                        help="Approve bounded OpenNeuro chunk access through the approved adapter (default: off)")
    parser.add_argument("--cache-root", default=None, help="Chunk cache directory (default: <output>/chunk_cache)")
    parser.add_argument("--max-recordings", type=int, default=5, help="Recordings to process (capped by the spec)")
    parser.add_argument("--max-epochs", type=int, default=120, help="TMS epochs per recording (and as many controls)")
    args = parser.parse_args()
    summary = run(
        Path(args.spec), Path(args.output),
        allow_network=args.allow_network,
        cache_root=Path(args.cache_root) if args.cache_root else None,
        max_recordings=args.max_recordings,
        max_epochs_per_recording=args.max_epochs,
    )
    metrics = summary["metrics_summary"]
    shown = {k: metrics[k] for k in ("I_mean", "heldout_auc", "p_value") if k in metrics}
    print(f"[hypothesis] spec={summary['spec_id']} run_id={summary['run_id']} "
          f"verdict={summary['verdict']} {shown} scientific_pass={summary.get('scientific_pass')}")
    if summary.get("verdict_reason"):
        print(f"[hypothesis] reason: {summary['verdict_reason']}")


if __name__ == "__main__":
    main()
