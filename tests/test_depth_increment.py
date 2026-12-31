"""Made-up data only. Nothing here reads ds008836."""
import hashlib
import io
import json

import numpy as np
import pytest

from tools.neurotech_benchmark import depth_increment as di
from tools.neurotech_benchmark.ds008836_manifest import SFREQ

EEG = ["Fp1", "Fp2", "T7", "T8", "C3", "C4"]
NAMES = EEG + ["EMG1", "EMG2", "EMG3", "EMG4", "ECG", "RESP", "GSR", "PPG"]
CHANNELS = [{"name": n, "type": "EEG" if n in EEG else n.rstrip("1234"),
             "status": "bad" if n == "PPG" else "good"} for n in NAMES]
SAMPLES = 200_000


def event(sample, kind, block="silent_probe", **fields):
    # BIDS onset (seconds) must agree with the native sample clock; the manifest checks it.
    return dict(sample=str(sample), onset=f"{sample / SFREQ:.3f}", trial_type=kind,
                block=block, **fields)


def report(sample, depth, block="silent_probe"):
    return [event(sample, "prompt_window_begin", block),
            event(sample + 4500, "depth_rating", block, depth=depth),
            event(sample + 9500, "confidence_rating", block, confidence="4")]


def recording(seed=0):
    data = np.random.default_rng(seed).normal(size=(len(NAMES), SAMPLES)).astype("<f4")
    return data.T.tobytes(), data


def fetcher(blob, log=None):
    def fetch(offset, length):
        if log is not None:
            log.append((offset, length))
        return blob[offset:offset + length]
    return fetch


def plain_process(window, names, sfreq, reference):
    return window, sfreq


def build(events, blob, **changes):
    options = dict(participant="sub-001", session="ses-1", fdt_size=len(blob), eeg_names=EEG,
                   process_fn=plain_process, topology_fn=lambda x: np.ones((len(x), 6)),
                   rate_fn=lambda kind, x, sfreq: 60.0 if kind == "heart" else 12.0)
    options.update(changes)
    return di.build_recording(fetcher(blob), CHANNELS, events, **options)["average"]


def test_file_size_must_hold_whole_samples():
    assert di.sample_count(72, 917_012_736) == 3_184_072
    with pytest.raises(ValueError):
        di.sample_count(72, 917_012_737)


def test_shared_channels_drop_any_bad_one():
    other = [dict(row) for row in CHANNELS]
    other[2]["status"] = "bad"
    assert di.shared_eeg_channels([CHANNELS, other]) == ["Fp1", "Fp2", "T8", "C3", "C4"]


def test_pieces_end_before_the_report_and_drop_middle_short_and_gapped():
    events = (report(20_000, "2") + report(50_000, "4") + report(80_000, "3")
              + report(110_000, "5", "sapo_probe") + [event(100_000, "boundary")]
              + report(150_000, "1"))
    pieces, reasons = di.plan_pieces(events, participant="sub-001", session="ses-1",
                                     n_samples=SAMPLES)
    # 20 000 is only 40 s in; the piece before 110 000 has a gap in its 60 s history.
    assert [(p.label, p.stop, p.previous_rating) for p in pieces] == [(1, 49_000, 2), (0, 149_000, 5)]
    assert all(p.stop - p.start == 5_000 and p.stop - p.body_start == 30_000 for p in pieces)
    assert reasons["short_body_history"] == 1 and reasons["middle_rating"] == 1
    assert reasons["gap_in_body_history"] == 1


def test_only_the_planned_bytes_are_read_and_they_are_the_right_ones():
    blob, data = recording()
    log = []
    got = di.read_samples(fetcher(blob, log), 100, 130, len(NAMES))
    np.testing.assert_array_equal(got, data[:, 100:130].astype(np.float64))
    assert log == [(100 * len(NAMES) * 4, 30 * len(NAMES) * 4)]


def test_one_recording_gives_labelled_rows_and_no_raw_samples():
    blob, _ = recording()
    arrays, summary = build(report(50_000, "4") + report(90_000, "1", "sapo_probe"), blob)
    assert arrays["labels"].tolist() == [1, 0] and summary["pieces"] == 2
    assert arrays["body"].shape == (2, 8 + 5)
    assert arrays["body"][:, :2].tolist() == [[60.0, 12.0], [60.0, 12.0]]
    # sapo, prompted, previous rating and "no previous rating"
    assert arrays["body"][:, [8, 9, 11, 12]].tolist() == [[0, 1, 0, 1], [1, 1, 4, 0]]
    assert arrays["topology"].shape == (2, 6) and np.isfinite(arrays["ordinary"]).all()
    assert set(arrays) == {"ordinary", "body", "topology", "labels", "participants", "window_ids"}


