"""Synthetic only. Window planning needs NumPy; the round trip needs the neurotech profile."""
from dataclasses import dataclass, replace
import importlib.util
import json
import os

import numpy as np
import pytest

from tools.neurotech_benchmark.report_epochs import (
    RecordingBinding,
    RecordingRead,
    events_sha256,
    load_report_epochs,
    plan_ds001787,
    plan_ds008836,
    run,
)

WINDOWS = {"window_seconds": 10.0, "guard_seconds": 2.0}


@dataclass
class Record:
    path: str
    subject_id: str
    session_id: str
    relative_path: str
    is_eeg_candidate: bool = True
    provenance: str = "real_bids"


def _record(folder, subject, extension="vhdr"):
    stem = f"sub-{subject:03d}_ses-1_task-meditation"
    return Record(str(folder / f"{stem}_eeg.{extension}"), f"sub-{subject:03d}", "ses-1", stem)


def _write_events(record, rows, columns):
    path = record.path.rsplit("_eeg.", 1)[0] + "_events.tsv"
    lines = ["\t".join(columns)] + ["\t".join(str(row.get(c, "n/a")) for c in columns) for row in rows]
    with open(path, "w", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")


def _prompts(rate, depths):
    """One ``silent_probe`` block with a prompt every 40 s and the given ratings."""
    rows = [{"sample": 10, "trial_type": "silent_probe_begin"}]
    for i, depth in enumerate(depths):
        onset = (20 + 40 * i) * rate
        rows += [{"sample": onset, "trial_type": "prompt_window_begin"},
                 {"sample": onset + 9 * rate, "trial_type": "depth_rating", "depth": depth},
                 {"sample": onset + 19 * rate, "trial_type": "confidence_rating", "confidence": 3}]
    for row in rows:
        row.update(block="silent_probe", onset=row["sample"] / rate, duration=0)
    return rows


COLUMNS = ("onset", "duration", "sample", "trial_type", "block", "depth", "confidence")


def test_ds008836_windows_stop_before_the_prompt_and_drop_middle_ratings(tmp_path):
    record = _record(tmp_path, 1)
    _write_events(record, _prompts(500, [1, 3, 5]), COLUMNS)
    windows, reasons = plan_ds008836(record, 500 * 160, 500.0, **WINDOWS)
    assert windows == [(20 * 500 - 6000, 20 * 500 - 1000, 0), (100 * 500 - 6000, 100 * 500 - 1000, 1)]
    assert reasons == ["middle_rating"]


def test_ds001787_windows_use_aligned_probes_and_avoid_earlier_events(tmp_path):
    from sciencer_d.btc_icft.level_m.ds001787_behavioral import ProbeRating

    record = _record(tmp_path, 1, "bdf")
    onsets = [30.0, 90.0, 150.0, 158.0]
    rows = [{"onset": t, "trial_type": "stimulus"} for t in onsets]
    rows.append({"onset": 33.0, "trial_type": "response"})
    _write_events(record, rows, ("onset", "duration", "trial_type"))
    ratings = [0, 3, 2, 1]
    behavior = {"01": {"1": [ProbeRating(t + 5.0, r, None, None) for t, r in zip(onsets, ratings)]}}
    windows, reasons = plan_ds001787(record, 100 * 200, 100.0, behavior=behavior, **WINDOWS)
    assert windows == [(1800, 2800, 0), (7800, 8800, 1), (13800, 14800, 1)]
    assert reasons == ["probe_or_answer_in_window"]
    assert plan_ds001787(record, 100, 100.0, behavior={}, **WINDOWS) == ([], ["no_behavioral_log"])


def test_samples_at_or_after_the_window_end_never_reach_it():
    from pathlib import Path
    root = Path.cwd()
    records, bindings, rows = _bound_records(root)
    base = np.random.default_rng(0).normal(0, 1e-5, (3, 30000))

    def load(data):
        return load_report_epochs(
            str(root), discover_fn=lambda _: records, bindings=bindings, raw_access_authorized=True, events_fn=lambda _: rows,
            read_fn=lambda path: RecordingRead(path, data.copy(), ["A", "B", "C"], 500.0),
            plan_fn=lambda record, n, sfreq, **kw: plan_ds008836(
                record, n, sfreq, window_seconds=.2, guard_seconds=.02, **kw),
            process_fn=lambda window, sfreq: (window - window.mean(axis=1, keepdims=True), sfreq))

    changed = base.copy()
    changed[:, 20000:] = 1.0
    epochs, reasons = load(base)
    again, _ = load(changed)
    np.testing.assert_array_equal(epochs.X, again.X)
    assert epochs.X.shape == (4, 3, 100) and list(epochs.y) == [0, 1, 0, 1]
    assert reasons == {}


def _bound_records(root):
    rows = _prompts(500, [1, 5])
    for row in rows:
        if row["sample"] >= 30000:
            row["sample"] -= 10000
            row["onset"] = row["sample"] / 500
    records, bindings = [], {}
    for i in (1, 2):
        subject = f"sub-{i:03d}"
        rel = f"{subject}/ses-1/eeg/{subject}_ses-1_task-meditation_eeg.vhdr"
        record = Record(str(root / rel), subject, "ses-1", rel)
        records.append(record)
        bindings[rel] = RecordingBinding("ds008836", "1.0.3", rel, subject, "ses-1",
                                         500.0, 30000, events_sha256(rows))
    return records, bindings, rows


@pytest.mark.parametrize('field,value', [('subject_id', 'sub-999'), ('session_id', 'ses-999')])
def test_declared_identity_mismatch_rejected_before_reader(tmp_path, field, value):
    records, bindings, _ = _bound_records(tmp_path)
    setattr(records[0], field, value)
    def forbidden(*args, **kwargs):
        pytest.fail('identity mismatch must be rejected before reading')
    with pytest.raises(ValueError, match='identity'):
        load_report_epochs(str(tmp_path), bindings=bindings, raw_access_authorized=True,
                           discover_fn=lambda _: records, read_fn=forbidden, events_fn=forbidden,
                           plan_fn=forbidden, process_fn=forbidden)


def test_report_average_reference_uses_shared_montage(tmp_path):
    records, bindings, rows = _bound_records(tmp_path)
    def read(path):
        extra = 'D' if path == records[0].path else 'E'
        values = [1., 2., 3., 8. if extra == 'D' else 20.]
        data = np.repeat(np.array(values)[:, None], 30000, axis=1) * 1e-6
        return RecordingRead(path, data, ['A', 'B', 'C', extra], 500.)
    epochs, _ = load_report_epochs(
        str(tmp_path), bindings=bindings, raw_access_authorized=True, reference='average',
        discover_fn=lambda _: records, read_fn=read, events_fn=lambda _: rows,
        plan_fn=lambda record, n, sfreq, **kw: plan_ds008836(
            record, n, sfreq, window_seconds=.2, guard_seconds=.02, **kw),
        process_fn=lambda x, sfreq: (x, sfreq))
    assert epochs.channel_ids == ('A', 'B', 'C')
    np.testing.assert_allclose(epochs.X[:, :, 0], np.tile([-1., 0., 1.], (len(epochs.y), 1)), atol=1e-12)


def test_scoring_rejects_swapped_recordings_clocks_masks_and_unbound_plans(tmp_path):
    records, bindings, rows = _bound_records(tmp_path)
    data = np.ones((3, 30000))

    def load(reader, **overrides):
        options = dict(bindings=bindings, raw_access_authorized=True, events_fn=lambda _: rows,
                       discover_fn=lambda _: records, read_fn=reader,
                       plan_fn=lambda record, n, sfreq, **kw: plan_ds008836(
                           record, n, sfreq, window_seconds=.2, guard_seconds=.02, **kw),
                       process_fn=lambda x, sfreq: (x, sfreq))
        options.update(overrides)
        return load_report_epochs(str(tmp_path), **options)

    def read(path, x=data, rate=500.0):
        return RecordingRead(path, x, ["A", "B", "C"], rate)

    with pytest.raises(ValueError, match="different recording"):
        load(lambda _: read(records[1].path))  # identical shape, wrong identity
    with pytest.raises(ValueError, match="clock mismatch"):
        load(lambda p: read(p, rate=250.0))
    with pytest.raises(ValueError, match="clock mismatch"):
        load(lambda p: read(p, x=data[:, :-1]))
    with pytest.raises(ValueError, match="masked"):
        load(lambda p: read(p, x=np.ma.array(data, mask=False)))
    with pytest.raises(ValueError, match="bindings required"):
        load(read, bindings=None)
    with pytest.raises(ValueError, match="events digest"):
        load(read, events_fn=lambda _: rows[:-1])
    with pytest.raises(ValueError, match="unbound"):
        load(read, plan_fn=lambda *a, **kw: ([(0, 100, 0)], []))
    with pytest.raises(ValueError, match="window lineage"):
        load(read, plan_fn=lambda record, n, sfreq, **kw: _swap_plan(record, n, sfreq, kw))


def _swap_plan(record, n, sfreq, kw):
    plan = plan_ds008836(record, n, sfreq, window_seconds=.2, guard_seconds=.02, **kw)
    a, b = plan.windows
    return replace(plan, windows=(replace(a, label=b.label, rating=b.rating), b))


def test_external_channels_typed_as_eeg_are_refused(tmp_path):
    records, bindings, rows = _bound_records(tmp_path)
    record = records[0]
    with pytest.raises(ValueError, match="non-scalp"):
        load_report_epochs(
            str(tmp_path), discover_fn=lambda _: [record], bindings=bindings, raw_access_authorized=True, events_fn=lambda _: rows,
            read_fn=lambda path: RecordingRead(path, np.ones((3, 30000)), ["Cz", "Pz", "EXG1"], 500.0),
            plan_fn=None, process_fn=None)


def test_round_trip_on_a_synthetic_ds008836_tree(tmp_path):
    needed = ("mne", "mne_bids", "sklearn", "pyriemann")
    missing = [name for name in needed if importlib.util.find_spec(name) is None]
    if missing:
        if os.environ.get("NTS_STRICT_OPTIONAL_DEPS") == "1":
            pytest.fail(f"backends required: {missing}")
        pytest.skip(f"needs {missing}")

    rng, rate, names = np.random.default_rng(0), 500, ("Fz", "Cz", "Pz", "Oz")
    (tmp_path / "dataset_description.json").write_text(
        json.dumps({"Name": "synthetic", "BIDSVersion": "1.8.0"}), encoding="utf-8")
    bindings = {}
    from tools.neurotech_benchmark.report_epochs import _events
    for subject in range(4):
        folder = tmp_path / f"sub-{subject:03d}" / "ses-1" / "eeg"
        folder.mkdir(parents=True)
        record = _record(folder, subject)
        stem = f"{record.relative_path}_eeg"
        # Minimal BrainVision triplet, multiplexed float32 in microvolts.
        rng.normal(0, 10, (rate * 100, len(names))).astype("<f4").tofile(folder / f"{stem}.eeg")
        channels = "".join(f"Ch{i}={n},,1,µV\n" for i, n in enumerate(names, 1))
        (folder / f"{stem}.vhdr").write_text(
            "Brain Vision Data Exchange Header File Version 1.0\n\n"
            "[Common Infos]\nCodepage=UTF-8\n"
            f"DataFile={stem}.eeg\nMarkerFile={stem}.vmrk\n"
            "DataFormat=BINARY\nDataOrientation=MULTIPLEXED\n"
            f"NumberOfChannels={len(names)}\nSamplingInterval={1e6 / rate}\n\n"
            "[Binary Infos]\nBinaryFormat=IEEE_FLOAT_32\n\n"
            f"[Channel Infos]\n{channels}", encoding="utf-8")
        (folder / f"{stem}.vmrk").write_text(
            "Brain Vision Data Exchange Marker File, Version 1.0\n\n"
            f"[Common Infos]\nCodepage=UTF-8\nDataFile={stem}.eeg\n\n[Marker Infos]\n",
            encoding="utf-8")
        _write_events(record, _prompts(rate, [1, 5]), COLUMNS)
        rel = __import__("pathlib").Path(record.path).relative_to(tmp_path).as_posix()
        bindings[rel] = RecordingBinding("ds008836", "1.0.3", rel, record.subject_id,
                                         record.session_id, float(rate), rate * 100, events_sha256(_events(record.path)))

    report = run(str(tmp_path), "ds008836", n_folds=2, h_freq=40.0, bindings=bindings,
                 raw_access_authorized=True)  # synthetic fixture only
    assert report["skipped"] == [] and report["class_counts"] == [4, 4]
    assert report["n_participants"] == 4 and report["scientific_pass"] is False
    assert len(report["window_lineage"]) == 8
    assert set(report["result"]["mean_accuracy"]) == {"spectral", "pyriemann", "nts_level_t_proxy"}
    assert set(report["pretraining_overlap"].values()) == {"unknown"}


def test_cli_forwards_seed_and_rejects_nonfinite_json(monkeypatch, tmp_path):
    from tools.neurotech_benchmark import report_epochs

    seen = {}

    def fake_run(bids_root, dataset_id, **kwargs):
        seen.update(kwargs)
        return {"n_participants": 4, "class_counts": [2, 2], "skipped": [],
                "result": {"mean_accuracy": {"spectral": 0.5}}}

    monkeypatch.setattr(report_epochs, "run", fake_run)
    out = tmp_path / "epochs.json"
    _, bindings, _ = _bound_records(tmp_path)
    from dataclasses import asdict
    manifest = tmp_path / "lineage.json"
    manifest.write_text(json.dumps([asdict(b) for b in bindings.values()]), encoding="utf-8")
    assert report_epochs.main(["--bids-root", "x", "--dataset", "ds008836",
                               "--lineage-manifest", str(manifest), "--authorize-raw-local", "--seed", "17", "--output", str(out)]) == 0
    assert seen["seed"] == 17
    assert json.loads(out.read_text(encoding="utf-8"))["result"]["mean_accuracy"]["spectral"] == 0.5

    def nan_run(bids_root, dataset_id, **kwargs):
        return {"n_participants": 4, "class_counts": [2, 2], "skipped": [],
                "result": {"mean_accuracy": {"spectral": float("inf")}}}

    monkeypatch.setattr(report_epochs, "run", nan_run)
    with pytest.raises(ValueError):
        report_epochs.main(["--bids-root", "x", "--dataset", "ds008836", "--lineage-manifest", str(manifest), "--authorize-raw-local",
                            "--output", str(tmp_path / "nan.json")])


def test_run_requires_requested_dataset_bindings_before_io():
    with pytest.raises(ValueError, match="bindings"):
        run("missing", "ds008836", raw_access_authorized=True)
    with pytest.raises(PermissionError, match="authorization"):
        run("missing", "ds008836")


def test_raw_access_requires_explicit_authorization_before_discovery():
    def forbidden(_):
        pytest.fail("discovery must not run without authorization")
    with pytest.raises(PermissionError, match="authorization"):
        load_report_epochs("missing", plan_fn=None, read_fn=None,
                           discover_fn=forbidden, process_fn=None)



def test_ds001787_scoring_is_blocked_before_any_discovery_or_read(tmp_path, monkeypatch):
    from tools.neurotech_benchmark import report_epochs

    records, bindings, _ = _bound_records(tmp_path)
    original = next(iter(bindings.values()))
    binding = replace(original, dataset_id="ds001787", dataset_version="1.0.0", behavior_sha256="a" * 64)
    def forbidden(*args, **kwargs):
        pytest.fail("no discovery, behavioral or raw reads permitted")
    monkeypatch.setattr(report_epochs, "read_bids_eeg", forbidden)
    monkeypatch.setattr(report_epochs, "_events", forbidden)
    with pytest.raises(ValueError, match="behavioral window lineage"):
        run(str(tmp_path), "ds001787", bindings={binding.relative_path: binding}, raw_access_authorized=True)
    with pytest.raises(ValueError, match="behavioral window lineage"):
        load_report_epochs(str(tmp_path), bindings={binding.relative_path: binding},
                           raw_access_authorized=True, discover_fn=forbidden, read_fn=forbidden,
                           events_fn=forbidden, plan_fn=forbidden, process_fn=forbidden)
    with pytest.raises(SystemExit):
        report_epochs.main(["--bids-root", str(tmp_path), "--dataset", "ds001787",
                            "--lineage-manifest", str(tmp_path / "missing.json"), "--authorize-raw-local"])


def test_bound_event_clock_and_binding_keys_are_checked(tmp_path):
    records, bindings, rows = _bound_records(tmp_path)
    bad_rows = [dict(row) for row in rows]
    bad_rows[1]["onset"] += 0.001  # half a native sample is ambiguous
    bad_bindings = {k: replace(b, events_sha256=events_sha256(bad_rows)) for k, b in bindings.items()}
    def forbidden(*args, **kwargs):
        pytest.fail("invalid binding must fail before discovery")
    with pytest.raises(ValueError, match="path key"):
        load_report_epochs(str(tmp_path), bindings={"wrong": next(iter(bindings.values()))},
                           raw_access_authorized=True, discover_fn=forbidden, read_fn=forbidden,
                           plan_fn=forbidden, process_fn=forbidden)
    with pytest.raises(ValueError, match="onset|clock"):
        load_report_epochs(
            str(tmp_path), bindings=bad_bindings, raw_access_authorized=True,
            discover_fn=lambda _: records, read_fn=lambda path: RecordingRead(
                path, np.ones((3, 30000)), ["A", "B", "C"], 500.0),
            events_fn=lambda _: bad_rows,
            plan_fn=lambda record, n, sfreq, **kw: plan_ds008836(
                record, n, sfreq, window_seconds=.2, guard_seconds=.02, **kw),
            process_fn=lambda x, sfreq: (x, sfreq))


def test_bound_scoring_rejects_events_omitting_onset_column(tmp_path):
    records, bindings, rows = _bound_records(tmp_path)
    no_onset_rows = [{k: v for k, v in row.items() if k != "onset"} for row in rows]
    no_onset_bindings = {k: replace(b, events_sha256=events_sha256(no_onset_rows))
                         for k, b in bindings.items()}
    # Unbound inspection remains available for legacy callers without onset.
    windows, _ = plan_ds008836(records[0], 30000, 500.0, window_seconds=.2, guard_seconds=.02,
                               events=no_onset_rows)
    assert len(windows) == 2
    # Bound planning and validation must still require finite onset clocks.
    with pytest.raises(ValueError, match="onset"):
        plan_ds008836(records[0], 30000, 500.0, window_seconds=.2, guard_seconds=.02,
                      binding=no_onset_bindings[records[0].relative_path], events=no_onset_rows)
    with pytest.raises(ValueError, match="onset"):
        load_report_epochs(
            str(tmp_path), bindings=no_onset_bindings, raw_access_authorized=True,
            discover_fn=lambda _: records, read_fn=lambda path: RecordingRead(
                path, np.ones((3, 30000)), ["A", "B", "C"], 500.0),
            events_fn=lambda _: no_onset_rows,
            plan_fn=lambda record, n, sfreq, **kw: plan_ds008836(
                record, n, sfreq, window_seconds=.2, guard_seconds=.02, **kw),
            process_fn=lambda x, sfreq: (x, sfreq))


def test_noncausal_processing_receives_only_pre_prompt_window(tmp_path):
    records, bindings, rows = _bound_records(tmp_path)
    base = np.random.default_rng(42).normal(size=(3, 30000))
    # Two prompts at 10000 and 20000; 10-sample guard, 100-sample window.
    bounds = [(9890, 9990), (19890, 19990)] * len(records)
    changed = base.copy()
    changed[:, 9990] += 100.0  # first excluded sample, before the prompt
    changed[:, 10000:] += 50.0  # prompt and later samples
    kernel = np.ones(5) / 5

    def noncausal(x):
        return np.stack([np.convolve(channel, kernel, mode="same") for channel in x])

    # Positive control: filtering the full recording would leak across the stop.
    assert not np.allclose(noncausal(base)[:, 9890:9990],
                           noncausal(changed)[:, 9890:9990])

    def load(data):
        seen = []

        def process(window, sfreq):
            start, stop = bounds[len(seen)]
            np.testing.assert_array_equal(window, data[:, start:stop])
            seen.append((start, stop))
            return noncausal(window), sfreq

        epochs, _ = load_report_epochs(
            str(tmp_path), bindings=bindings, raw_access_authorized=True,
            discover_fn=lambda _: records, events_fn=lambda _: rows,
            read_fn=lambda path: RecordingRead(path, data.copy(), ["A", "B", "C"], 500.0),
            plan_fn=lambda record, n, sfreq, **kw: plan_ds008836(
                record, n, sfreq, window_seconds=.2, guard_seconds=.02, **kw),
            process_fn=process)
        assert seen == bounds
        return epochs

    original, perturbed = load(base), load(changed)
    np.testing.assert_array_equal(original.X[0], perturbed.X[0])


def test_ds001787_rejected_before_filesystem_or_reader_io(tmp_path, monkeypatch):
    import builtins
    import os
    from pathlib import Path
    from tools.neurotech_benchmark import report_epochs

    _, bindings, _ = _bound_records(tmp_path)
    original = next(iter(bindings.values()))
    blocked = replace(original, dataset_id="ds001787", dataset_version="1.0.0",
                      behavior_sha256="a" * 64)

    def forbidden(*args, **kwargs):
        pytest.fail("ds001787 must be rejected before any I/O")

    with monkeypatch.context() as m:
        m.setattr(builtins, "open", forbidden)
        m.setattr(Path, "open", forbidden)
        m.setattr(Path, "resolve", forbidden)
        m.setattr(os, "scandir", forbidden)
        m.setattr(report_epochs, "read_bids_eeg", forbidden)
        m.setattr(report_epochs, "_events", forbidden)
        for authorized in (False, True):
            with pytest.raises(ValueError, match="behavioral window lineage"):
                run("unused", "ds001787", bindings={blocked.relative_path: blocked},
                    raw_access_authorized=authorized)
        with pytest.raises(ValueError, match="behavioral window lineage"):
            load_report_epochs(
                "unused", bindings={**bindings, blocked.relative_path: blocked},
                raw_access_authorized=True, discover_fn=forbidden, read_fn=forbidden,
                events_fn=forbidden, plan_fn=forbidden, process_fn=forbidden)
        with pytest.raises(SystemExit):
            report_epochs.main(["--bids-root", "unused", "--dataset", "ds001787",
                                "--lineage-manifest", "unused.json", "--authorize-raw-local"])


def test_run_checks_guarded_windows_after_skipping_synthetic_epoch(tmp_path, monkeypatch):
    from data import bids_ingest
    from tools.neurotech_benchmark import guarded_matched, report_epochs
    from tools.neurotech_benchmark.matched import MatchedResult

    records, bindings, rows = _bound_records(tmp_path)
    data = np.random.default_rng(1).normal(size=(3, 30000))
    original_load = report_epochs.load_report_epochs
    calls = []
    processed = 0

    def load(*args, **kwargs):
        return original_load(*args, events_fn=lambda _: rows, **kwargs)

    def process(window, sfreq, **kwargs):
        nonlocal processed
        processed += 1
        return (np.zeros_like(window) if processed == 1 else window), sfreq

    def score(X, y, people, **kwargs):
        calls.append((X, y, people, kwargs))
        return MatchedResult("m", "d", {}, {"spectral": .5}, {}, {})

    seen_metadata = []
    def rivals(meta):
        from tools.neurotech_benchmark.bids_matched import RivalMetadata
        assert isinstance(meta, RivalMetadata)
        assert not any(hasattr(meta, name) for name in ('X', 'y', 'participant_ids', 'sources'))
        seen_metadata.append(meta)
        return {}

    monkeypatch.setattr(bids_ingest, "discover_bids_eeg", lambda _: records)
    monkeypatch.setattr(report_epochs, "load_report_epochs", load)
    def read(path, **kw):
        assert kw['reference'] == 'as_recorded'
        return data.copy(), ["A", "B", "C"], 500.0
    monkeypatch.setattr(report_epochs, "read_bids_eeg", read)
    monkeypatch.setattr(report_epochs, "process_window", process)
    monkeypatch.setattr(guarded_matched, "compare_participant_folds", score)
    report = report_epochs.run(str(tmp_path), "ds008836", bindings=bindings,
                               raw_access_authorized=True, n_folds=2, seed=7,
                               window_seconds=.2, guard_seconds=.02, evaluation_guard_seconds=.75, rivals=rivals)
    assert len(seen_metadata) == 1
    assert seen_metadata[0].channel_ids == ('A', 'B', 'C')
    assert seen_metadata[0].reference == 'average' and seen_metadata[0].dataset_id == 'ds008836'
    assert len(calls) == 1
    X, y, people, kwargs = calls[0]
    assert len(X) == len(y) == len(people) == len(report["window_lineage"]) == 3
    assert list(y) == [1, 0, 1] and people == ("sub-001", "sub-002", "sub-002")
    assert kwargs["held_out"] == {k: tuple(v) for k, v in
                                  report_epochs.participant_folds(people, 2, 7).items()}
    receipt = report["guarded_evaluation"]
    assert receipt["status"] == "DECLARED_SPLITS_CHECKED"
    assert all(check["guard_s"] == .75 for check in receipt["fold_checks"])
    assert receipt["scientific_pass"] is False
    for window, entry in zip(receipt["windows"], report["window_lineage"]):
        native, binding = entry["window"], entry["binding"]
        assert window["participant"] == binding["participant"]
        assert window["recording"] == f'ds008836@1.0.3/{binding["relative_path"]}'
        assert window["start_s"] == native["start"] / binding["sfreq"]
        assert window["end_s"] == native["stop"] / binding["sfreq"]
    assert receipt["window_ids"] == [w["window_id"] for w in receipt["windows"]]
    assert report["left_out"]["empty_or_nonfinite_window"] == 1


@pytest.mark.parametrize("damage", ["length", "participant", "label", "path", "interval"])
def test_run_rejects_misaligned_lineage_before_scoring(tmp_path, monkeypatch, damage):
    from tools.neurotech_benchmark import report_epochs

    records, bindings, _ = _bound_records(tmp_path)
    lineage = []
    def fake_load(root, **kwargs):
        from tools.neurotech_benchmark.bids_matched import EpochSet
        from dataclasses import asdict
        binding = bindings[records[0].relative_path]
        lineage.extend([{"binding": asdict(binding), "window_samples": 100, "guard_samples": 10,
                         "window": {"start": 9890, "stop": 9990, "label": 0,
                                    "anchor_sample": 10000, "rating": 1, "depth_sample": 14500}}])
        if damage == "length":
            lineage.clear()
        elif damage == "participant":
            lineage[0]["binding"]["participant"] = "sub-999"
        elif damage == "label":
            lineage[0]["window"]["label"] = 1
        elif damage == "path":
            lineage[0]["binding"]["relative_path"] = "missing.vhdr"
        else:
            lineage[0]["window"]["stop"] += 1
        kwargs["lineage_out"].extend(lineage)
        return EpochSet(np.ones((1, 3, 100)), np.array([0]), ("sub-001",),
                        ("A", "B", "C"), 500., ("low_depth", "high_depth"),
                        (binding.relative_path,), ()), {}

    monkeypatch.setattr(report_epochs, "load_report_epochs", fake_load)
    monkeypatch.setattr(report_epochs, "compare_guarded",
                        lambda *a, **kw: pytest.fail("must reject before scoring"))
    with pytest.raises(ValueError, match="lineage|binding|interval"):
        report_epochs.run(str(tmp_path), "ds008836", bindings=bindings, raw_access_authorized=True)
