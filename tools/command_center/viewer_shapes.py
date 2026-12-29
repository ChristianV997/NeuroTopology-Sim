"""Shape checks for the generated JSON files the brain viewers read.

The viewers are fed from git-ignored files under `outputs/`, written by the
`tools/export_*` and `tools/stream_*` scripts. A stale or half-written file
used to reach the page as a 500 error, a blank panel or a wrong average. Each
check here names the first field that does not match what the viewers read.

Standard library only: this runs inside the Awareness Studio process, which has
no numpy. Messages name fields and positions, never values from the file,
because some viewers insert the reason into the page as HTML.
"""
from __future__ import annotations

import math
from typing import Any

CONDITIONS = ("awake", "sedated")
# `export_cohort_vortex_field_data.build_payload` averages exactly these windows.
COHORT_WINDOWS = (0, 1, 2)


class ShapeError(ValueError):
    """A generated file does not have the shape its viewer reads."""


def _fail(where: str, problem: str) -> None:
    raise ShapeError(f"{where} {problem}")


def _object(value: Any, where: str, keys: tuple[str, ...] = ()) -> dict:
    if not isinstance(value, dict):
        _fail(where, "is not an object")
    for key in keys:
        if key not in value:
            _fail(where, f"has no '{key}'")
    return value


def _array(value: Any, where: str, length: int | None = None) -> list:
    if not isinstance(value, list):
        _fail(where, "is not a list")
    if length is not None and len(value) != length:
        _fail(where, f"has {len(value)} items, expected {length}")
    return value


def _number(value: Any, where: str, *, optional: bool = False) -> None:
    if value is None and optional:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        _fail(where, "is not a finite number")


def _numbers(value: Any, where: str, length: int | None = None) -> list:
    for i, item in enumerate(_array(value, where, length)):
        _number(item, f"{where}[{i}]")
    return value


