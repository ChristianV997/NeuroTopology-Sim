"""All three released encoders together through ``encoders run``, on made-up recordings.

Runs only where the pinned weights are on disk and their terms were accepted:
set ``NTS_ENCODER_WEIGHTS`` to the fetched directory and ``NTS_ENCODER_ACCEPT_TERMS=1``.
The recordings are noise with a planted 10 Hz rhythm in one state, so a score says
whether the pipeline carries signal to each model, never how accurate a model is.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from tools.neurotech_benchmark import encoders

WEIGHTS = os.environ.get("NTS_ENCODER_WEIGHTS")
pytestmark = pytest.mark.skipif(
    not WEIGHTS or os.environ.get("NTS_ENCODER_ACCEPT_TERMS") != "1",
    reason="needs fetched weights and NTS_ENCODER_ACCEPT_TERMS=1")

NAMES = encoders.CHECK_CHANNELS
BASELINES = {"spectral", "pyriemann", "nts_level_t_proxy"}
PEOPLE = 4
TASK_RATE, REPORT_RATE = 256, 500  # the ds008836 loader requires its native clock


def _describe(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "dataset_description.json").write_text(
        json.dumps({"Name": "made-up", "BIDSVersion": "1.8.0"}), encoding="utf-8")


def _write_recording(folder, stem, microvolts, rate):
    """Minimal BrainVision triplet, multiplexed float32, ``(samples, channels)``."""
    folder.mkdir(parents=True, exist_ok=True)
    microvolts.astype("<f4").tofile(folder / f"{stem}.eeg")
    channels = "".join(f"Ch{i}={name},,1,µV\n" for i, name in enumerate(NAMES, 1))
    (folder / f"{stem}.vhdr").write_text(
        "Brain Vision Data Exchange Header File Version 1.0\n\n"
        "[Common Infos]\nCodepage=UTF-8\n"
        f"DataFile={stem}.eeg\nMarkerFile={stem}.vmrk\n"
        "DataFormat=BINARY\nDataOrientation=MULTIPLEXED\n"
        f"NumberOfChannels={len(NAMES)}\nSamplingInterval={1e6 / rate}\n\n"
        "[Binary Infos]\nBinaryFormat=IEEE_FLOAT_32\n\n"
        f"[Channel Infos]\n{channels}", encoding="utf-8")
    (folder / f"{stem}.vmrk").write_text(
        "Brain Vision Data Exchange Marker File, Version 1.0\n\n"
        f"[Common Infos]\nCodepage=UTF-8\nDataFile={stem}.eeg\n\n[Marker Infos]\n",
        encoding="utf-8")


def _signal(rng, seconds, rhythm, rate):
    """Noise, plus a 10 Hz rhythm with its own phase per channel where asked."""
    time = np.arange(rate * seconds)[:, None] / rate
    data = rng.normal(0, 10, (len(time), len(NAMES)))
    if rhythm:
        data += 20 * np.sin(2 * np.pi * 10 * time + rng.uniform(0, 2 * np.pi, len(NAMES)))
    return data


def _task_blocks(root):
    """ds003969 layout: one recording per state, labelled by its task."""
    rng = np.random.default_rng(0)
    _describe(root)
    for person in range(PEOPLE):
        for task, rhythm in (("med1breath", True), ("think1", False)):
            _write_recording(root / f"sub-{person:03d}" / "eeg",
                             f"sub-{person:03d}_task-{task}_eeg",
                             _signal(rng, 40, rhythm, TASK_RATE), TASK_RATE)


def _report_windows(root):
    """ds008836 layout: depth ratings after prompts, the rhythm before shallow ones."""
    rng = np.random.default_rng(1)
    _describe(root)
    columns = ("onset", "duration", "sample", "trial_type", "block", "depth", "confidence")
    for person in range(PEOPLE):
        folder = root / f"sub-{person:03d}" / "ses-1" / "eeg"
        stem = f"sub-{person:03d}_ses-1_task-meditation"
        data = _signal(rng, 100, False, REPORT_RATE)
        rows = [{"sample": 10, "trial_type": "silent_probe_begin"}]
        for index, depth in enumerate((1, 5)):
            onset = (20 + 40 * index) * REPORT_RATE
            if depth == 1:
                data[onset - 14 * REPORT_RATE:onset] = _signal(rng, 14, True, REPORT_RATE)
            rows += [{"sample": onset, "trial_type": "prompt_window_begin"},
                     {"sample": onset + 9 * REPORT_RATE, "trial_type": "depth_rating", "depth": depth},
                     {"sample": onset + 19 * REPORT_RATE, "trial_type": "confidence_rating", "confidence": 3}]
        for row in rows:
            row.update(block="silent_probe", onset=row["sample"] / REPORT_RATE, duration=0)
        _write_recording(folder, f"{stem}_eeg", data, REPORT_RATE)
        lines = ["\t".join(columns)] + ["\t".join(str(row.get(c, "n/a")) for c in columns)
                                        for row in rows]
        (folder / f"{stem}_events.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _run(root, dataset, models, output):
    """The documented command, in a fresh process."""
    subprocess.run(
        [sys.executable, "-m", "tools.neurotech_benchmark.encoders", "run",
         "--weights-dir", WEIGHTS, "--bids-root", str(root), "--dataset", dataset,
         "--models", ",".join(models), "--folds", "2", "--accept-terms", "--output", str(output)],
        check=True, stdout=subprocess.DEVNULL, cwd=Path(__file__).resolve().parents[1])
    return json.loads(output.read_text(encoding="utf-8"))


@pytest.mark.parametrize("dataset, build", [("ds003969", _task_blocks), ("ds008836", _report_windows)])
def test_three_released_encoders_share_one_comparison(dataset, build, tmp_path):
    root = tmp_path / "bids"
    build(root)
    together = _run(root, dataset, encoders.ENCODERS, tmp_path / "together.json")
    result = together["result"]
    assert together["skipped"] == [] and together["scientific_pass"] is False
    assert set(result["mean_accuracy"]) == BASELINES | set(encoders.ENCODERS)
    for name in encoders.ENCODERS:
        assert set(result["participant_accuracy"][name]) == set(result["participant_accuracy"]["spectral"])
        scaling = result["manifest"]["rivals"][name]["parameters"]["shared_input_scaling"]
        assert scaling == encoders.SCALING[name][0]

        # Running beside the others changes nothing: same data, folds and scores.
        alone = _run(root, dataset, (name,), tmp_path / f"{name}.json")["result"]
        assert alone["data_sha256"] == result["data_sha256"]
        assert alone["manifest"]["folds"] == result["manifest"]["folds"]
        assert alone["participant_accuracy"][name] == result["participant_accuracy"][name]

    epochs = together.get("n_epochs") or sum(together["class_counts"])  # key differs per loader
    print(f"\nMADE-UP {dataset}: epochs={epochs} "
          f"mean_accuracy={json.dumps(result['mean_accuracy'], sort_keys=True)}")
