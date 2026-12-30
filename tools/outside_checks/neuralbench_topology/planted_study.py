"""A made-up study with a known answer, in the form NeuralBench loads.

The signals come from ``plain_checks.made_up_data``. ``topology``: only the ring
structure between channels carries the label. ``eeg_only``: only the amplitude
does, noisily. ``null``: nothing does. Each participant has their own channel
order. Nothing is downloaded and nothing here is a recording.
"""
from __future__ import annotations

import functools
import typing as tp

import mne
import numpy as np
import pandas as pd

from neuralset.events import study

from tools.outside_checks.neuralbench_topology.plain_checks import made_up_data

CHANNELS = ["F3", "F4", "C3", "C4", "P3", "P4", "O1", "O2"]
PARTICIPANTS = 30
EPOCHS = 20
SECONDS = 8.0
SFREQ = 256.0


@functools.lru_cache(maxsize=None)
def _data(scenario: str) -> dict:
    return made_up_data(
        scenario, participants=PARTICIPANTS, epochs=EPOCHS, sfreq=SFREQ, seconds=SECONDS, seed=0
    )


class NtsPlantedRings(study.Study):
    """Made-up EEG with a planted answer, one recording per participant."""

    scenario: tp.ClassVar[str] = "topology"

    def _download(self, overwrite: bool = False) -> None:
        raise NotImplementedError("made-up data: there is nothing to download")

    def iter_timelines(self) -> tp.Iterator[dict[str, tp.Any]]:
        for i in range(PARTICIPANTS):
            yield {"subject": f"p{i:02d}", "planted": self.scenario}

    def _load_raw(self, timeline: dict[str, tp.Any]) -> mne.io.RawArray:
        data = _data(timeline["planted"])
        mine = data["participants"] == timeline["subject"]
        signal = np.concatenate(list(data["epochs"][mine]), axis=1) * 1e-5  # volts
        raw = mne.io.RawArray(signal, mne.create_info(CHANNELS, SFREQ, "eeg"), verbose=False)
        raw.set_montage("standard_1020")
        return raw

    def _load_timeline_events(self, timeline: dict[str, tp.Any]) -> pd.DataFrame:
        data = _data(timeline["planted"])
        labels = data["labels"][data["participants"] == timeline["subject"]]
        rows: list[dict[str, tp.Any]] = [
            {"type": "Stimulus", "start": SECONDS * i, "duration": SECONDS,
             "code": int(label), "description": f"class{label}"}
            for i, label in enumerate(labels)
        ]
        info = study.SpecialLoader(method=self._load_raw, timeline=timeline).to_json()
        rows.append({"type": "Eeg", "filepath": info, "start": 0})
        return pd.DataFrame(rows)


# NeuralSet takes no study parameters, so each planted answer is its own study.
class NtsPlantedEegOnly(NtsPlantedRings):
    """Only the amplitude carries the label."""

    scenario: tp.ClassVar[str] = "eeg_only"


class NtsPlantedNull(NtsPlantedRings):
    """Nothing carries the label."""

    scenario: tp.ClassVar[str] = "null"


STUDIES = {"topology": NtsPlantedRings, "eeg_only": NtsPlantedEegOnly, "null": NtsPlantedNull}
