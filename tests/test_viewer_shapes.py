"""The viewer data feeds refuse generated files with the wrong shape.

Offline and synthetic. The rejection tests use only the standard library; the
producer test runs the real export code and skips without the science packages.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from tools.command_center import real_results_adapter as adapter
from tools.command_center import viewer_shapes as shapes


def _snapshot() -> dict:
    return {
        "channel_coordinates": [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]],
        "phase": [0.1, 0.2, 0.3],
        "defects": {"triangle_indices": [[0, 1, 2]], "signed_winding": [1.0]},
        "h1_cycles": [{"birth_cell": [0, 1], "death_cell": [0, 2], "birth": 0.1, "death": 0.4}],
    }


def _record(subject: str = "sub-01") -> dict:
    rows = [
        {
            "window": i, "start_s": 10.0 * i, "mean_plv": 0.5, "integrated_landscape_area": 0.01,
            "beta1": 1, "filtration_beta1_max": 1,
            "cubical_persistence": {"diagrams": {"1": [[0.1, 0.4], [0.2, None]]}},
        }
        for i in range(3)
    ]
    return {
        "subject": subject,
        "n_channels": 3,
        "spatial": {"awake": _snapshot(), "sedated": _snapshot()},
        "topology_windows": {"awake": rows, "sedated": copy.deepcopy(rows)},
        "cubical_h1_bottleneck_distance_last_window": 0.2,
    }


def _write(root: Path, record: dict, name: str = "sub-01") -> None:
    (root / "subjects").mkdir(parents=True, exist_ok=True)
    (root / "subjects" / f"{name}.json").write_text(json.dumps(record), encoding="utf-8")


def _drop_window(record):
    record["topology_windows"]["sedated"].pop()


def _short_phase(record):
    record["spatial"]["awake"]["phase"].pop()


def _bad_vertex(record):
    record["spatial"]["awake"]["defects"]["triangle_indices"] = [[0, 1, 9]]


def _no_defects(record):
    del record["spatial"]["sedated"]["defects"]


def _nan_extra(record):
    record["spatial"]["awake"]["zone_band_power"] = {"frontal": {"n": float("nan")}}


@pytest.mark.parametrize(
    "damage, message",
    [
        (_drop_window, "topology_windows.sedated has 2 items, expected 3"),
        (_short_phase, "spatial.awake.phase has 2 items, expected 3"),
        (_bad_vertex, "triangle_indices[0][2] is not an index below 3"),
        (_no_defects, "spatial.sedated has no 'defects'"),
        (_nan_extra, "is not a finite number"),
    ],
)
def test_vortex_field_names_the_first_wrong_field(tmp_path, damage, message):
    record = _record()
    damage(record)
    _write(tmp_path, record)
    result = adapter.build_vortex_field_payload(tmp_path)
    assert result["status"] == "unavailable"
    assert message in result["reason"]
    assert "subjects/sub-01.json" in result["reason"]


def test_spatial_and_persistence_plots_skip_and_report_a_bad_record(tmp_path):
    _write(tmp_path, _record(), "sub-01")
    bad = _record("sub-02")
    bad["spatial"]["awake"]["phase"] = "not a list"
    bad["topology_windows"]["awake"][0]["cubical_persistence"]["diagrams"]["1"] = [[0.1]]
    _write(tmp_path, bad, "sub-02")
    (tmp_path / "subjects" / "sub-03.json").write_text("{half", encoding="utf-8")

    for build in (adapter.build_pitnn_cohort_spatial_artifact, adapter.build_pitnn_cohort_persistence_artifact):
        result = build(tmp_path)
        assert result["status"] == "available"
        assert [s["subject_id"] for s in result["subjects"]] == ["sub-01"]
        assert len(result["rejected_records"]) == 2
        assert "sub-02.json" in result["rejected_records"][0]


@pytest.mark.parametrize(
    "build, filename",
    [
        (lambda root: adapter.build_mapper_graph_payload(root), "mapper_graph.json"),
        (lambda root: adapter.build_fmri_connectome_payload("ds005917", root), "fmri_connectome.json"),
        (lambda root: adapter.build_fmri_connectome_payload("ds006644", root), "fmri_connectome_labeled.json"),
    ],
)
@pytest.mark.parametrize("content", ["{}", "[]", "{half"])
def test_precomputed_files_with_the_wrong_shape_are_unavailable(tmp_path, build, filename, content):
    (tmp_path / filename).write_text(content, encoding="utf-8")
    result = build(tmp_path)
    assert result["status"] == "unavailable"
    assert filename in result["reason"]


def test_reasons_never_repeat_text_from_the_file():
    graph = {
        "n_windows": 1, "n_subjects": 1, "nodes": [],
        "edges": [{"source": "<img src=x>", "target": "<img src=x>"}],
    }
    with pytest.raises(shapes.ShapeError) as error:
        shapes.check_mapper_graph(graph, "mapper_graph.json")
    assert "<" not in str(error.value)


def test_what_the_real_exporters_write_passes(tmp_path):
    """Run the producers' own code on synthetic signals and feed the adapter."""
    np = pytest.importorskip("numpy")
    for module in ("scipy", "sklearn", "mne", "gudhi", "ripser", "kmapper"):
        pytest.importorskip(module)
    from core.persistence_export import bottleneck_distance, deserialize_diagram
    from tools import stream_pitnn_cohort_ds005620 as stream
    from tools.export_mapper_graph_for_vortex_field import build_mapper_graph
    from tools.export_vortex_field_clustering_landscape import build_clustering_landscape

    rng = np.random.default_rng(0)
    names = ["Fz", "Cz", "Pz", "Oz", "F3", "F4", "P3", "P4"]
    montage = np.array(
        [[0, 3, 0], [0, 0, 1], [0, -2, 0], [0, -4, 0], [-2, 2, 0], [2, 2, 0], [-2, -2, 0], [2, -2, 0]],
        dtype=float,
    )
    rate = 250.0

    for number in (1, 2):
        conditions = {}
        for label in ("awake", "sedated"):
            data = rng.standard_normal((int(30 * rate), len(names)))
            rows, phase, last_plv = stream.window_topology(
                data, rate, montage, band=(8.0, 13.0), window_seconds=10.0, plv_threshold=0.1,
                landscape_layers=3, export_cubical_persistence=True, keep_last_plv=True,
            )
            spatial = stream.spatial_defect_snapshot(
                phase, montage, beta1=rows[-1]["filtration_beta1_max"], last_plv=last_plv
            )
            spatial["zone_band_power"] = stream.zone_band_power(data, rate, names, montage=montage)
            spatial["eeg_waveform"] = stream.extract_waveform_snippet(data, rate, names)
            conditions[label] = {"windows": rows, "spatial": spatial}
        awake, sedated = (
            deserialize_diagram(conditions[label]["windows"][-1]["cubical_persistence"]["diagrams"]["1"])
            for label in ("awake", "sedated")
        )
        _write(tmp_path, {
            "subject": f"sub-{number}",
            "n_channels": len(names),
            "spatial": {label: conditions[label]["spatial"] for label in conditions},
            "topology_windows": {label: conditions[label]["windows"] for label in conditions},
            "cubical_h1_bottleneck_distance_last_window": bottleneck_distance(awake, sedated),
        }, f"sub-{number}")

    for name, data in (
        ("vortex_field_clustering_landscape.json", build_clustering_landscape(tmp_path)),
        ("mapper_graph.json", build_mapper_graph(tmp_path)),
    ):
        (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")

    for build in (
        adapter.build_vortex_field_payload,
        adapter.build_mapper_graph_payload,
        adapter.build_pitnn_cohort_spatial_artifact,
        adapter.build_pitnn_cohort_persistence_artifact,
    ):
        result = build(tmp_path)
        assert result["status"] == "available", result.get("reason")
        assert not result.get("rejected_records")


def test_what_the_real_connectome_exporters_write_passes(tmp_path):
    np = pytest.importorskip("numpy")
    from tools.export_ds006644_connectome_for_command_center import build_payload as build_labelled
    from tools.export_fmri_connectome_for_command_center import build_payload as build_drug_placebo

    centroids = np.eye(3)
    connectivity = np.array([[1.0, 0.8, 0.1], [0.8, 1.0, -0.5], [0.1, -0.5, 1.0]])
    drug = tmp_path / "ds005917"
    (drug / "graph_structure").mkdir(parents=True)
    (drug / "cohort_result.json").write_text(json.dumps({"sub-01": {}}), encoding="utf-8")
    (drug / "paired_stats.json").write_text(
        '{"metrics": {"betti1": {"n_subjects": 1, "drug_mean": 1.0, "placebo_mean": 1.0, "paired_t_p": NaN}}}',
        encoding="utf-8",
    )
    np.savez(drug / "graph_structure" / "sub-01_drug_graph_structure.npz",
             centroids=centroids, connectivity=connectivity)
    (drug / "fmri_connectome.json").write_text(json.dumps(build_drug_placebo(drug)), encoding="utf-8")

    labelled = tmp_path / "ds006644"
    (labelled / "graph_structure").mkdir(parents=True)
    (labelled / "manifest.json").write_text(
        json.dumps({"processed": {"sub-01": {"group": "verum"}}}), encoding="utf-8"
    )
    np.savez(labelled / "graph_structure" / "sub-01_verum_graph_structure.npz",
             centroids=centroids, connectivity=connectivity, labels=np.array(["a", "b", "c"]))
    (labelled / "fmri_connectome_labeled.json").write_text(json.dumps(build_labelled(labelled)), encoding="utf-8")

    for dataset, root in (("ds005917", drug), ("ds006644", labelled)):
        result = adapter.build_fmri_connectome_payload(dataset, root)
        assert result["status"] == "available", result.get("reason")
