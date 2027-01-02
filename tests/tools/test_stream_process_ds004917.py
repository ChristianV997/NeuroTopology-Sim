"""An unreadable ds004917 recording is a failed subject, not a finished one."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

pytest.importorskip("mne")

import tools.stream_process_ds004917 as streamer
from tests.test_refusal_fixes import _events, _noise, _write_brainvision


@pytest.fixture
def stream(tmp_path, monkeypatch):
    """Run the streamer on made-up subjects; `readable` controls the .eeg file."""
    readable: dict[str, bool] = {}

    def sync(bucket, dataset_id, subject, work_path, *, required_duration_seconds=None, allow_network=False):
        assert allow_network is True
        assert required_duration_seconds == 20
        folder = _write_brainvision(work_path, subject.removeprefix("sub-"), "pdm", _noise(),
                                    with_data=readable[subject])
        _events(folder, subject.removeprefix("sub-"), "pdm",
                ["onset", "duration", "value", "TMSips", "TMSppc", "TMSvertex"],
                [[1 + i, 0, "10", int(i % 3 == 0), int(i % 3 == 1), int(i % 3 == 2)]
                 for i in range(18)])

    monkeypatch.setattr(streamer.base_runner, "sync_s3_subject", sync)
    # Threads, so the monkeypatched download is what the worker calls.
    monkeypatch.setattr(streamer, "ProcessPoolExecutor", ThreadPoolExecutor)
    out = tmp_path / "out"

    def run(**subjects):
        readable.update({f"sub-{k[1:]}": v for k, v in subjects.items()})
        streamer.run(str(out), str(tmp_path / "work"), workers=1, subjects=sorted(readable),
                     allow_network=True, required_duration_seconds=20)
        rows_path = out / "pcist_by_site.jsonl"
        rows = [json.loads(x) for x in rows_path.read_text().splitlines()] if rows_path.exists() else []
        return json.loads((out / "manifest.json").read_text()), rows

    return run


def test_unreadable_recording_is_failed_then_retried(stream):
    manifest, rows = stream(s01=False, s02=True)
    assert set(manifest["processed_subjects"]) == {"sub-02"}
    assert "could not read recording" in manifest["failed_subjects"]["sub-01"]
    assert {row["subject_id"] for row in rows} == {"sub-02"}

    manifest, rows = stream(s01=True)  # the next run gets a complete download
    assert set(manifest["processed_subjects"]) == {"sub-01", "sub-02"}
    assert manifest["failed_subjects"] == {}
    assert {row["subject_id"] for row in rows} == {"sub-01", "sub-02"}


def test_filter_errors_are_not_reported_as_read_errors(tmp_path, monkeypatch):
    from sciencer_d.btc_icft.level_m import ds004917_pcist_real as builder

    folder = _write_brainvision(tmp_path, "01", "pdm", _noise())
    _events(folder, "01", "pdm", ["onset", "duration", "value", "TMSips", "TMSppc", "TMSvertex"],
            [[2 + 2 * i, 0, "10", 1, 0, 0] for i in range(6)])
    # Above Nyquist (125 Hz): a parameter error on a readable recording.
    monkeypatch.setattr(builder, "_DEFAULT_PREPROCESS", dict(l_freq=1.0, h_freq=500.0))
    with pytest.raises(ValueError) as caught:
        builder.compute_pcist_by_site(str(tmp_path))
    assert "could not read" not in str(caught.value)
    assert not isinstance(caught.value, builder.UnreadableRecordingError)


@pytest.mark.parametrize("refusal", ["StreamConfigurationError", "NetworkDisabledError"])
def test_pool_propagates_configuration_refusal(monkeypatch, tmp_path, refusal):
    from concurrent.futures import ThreadPoolExecutor
    from tools import stream_process_ds004917 as mod
    from tools.streaming import base_runner

    error = getattr(base_runner, refusal)
    monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)

    def reject(*args):
        raise error("synthetic refusal")

    monkeypatch.setattr(mod, "_process_one_subject", reject)
    with pytest.raises(error, match="synthetic refusal"):
        mod.run(str(tmp_path / "out"), str(tmp_path / "work"),
                subjects=["sub-01"], workers=1, allow_network=True, required_duration_seconds=20)