def test_a_missing_body_signal_drops_the_piece_and_says_why():
    blob, data = recording()
    data = data.copy()
    data[NAMES.index("ECG")] = np.nan
    arrays, summary = build(report(50_000, "4"), data.T.tobytes())
    assert not len(arrays["labels"]) and summary["left_out"] == {"body signal empty or flat": 1}
    with pytest.raises(ValueError, match="lacks channels"):
        build(report(50_000, "4"), blob, eeg_names=EEG + ["Oz"])


def write_lock(folder, **changes):
    (folder / "protocol.md").write_text("signed", encoding="utf-8")
    lock = {"locked": True, "dataset_id": "ds008836", "dataset_version": "1.0.3",
            "protocol": "protocol.md", "protocol_sha256": hashlib.sha256(b"signed").hexdigest(),
            "recordings": [{"participant": "sub-001", "session": "ses-1"}], "eeg_channels": EEG}
    lock.update(changes)
    path = folder / "lock.json"
    path.write_text(json.dumps(lock), encoding="utf-8")
    return path


class Untouchable:
    def read_range(self, **kwargs):
        pytest.fail("data was requested without a lock")


@pytest.mark.parametrize("changes", [
    {"locked": False}, {"locked": "true"}, {"dataset_version": "1.0.2"},
    {"protocol_sha256": "0" * 64}, {"recordings": []},
])
def test_nothing_is_fetched_without_a_valid_lock(tmp_path, changes):
    with pytest.raises(PermissionError):
        di.build(write_lock(tmp_path, **changes), tmp_path / "out", reader=Untouchable(),
                 fetch_small=lambda url: pytest.fail("data was requested without a lock"))


def as_tsv(rows, columns):
    lines = ["\t".join(columns)] + ["\t".join(row.get(c, "n/a") for c in columns) for row in rows]
    return "\n".join(lines).encode()


class MemoryReader:
    def __init__(self, blob):
        self.blob, self.calls = blob, []

    def read_range(self, *, key, expected_size, start_byte, end_byte, chunk_index):
        assert key.endswith("_eeg.fdt") and expected_size == len(self.blob)
        self.calls.append((start_byte, end_byte))
        return self.blob[start_byte:end_byte + 1]


def locked_study(folder):
    blob, _ = recording()
    tables = {"_channels.tsv": as_tsv(CHANNELS, ["name", "type", "status"]),
              "_events.tsv": as_tsv(report(50_000, "4") + report(90_000, "1"),
                                    ["sample", "onset", "trial_type", "block", "depth", "confidence"])}
    entry = {"participant": "sub-001", "session": "ses-1", "fdt_size": len(blob),
             **{f"{name[1:-4]}_sha256": hashlib.sha256(data).hexdigest() for name, data in tables.items()}}
    lock = write_lock(folder, recordings=[entry])
    fetch_small = lambda url: tables["_" + url.rsplit("_", 1)[-1]]
    return lock, MemoryReader(blob), fetch_small, tables


def test_a_locked_run_reads_each_piece_once_and_never_redoes_a_recording(tmp_path):
    lock, reader, fetch_small, _ = locked_study(tmp_path)
    fakes = dict(process_fn=plain_process, topology_fn=lambda x: np.ones((len(x), 6)),
                 rate_fn=lambda kind, x, sfreq: 60.0)
    first = di.build(lock, tmp_path / "out", reader=reader, fetch_small=fetch_small, **fakes)
    assert first["recordings_built"] == 1
    frame = len(NAMES) * 4
    assert reader.calls == [(19_000 * frame, 49_000 * frame - 1), (59_000 * frame, 89_000 * frame - 1)]
    for reference in ("average", "laplacian"):
        data = di.load_features(tmp_path / "out" / reference)
        assert data["labels"].tolist() == [1, 0] and data["participants"].tolist() == ["sub-001"] * 2
    again = di.build(lock, tmp_path / "out", reader=reader, fetch_small=fetch_small, **fakes)
    assert again["recordings_built"] == 0 and len(reader.calls) == 2


def test_a_changed_label_file_stops_the_run(tmp_path):
    lock, reader, fetch_small, tables = locked_study(tmp_path)
    tables["_events.tsv"] += b"\n1\tboundary\tn/a"
    with pytest.raises(ValueError, match="changed since the lock"):
        di.build(lock, tmp_path / "out", reader=reader, fetch_small=fetch_small)
    assert not reader.calls


