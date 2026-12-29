"""Offline checks for the one-command viewer data build (no download, no science deps)."""
from __future__ import annotations

import json
from pathlib import Path

from tools import build_viewer_data as build


def test_output_folder_follows_the_variable_the_command_centre_reads(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("NEUROTOPOLOGY_PITNN_COHORT_ROOT", str(tmp_path))
    assert build.default_out() == tmp_path


def test_stages_write_the_files_the_viewers_read(tmp_path: Path):
    cohort = build.cohort_command(tmp_path, tmp_path / "work", limit=2)
    assert "--export-spatial" in cohort and "--export-persistence" in cohort
    assert cohort[-2:] == ["--limit", "2"]
    outputs = [command[-1] for command in build.derived_commands(tmp_path)]
    assert outputs == [
        str(tmp_path / "vortex_field_clustering_landscape.json"),
        str(tmp_path / "mapper_graph.json"),
    ]


def test_missing_packages_stop_the_run_before_any_download(monkeypatch, capsys):
    monkeypatch.setattr(build, "missing_requirements", lambda: ["mne"])
    monkeypatch.setattr(build, "_run", lambda command: (_ for _ in ()).throw(AssertionError(command)))
    assert build.main([]) == 2
    assert "mne" in capsys.readouterr().err


def test_a_run_that_produced_no_subjects_fails(tmp_path: Path, monkeypatch):
    commands: list[list[str]] = []
    monkeypatch.setattr(build, "missing_requirements", lambda: [])
    monkeypatch.setattr(build, "_run", commands.append)
    assert build.main(["--out", str(tmp_path), "--work-root", str(tmp_path / "work")]) == 1
    assert len(commands) == 1


def test_summary_reports_the_cohort_figures_the_report_states(tmp_path: Path):
    (tmp_path / "subjects").mkdir()
    for name, winding, distance in (("sub-1", [1.0, -1.0], 0.1), ("sub-2", [0.0, 1.0], 0.3)):
        record = {
            "spatial": {c: {"defects": {"signed_winding": winding}} for c in ("awake", "sedated")},
            "cubical_h1_bottleneck_distance_last_window": distance,
        }
        (tmp_path / "subjects" / f"{name}.json").write_text(json.dumps(record))
    assert build.cohort_summary(tmp_path) == (
        "n = 2, mean unsigned winding awake 1.50, mean unsigned winding sedated 1.50, "
        "mean H1 bottleneck distance 0.200"
    )
