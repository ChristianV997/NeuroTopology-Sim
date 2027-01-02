"""Offline BrainVision/MNE integration for the ds004917 retry boundary."""
from __future__ import annotations

import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest


pytestmark = pytest.mark.requires_mne


def _write_recording(root, subject, *, readable):
    """Write a tiny local BrainVision fixture; omit the binary on the first try."""
    folder = root / subject / "eeg"
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{subject}_task-pdm_eeg"
    channels, sfreq, seconds = 4, 250, 20
    header = [
        "Brain Vision Data Exchange Header File Version 1.0",
        "[Common Infos]", "Codepage=UTF-8",
        f"DataFile={stem}.eeg", f"MarkerFile={stem}.vmrk",
        "DataFormat=BINARY", "DataOrientation=MULTIPLEXED",
        f"NumberOfChannels={channels}", f"SamplingInterval={1e6 / sfreq:g}",
        "[Binary Infos]", "BinaryFormat=IEEE_FLOAT_32", "[Channel Infos]",
        *(f"Ch{i + 1}=E{i + 1},,1,µV" for i in range(channels)),
    ]
    (folder / f"{stem}.vhdr").write_text("\n".join(header) + "\n", encoding="utf-8")
    (folder / f"{stem}.vmrk").write_text(
        "Brain Vision Data Exchange Marker File, Version 1.0\n[Common Infos]\n"
        f"Codepage=UTF-8\nDataFile={stem}.eeg\n[Marker Infos]\n",
        encoding="utf-8",
    )
    onsets = [2 + 2 * i for i in range(6)]
    (folder / f"{subject}_task-pdm_events.tsv").write_text(
        "onset\tduration\tvalue\tTMSips\tTMSppc\tTMSvertex\n"
        + "".join(f"{t}\t0\t10\t1\t0\t0\n" for t in onsets),
        encoding="utf-8",
    )
    if readable:
        rng = np.random.default_rng(42)
        data = rng.normal(0, 1, (seconds * sfreq, channels))  # microvolts
        t = np.arange(int(0.3 * sfreq)) / sfreq
        response = 12 * np.exp(-t / 0.12) * np.sin(2 * np.pi * 12 * t)
        for onset in onsets:
            start = onset * sfreq
            data[start:start + len(t)] += response[:, None] * np.array([1, -1, 0.5, -0.5])
        data.astype("<f4").tofile(folder / f"{stem}.eeg")
    return folder / f"{stem}.vhdr"


@pytest.mark.parametrize("min_trials", [5, 10], ids=["producer", "preflight"])
def test_real_mne_unreadable_then_retry(tmp_path, monkeypatch, require_optional_module, min_trials):
    require_optional_module("mne")
    # The Windows root conftest wraps Popen as a function. MNE may import
    # asyncio, which subclasses Popen; restore the saved class only for this test.
    if os.name == "nt" and not isinstance(subprocess.Popen, type):
        # Pytest may import the root conftest more than once in a combined
        # collection. Unwrap only its known compatibility wrapper.
        popen = subprocess.Popen
        seen = set()
        while (not isinstance(popen, type) and id(popen) not in seen
               and getattr(popen, "__name__", "") == "_popen_with_make_compat"):
            seen.add(id(popen))
            popen = popen.__globals__["_subprocess_popen"]
        assert isinstance(popen, type)
        monkeypatch.setattr(subprocess, "Popen", popen)

    import mne
    from sciencer_d.btc_icft.level_m import ds004917_pcist_real as pcist
    from tools import stream_process_ds004917 as runner

    attempts = []

    def local_sync(bucket, dataset_id, subject, root, **kwargs):
        attempts.append(subject)
        _write_recording(root, subject, readable=len(attempts) > 1)

    def no_discovery(*args, **kwargs):
        pytest.fail("unexpected remote subject discovery")

    # Exercise the actual worker and reader, but never spawn or sync remotely.
    monkeypatch.setattr(runner.base_runner, "sync_s3_subject", local_sync)
    monkeypatch.setattr(runner.base_runner, "list_s3_subjects", no_discovery)
    monkeypatch.setattr(runner, "ProcessPoolExecutor", ThreadPoolExecutor)
    out, work = tmp_path / "out", tmp_path / "work"
    options = dict(subjects=["sub-01"], workers=1, allow_network=True,
                   required_duration_seconds=20, max_transfer_bytes=10**9, min_trials=min_trials)

    assert runner.run(str(out), str(work), **options) == 1
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert not manifest["processed_subjects"]
    assert "could not read recording" in manifest["failed_subjects"]["sub-01"]
    assert not (work / "sub-01").exists()

    assert runner.run(str(out), str(work), **options) == 0
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert not manifest["failed_subjects"]
    rows = manifest["processed_subjects"]["sub-01"]["rows"]
    assert {r["site"] for r in rows} == {"ips", "ppc", "vertex"}
    ips = next(r for r in rows if r["site"] == "ips")
    assert ips["n_trials"] == 6
    assert ips["status"] == ("OK" if min_trials == 5 else "INSUFFICIENT_TRIALS")
    if min_trials == 5:
        assert np.isfinite(ips["pcist"])
    assert all(r["pcist"] is None for r in rows if r["site"] != "ips")
    assert attempts == ["sub-01", "sub-01"]

    # Read the same synthetic format independently after the worker removes
    # its scratch copy; verify actual samples and the project's dispatch.
    path = _write_recording(tmp_path / "reader", "sub-01", readable=True)
    raw = pcist._read_raw_any(str(path))
    try:
        assert isinstance(raw, mne.io.BaseRaw)
        assert raw.info["sfreq"] == 250
        assert raw.get_data().shape == (4, 5000)
        expected = np.random.default_rng(42).normal(0, 1, (5000, 4))[0] * 1e-6
        np.testing.assert_allclose(raw.get_data(start=0, stop=1)[:, 0], expected, rtol=1e-6)
    finally:
        raw.close()