def test_the_approved_reader_asks_for_the_range_and_deletes_it(tmp_path):
    pytest.importorskip("scipy")
    from pipelines.openneuro_chunked import ApprovedChunkReader
    from tools.data_access.approved_adapter import ApprovedAcquisitionAdapter
    from tools.data_access.chunk_cache import MockTransferAdapter

    mock = MockTransferAdapter()
    mock.register_remote_object(f"{di.BUCKET_URL}/ds008836/sub-001/ses-1/eeg/sub-001_ses-1_task-meditation_eeg.fdt", bytes(range(200)) * 5)
    adapter = ApprovedAcquisitionAdapter(tmp_path, transfer_adapter=mock)
    reader = ApprovedChunkReader(adapter, dataset_id="ds008836", base_url=di.BUCKET_URL,
                                 allow_network=True, license_state="open_cc0")
    data = reader.read_range(key="sub-001/ses-1/eeg/sub-001_ses-1_task-meditation_eeg.fdt", expected_size=1000,
                             start_byte=8, end_byte=87, chunk_index=0)
    assert data == bytes(range(8, 88)) and reader.records[0].evicted


def test_auc_and_its_range():
    labels = np.array([0, 0, 1, 1] * 3)
    people = np.repeat(["a", "b", "c"], 4)
    good, chance = labels.astype(float), np.zeros(12)
    assert di.auc(labels, good) == 1.0 and di.auc(labels, chance) == 0.5
    gain = di.auc_gain(chance, good, labels, people)
    assert gain == {"mean": 0.5, "low": 0.5, "high": 0.5, "people": 3}


@pytest.mark.parametrize("informative, verdict, passes", [
    (True, di.ADDS, True), (False, di.ADDS, False), (True, "NO_INCREMENTAL_GAIN", False),
])
def test_passing_needs_both_the_error_drop_and_the_ranking_gain(informative, verdict, passes):
    labels = np.array([0, 0, 1, 1] * 3)
    data = {"ordinary": np.zeros((12, 1)), "body": np.zeros((12, 1)),
            "topology": labels[:, None].astype(float), "labels": labels,
            "participants": np.repeat(["a", "b", "c"], 4)}

    data["window_ids"] = np.asarray([hashlib.sha256(str(i).encode()).hexdigest() for i in range(len(labels))])

    def probability(features, y, people):
        return features[:, -1] if informative else np.zeros(len(y))

    result = di.score(data, evaluate_fn=lambda *a: {
        "verdict": "ABSTAIN" if verdict == di.ADDS else verdict,
        "evidence_class": "DIAGNOSTIC_FLOAT_ONLY",
        "gain": 0.1, "shuffled_topology_gain": 0.0,
    }, probability_fn=probability)
    assert result["diagnostic_marks_met"] is passes and result["scientific_pass"] is False
    assert result["passes"] is False
    assert di.pass_mark(result, result)["diagnostic_marks_met"] is passes
    assert di.pass_mark(result, result)["topology_adds_value"] is False
    assert di.pass_mark(result, {**result, "diagnostic_marks_met": False})["diagnostic_marks_met"] is False


def test_the_whole_scoring_finds_a_planted_signal_with_the_real_libraries():
    pytest.importorskip("sklearn")
    rng = np.random.default_rng(0)
    people = np.repeat([f"p{i:02d}" for i in range(12)], 20)
    labels = np.tile([0, 1], 120)
    data = {"ordinary": rng.normal(size=(240, 5)), "body": rng.normal(size=(240, 2)),
            "topology": labels[:, None] + rng.normal(0, 0.5, (240, 1)), "labels": labels,
            "participants": people}
    data["window_ids"] = np.asarray([hashlib.sha256(str(i).encode()).hexdigest() for i in range(len(labels))])
    assert di.score(data)["diagnostic_marks_met"]
    data["topology"] = rng.normal(size=(240, 1))
    assert not di.score(data)["diagnostic_marks_met"]


def test_processing_and_second_reference_with_mne():
    pytest.importorskip("mne")
    window = np.random.default_rng(0).normal(size=(len(EEG), 5000)) * 10
    for reference in ("average", "laplacian"):
        clean, rate = di.process_eeg(window, EEG, 500.0, reference)
        assert rate == 256.0 and clean.shape == (len(EEG), 2560) and np.isfinite(clean).all()


def test_heart_and_breathing_rates_with_neurokit():
    nk = pytest.importorskip("neurokit2")
    ecg = nk.ecg_simulate(duration=60, sampling_rate=500, heart_rate=66, random_state=1)
    breath = nk.rsp_simulate(duration=60, sampling_rate=500, respiratory_rate=12, random_state=1)
    assert di.neurokit_rate("heart", ecg, 500.0) == pytest.approx(66, abs=4)
    assert di.neurokit_rate("breath", breath, 500.0) == pytest.approx(12, abs=2)


