"""Offline checks for the one-command viewer data build (no download, no science deps)."""
from __future__ import annotations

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