def _index(value: Any, where: str, size: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < size:
        _fail(where, f"is not an index below {size}")


def _points(value: Any, where: str, width: int) -> list:
    for i, point in enumerate(_array(value, where)):
        _numbers(point, f"{where}[{i}]", width)
    return value


def reject_non_finite(value: Any, where: str) -> None:
    """NaN and Infinity parse in Python but cannot be sent to a browser as JSON."""
    if isinstance(value, float):
        _number(value, where)
    elif isinstance(value, dict):
        for i, item in enumerate(value.values()):
            reject_non_finite(item, f"{where}.value[{i}]")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            reject_non_finite(item, f"{where}[{i}]")


# ---------------------------------------------------------------- PITNN cohort


def check_spatial_snapshot(snapshot: Any, where: str) -> None:
    """One condition's `spatial` block: electrode positions, phase and winding."""
    _object(snapshot, where, ("channel_coordinates", "phase", "defects"))
    channels = len(_points(snapshot["channel_coordinates"], f"{where}.channel_coordinates", 2))
    _numbers(snapshot["phase"], f"{where}.phase", channels)

    defects = _object(snapshot["defects"], f"{where}.defects", ("triangle_indices", "signed_winding"))
    triangles = _array(defects["triangle_indices"], f"{where}.defects.triangle_indices")
    for i, triangle in enumerate(triangles):
        for j, vertex in enumerate(_array(triangle, f"{where}.defects.triangle_indices[{i}]", 3)):
            _index(vertex, f"{where}.defects.triangle_indices[{i}][{j}]", channels)
    _numbers(defects["signed_winding"], f"{where}.defects.signed_winding", len(triangles))

    cycles = snapshot.get("h1_cycles")
    if cycles is not None:
        for i, cycle in enumerate(_array(cycles, f"{where}.h1_cycles")):
            at = f"{where}.h1_cycles[{i}]"
            _object(cycle, at, ("birth_cell", "death_cell", "birth", "death"))
            for cell in ("birth_cell", "death_cell"):
                for j, channel in enumerate(_array(cycle[cell], f"{at}.{cell}", 2)):
                    _index(channel, f"{at}.{cell}[{j}]", channels)
            _number(cycle["birth"], f"{at}.birth")
            _number(cycle["death"], f"{at}.death")

    reject_non_finite(snapshot, where)


def check_h1_diagram(diagram: Any, where: str) -> None:
    """Birth/death pairs; `null` death marks a feature that never dies."""
    for i, pair in enumerate(_array(diagram, where)):
        _array(pair, f"{where}[{i}]", 2)
        _number(pair[0], f"{where}[{i}][0]")
        _number(pair[1], f"{where}[{i}][1]", optional=True)


def check_window_diagrams(windows: Any, where: str) -> None:
    """The part of `topology_windows` the persistence plots read."""
    _object(windows, where)
    for label in CONDITIONS:
        rows = windows.get(label)
        if not rows:
            continue
        for i, row in enumerate(_array(rows, f"{where}.{label}")):
            at = f"{where}.{label}[{i}]"
            persistence = _object(row, at).get("cubical_persistence")
            if persistence is None:
                continue
            diagrams = _object(persistence, f"{at}.cubical_persistence").get("diagrams")
            if diagrams is None:
                continue
            h1 = _object(diagrams, f"{at}.cubical_persistence.diagrams").get("1")
            if h1 is not None:
                check_h1_diagram(h1, f"{at}.cubical_persistence.diagrams.1")


def check_cohort_record(record: Any, where: str) -> None:
    """Everything the vortex-field cohort payload needs from one subject record."""
    _object(record, where, (
        "subject", "n_channels", "spatial", "topology_windows",
        "cubical_h1_bottleneck_distance_last_window",
    ))
    _number(record["n_channels"], f"{where}: n_channels")
    _number(
        record["cubical_h1_bottleneck_distance_last_window"],
        f"{where}: cubical_h1_bottleneck_distance_last_window",
        optional=True,
    )
    spatial = _object(record["spatial"], f"{where}: spatial", CONDITIONS)
    windows = _object(record["topology_windows"], f"{where}: topology_windows", CONDITIONS)
    for label in CONDITIONS:
        check_spatial_snapshot(spatial[label], f"{where}: spatial.{label}")
        at = f"{where}: topology_windows.{label}"
        rows = _array(windows[label], at, len(COHORT_WINDOWS))
        for i, row in enumerate(rows):
            _object(row, f"{at}[{i}]", (
                "window", "start_s", "mean_plv", "integrated_landscape_area",
                "beta1", "filtration_beta1_max",
            ))
            for key in ("start_s", "mean_plv", "integrated_landscape_area", "beta1", "filtration_beta1_max"):
                _number(row[key], f"{at}[{i}].{key}")
            if row["window"] != i:
                _fail(f"{at}[{i}].window", f"is out of order, expected {i}")
        last = _object(rows[-1].get("cubical_persistence"), f"{at}[-1].cubical_persistence", ("diagrams",))
        diagrams = _object(last["diagrams"], f"{at}[-1].cubical_persistence.diagrams", ("1",))
        check_h1_diagram(diagrams["1"], f"{at}[-1].cubical_persistence.diagrams.1")


def check_clustering_landscape(data: Any, n_triangles: int, where: str) -> None:
    """`vortex_field_clustering_landscape.json`."""

    def entry(value: Any, at: str) -> None:
        _object(value, at, CONDITIONS)
        for label in CONDITIONS:
            here = f"{at}.{label}"
            _object(value[label], here, ("clustering", "landscape"))
            clustering = _object(
                value[label]["clustering"], f"{here}.clustering",
                ("n_clusters", "n_noise", "triangle_cluster_label"),
            )
            _number(clustering["n_clusters"], f"{here}.clustering.n_clusters")
            _number(clustering["n_noise"], f"{here}.clustering.n_noise")
            _numbers(clustering["triangle_cluster_label"], f"{here}.clustering.triangle_cluster_label", n_triangles)
            landscape = _object(value[label]["landscape"], f"{here}.landscape", ("grid", "curve"))
            grid = _numbers(landscape["grid"], f"{here}.landscape.grid")
            _numbers(landscape["curve"], f"{here}.landscape.curve", len(grid))

    _object(data, where, ("cohort_average", "subjects"))
    entry(data["cohort_average"], f"{where}: cohort_average")
    for i, subject in enumerate(_object(data["subjects"], f"{where}: subjects").values()):
        entry(subject, f"{where}: subjects.value[{i}]")
    reject_non_finite(data, where)


# ---------------------------------------------------------------- Mapper graph


def check_mapper_graph(graph: Any, where: str) -> None:
    """`mapper_graph.json`."""
    _object(graph, where, ("n_windows", "n_subjects", "nodes", "edges"))
    _number(graph["n_windows"], f"{where}: n_windows")
    _number(graph["n_subjects"], f"{where}: n_subjects")
    ids: set[str] = set()
    for i, node in enumerate(_array(graph["nodes"], f"{where}: nodes")):
        at = f"{where}: nodes[{i}]"
        _object(node, at, ("id", "size", "awake_fraction", "feature_mean", "members"))
        if not isinstance(node["id"], str):
            _fail(f"{at}.id", "is not text")
        ids.add(node["id"])
        _number(node["size"], f"{at}.size")
        _number(node["awake_fraction"], f"{at}.awake_fraction")
        features = _object(node["feature_mean"], f"{at}.feature_mean", ("mean_plv",))
        for j, value in enumerate(features.values()):
            _number(value, f"{at}.feature_mean.value[{j}]")
        for j, member in enumerate(_array(node["members"], f"{at}.members")):
            _object(member, f"{at}.members[{j}]", ("subject", "condition", "window", "start_s"))
    for i, edge in enumerate(_array(graph["edges"], f"{where}: edges")):
        _object(edge, f"{where}: edges[{i}]", ("source", "target"))
        for end in ("source", "target"):
            if not isinstance(edge[end], str) or edge[end] not in ids:
                _fail(f"{where}: edges[{i}].{end}", "names no node")
    reject_non_finite(graph, where)


# ------------------------------------------------------------- fMRI connectome


def _check_brain_graph(graph: Any, where: str) -> int:
    _object(graph, where, ("centroids", "edges"))
    nodes = len(_points(graph["centroids"], f"{where}.centroids", 3))
    for i, edge in enumerate(_array(graph["edges"], f"{where}.edges")):
        _object(edge, f"{where}.edges[{i}]", ("source", "target", "weight"))
        _index(edge["source"], f"{where}.edges[{i}].source", nodes)
        _index(edge["target"], f"{where}.edges[{i}].target", nodes)
        _number(edge["weight"], f"{where}.edges[{i}].weight")
    return nodes


def check_drug_placebo_connectome(payload: Any, where: str) -> None:
    """`fmri_connectome.json` (ds005917). A missing graph is `null`, not absent."""
    _object(payload, where, ("n_subjects", "n_subjects_with_graph_structure", "subjects"))
    _number(payload["n_subjects"], f"{where}: n_subjects")
    _number(payload["n_subjects_with_graph_structure"], f"{where}: n_subjects_with_graph_structure")
    for i, subject in enumerate(_array(payload["subjects"], f"{where}: subjects")):
        at = f"{where}: subjects[{i}]"
        _object(subject, at, ("id", "conditions"))
        conditions = _object(subject["conditions"], f"{at}.conditions", ("drug", "placebo"))
        for arm in ("drug", "placebo"):
            entry = _object(conditions[arm], f"{at}.conditions.{arm}", ("graph",))
            if entry["graph"] is not None:
                _check_brain_graph(entry["graph"], f"{at}.conditions.{arm}.graph")
    stats = payload.get("paired_stats")
    if stats is not None:
        metrics = _object(stats, f"{where}: paired_stats").get("metrics")
        if metrics is not None:
            for i, metric in enumerate(_object(metrics, f"{where}: paired_stats.metrics").values()):
                at = f"{where}: paired_stats.metrics.value[{i}]"
                _object(metric, at, ("drug_mean", "placebo_mean"))
                for key in ("drug_mean", "placebo_mean", "paired_t_p", "effect_size_dz"):
                    _number(metric.get(key), f"{at}.{key}", optional=True)
    reject_non_finite(payload, where)


def check_labelled_connectome(payload: Any, where: str) -> None:
    """`fmri_connectome_labeled.json` (ds006644): one named graph per subject."""
    _object(payload, where, ("subjects",))
    for i, subject in enumerate(_array(payload["subjects"], f"{where}: subjects")):
        at = f"{where}: subjects[{i}]"
        _object(subject, at, ("id", "group", "graph"))
        nodes = _check_brain_graph(subject["graph"], f"{at}.graph")
        _array(_object(subject["graph"], f"{at}.graph", ("labels",))["labels"], f"{at}.graph.labels", nodes)
    reject_non_finite(payload, where)
