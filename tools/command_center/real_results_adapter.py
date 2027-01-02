"""Read empirical BTC/ICFT result artifacts into a stable Command Center payload."""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESULTS_ROOT = REPOSITORY_ROOT / "outputs/btc_icft/ds005620/full_21_optimized"
DEFAULT_PITNN_COHORT_ROOT = REPOSITORY_ROOT / "outputs/pitnn_cohort/ds005620"
DEFAULT_DS000245_ROOT = REPOSITORY_ROOT / "data" / "ds000245"
def _load_viewer_shapes():
    """Load the sibling checks by path: inside Awareness Studio another `tools`
    package can shadow this repository's one (see `build_vortex_field_payload`)."""
    name = "neurotopology_viewer_shapes"
    module = sys.modules.get(name)
    if module is None:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("viewer_shapes.py"))
        if spec is None or spec.loader is None:
            raise ImportError("Cannot load viewer shape validators")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(name, None)
            raise
    return module


shapes = _load_viewer_shapes()

SCHEMA_VERSION = "command-center-real-results/v1"
PROXY_METRICS = {
    "q_net": "channel-mean topology proxy; not a demonstrated conserved physical charge",
    "f_dress": "topology dressing proxy; not a validated thermodynamic friction or TUR estimator",
    "defect_density": "triangle-based proxy from the current Level T method",
}


def _number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _result_root(root: str | Path | None = None) -> Path:
    return Path(root or os.getenv("NEUROTOPOLOGY_RESULTS_ROOT", DEFAULT_RESULTS_ROOT))


def _read_manifest(root: Path) -> dict[str, Any]:
    path = root / "manifest.json"
    if not path.exists():
        return {"processed_subjects": {}, "failed_subjects": {}, "source": str(path)}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"processed_subjects": {}, "failed_subjects": {}, "source": str(path), "read_error": "manifest_unreadable"}
    if not isinstance(data, dict):
        return {"processed_subjects": {}, "failed_subjects": {}, "source": str(path), "read_error": "manifest_not_object"}
    data.setdefault("processed_subjects", {})
    data.setdefault("failed_subjects", {})
    data["source"] = str(path)
    return data


def _reports(root: Path) -> list[str]:
    names = sorted({*root.glob("REPORT_*.md"), *root.glob("*_REPORT.md")})
    return [str(path) for path in names]