# Moved from tests/tools/test_stream_process_ds004917.py: that file is a
# Round 6 candidate suite run in the CPU/base profile (no MNE, and skips
# fail closed there), while these two tests exercise the real MNE reader.
def test_unreadable_recording_is_failed_then_retried(tmp_path, monkeypatch, require_optional_module):
    require_optional_module("mne")
    from tools import stream_process_ds004917 as mod
    from tests.test_refusal_fixes import _events, _noise, _write_brainvision

    readable: dict[str, bool] = {}

    def sync(bucket, dataset_id, subject, work_path, *, required_duration_seconds=None, allow_network=False,
             eeg_task=None, max_transfer_bytes=None):
        assert eeg_task == "pdm"
        assert type(max_transfer_bytes) is int and max_transfer_bytes > 0
        assert allow_network is True
        assert required_duration_seconds == 20
        folder = _write_brainvision(work_path, subject.removeprefix("sub-"), "pdm", _noise(),
                                    with_data=readable[subject])
        _events(folder, subject.removeprefix("sub-"), "pdm",
                ["onset", "duration", "value", "TMSips", "TMSppc", "TMSvertex"],
                [[1 + i, 0, "10", int(i % 3 == 0), int(i % 3 == 1), int(i % 3 == 2)]
                 for i in range(18)])

    monkeypatch.setattr(mod.base_runner, "sync_s3_subject", sync)
    monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)
    out = tmp_path / "out"

    def run_once(**subjects):
        readable.update({f"sub-{k[1:]}": v for k, v in subjects.items()})
        mod.run(str(out), str(tmp_path / "work"), workers=1, subjects=sorted(readable),
                allow_network=True, required_duration_seconds=20, max_transfer_bytes=10**9)
        rows_path = out / "pcist_by_site.jsonl"
        rows = [json.loads(x) for x in rows_path.read_text().splitlines()] if rows_path.exists() else []
        return json.loads((out / "manifest.json").read_text()), rows

    manifest, rows = run_once(s01=False, s02=True)
    assert set(manifest["processed_subjects"]) == {"sub-02"}
    assert "could not read recording" in manifest["failed_subjects"]["sub-01"]
    assert {row["subject_id"] for row in rows} == {"sub-02"}

    manifest, rows = run_once(s01=True)
    assert set(manifest["processed_subjects"]) == {"sub-01", "sub-02"}
    assert manifest["failed_subjects"] == {}
    assert {row["subject_id"] for row in rows} == {"sub-01", "sub-02"}


def test_filter_errors_are_not_reported_as_read_errors(tmp_path, monkeypatch, require_optional_module):
    require_optional_module("mne")
    from sciencer_d.btc_icft.level_m import ds004917_pcist_real as builder
    from tests.test_refusal_fixes import _events, _noise, _write_brainvision

    folder = _write_brainvision(tmp_path, "01", "pdm", _noise())
    _events(folder, "01", "pdm", ["onset", "duration", "value", "TMSips", "TMSppc", "TMSvertex"],
            [[2 + 2 * i, 0, "10", 1, 0, 0] for i in range(6)])
    monkeypatch.setattr(builder, "_DEFAULT_PREPROCESS", dict(l_freq=1.0, h_freq=500.0))
    with pytest.raises(ValueError) as caught:
        builder.compute_pcist_by_site(str(tmp_path))
    assert "could not read" not in str(caught.value)
    assert not isinstance(caught.value, builder.UnreadableRecordingError)