@pytest.mark.parametrize("approval", [{}, {"allow_network": "yes"}])
def test_a_locked_run_needs_explicit_network_approval(tmp_path, approval):
    with pytest.raises(PermissionError):
        di.build(write_lock(tmp_path), tmp_path / "out", **approval)
    assert not (tmp_path / "out").exists()


# Positive and negative control: the planned pass marks must be reachable.
# 32 made-up sensors with 32 equally strong linked pairs in both states, four
# rings of eight against eight rings of four, so only the loops differ. Each
# person has their own sensor order. Average reference; mark 4 needs MNE.
LOOP_FS, LOOP_CHANNELS, LOOP_SHARE = 128.0, 32, 0.35
LOOP_NAMES = ["Fp1", "Fp2", "T7", "T8"] + [f"S{i}" for i in range(4, LOOP_CHANNELS)]


def _rings(noise, size):
    following = np.concatenate([np.roll(np.arange(start, start + size), -1)
                                for start in range(0, LOOP_CHANNELS, size)])
    return (noise + noise[following]) / np.sqrt(2)


def _loop_data(loops_differ, seed=0, participants=12, epochs=20):
    # Skip only these two tests, not a whole file they are pasted into.
    pytest.importorskip("sklearn")
    pytest.importorskip("ripser")
    rng = np.random.default_rng(seed)
    samples = int(LOOP_FS * 8)
    x, labels, people = [], [], []
    for person in range(participants):
        order = rng.permutation(LOOP_CHANNELS)
        for label in rng.permutation(np.arange(epochs) % 2):
            size = 4 if (label and loops_differ) else 8
            ring = _rings(rng.normal(size=(LOOP_CHANNELS, samples)), size)[order]
            own = rng.normal(size=(LOOP_CHANNELS, samples))
            x.append(np.sqrt(LOOP_SHARE) * ring + np.sqrt(1 - LOOP_SHARE) * own)
            labels.append(int(label))
            people.append(f"p{person:02d}")
    x = np.asarray(x)
    x = x - x.mean(axis=1, keepdims=True)
    ordinary = np.column_stack([di.ordinary_features(x, LOOP_FS),
                                [di.extra_eeg_features(e, LOOP_NAMES, LOOP_FS) for e in x]])
    return {"ordinary": ordinary, "body": rng.normal(size=(len(labels), 2)),
            "topology": di.topology_features(x),
            "labels": np.asarray(labels), "participants": np.asarray(people),
            "window_ids": np.asarray([hashlib.sha256(str(i).encode()).hexdigest() for i in range(len(labels))])}


def test_planned_pass_marks_can_be_met_when_only_loops_differ():
    assert di.score(_loop_data(True))["diagnostic_marks_met"]


def test_planned_pass_marks_are_not_met_when_loops_match():
    assert not di.score(_loop_data(False))["diagnostic_marks_met"]

def test_reference_roster_requires_same_windows_labels_and_people():
    labels = np.array([0, 1, 0, 1])
    data = {"ordinary": np.zeros((4, 1)), "body": np.zeros((4, 1)),
            "topology": np.zeros((4, 1)), "labels": labels,
            "participants": np.array(["a", "a", "b", "b"]),
            "window_ids": np.asarray([hashlib.sha256(str(i).encode()).hexdigest() for i in range(4)])}
    order = np.array([2, 0, 3, 1])
    shuffled = {k: v[order] for k, v in data.items()}
    assert di._roster(data) == di._roster(shuffled)
    for key in ("window_ids", "labels", "participants"):
        changed = {k: v.copy() for k, v in data.items()}
        if key == "window_ids":
            changed[key][0] = "f" * 64
        elif key == "labels":
            changed[key][0] = 1
        else:
            changed[key][0] = "b"
        assert di._roster(data) != di._roster(changed)
    with pytest.raises(ValueError, match="missing"):
        di._roster({k: v for k, v in data.items() if k != "window_ids"})
    with pytest.raises(ValueError, match="duplicate"):
        di._roster({**data, "window_ids": np.repeat(data["window_ids"][0], 4)})
    with pytest.raises(ValueError, match="rosters"):
        di.pass_mark({"passes": True, "window_roster_sha256": di._roster(data)},
                     {"passes": True, "window_roster_sha256": "f" * 64})
    with pytest.raises(ValueError, match="rosters"):
        di.pass_mark({"passes": True}, {"passes": True})


