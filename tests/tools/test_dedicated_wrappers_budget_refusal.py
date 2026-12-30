"""Dedicated dataset wrappers have no validated transfer budget.

Each must stop at its first subject with RefusedConfigurationError. The real
sync_subject path is kept: nothing is patched in front of the duration check,
so the refusal is the one a production run would meet.
"""
from __future__ import annotations

import importlib
from concurrent.futures import ThreadPoolExecutor

import pytest

from tools.streaming import base_runner

WRAPPERS = (
    "tools.stream_process_ds001787",
    "tools.stream_process_ds004040",
    "tools.stream_process_ds004541",
    "tools.stream_process_ds005555",
    "tools.stream_process_ds004917",
)


def _unexpected(*_args, **_kwargs):
    raise AssertionError("no processing or metadata sync may run without a validated budget")


@pytest.mark.parametrize("module_name", WRAPPERS)
def test_dedicated_wrapper_stops_at_first_subject_without_a_budget(module_name, tmp_path, monkeypatch):
    mod = importlib.import_module(module_name)
    for name in ("process_subject", "sync_dataset_metadata"):
        if hasattr(mod, name):
            monkeypatch.setattr(mod, name, _unexpected)
    monkeypatch.setattr("sciencer_d.btc_icft.level_m.ds001787_behavioral.parse_behavioral_zip", lambda _b: {})
    if hasattr(mod, "ProcessPoolExecutor"):
        monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)
    work = tmp_path / "work"
    (work / "code").mkdir(parents=True)
    (work / "participants.tsv").write_text("participant_id\n", encoding="utf-8")
    (work / "code" / "MW_Current_TextFileBIDS.zip").write_bytes(b"not parsed")

    with pytest.raises(base_runner.RefusedConfigurationError,
                       match="requires a finite positive required_duration_seconds"):
        mod.run(str(tmp_path / "out"), str(work), subjects=["sub-01", "sub-02"], allow_network=True)

    assert not (work / "sub-01").exists()
    assert not (work / "sub-02").exists()


def test_ds004917_limit_zero_schedules_no_work(tmp_path, monkeypatch):
    from tools import stream_process_ds004917 as mod

    def _no_subject_work(*_args, **_kwargs):
        raise AssertionError("limit=0 must schedule no subject work")

    monkeypatch.setattr(mod, "_process_one_subject", _no_subject_work)
    monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)
    out = tmp_path / "out"
    assert mod.run(str(out), str(tmp_path / "work"), subjects=["sub-01"], limit=0, allow_network=True) == 0
    manifest = base_runner.load_manifest(out / "manifest.json")
    assert manifest["processed_subjects"] == {}
    assert manifest["failed_subjects"] == {}
