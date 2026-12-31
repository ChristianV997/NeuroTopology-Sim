"""Offline ds004917 prefix binding and real sync preflight; no raw EEG."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from tools import stream_process_ds004917 as runner
from tools.streaming import base_runner
from tests.performance.streaming_optimization.conftest import (
    FakePaginator, FakeS3Client, fake_s3_modules, ranged_body,
)


@pytest.mark.parametrize("duration", [None, False, 0, -1, float("nan"), float("inf"), "20", 10**1000])
def test_invalid_duration_before_io(tmp_path, monkeypatch, duration):
    monkeypatch.setattr(base_runner, "sync_s3_subject", lambda *a, **k: pytest.fail("transfer"))
    with pytest.raises(base_runner.StreamConfigurationError):
        runner.run(str(tmp_path / "out"), str(tmp_path / "work"), subjects=["sub-01"],
                   allow_network=True, required_duration_seconds=duration)
    assert not list(tmp_path.iterdir())


def test_real_sync_preflight_and_worker_binding(tmp_path, monkeypatch, fake_s3_modules):
    stem = "ds004917/sub-01/eeg/sub-01_task-pdm_eeg"
    header = ("Brain Vision Data Exchange Header File Version 1.0\n[Common Infos]\n"
              "DataFile=sub-01_task-pdm_eeg.eeg\nMarkerFile=sub-01_task-pdm_eeg.vmrk\n"
              "DataFormat=BINARY\nDataOrientation=MULTIPLEXED\nNumberOfChannels=2\n"
              "SamplingInterval=1000\n[Binary Infos]\nBinaryFormat=IEEE_FLOAT_32\n").encode()
    marker = b"Brain Vision Data Exchange Marker File, Version 1.0\n[Common Infos]\nDataFile=sub-01_task-pdm_eeg.eeg\n"
    events = b"onset\tvalue\tTMSips\tTMSppc\tTMSvertex\n2\t10\t1\t0\t0\n"
    payload = {stem + ".vhdr": header, stem + ".vmrk": marker,
               stem + ".eeg": b"E" * 80000,
               "ds004917/sub-01/eeg/sub-01_task-pdm_events.tsv": events}
    listing = [{"Key": k, "Size": len(v)} for k, v in payload.items()]
    client = FakeS3Client(FakePaginator(lambda _: [{"Contents": listing}]),
                          get_object_impl=lambda **kw: ranged_body(payload[kw["Key"]], kw["Range"]))
    fake_s3_modules["client"] = client
    from sciencer_d.btc_icft.level_m import ds004917_pcist_real as builder
    monkeypatch.setattr(builder, "compute_pcist_by_site", lambda *a, **k: [{"pcist": 1}])
    monkeypatch.setattr(runner, "ProcessPoolExecutor", ThreadPoolExecutor)
    out = tmp_path / "out"
    assert runner.run(str(out), str(tmp_path / "work"), subjects=["sub-01"], workers=1,
                      allow_network=True, required_duration_seconds=3) == 0
    assert [c["Range"] for c in client.get_object_calls if c["Key"].endswith(".eeg")] == ["bytes=0-23999"]
    with pytest.raises(ValueError, match="differs from manifest binding"):
        runner.run(str(out), str(tmp_path / "work"), subjects=["sub-01"], workers=1,
                   allow_network=True, required_duration_seconds=4)
    assert len([c for c in client.get_object_calls if c["Key"].endswith(".eeg")]) == 1


@pytest.mark.parametrize("onset,site", [(2.8, "1\t0\t0"), (0.1, "1\t0\t0"),
                                       ("nan", "1\t0\t0"), (2, "1\t1\t0")])
def test_pulse_window_rejects_incomplete_or_ambiguous(tmp_path, monkeypatch, onset, site):
    folder = tmp_path / "sub-01" / "eeg"
    folder.mkdir(parents=True)
    path = folder / "sub-01_task-pdm_eeg.vhdr"
    path.with_name("sub-01_task-pdm_events.tsv").write_text(
        f"onset\tvalue\tTMSips\tTMSppc\tTMSvertex\n{onset}\t10\t{site}\n", encoding="utf-8")
    monkeypatch.setattr("data.bids_ingest.discover_bids_eeg", lambda _: [
        SimpleNamespace(subject_id="sub-01", is_eeg_candidate=True, task_label="pdm", path=str(path))])
    with pytest.raises(ValueError, match="fail-closed"):
        runner._check_pulse_prefix(tmp_path / "sub-01", "sub-01", 3)