def _window_rows(root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in sorted(root.glob("*_features_t.csv")):
        try:
            handle = path.open(encoding="utf-8", newline="")
        except OSError:
            continue
        with handle:
            for raw in csv.DictReader(handle):
                task = (raw.get("task_label") or "unknown").strip() or "unknown"
                row = {
                    "row_id": raw.get("row_id", ""),
                    "subject_id": raw.get("subject_id", ""),
                    "task_label": task,
                    "window_id": raw.get("window_id", ""),
                    "window_start_s": _number(raw.get("window_start_s")),
                    "window_end_s": _number(raw.get("window_end_s")),
                    "q_net": _number(raw.get("q_net")),
                    "q_abs": _number(raw.get("q_abs")),
                    "f_dress": _number(raw.get("f_dress")),
                    "defect_density": _number(raw.get("defect_density")),
                    "topology_quality": _number(raw.get("topology_quality")),
                    "null_method": raw.get("null_method", ""),
                    "warnings": raw.get("warnings", ""),
                    "source_file": raw.get("source_file", ""),
                    "source_artifact": str(path),
                }
                if row["q_net"] is not None and row["f_dress"] is not None:
                    rows.append(row)
    return rows


def _summaries(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        buckets[row["task_label"]].append(row)
    output = []
    for task, items in sorted(buckets.items()):
        subjects = {item["subject_id"] for item in items if item["subject_id"]}
        output.append({
            "task_label": task,
            "window_count": len(items),
            "subject_count": len(subjects),
            "q_net_mean": sum(item["q_net"] for item in items) / len(items),
            "f_dress_mean": sum(item["f_dress"] for item in items) / len(items),
            "defect_density_mean": sum(item["defect_density"] or 0.0 for item in items) / len(items),
            "topology_quality_mean": sum(item["topology_quality"] or 0.0 for item in items) / len(items),
        })
    return output


def _mean(items: list[dict[str, Any]], field: str) -> float | None:
    values = [item[field] for item in items if item.get(field) is not None]
    return sum(values) / len(values) if values else None


def _subject_summaries(rows: list[dict[str, Any]], state_order: list[str]) -> list[dict[str, Any]]:
    """Aggregate only existing window telemetry for an operator-facing table."""
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        buckets[row["subject_id"] or "unknown"].append(row)

    summaries = []
    for subject_id, items in sorted(buckets.items()):
        states = []
        for state in state_order:
            state_items = [item for item in items if item["task_label"] == state]
            if not state_items:
                continue
            states.append({
                "task_label": state,
                "window_count": len(state_items),
                "q_net_mean": _mean(state_items, "q_net"),
                "f_dress_mean": _mean(state_items, "f_dress"),
                "defect_density_mean": _mean(state_items, "defect_density"),
                "topology_quality_mean": _mean(state_items, "topology_quality"),
            })
        summaries.append({
            "subject_id": subject_id,
            "window_count": len(items),
            "warning_count": sum(bool(item["warnings"].strip()) for item in items),
            "q_net_mean": _mean(items, "q_net"),
            "f_dress_mean": _mean(items, "f_dress"),
            "defect_density_mean": _mean(items, "defect_density"),
            "topology_quality_mean": _mean(items, "topology_quality"),
            "states": states,
        })
    return summaries


def _failure_registry(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    failures = manifest.get("failed_subjects", {})
    if not isinstance(failures, dict):
        return []
    return [{
        "subject_id": subject_id,
        "reason": reason if isinstance(reason, str) else json.dumps(reason, sort_keys=True),
        "status": "needs_review",
    } for subject_id, reason in sorted(failures.items())]


def build_real_results(root: str | Path | None = None) -> dict[str, Any]:
    result_root = _result_root(root)
    manifest = _read_manifest(result_root)
    rows = _window_rows(result_root) if result_root.exists() else []
    state_order = [state for state in ("awake", "sed", "sed2") if any(r["task_label"] == state for r in rows)]
    state_order.extend(sorted({r["task_label"] for r in rows} - set(state_order)))
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "available" if rows else "not_available",
        "dataset": "ds005620" if "ds005620" in str(result_root) else result_root.name,
        "results_root": str(result_root),
        "manifest": manifest,
        "reports": _reports(result_root) if result_root.exists() else [],
        "metric_provenance": PROXY_METRICS,
        "evidence_state": "empirical_window_telemetry_with_proxy_labels",
        "claim_scope": "research_hypothesis_not_clinical_or_physical_proof",
        "state_order": state_order,
        "state_summaries": _summaries(rows),
        "subject_summaries": _subject_summaries(rows, state_order),
        "data_quality": {
            "window_count": len(rows),
            "subject_count": len({row["subject_id"] for row in rows if row["subject_id"]}),
            "warning_window_count": sum(bool(row["warnings"].strip()) for row in rows),
            "level_t_artifact_count": len({row["source_artifact"] for row in rows}),
        },
        "windows": rows,
        "spatial_artifact": {
            "status": "unavailable",
            "reason": "Current Level T CSVs do not contain channel phase, cortical coordinates, defect locations, wave vectors, or beta1.",
            "required_fields": ["channel_coordinates", "phase", "defects", "wave_vectors", "beta1", "coordinate_frame", "quality_control"],
        },
        "source_artifacts": sorted({manifest["source"], *[row["source_artifact"] for row in rows], *(_reports(result_root) if result_root.exists() else [])}),
        "failure_registry": _failure_registry(manifest),
    }


def _pitnn_cohort_root(root: str | Path | None = None) -> Path:
    return Path(root or os.getenv("NEUROTOPOLOGY_PITNN_COHORT_ROOT", DEFAULT_PITNN_COHORT_ROOT))


def _pitnn_record_identity(record: Any, path: Path) -> str:
    """Bind a subject file to its declared identity without authenticating it.

    Older records may omit `subject`; only then use the filename. Explicit
    null, malformed, or conflicting declarations cannot be treated as absent.
    """
    where = f"subjects/{path.name}"
    if not isinstance(record, dict):
        raise shapes.ShapeError(f"{where}: record is not an object")
    subject = record.get("subject", path.stem)
    if not isinstance(subject, str) or not subject or subject != subject.strip():
        raise shapes.ShapeError(f"{where}: invalid subject identity")
    if subject != path.stem:
        raise shapes.ShapeError(f"{where}: subject identity conflicts with filename")
    return subject


def build_pitnn_cohort_spatial_artifact(root: str | Path | None = None) -> dict[str, Any]:
    """Real channel-coordinate defect maps from `tools/stream_pitnn_cohort_ds005620.py`.

    This is a SEPARATE, additive source from `build_real_results`'s `spatial_artifact`
    (which stays tied to the Level-T channel-mean CSVs and correctly reports
    "unavailable" there -- those CSVs never carried coordinates or phase). The PITNN
    cohort pipeline's `--export-spatial` flag calls
    `validation.montage_topology.signed_defect_map` on each condition's real montage
    and last-window phase, which is exactly the set of fields the CSV path was always
    missing: `channel_coordinates`, `phase`, `defects`, `beta1`, `coordinate_frame`,
    `quality_control`. `wave_vectors` stays `None` -- no wave-vector estimator exists
    anywhere in this repo, so it is reported absent rather than fabricated.

    Absence (no cohort run yet, or run without `--export-spatial`) is reported as
    `"unavailable"` with the same required_fields contract as the CSV path, never as
    an empty-but-"available" bundle.
    """
    result_root = _pitnn_cohort_root(root)
    subjects_dir = result_root / "subjects"
    required_fields = ["channel_coordinates", "phase", "defects", "wave_vectors", "beta1", "coordinate_frame", "quality_control"]
    if not subjects_dir.exists():
        return {
            "status": "unavailable",
            "reason": f"No PITNN cohort subject records at {subjects_dir}. Run "
                      "tools/stream_pitnn_cohort_ds005620.py --export-spatial first.",
            "required_fields": required_fields,
        }

    subjects: list[dict[str, Any]] = []
    rejected: list[str] = []
    for path in sorted(subjects_dir.glob("sub-*.json")):
        where = f"subjects/{path.name}"
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rejected.append(f"{where} is not readable JSON")
            continue
        try:
            subject_id = _pitnn_record_identity(record, path)
            if not isinstance(record, dict) or not isinstance(record.get("spatial") or {}, dict):
                raise shapes.ShapeError(f"{where}: spatial is not an object")
            spatial = record.get("spatial") or {}
            conditions = {label: snap for label, snap in spatial.items() if snap}
            if not conditions:
                continue
            for label, snap in conditions.items():
                if label not in shapes.CONDITIONS:
                    raise shapes.ShapeError(f"{where}: spatial has an unknown condition")
                if not isinstance(snap, dict) or ("subject_id" in snap and snap["subject_id"] != subject_id) or (
                    "condition" in snap and snap["condition"] != label
                ):
                    raise shapes.ShapeError(f"{where}: spatial.{label} identity conflict")
                shapes.check_spatial_snapshot(snap, f"{where}: spatial.{label}")
            shapes.reject_non_finite(
                record.get("cubical_h1_bottleneck_distance_last_window"),
                f"{where}: cubical_h1_bottleneck_distance_last_window",
            )
        except shapes.ShapeError as exc:
            rejected.append(str(exc))
            continue
        subjects.append({
            "subject_id": subject_id,
            "conditions": conditions,
            "bottleneck_distance_h1_last_window": record.get("cubical_h1_bottleneck_distance_last_window"),
        })

    if not subjects:
        reason = (
            f"Every subject record was rejected. First problem: {rejected[0]}"
            if rejected else
            f"{subjects_dir} exists but no subject record includes a spatial "
            "snapshot. Re-run with --export-spatial."
        )
        return {
            "status": "unavailable",
            "reason": reason,
            "required_fields": required_fields,
            "rejected_records": rejected,
        }

    return {
        "status": "available",
        "rejected_records": rejected,
        "source": "tools/stream_pitnn_cohort_ds005620.py --export-spatial",
        "results_root": str(result_root),
        "coordinate_frame": "sensor_2d_projection_of_standard_1020_montage",
        "subject_count": len(subjects),
        "subjects": subjects,
        "scientific_note": "Per-subject last-window signed defect maps and betti1; "
                            "descriptive spatial topology, not a validated physical or "
                            "clinical measurement.",
    }


def build_pitnn_cohort_persistence_artifact(root: str | Path | None = None) -> dict[str, Any]:
    """Real cubical-persistence H1 birth/death diagrams from the PITNN cohort run.

    Populated only when the streaming run used `--export-persistence`
    (`tools/stream_pitnn_cohort_ds005620.py`'s `window_topology` then calls
    `core.topology.export_persistence_json` on each window's PLV matrix).
    `diagrams_h1` reads the LAST window's H1 diagram per condition per subject
    -- the same window `cubical_h1_bottleneck_distance_last_window` was
    computed from, so a viewer plotting both is showing the same pair of
    diagrams the bottleneck number describes, not a different window.
    `diagrams_h1_by_window` carries every window's H1 diagram per condition
    (real data already stored per-window in `topology_windows`, not newly
    computed here) so a viewer can render a vineyard -- the diagram's real
    trajectory across the recording, rather than a single static snapshot.

    "Available" always means every subject record it returns actually carries a
    diagram; a subject whose windows lack `cubical_persistence` (streaming run
    without `--export-persistence`) is skipped, and a cohort where none carry it
    is reported "unavailable" -- never backfilled with an empty plot.
    """
    result_root = _pitnn_cohort_root(root)
    subjects_dir = result_root / "subjects"
    if not subjects_dir.exists():
        return {
            "status": "unavailable",
            "reason": f"No PITNN cohort subject records at {subjects_dir}. Run "
                      "tools/stream_pitnn_cohort_ds005620.py --export-persistence first.",
        }

    subjects: list[dict[str, Any]] = []
    rejected: list[str] = []
    for path in sorted(subjects_dir.glob("sub-*.json")):
        where = f"subjects/{path.name}"
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rejected.append(f"{where} is not readable JSON")
            continue
        try:
            subject_id = _pitnn_record_identity(record, path)
            if not isinstance(record, dict):
                raise shapes.ShapeError(f"{where} is not an object")
            windows = record.get("topology_windows") or {}
            shapes.check_window_diagrams(windows, f"{where}: topology_windows")
            for label in shapes.CONDITIONS:
                for row in windows.get(label) or []:
                    if ("subject_id" in row and row["subject_id"] != subject_id) or (
                        "condition" in row and row["condition"] != label
                    ):
                        raise shapes.ShapeError(f"{where}: topology_windows.{label} identity conflict")
            shapes.reject_non_finite(
                record.get("cubical_h1_bottleneck_distance_last_window"),
                f"{where}: cubical_h1_bottleneck_distance_last_window",
            )
        except shapes.ShapeError as exc:
            rejected.append(str(exc))
            continue
        diagrams: dict[str, list[list[float | None]]] = {}
        diagrams_by_window: dict[str, list[list[list[float | None]]]] = {}
        for label in shapes.CONDITIONS:
            rows = windows.get(label)
            if not rows:
                continue
            per_window_h1: list[list[list[float | None]]] = []
            for row in rows:
                cp = row.get("cubical_persistence")
                h1 = (cp.get("diagrams") or {}).get("1") if cp else None
                per_window_h1.append(h1 if h1 is not None else [])
            if any(per_window_h1):
                diagrams_by_window[label] = per_window_h1
            last_h1 = ((rows[-1].get("cubical_persistence") or {}).get("diagrams") or {}).get("1")
            if last_h1 is None:
                continue
            diagrams[label] = last_h1
        if not diagrams:
            continue
        subjects.append({
            "subject_id": subject_id,
            "diagrams_h1": diagrams,
            "diagrams_h1_by_window": diagrams_by_window,
            "bottleneck_distance_h1_last_window": record.get("cubical_h1_bottleneck_distance_last_window"),
        })

    if not subjects:
        reason = (
            f"Every subject record was rejected. First problem: {rejected[0]}"
            if rejected else
            f"{subjects_dir} exists but no subject record includes a cubical "
            "persistence diagram. Re-run with --export-persistence."
        )
        return {"status": "unavailable", "reason": reason, "rejected_records": rejected}

    return {
        "status": "available",
        "rejected_records": rejected,
        "source": "tools/stream_pitnn_cohort_ds005620.py --export-persistence",
        "results_root": str(result_root),
        "subject_count": len(subjects),
        "subjects": subjects,
        "scientific_note": "GUDHI sub-level cubical persistence on each window's PLV "
                            "matrix. diagrams_h1 is the last window per condition; "
                            "diagrams_h1_by_window carries every real window (a "
                            "vineyard -- the diagram's trajectory across the "
                            "recording, not interpolated). Descriptive spatial-"
                            "network summary, not a validated physical or clinical "
                            "measurement. Infinite-death H0 features are omitted from H1.",
    }


def build_visualization_payload(root: str | Path | None = None) -> dict[str, Any]:
    results = build_real_results(root)
    return {
        "schema_version": "cortex-viewer/v1",
        "dataset": results["dataset"],
        "metric_provenance": results["metric_provenance"],
        "state_order": results["state_order"],
        "frames": results["windows"],
        "phase_space": results["state_summaries"],
        "subject_summaries": results["subject_summaries"],
        "spatial_artifact": results["spatial_artifact"],
        "pitnn_cohort_spatial_artifact": build_pitnn_cohort_spatial_artifact(),
        "pitnn_cohort_persistence_artifact": build_pitnn_cohort_persistence_artifact(),
        "source_artifacts": results["source_artifacts"],
    }


def build_vortex_field_payload(root: str | Path | None = None) -> dict[str, Any]:
    """Real per-subject + grand-average ds005620 vortex-field data for `/vortex-field`.

    Reuses `tools/export_cohort_vortex_field_data.py`'s `build_payload()` -- the
    same reproducible extraction already verified byte-identical against the
    page's previously-shipped inline payload -- and enriches it with two real,
    precomputed additions that used to be duplicated/approximated client-side:

    - `clustering`: `validation.montage_topology.defect_spatial_clustering()`, the
      real, tested DBSCAN implementation, replacing the page's prior live-JS BFS
      connected-components reimplementation.
    - `landscape`: `core.topology.persistence_landscape()` layer-0 curve alongside
      the existing H1 birth/death diagrams.

    Both are computed offline by `tools/export_vortex_field_clustering_landscape.py`
    (which needs numpy/scikit-learn, available in the root environment) and read
    here as plain JSON -- this module is loaded inside the Awareness Studio
    process, which intentionally has neither dependency (see CLAUDE.md's
    two-environment split), so no numpy/sklearn import happens at request time.

    "unavailable" (no cohort run yet) mirrors the other `pitnn_cohort_*` builders
    in this module.
    """
    result_root = _pitnn_cohort_root(root)
    subjects_dir = result_root / "subjects"
    if not subjects_dir.exists():
        return {
            "status": "unavailable",
            "reason": f"No PITNN cohort subject records at {subjects_dir}. Run "
                      "tools/stream_pitnn_cohort_ds005620.py --export-spatial "
                      "--export-persistence first.",
        }

    # Load by file path, not `from tools.export_cohort_vortex_field_data import ...`:
    # a same-named `tools` package lives inside apps/awareness_studio's own tree, and
    # whichever one is imported first wins the `sys.modules["tools"]` cache for the
    # whole process, silently shadowing this repository's `tools` package otherwise.
    import importlib.util

    _export_path = REPOSITORY_ROOT / "tools" / "export_cohort_vortex_field_data.py"
    if not _export_path.is_file():
        return {"status": "unavailable", "reason": f"Extraction module not found at {_export_path}."}
    _export_spec = importlib.util.spec_from_file_location(
        "neurotopology_export_cohort_vortex_field_data", _export_path
    )
    _export_module = importlib.util.module_from_spec(_export_spec)
    _export_spec.loader.exec_module(_export_module)
    _build_cohort_payload = _export_module.build_payload

    try:
        # Check every record first: the extractor raises KeyError or TypeError on
        # a wrong shape, and averages silently over a short window list.
        for path in sorted(subjects_dir.glob("sub-*.json")):
            record = json.loads(path.read_text(encoding="utf-8"))
            _pitnn_record_identity(record, path)
            shapes.check_cohort_record(record, f"subjects/{path.name}")
        payload = _build_cohort_payload(result_root)
    except (OSError, ValueError) as exc:
        return {
            "status": "unavailable",
            "reason": f"{exc}. Rebuild the cohort files with `make viewer-data`.",
        }

    enriched_path = result_root / "vortex_field_clustering_landscape.json"
    if not enriched_path.exists():
        return {
            "status": "unavailable",
            "reason": f"No precomputed clustering/landscape data at {enriched_path}. Run "
                      "tools/export_vortex_field_clustering_landscape.py first.",
        }
    try:
        enriched = json.loads(enriched_path.read_text(encoding="utf-8"))
        shapes.check_clustering_landscape(enriched, len(payload["tri"]), enriched_path.name)
    except (OSError, ValueError) as exc:
        return {"status": "unavailable", "reason": f"Could not read {enriched_path}: {exc}"}

    payload["cohort_average"]["clustering_and_landscape"] = enriched["cohort_average"]
    for subject in payload["subjects"]:
        subject_enriched = enriched["subjects"].get(subject["id"])
        if subject_enriched is not None:
            subject["clustering_and_landscape"] = subject_enriched

    payload["status"] = "available"
    payload["source"] = (
        "tools/export_cohort_vortex_field_data.py "
        "+ tools/export_vortex_field_clustering_landscape.py "
        "(validation.montage_topology.defect_spatial_clustering "
        "+ core.topology.persistence_landscape)"
    )
    return payload


def build_visualizer_data_status() -> dict[str, dict[str, Any]]:
    """Which brain viewers have their input files on disk, without loading them.

    Presence only: a file that exists but fails to parse is still reported by
    the viewer's own data endpoint.
    """
    pitnn = _pitnn_cohort_root()
    vortex = (pitnn / "subjects").is_dir() and (pitnn / "vortex_field_clustering_landscape.json").is_file()
    mapper = (pitnn / "mapper_graph.json").is_file()
    fmri = (DEFAULT_DS005917_ROOT / "fmri_connectome.json").is_file()
    volumetric = bool(list_ds000245_subjects())
    cortex = build_real_results().get("status") == "available"

    def status(ready: bool, hint: str) -> dict[str, Any]:
        return {"data_ready": ready, "data_hint": "" if ready else hint}

    build_hint = (
        "Run `make viewer-data` from the repository root. It fetches about 2 GB of public "
        "ds005620 EEG and writes the files under outputs/pitnn_cohort/ds005620."
    )
    return {
        "holo-atlas": status(vortex, build_hint),
        "atlas": status(
            vortex or mapper or fmri or volumetric,
            "Needs the outputs of at least one of the vortex, Mapper, fMRI or volumetric viewers.",
        ),
        "cortex": status(cortex, "Needs ds005620 Level T results under outputs/btc_icft/ds005620."),
        "vortex-field": status(vortex, build_hint),
        "mapper-graph": status(mapper, build_hint),
        "volumetric": status(volumetric, "Needs ds000245 rest-BOLD files under data/ds000245."),
        "fmri-connectome": status(
            fmri,
            "Run tools/stream_process_ds005917.py --save-graph-structure, then "
            "tools/export_fmri_connectome_for_command_center.py.",
        ),
    }


def build_mapper_graph_payload(root: str | Path | None = None) -> dict[str, Any]:
    """Real KeplerMapper topological network graph over the ds005620 cohort's
    per-window feature vectors, for `/mapper-graph`.

    Precomputed by `tools/export_mapper_graph_for_vortex_field.py` (needs
    numpy/scikit-learn/kmapper, available in the root environment, not this
    process -- see `build_vortex_field_payload`'s docstring for the same
    two-environment constraint). Read here as plain JSON.
    """
    result_root = _pitnn_cohort_root(root)
    graph_path = result_root / "mapper_graph.json"
    if not graph_path.exists():
        return {
            "status": "unavailable",
            "reason": f"No precomputed Mapper graph at {graph_path}. Run "
                      "tools/export_mapper_graph_for_vortex_field.py first.",
        }
    try:
        graph = json.loads(graph_path.read_text(encoding="utf-8"))
        shapes.check_mapper_graph(graph, graph_path.name)
    except (OSError, ValueError) as exc:
        return {"status": "unavailable", "reason": f"Could not read {graph_path}: {exc}"}

    graph["status"] = "available"
    graph["source"] = "tools/export_mapper_graph_for_vortex_field.py (kmapper.KeplerMapper, MIT-licensed)"
    return graph


DEFAULT_DS005917_ROOT = REPOSITORY_ROOT / "outputs" / "dual_engine" / "ds005917"
DEFAULT_DS006644_LABELED_ROOT = REPOSITORY_ROOT / "outputs" / "dual_engine" / "ds006644_labeled"


def build_fmri_connectome_payload(dataset: str = "ds005917", root: str | Path | None = None) -> dict[str, Any]:
    """Real fMRI connectome graph for `/fmri-connectome`.

    `dataset="ds005917"` (default): real ketamine drug-vs-placebo connectome, real
    Pearson connectivity, but anonymous synthetic (KMeans-coordinate) parcels --
    ds005917 ships raw BOLD with no spatial normalization, so no real anatomical
    atlas can be validly attached (see `tools/stream_process_ds005917.py`'s
    docstring). Precomputed by `tools/export_fmri_connectome_for_command_center.py`.

    `dataset="ds006644"`: real DMT/harmine-vs-placebo connectome with REAL Schaefer-
    2018 atlas region names -- valid here because ds006644 uses fMRIPrep's
    spatially-normalized, AROMA-denoised BOLD (same template family as the atlas).
    One real session per subject (no drug/placebo morph pair; ds006644's group is
    between-subject). Precomputed by
    `tools/export_ds006644_connectome_for_command_center.py`.

    Both are read here as plain JSON -- same two-environment constraint as
    `build_vortex_field_payload` and `build_mapper_graph_payload` (this process
    has no numpy of its own).
    """
    if dataset == "ds005917":
        cohort_dir = Path(root) if root is not None else DEFAULT_DS005917_ROOT
        payload_path = cohort_dir / "fmri_connectome.json"
        missing_reason = (
            f"No precomputed fMRI connectome payload at {payload_path}. Run "
            "tools/stream_process_ds005917.py --save-graph-structure ... then "
            "tools/export_fmri_connectome_for_command_center.py first."
        )
        source = (
            "tools/stream_process_ds005917.py --save-graph-structure "
            "+ tools/export_fmri_connectome_for_command_center.py"
        )
    elif dataset == "ds006644":
        cohort_dir = Path(root) if root is not None else DEFAULT_DS006644_LABELED_ROOT
        payload_path = cohort_dir / "fmri_connectome_labeled.json"
        missing_reason = (
            f"No precomputed labeled fMRI connectome payload at {payload_path}. Run "
            "tools/stream_process_ds006644.py --save-graph-structure ... then "
            "tools/export_ds006644_connectome_for_command_center.py first."
        )
        source = (
            "tools/stream_process_ds006644.py --save-graph-structure "
            "+ tools/export_ds006644_connectome_for_command_center.py"
        )
    else:
        return {"status": "unavailable", "reason": f"No connectome payload builder for dataset={dataset!r} yet."}

    if not payload_path.exists():
        return {"status": "unavailable", "reason": missing_reason}
    check = (
        shapes.check_drug_placebo_connectome if dataset == "ds005917" else shapes.check_labelled_connectome
    )
    try:
        payload = json.loads(payload_path.read_text(encoding="utf-8"))
        check(payload, payload_path.name)
    except (OSError, ValueError) as exc:
        return {"status": "unavailable", "reason": f"Could not read {payload_path}: {exc}"}

    payload["status"] = "available"
    payload["source"] = source
    return payload


def build_command_center_registry(root: str | Path | None = None) -> dict[str, Any]:
    """Return a UI-safe, read-only inventory of empirical run artifacts.

    The registry deliberately describes commands without executing them.  It is
    intended for an operations UI where discovery and review are separated from
    data acquisition or pipeline execution.
    """
    results = build_real_results(root)
    result_root = _result_root(root)
    processed = results["manifest"].get("processed_subjects", {})
    failed = results["manifest"].get("failed_subjects", {})
    report_files = [Path(path) for path in results["reports"]]
    pdf_reports = sorted(result_root.glob("*.pdf")) if result_root.exists() else []
    failed_subjects = results["manifest"].get("failed_subjects", {})
    pitnn_cohort_spatial = build_pitnn_cohort_spatial_artifact()

    artifacts = [{
        "id": "manifest",
        "name": "manifest.json",
        "kind": "run_manifest",
        "description": "Atomic completion checkpoint and per-subject row counts.",
        "downloadable": True,
        "path": str(result_root / "manifest.json"),
    }]
    for index, report in enumerate([*report_files, *pdf_reports]):
        artifacts.append({
            "id": f"report-{index}",
            "name": report.name,
            "kind": "compiled_report" if report.suffix.lower() == ".pdf" else "run_report",
            "description": "Compiled full-dataset report." if report.suffix.lower() == ".pdf" else "Source run report in Markdown.",
            "downloadable": True,
            "path": str(report),
        })
    artifacts.append({
        "id": "level-t-telemetry",
        "name": f"{len(set(row['source_artifact'] for row in results['windows']))} Level T CSV artifacts",
        "kind": "window_telemetry",
        "description": f"{len(results['windows'])} empirical window rows; exposed through the visualization API, not a browser bulk download.",
        "downloadable": False,
        "path": str(result_root),
    })

    return {
        "schema_version": "command-center-registry/v1",
        "data_mode": "real",
        "dataset_registry": [{
            "accession": results["dataset"],
            "label": "Propofol consciousness EEG",
            "status": results["status"],
            "participant_count": len(processed),
            "failed_subject_count": len(failed),
            "window_count": len(results["windows"]),
            "state_order": results["state_order"],
            "evidence_state": results["evidence_state"],
        }],
        "artifact_registry": artifacts,
        "metric_registry": [{"id": key, "label": key.replace("_", " "), "provenance": description, "available": any(row.get(key) is not None for row in results["windows"])} for key, description in results["metric_provenance"].items()],
        "failure_registry": results["failure_registry"],
        "run_history": [{
            "run_id": f"{results['dataset']}-full-21-optimized",
            "dataset": results["dataset"],
            "label": "Propofol consciousness EEG / full_21_optimized",
            "status": results["status"],
            "completed_subject_count": len(processed),
            "failed_subject_count": len(failed),
            "window_count": len(results["windows"]),
            "failure_summary": "No failed subjects recorded in manifest." if not failed_subjects else f"{len(failed_subjects)} subject failures recorded in manifest.",
            "source": str(result_root / "manifest.json"),
        }],
        "proposed_runs": [
            {
                "proposal_id": "rerun-failed-subjects-with-preflight",
                "label": "Targeted rerun: failed subjects + preflight",
                "dataset": results["dataset"],
                "status": "planned",
                "scope": "Only subjects listed in manifest.failed_subjects; preserve successful artifacts.",
                "acceptance": ["input contract passes", "per-subject checkpoint is atomic", "failure reason is retained", "output manifest validates"],
            },
            {
                "proposal_id": "spatial-topology-pilot",
                "label": "Spatial topology pilot",
                "dataset": results["dataset"],
                "status": "available" if pitnn_cohort_spatial["status"] == "available" else "blocked_pending_inputs",
                "scope": "Export channel coordinates, phase/wave-vector fields, defect locations, and registered coordinate frame.",
                "acceptance": ["coordinate frame declared", "QC mask emitted", "defect localization validated on synthetic control", "no anatomical claim without registration"],
                "note": (
                    f"{pitnn_cohort_spatial['subject_count']} subject(s) with real defect maps "
                    "via tools/stream_pitnn_cohort_ds005620.py --export-spatial."
                    if pitnn_cohort_spatial["status"] == "available"
                    else "Run tools/stream_pitnn_cohort_ds005620.py --export-spatial to populate this."
                ),
            },
            {
                "proposal_id": "cross-dataset-replication",
                "label": "Cross-dataset replication candidate",
                "dataset": "ds000245 or a pre-registered EEG replication",
                "status": "candidate",
                "scope": "Compare effect directions and uncertainty with the same proxy definitions and null model.",
                "acceptance": ["dataset provenance recorded", "protocol compatibility reviewed", "effect sizes and confidence intervals reported"],
            },
        ],
        "command_registry": [
            {
                "id": "refresh-empirical-status",
                "label": "Refresh empirical status",
                "endpoint": "/command-center/status",
                "kind": "read_only",
                "execution_allowed": False,
            },
            {
                "id": "open-cortex-viewer",
                "label": "Open cortex playback",
                "endpoint": "/cortex",
                "kind": "viewer",
                "execution_allowed": False,
            },
            {
                "id": "dataset-candidates",
                "label": "Find datasets to verify",
                "endpoint": "/datasets/search",
                "kind": "candidate_discovery",
                "execution_allowed": False,
            },
            {
                "id": "export-osc-replay",
                "label": "Prepare local OSC replay",
                "endpoint": "tools/visualization/osc_broadcaster.py",
                "kind": "local_manual_command",
                "execution_allowed": False,
            },
        ],
        "guardrails": {
            "pipeline_execution": "blocked_from_ui",
            "dataset_discovery": "candidates_to_verify_only",
            "metric_interpretation": results["claim_scope"],
            "spatial_data": results["spatial_artifact"],
            "pitnn_cohort_spatial_data": {"status": pitnn_cohort_spatial["status"]},
        },
    }


def get_downloadable_artifact(artifact_id: str, root: str | Path | None = None) -> Path | None:
    """Resolve an artifact id through the registry rather than a client path.

    A listed path is returned only when it is a regular file inside the
    results root. Symlinks are refused, including a link whose target stays
    inside that root, so the download cannot follow a planted link.
    """
    result_root = _result_root(root).resolve()
    for artifact in build_command_center_registry(root)["artifact_registry"]:
        if artifact["id"] != artifact_id or not artifact["downloadable"]:
            continue
        path = Path(artifact["path"])
        if path.is_symlink():
            return None
        try:
            resolved = path.resolve(strict=True)
            resolved.relative_to(result_root)
        except (OSError, ValueError):
            return None
        if resolved.is_symlink() or not resolved.is_file():
            return None
        return path
    return None


_SUBJECT_ID_RE = re.compile(r"^sub-[A-Za-z0-9]+$")


def list_ds000245_subjects(root: str | Path | None = None) -> list[str]:
    """Real subject ids with a rest-BOLD NIfTI on disk for ds000245, sorted."""
    dataset_root = Path(root) if root is not None else DEFAULT_DS000245_ROOT
    if not dataset_root.is_dir():
        return []
    return sorted(
        p.parent.parent.name
        for p in dataset_root.glob("sub-*/func/*_task-rest_bold.nii.gz")
        if _SUBJECT_ID_RE.match(p.parent.parent.name)
    )


def get_ds000245_bold_path(subject_id: str, root: str | Path | None = None) -> Path | None:
    """Resolve a client-supplied ds000245 subject id to its real BOLD NIfTI path.

    Never opens an arbitrary client-supplied path: `subject_id` must match the
    strict `sub-<alnum>` pattern and the resolved path must land inside
    `dataset_root` (no `..`, no symlink escape) and actually exist on disk.
    """
    if not _SUBJECT_ID_RE.match(subject_id):
        return None
    dataset_root = Path(root) if root is not None else DEFAULT_DS000245_ROOT
    dataset_root = dataset_root.resolve()
    candidate = (dataset_root / subject_id / "func" / f"{subject_id}_task-rest_bold.nii.gz").resolve()
    try:
        candidate.relative_to(dataset_root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None
