from types import SimpleNamespace
from hashlib import sha256

import numpy as np
import pytest

from adapters.yasa_sleep import predict_sleep


class Raw:
    ch_names = ["Cz", "EOG"]
    info = {"sfreq": 100.0}
    n_times = 6000

    def copy(self):
        return Raw()

    def get_data(self, picks, start=0, stop=None):
        return np.zeros((len(picks), (stop or self.n_times) - start))


def test_requires_explicit_local_trust_and_channels(tmp_path):
    model = tmp_path / "trusted.joblib"
    model.write_bytes(b"fixture only")
    with pytest.raises(ValueError, match="trust"):
        predict_sleep(Raw(), eeg_name="Cz", model_path=model)
    with pytest.raises(ValueError, match="absent"):
        predict_sleep(Raw(), eeg_name="missing", model_path=model, trusted_model=True,
                      expected_model_sha256=sha256(model.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match="distinct"):
        predict_sleep(Raw(), eeg_name="Cz", eog_name="Cz", model_path=model, trusted_model=True,
                      expected_model_sha256=sha256(model.read_bytes()).hexdigest())


def test_hash_is_required_and_mismatch_never_deserializes(tmp_path, monkeypatch):
    import adapters.yasa_sleep as adapter
    model = tmp_path / "trusted.joblib"
    model.write_bytes(b"fixture")
    with pytest.raises(ValueError, match="pinned"):
        predict_sleep(Raw(), eeg_name="Cz", model_path=model, trusted_model=True)
    class NeverStage:
        def __init__(self, *args, **kwargs):
            pytest.fail("unverified model must not reach backend")
    monkeypatch.setattr(adapter, "import_module", lambda _: SimpleNamespace(SleepStaging=NeverStage))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        predict_sleep(Raw(), eeg_name="Cz", model_path=model, trusted_model=True,
                      expected_model_sha256="0" * 64)


def test_rejects_nonfinite_samples_before_backend(tmp_path):
    model = tmp_path / "trusted.joblib"
    model.write_bytes(b"fixture")
    raw = Raw()
    raw.get_data = lambda picks, start, stop: np.full((len(picks), stop - start), np.nan)
    with pytest.raises(ValueError, match="finite"):
        predict_sleep(raw, eeg_name="Cz", model_path=model, trusted_model=True,
                      expected_model_sha256=sha256(model.read_bytes()).hexdigest())


def test_prediction_preserves_probabilities_and_provenance(tmp_path, monkeypatch):
    import adapters.yasa_sleep as adapter
    model = tmp_path / "trusted.joblib"
    model.write_bytes(b"fixture only")
    class Staging:
        def __init__(self, raw, **kwargs):
            assert kwargs == {"eeg_name": "Cz", "eog_name": "EOG", "emg_name": None}
    # Use an array-compatible stand-in for YASA's pandas probability frame.
    class Frame:
        columns = ["WAKE", "N1"]
        def __array__(self, dtype=None, copy=None):
            return np.asarray([[0.8, 0.2], [0.1, 0.9]], dtype=dtype)
    def predict(self, path_to_model):
        from pathlib import Path
        assert Path(path_to_model).read_bytes() == model.read_bytes()
        assert Path(path_to_model) != model
        return SimpleNamespace(hypno=["WAKE", "N1"], proba=Frame())
    monkeypatch.setattr(Staging, "predict", predict, raising=False)
    monkeypatch.setattr(adapter, "import_module", lambda _: SimpleNamespace(SleepStaging=Staging))
    result = predict_sleep(Raw(), eeg_name="Cz", eog_name="EOG", model_path=model, trusted_model=True,
                           expected_model_sha256=sha256(model.read_bytes()).hexdigest())
    assert result.stages == ("WAKE", "N1")
    assert result.probabilities[1] == (0.1, 0.9)
    assert len(result.model_sha256) == 64 and not result.scientific_pass


def test_real_yasa_with_synthetic_raw_and_packaged_model():
    # Explicitly trust only the installed upstream distribution's own model.
    # CI installs the optional sleep profile for this test.
    yasa = pytest.importorskip("yasa")
    mne = pytest.importorskip("mne")
    from pathlib import Path
    model = Path(yasa.__file__).parent / "classifiers" / "clf_eeg_lgb_0.5.0.joblib"
    assert model.is_file()
    t = np.arange(60000) / 100
    signal = 20e-6 * np.sin(2 * np.pi * 10 * t) + 3e-6 * np.random.default_rng(1).normal(size=t.size)
    raw = mne.io.RawArray(signal[None, :], mne.create_info(["Cz"], 100, "eeg"), verbose=False)
    result = predict_sleep(raw, eeg_name="Cz", model_path=model, trusted_model=True,
                           expected_model_sha256=sha256(model.read_bytes()).hexdigest())
    assert len(result.stages) == 20
    assert set(result.probability_columns) == {"WAKE", "N1", "N2", "N3", "REM"}
    assert not result.scientific_pass
