"""Offline checks of the shared encoder loader; no torch, weights or network."""
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from tools.neurotech_benchmark import bids_matched, encoders
from tools.neurotech_benchmark.model_registry import get_model


def test_nothing_is_accepted_without_the_flag(tmp_path, capsys):
    with pytest.raises(ValueError, match="accept-terms"):
        encoders.terms("reve", False)
    with pytest.raises(ValueError, match="accept-terms"):
        encoders.fetch(tmp_path, accept_terms=False)
    with pytest.raises(SystemExit):
        encoders.main(["fetch", "--weights-dir", str(tmp_path)])
    assert "--accept-terms is required" in capsys.readouterr().err
    assert encoders.terms("universal-brain", True) == {
        "accepted_license": "cc-by-nc-4.0", "use": "academic_noncommercial"}


def test_repositories_and_files_come_from_the_registry(tmp_path):
    assert [encoders.repository(name) for name in encoders.ENCODERS] == [
        "brain-bzh/reve-base", "OrangeJuicy/mind-eeg", "facebook/universal-brain-base"]
    for name in encoders.ENCODERS:
        assert encoders.weight_path(tmp_path, name).name == get_model(name).pins[0].filename


def test_fetch_rejects_wrong_bytes_and_reports_each_model(tmp_path, monkeypatch):
    calls = []

    def fake_download(repo_id, filename, *, revision, local_dir):
        calls.append((repo_id, filename, revision))
        if repo_id == "brain-bzh/reve-base":
            raise PermissionError("gated repository")
        local_dir.mkdir(parents=True, exist_ok=True)
        (local_dir / filename).write_bytes(b"not the released weights")

    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(hf_hub_download=fake_download))
    report = encoders.fetch(tmp_path, accept_terms=True)
    assert [report[name]["ok"] for name in encoders.ENCODERS] == [False, False, False]
    assert "gated" in report["reve"]["error"]
    assert "SHA-256 mismatch" in report["mind-eeg"]["error"]
    assert all(revision == get_model("reve").pins[0].revision for repo, _, revision in calls
               if repo == "brain-bzh/reve-base")


def test_mind_source_must_match_before_import(tmp_path):
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "mind.py").write_text("raise SystemExit('never imported')")
    with pytest.raises(ValueError, match="does not match the pinned commit"):
        encoders.check_mind_source(tmp_path)


def test_scalings():
    x = np.random.default_rng(0).normal(size=(2, 3, 1600)) * 40 + 7
    z = encoders.zscore(x)
    np.testing.assert_allclose(z.mean(axis=-1), 0, atol=1e-10)
    np.testing.assert_allclose(z.std(axis=-1), 1)
    x[0, 0, 0] = 1e6
    r = encoders.robust_clip(x)
    assert r.max() == 20 and np.abs(np.median(r, axis=-1)).max() < 1e-10
    for scale in (encoders.zscore, encoders.robust_clip):
        with pytest.raises(ValueError):
            scale(np.ones((1, 2, 10)))


def test_scaled_rival_records_and_applies_its_scaling():
    seen = []

    class Probe:
        def manifest_config(self):
            return {"model_id": "probe", "parameters": {}}

        def fit(self, X, y, participant_ids, *, channel_ids):
            seen.append(X)

        def predict(self, X, participant_ids, *, channel_ids):
            seen.append(X)
            return np.zeros(len(X))

    x = np.random.default_rng(1).normal(size=(2, 3, 100)) * 50
    rival = encoders.ScaledRival(Probe(), "per_window_zscore", encoders.zscore)
    assert rival.manifest_config()["parameters"] == {"shared_input_scaling": "per_window_zscore"}
    rival.fit(x, [0, 1], ["a", "b"], channel_ids=("x", "y", "z")).predict(x, ["c", "d"], channel_ids=())
    assert all(np.allclose(value.std(axis=-1), 1) for value in seen)


def test_run_builds_rivals_from_the_loaded_channels(monkeypatch):
    epochs = bids_matched.EpochSet(np.zeros((4, 3, 1600)), np.array([0, 1, 0, 1]), ("a", "b", "c", "d"),
                                   ("C3", "Cz", "C4"), 200.0, ("x", "y"), (), ())
    seen = {}

    def fake_factories(weights_dir, channels, **kwargs):
        seen.update(channels=channels, **kwargs)
        return {"sentinel": object}

    def fake_compare(*args, rivals, **kwargs):
        seen.update(rivals=rivals, sfreq=kwargs["sfreq"])
        raise KeyboardInterrupt

    monkeypatch.setattr(bids_matched, "load_epochs", lambda *a, **k: epochs)
    monkeypatch.setattr(bids_matched, "compare_participant_folds", fake_compare)
    monkeypatch.setattr(encoders, "rival_factories", fake_factories)
    with pytest.raises(KeyboardInterrupt):
        encoders.run("weights", "root", "ds003969", accept_terms=True, n_folds=2)
    assert seen["channels"] == ("C3", "Cz", "C4") and seen["rivals"] == {"sentinel": object}
    assert seen["dataset_id"] == "ds003969" and seen["units"] == "microvolts" and seen["sfreq"] == 200.0
