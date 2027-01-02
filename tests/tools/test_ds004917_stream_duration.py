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
              "SamplingInterval=1000\n[Binary Infos]\nBinaryFormat=IEEE_FLOAT_32\n[Channel Infos]\nCh1=E1,,1,uV\nCh2=E2,,1,uV\n").encode()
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

    class FakeRaw:
        """Reader stand-in matching the synthetic header/payload above.

        This suite runs in the CPU/base profile without MNE; the real
        BrainVision reader is covered by the requires_mne integration
        tests. What is under test here is sync preflight/worker binding.
        """

        info = {"sfreq": 1000.0}
        n_times = 10000  # 80000 payload bytes / 2 channels / float32
        ch_names = ["E1", "E2"]

        def get_data(self, start=0, stop=None):
            return SimpleNamespace(shape=(2, (self.n_times if stop is None else stop) - start))

        def close(self):
            pass

    monkeypatch.setattr(builder, "_read_raw_any", lambda source: FakeRaw())
    monkeypatch.setattr(builder, "compute_pcist_by_site", lambda root, **k: [
        {"subject_id": "sub-01", "source_file": str(next((tmp_path / "work").rglob("*.vhdr")).resolve()), "site": site,
         "n_trials": 5, "pcist": 1.0, "warnings": []} for site in ("ips", "ppc", "vertex")])
    monkeypatch.setattr(runner, "ProcessPoolExecutor", ThreadPoolExecutor)
    out = tmp_path / "out"
    assert runner.run(str(out), str(tmp_path / "work"), subjects=["sub-01"], workers=1,
                      allow_network=True, required_duration_seconds=3,
                      max_transfer_bytes=10**6) == 0
    assert [c["Range"] for c in client.get_object_calls if c["Key"].endswith(".eeg")] == ["bytes=0-23999"]
    with pytest.raises(ValueError, match="differs from manifest binding"):
        runner.run(str(out), str(tmp_path / "work"), subjects=["sub-01"], workers=1,
                   allow_network=True, required_duration_seconds=4,
                   max_transfer_bytes=10**6)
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


@pytest.mark.parametrize("bad", ["empty", "none", "nan", "short", "missing", "duplicate", "foreign"])
def test_invalid_site_results_remain_retryable(tmp_path, monkeypatch, bad):
    from sciencer_d.btc_icft.level_m import ds004917_pcist_real as builder

    source = str((tmp_path / "work" / "sub-01" / "eeg" / "sub-01_task-pdm_eeg.vhdr").resolve())
    good = [{"subject_id": "sub-01", "source_file": source, "site": site,
             "n_trials": 5, "pcist": 1.0, "warnings": []} for site in ("ips", "ppc", "vertex")]
    rows = [dict(row) for row in good]
    if bad == "empty":
        rows = []
    elif bad == "none":
        rows[0]["pcist"] = None
    elif bad == "nan":
        rows[0]["pcist"] = float("nan")
    elif bad == "short":
        rows[0]["n_trials"] = 4
    elif bad == "missing":
        rows.pop()
    elif bad == "duplicate":
        rows.append(dict(rows[0]))
    elif bad == "foreign":
        rows[0]["subject_id"] = "sub-02"
    monkeypatch.setattr(base_runner, "sync_s3_subject", lambda *a, **k: None)
    monkeypatch.setattr(runner, "_check_pulse_prefix", lambda *a: [source])
    monkeypatch.setattr(runner, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(builder, "compute_pcist_by_site", lambda *a, **k: rows)
    out = tmp_path / "out"
    args = (str(out), str(tmp_path / "work"))
    kwargs = dict(subjects=["sub-01"], workers=1, allow_network=True, required_duration_seconds=3,
                  max_transfer_bytes=10**6)
    assert runner.run(*args, **kwargs) == 1
    import json
    manifest = json.loads((out / "manifest.json").read_text())
    assert "sub-01" not in manifest["processed_subjects"]
    assert "sub-01" in manifest["failed_subjects"]
    assert not (out / "pcist_by_site.jsonl").read_text(encoding="utf-8").strip()
    monkeypatch.setattr(builder, "compute_pcist_by_site", lambda *a, **k: good)
    assert runner.run(*args, **kwargs) == 0
    manifest = json.loads((out / "manifest.json").read_text())
    assert "sub-01" in manifest["processed_subjects"]
    assert not manifest["failed_subjects"]


def test_missing_entire_recording_is_retryable(tmp_path, monkeypatch):
    import json
    from sciencer_d.btc_icft.level_m import ds004917_pcist_real as builder

    root = tmp_path / "work" / "sub-01" / "eeg"
    sources = [root / f"sub-01_task-pdm_run-{i}_eeg.vhdr" for i in (1, 2)]
    records = [SimpleNamespace(subject_id="sub-01", is_eeg_candidate=True,
                               task_label="pdm", path=str(p)) for p in sources]

    def sync(*args, **kwargs):
        root.mkdir(parents=True, exist_ok=True)
        for p in sources:
            builder._events_tsv_path(p).write_text(
                "onset\tvalue\tTMSips\tTMSppc\tTMSvertex\n"
                + "".join(f"{0.5 + 0.4 * j:.1f}\t10\t1\t0\t0\n" for j in range(5)),
                encoding="utf-8")

    monkeypatch.setattr(base_runner, "sync_s3_subject", sync)
    monkeypatch.setattr("data.bids_ingest.discover_bids_eeg", lambda _: records)
    monkeypatch.setattr(runner, "ProcessPoolExecutor", ThreadPoolExecutor)
    rows = [{"subject_id": "sub-01", "source_file": str(p.resolve()), "site": site,
             "n_trials": 5, "pcist": 1.0, "warnings": []} for p in sources for site in ("ips", "ppc", "vertex")]
    monkeypatch.setattr(builder, "compute_pcist_by_site", lambda *a, **k: rows[:3])
    out = tmp_path / "out"
    args = (str(out), str(tmp_path / "work"))
    kwargs = dict(subjects=["sub-01"], workers=1, allow_network=True, required_duration_seconds=3,
                  max_transfer_bytes=10**6)
    assert runner.run(*args, **kwargs) == 1
    manifest = json.loads((out / "manifest.json").read_text())
    assert not manifest["processed_subjects"]
    assert "roster differs" in manifest["failed_subjects"]["sub-01"]
    assert not (out / "pcist_by_site.jsonl").read_text(encoding="utf-8").strip()
    monkeypatch.setattr(builder, "compute_pcist_by_site", lambda *a, **k: rows)
    assert runner.run(*args, **kwargs) == 0
    manifest = json.loads((out / "manifest.json").read_text())
    assert "sub-01" in manifest["processed_subjects"]
    assert not manifest["failed_subjects"]