def test_window_ids_bind_recording_and_event_not_only_label():
    events = report(50_000, "4") + report(90_000, "4")
    one, _ = di.plan_pieces(events, participant="sub-001", session="ses-1", n_samples=SAMPLES)
    two, _ = di.plan_pieces(events, participant="sub-001", session="ses-2", n_samples=SAMPLES)
    assert len(one) == len(two) == 2
    assert one[0].window_id != one[1].window_id
    assert one[0].window_id != two[0].window_id

def test_feature_validity_and_body_pairing_are_order_independent():
    data = {"ordinary": np.zeros((4, 1)), "body": np.arange(8.).reshape(4, 2),
            "topology": np.zeros((4, 1)), "labels": np.array([0, 1, 0, 1]),
            "participants": np.array(["a", "a", "b", "b"]),
            "window_ids": np.asarray([hashlib.sha256(str(i).encode()).hexdigest() for i in range(4)])}
    order = [3, 0, 2, 1]
    assert di._body_digest(data) == di._body_digest({k: v[order] for k, v in data.items()})
    changed = {**data, "body": data["body"].copy()}
    changed["body"][0, 0] += 1
    assert di._body_digest(data) != di._body_digest(changed)
    base = {"passes": True, "window_roster_sha256": di._roster(data),
            "body_roster_sha256": di._body_digest(data)}
    with pytest.raises(ValueError, match="body"):
        di.pass_mark(base, {**base, "body_roster_sha256": di._body_digest(changed)})
    for key in ("ordinary", "body", "topology"):
        with pytest.raises(ValueError, match="masked"):
            di._roster({**data, key: np.ma.array(data[key], mask=False)})
        bad = data[key].copy()
        bad[0, 0] = np.nan
        with pytest.raises(ValueError, match="nonfinite"):
            di._roster({**data, key: bad})


def test_inventory_rejects_missing_extra_mixed_and_modified_files(tmp_path):
    lock, reader, fetch_small, _ = locked_study(tmp_path)
    out = tmp_path / "out"
    di.build(lock, out, reader=reader, fetch_small=fetch_small, process_fn=plain_process,
             topology_fn=lambda x: np.ones((len(x), 6)), rate_fn=lambda kind, x, sfreq: 60.0)
    folder = out / "average"
    path = next(folder.glob("*.npz"))
    original = path.read_bytes()
    assert len(di.load_features(folder)["labels"]) == 2
    path.write_bytes(original + b"changed")
    with pytest.raises(ValueError, match="digest"):
        di.load_features(folder)
    path.write_bytes(original)
    extra = folder / "extra.npz"
    extra.write_bytes(original)
    with pytest.raises(ValueError, match="extra"):
        di.load_features(folder)
    extra.unlink()
    path.unlink()
    with pytest.raises(ValueError, match="missing"):
        di.load_features(folder)
    with pytest.raises(ValueError, match="matching reference"):
        di.load_features(out / "laplacian", reference="average")

"""Synthetic regression using the real topology evaluator."""
import hashlib

import numpy as np
import pytest

from tools.neurotech_benchmark import depth_increment as depth


def synthetic():
    rng = np.random.default_rng(17)
    people = np.repeat([f"p{i:02d}" for i in range(12)], 40)
    labels = np.tile([0, 1], len(people) // 2)
    return {
        "ordinary": rng.normal(size=(len(labels), 3)),
        "body": rng.normal(size=(len(labels), 2)),
        "topology": (2 * labels - 1)[:, None] + rng.normal(0, .15, (len(labels), 1)),
        "labels": labels, "participants": people,
        "window_ids": np.array([hashlib.sha256(str(i).encode()).hexdigest() for i in range(len(labels))]),
    }


def test_real_evaluator_keeps_abstention_and_exposes_diagnostic_marks():
    data = synthetic()
    result = depth.score(data)
    assert result["verdict"] == "ABSTAIN"
    assert result["evidence_class"] == "DIAGNOSTIC_FLOAT_ONLY"
    assert result["scientific_pass"] is False
    assert result["passes"] is False
    assert result["diagnostic_marks_met"] is True
    combined = depth.pass_mark(result, result)
    assert combined["diagnostic_marks_met"] is True
    assert combined["topology_adds_value"] is False
    assert combined["verdict"] == "ABSTAIN"
    assert combined["scientific_pass"] is False


def test_uninformative_topology_does_not_meet_diagnostic_marks():
    data = synthetic()
    data["topology"] = np.zeros_like(data["topology"])
    assert depth.score(data)["diagnostic_marks_met"] is False


def test_mismatched_reference_still_rejected():
    result = depth.score(synthetic())
    with pytest.raises(ValueError, match="window rosters"):
        depth.pass_mark(result, {**result, "window_roster_sha256": "different"})
