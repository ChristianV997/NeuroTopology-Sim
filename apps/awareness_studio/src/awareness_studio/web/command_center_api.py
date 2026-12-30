"""Unified read-only API builders for the SCIENCER-D Command Centre v2.

Provides:
  - ``build_command_center_overview``: single-round-trip bootstrap payload
    combining health, repository inventory, empirical adapter status/registry,
    recent orchestrator runs, and visualizer availability.
  - ``build_concept_graph_payload``: deterministic, repository-grounded graph
    linking datasets, simulation reports, artifact groups, command payloads,
    and guardrail anchors (inventory only; no inferred scientific links).
  - ``build_synthetic_workbench_payload``: deterministic, watermarked synthetic
    8-channel waveform & proxy-topology sandbox for interactive UI exploration
    (strictly ``is_synthetic=True``, ``metrics_are_empirical=False``,
    ``scientific_pass=False``).

Pure standard-library implementation so the web layer stays fast and works
offline even when optional scientific extras are absent.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from pathlib import Path
from typing import Any

from awareness_studio import config
from awareness_studio.integrations.airtable_sync import airtable_status
from awareness_studio.integrations.neurotopology_results import (
    build_command_center_registry,
    build_real_results,
    build_visualizer_data_status,
)
from awareness_studio.web.research_ops import build_research_snapshot

_STATIC_DIR = Path(__file__).parent / "static"

_CHANNELS: tuple[str, ...] = (
    "FP1-F7",
    "F3-C3",
    "C3-P3",
    "P3-O1",
    "FP2-F8",
    "F4-C4",
    "C4-P4",
    "P4-O2",
)

_VISUALIZERS: tuple[tuple[str, str, str, str, str], ...] = (
    ("holo-atlas", "Holo-atlas (combined 3D)", "/holo-atlas", "holo_atlas.html", "EEG vortex field, fMRI connectome & Mapper graph"),
    ("atlas", "Unified atlas (all 4)", "/atlas", "unified_atlas.html", "Tabbed view across all four dataset viewers"),
    ("cortex", "Cortex playback", "/cortex", "3d_cortex_viewer.html", "3D cortical surface scalar window replay"),
    ("vortex-field", "Vortex field (ds005620)", "/vortex-field", "vortex_field.html", "Per-triangle phase winding proxy field"),
    ("mapper-graph", "Mapper graph (ds005620)", "/mapper-graph", "mapper_graph.html", "KeplerMapper cohort network graph"),
    ("volumetric", "Volumetric BOLD (ds000245)", "/volumetric", "volume_viewer.html", "NiiVue resting-state BOLD volume viewer"),
    ("fmri-connectome", "fMRI connectome (ds005917)", "/fmri-connectome", "fmri_connectome.html", "Functional connectome node/edge view"),
    ("studio", "Research workspace", "/", "index.html", "Repository report inventory and artifact preview"),
)


def _list_recent_runs(limit: int = 10) -> list[dict[str, Any]]:
    orch_base = config.APP_ROOT / "outputs" / "orchestrator"
    if not orch_base.exists():
        return []
    run_dirs = sorted(
        (p for p in orch_base.iterdir() if p.is_dir()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    runs: list[dict[str, Any]] = []
    for run_dir in run_dirs[:limit]:
        artifacts = sorted(f.name for f in run_dir.iterdir() if f.is_file())
        runs.append({"run_id": run_dir.name, "artifact_count": len(artifacts), "artifacts": artifacts})
    return runs


def _list_visualizers(static_dir: Path | None = None) -> list[dict[str, Any]]:
    """Viewer launchers. ``available`` = the page ships; ``data_ready`` = its inputs exist."""
    base = static_dir or _STATIC_DIR
    data_status = build_visualizer_data_status()
    missing_adapter = {
        "data_ready": False,
        "data_hint": "No repository artifact adapter is available in this deployment.",
    }
    items: list[dict[str, Any]] = []
    for vid, label, route, filename, description in _VISUALIZERS:
        # The research workspace lists committed reports, so it needs no mounted outputs.
        status = (
            {"data_ready": True, "data_hint": ""}
            if vid == "studio"
            else data_status.get(vid, missing_adapter)
        )
        items.append(
            {
                "id": vid,
                "label": label,
                "route": route,
                "description": description,
                "available": (base / filename).is_file(),
                **status,
            }
        )
    return items


def build_command_center_overview(
    root: Path | None = None,
    *,
    static_dir: Path | None = None,
) -> dict[str, Any]:
    """Return a single-round-trip bootstrap payload for the Command Centre UI."""
    research_ops = build_research_snapshot(root)
    real_results = build_real_results()
    registry = build_command_center_registry()
    data_mode = "artifact_backed" if real_results.get("status") == "available" else "unavailable"
    return {
        "schema_version": "command-center-overview/v2",
        "health": {
            "status": "ok",
            "version": "0.3.0",
            "backend": config.INDEX_BACKEND,
            "embedding_provider": (
                config.EMBEDDING_PROVIDER if config.INDEX_BACKEND == "embedding" else None
            ),
            "tools_enabled": config.TOOLS_ENABLED,
            "auth_enabled": config.AUTH_ENABLED,
        },
        "data_mode": data_mode,
        "command_center_status": {
            "ok": True,
            "data_mode": data_mode,
            "real_results": real_results,
        },
        "command_center_registry": registry,
        "research_ops": research_ops,
        "recent_runs": _list_recent_runs(limit=10),
        "visualizers": _list_visualizers(static_dir=static_dir),
        "integrations": {
            "airtable": airtable_status(),
            "tools_enabled": config.TOOLS_ENABLED,
            "tools_allowlist": list(config.TOOLS_ALLOWLIST),
            "linear_configured": bool(config.LINEAR_API_KEY),
        },
        "claim_scope": "research_operations_inventory_not_clinical_or_physical_proof",
        "scientific_pass": False,
    }


def _place_ring(
    count: int,
    *,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    phase: float = -math.pi / 2.0,
) -> list[tuple[float, float]]:
    if count <= 0:
        return []
    if count == 1:
        return [(round(cx, 1), round(cy, 1))]
    points: list[tuple[float, float]] = []
    for idx in range(count):
        angle = phase + (2.0 * math.pi * idx) / count
        points.append((round(cx + rx * math.cos(angle), 1), round(cy + ry * math.sin(angle), 1)))
    return points


def build_concept_graph_payload(root: Path | None = None) -> dict[str, Any]:
    """Build a deterministic repository-backed Concept & Artifact Graph.

    Nodes and edges are derived strictly from files and guardrail constants
    present in the checkout. No scientific correlations or causal claims are
    inferred.
    """
    snapshot = build_research_snapshot(root)
    simulations: list[dict[str, Any]] = snapshot["simulations"]
    artifact_groups: list[dict[str, Any]] = snapshot["artifact_groups"][:10]
    payloads: list[dict[str, Any]] = snapshot["command_center_payloads"][:8]
    guardrail_labels: list[str] = list(snapshot["guardrails"])

    dataset_ids = sorted({item["dataset"] for item in simulations if item.get("dataset")})
    safety = ["NO_CLINICAL_CLAIM", "NO_ONTOLOGY_PROMOTION", "ARTIFACT_INVENTORY_ONLY"]

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    node_ids: set[str] = set()

    def _add_node(
        node_id: str,
        label: str,
        category: str,
        x: float,
        y: float,
        *,
        path: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        if node_id in node_ids:
            return
        node_ids.add(node_id)
        nodes.append(
            {
                "id": node_id,
                "label": label,
                "category": category,
                "x": x,
                "y": y,
                "path": path,
                "safety_labels": list(safety),
                "metadata": meta or {},
            }
        )

    def _add_edge(source: str, target: str, kind: str) -> None:
        if source in node_ids and target in node_ids and source != target:
            edges.append({"source": source, "target": target, "kind": kind})

    # 5 well-separated vertical/clustered zones across a 1200x760 viewBox to avoid label overlap.
    guardrail_positions = _place_ring(len(guardrail_labels), cx=600.0, cy=380.0, rx=105.0, ry=130.0)
    guardrail_ids: list[str] = []
    for idx, text in enumerate(guardrail_labels):
        gid = f"guardrail:{idx}"
        guardrail_ids.append(gid)
        _add_node(gid, text, "guardrail", *guardrail_positions[idx], meta={"source": "AGENTS.md"})

    # Inner-left column/ring: Datasets.
    ds_positions = _place_ring(len(dataset_ids), cx=355.0, cy=380.0, rx=75.0, ry=270.0)
    for idx, ds in enumerate(dataset_ids):
        _add_node(f"dataset:{ds}", ds, "dataset", *ds_positions[idx], meta={"accession": ds})
        if guardrail_ids:
            _add_edge(f"dataset:{ds}", guardrail_ids[idx % len(guardrail_ids)], "governed_by")

    # Left column stack: Simulation reports (capped at 16, evenly spaced vertically).
    shown_reports = simulations[:16]
    rep_step = 660.0 / max(len(shown_reports) - 1, 1) if len(shown_reports) > 1 else 0.0
    rep_positions = [
        (115.0, round(50.0 + idx * rep_step, 1) if len(shown_reports) > 1 else 380.0)
        for idx in range(len(shown_reports))
    ]
    for idx, report in enumerate(shown_reports):
        rid = f"report:{report['path']}"
        _add_node(
            rid,
            report["title"][:36],
            "report",
            *rep_positions[idx],
            path=report["path"],
            meta={
                "dataset": report.get("dataset"),
                "bytes": report.get("bytes"),
                "updated_at": report.get("updated_at"),
            },
        )
        ds = report.get("dataset")
        if ds:
            _add_edge(rid, f"dataset:{ds}", "documents")
        elif guardrail_ids:
            _add_edge(rid, guardrail_ids[0], "governed_by")

    # Upper-right cluster: Artifact groups.
    group_positions = _place_ring(len(artifact_groups), cx=940.0, cy=205.0, rx=165.0, ry=135.0)
    for idx, grp in enumerate(artifact_groups):
        gid = f"group:{grp['name']}"
        _add_node(
            gid,
            grp["name"].replace("_", " "),
            "artifact_group",
            *group_positions[idx],
            meta={"artifact_count": grp["count"]},
        )
        if guardrail_ids:
            _add_edge(gid, guardrail_ids[idx % len(guardrail_ids)], "governed_by")

    # Lower-right cluster: Command Center payloads.
    payload_positions = _place_ring(len(payloads), cx=940.0, cy=575.0, rx=165.0, ry=115.0)
    for idx, item in enumerate(payloads):
        pid = f"payload:{item['path']}"
        _add_node(
            pid,
            item["name"],
            "payload",
            *payload_positions[idx],
            path=item["path"],
            meta={"bytes": item.get("bytes"), "updated_at": item.get("updated_at")},
        )
        if "group:command_center" in node_ids:
            _add_edge(pid, "group:command_center", "belongs_to_group")

    # Link reports referencing the same dataset via lightweight shared-dataset edges.
    by_dataset: dict[str, list[str]] = {}
    for report in shown_reports:
        ds = report.get("dataset")
        if ds:
            by_dataset.setdefault(ds, []).append(f"report:{report['path']}")
    for ds, rids in sorted(by_dataset.items()):
        for a, b in zip(rids, rids[1:]):
            _add_edge(a, b, "shares_dataset")

    category_counts: dict[str, int] = {}
    for node in nodes:
        cat = node["category"]
        category_counts[cat] = category_counts.get(cat, 0) + 1

    return {
        "schema_version": "research-ops-graph/v1",
        "source": "repository_checkout",
        "claim_scope": "artifact_inventory_only",
        "scientific_pass": False,
        "bounds": {"width": 1200, "height": 760},
        "counts": {
            "nodes": len(nodes),
            "edges": len(edges),
            "datasets": len(dataset_ids),
            "reports_total": len(simulations),
            "reports_shown": len(shown_reports),
            "categories": category_counts,
        },
        "nodes": nodes,
        "edges": edges,
    }


def _validate_float(value: Any, name: str, lo: float, hi: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number in [{lo}, {hi}]")
    fval = float(value)
    if not math.isfinite(fval) or not (lo <= fval <= hi):
        raise ValueError(f"{name} must be a finite number in [{lo}, {hi}]")
    return fval


def _simulate_signals(
    *,
    frequency_hz: float,
    coupling: float,
    noise: float,
    perturbation: float,
    seed: int,
) -> dict[str, Any]:
    sfreq_hz = 128
    n_samples = 128
    rng = random.Random(seed)
    n_ch = len(_CHANNELS)
    base_phases = [((2.0 * math.pi * idx) / n_ch) * (1.0 - 0.85 * coupling) for idx in range(n_ch)]
    times = [round(t / sfreq_hz, 4) for t in range(n_samples)]
    channels: list[dict[str, Any]] = []
    phase_matrix: list[list[float]] = []

    for ch_idx, ch_name in enumerate(_CHANNELS):
        samples: list[float] = []
        phases: list[float] = []
        drift = rng.uniform(-0.2, 0.2) * (1.0 - coupling)
        for t_idx in range(n_samples):
            t_sec = t_idx / sfreq_hz
            pulse = 0.0
            if perturbation > 0.0 and 0.35 <= t_sec <= 0.60:
                pulse = perturbation * math.sin(math.pi * (t_sec - 0.35) / 0.25)
            phase = 2.0 * math.pi * frequency_hz * t_sec + base_phases[ch_idx] + drift + pulse * 1.4
            amp = 1.0 + 0.35 * pulse
            val = amp * math.sin(phase) + noise * rng.gauss(0.0, 1.0)
            samples.append(round(val, 4))
            phases.append(math.atan2(math.sin(phase), math.cos(phase)))
        channels.append({"id": ch_name, "samples": samples})
        phase_matrix.append(phases)

    # Mean resultant length (phase-coherence proxy).
    r_sum = 0.0
    for t_idx in range(n_samples):
        cx = sum(math.cos(phase_matrix[ch][t_idx]) for ch in range(n_ch)) / n_ch
        cy = sum(math.sin(phase_matrix[ch][t_idx]) for ch in range(n_ch)) / n_ch
        r_sum += math.hypot(cx, cy)
    r_proxy = round(r_sum / n_samples, 4)

    # Discrete closed-ring phase-winding proxy over adjacent channel triplets.
    triplets = [(i, (i + 1) % n_ch, (i + 2) % n_ch) for i in range(n_ch)]
    q_net_total = 0.0
    q_abs_total = 0.0
    for t_idx in range(n_samples):
        step_net = 0.0
        step_abs = 0.0
        for a, b, c in triplets:
            d1 = math.atan2(math.sin(phase_matrix[b][t_idx] - phase_matrix[a][t_idx]), math.cos(phase_matrix[b][t_idx] - phase_matrix[a][t_idx]))
            d2 = math.atan2(math.sin(phase_matrix[c][t_idx] - phase_matrix[b][t_idx]), math.cos(phase_matrix[c][t_idx] - phase_matrix[b][t_idx]))
            d3 = math.atan2(math.sin(phase_matrix[a][t_idx] - phase_matrix[c][t_idx]), math.cos(phase_matrix[a][t_idx] - phase_matrix[c][t_idx]))
            winding = round((d1 + d2 + d3) / (2.0 * math.pi))
            step_net += winding
            step_abs += abs(winding)
        q_net_total += step_net / len(triplets)
        q_abs_total += step_abs / len(triplets)
    q_net_proxy = round(q_net_total / n_samples, 4)
    q_abs_proxy = round(q_abs_total / n_samples, 4)

    # Deterministic synthetic birth/death scatter points for persistence diagram preview.
    persistence: list[dict[str, Any]] = []
    for idx in range(10):
        dim = 1 if idx < 7 else 2
        birth = round(rng.uniform(0.05, 0.55), 3)
        spread = 0.08 + 0.35 * coupling + 0.18 * perturbation + (0.08 if dim == 1 else 0.0)
        death = round(min(0.98, birth + rng.uniform(0.06, spread)), 3)
        persistence.append({"dim": dim, "birth": birth, "death": death})

    return {
        "sfreq_hz": sfreq_hz,
        "n_samples": n_samples,
        "units": "a.u. (synthetic)",
        "times_s": times,
        "channels": channels,
        "proxies": {
            "r_proxy": r_proxy,
            "q_net_proxy": q_net_proxy,
            "q_abs_proxy": q_abs_proxy,
            "betti_0_proxy": 1,
            "betti_1_proxy": sum(1 for p in persistence if p["dim"] == 1 and (p["death"] - p["birth"]) > 0.18),
            "betti_2_proxy": sum(1 for p in persistence if p["dim"] == 2 and (p["death"] - p["birth"]) > 0.15),
        },
        "persistence_diagram": persistence,
    }


def build_synthetic_workbench_payload(
    *,
    frequency_hz: float = 10.0,
    coupling: float = 0.65,
    noise: float = 0.15,
    perturbation: float = 0.0,
    seed: int = 0,
    compare_mode: bool = False,
) -> dict[str, Any]:
    """Generate a watermarked synthetic waveform & topology-proxy sandbox payload."""
    freq = _validate_float(frequency_hz, "frequency_hz", 1.0, 45.0)
    coup = _validate_float(coupling, "coupling", 0.0, 1.0)
    nz = _validate_float(noise, "noise", 0.0, 1.0)
    pert = _validate_float(perturbation, "perturbation", 0.0, 1.0)
    if type(seed) is not int or not (0 <= seed <= 10_000):
        raise ValueError("seed must be an integer in [0, 10000]")
    if type(compare_mode) is not bool:
        raise ValueError("compare_mode must be a boolean")

    params = {
        "frequency_hz": freq,
        "coupling": coup,
        "noise": nz,
        "perturbation": pert,
        "seed": seed,
        "compare_mode": compare_mode,
    }
    primary = _simulate_signals(
        frequency_hz=freq, coupling=coup, noise=nz, perturbation=pert, seed=seed
    )
    compare = None
    if compare_mode:
        compare = _simulate_signals(
            frequency_hz=max(1.0, round(freq * 0.75, 2)),
            coupling=max(0.0, round(coup * 0.45, 3)),
            noise=min(1.0, round(nz + 0.08, 3)),
            perturbation=0.0,
            seed=seed + 101,
        )

    checksum = hashlib.sha256(
        json.dumps(params, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()[:16]

    return {
        "schema_version": "synthetic-workbench/v1",
        "is_synthetic": True,
        "evidence_class": "synthetic_scaffolding",
        "run_mode": "synthetic",
        "metrics_are_empirical": False,
        "scientific_pass": False,
        "disclaimer": (
            "Synthetic waveform sandbox for UI/pipeline exploration only; "
            "not empirical EEG, cortical topology, or clinical evidence."
        ),
        "params": params,
        "params_sha256_prefix": checksum,
        "primary": primary,
        "compare": compare,
    }
