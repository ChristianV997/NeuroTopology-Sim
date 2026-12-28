"""REVE, MIND-EEG and Universal Brain on their released weights.

    python -m tools.neurotech_benchmark.encoders fetch --weights-dir DIR --accept-terms
    python -m tools.neurotech_benchmark.encoders check --weights-dir DIR --accept-terms
    python -m tools.neurotech_benchmark.encoders run --weights-dir DIR --accept-terms \\
        --bids-root BIDS --dataset ds003969

``--accept-terms`` is your own declaration that you accept each selected model's
weight license and that your use is academic and non-commercial. Nothing is
accepted for you, and REVE also requires you to accept its terms on its Hugging
Face page and to set ``HF_TOKEN``. Weights are downloaded only by ``fetch``, at
the revision and SHA-256 pinned in ``model_registry``.

Install with ``requirements-encoders.txt`` (Python 3.12).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from copy import deepcopy
from hashlib import sha256
from importlib import import_module, metadata
from pathlib import Path

import numpy as np

from .encoder_identity import encoder_identity
from .mind_features import (FrozenMINDProbe, _MIND_GEOMETRY_HASH, _MIND_SOURCE_HASHES,
                            _mind_checkpoint_keys, encoder_state_sha256)
from .model_registry import authorize_weights, get_model, verify_local_artifact
from .reve_features import EncoderSource, FrozenREVEProbe, checkpoint_names, is_unused_reve_head
from .universal_brain_features import (CLIP, COORDINATE_FRAME, WINDOW_SAMPLES, FrozenUniversalBrainProbe,
                                       universal_brain_identity)

ENCODERS = ("reve", "mind-eeg", "universal-brain")
USE = "academic_noncommercial"
MIND_REPOSITORY = "https://github.com/OrangeP0P/mind-eeg.git"
MIND_COMMIT = "6b254e079d84ee8bebc7ff1bfe29fd0caaf289e7"
# One input every encoder can take, shared by all rivals so the folds stay matched.
SHARED_INPUT = {"l_freq": 0.5, "h_freq": 45.0, "resample_hz": 200.0, "window_seconds": 8.0}
CHECK_CHANNELS = ("Fp1", "Fp2", "F7", "F3", "Fz", "F4", "F8", "T7", "C3", "Cz", "C4", "T8",
                  "P7", "P3", "Pz", "P4", "P8", "O1", "O2")


def terms(model_id: str, accept_terms: bool) -> dict:
    """The authorization arguments for one model, only after an explicit acceptance."""
    if accept_terms is not True:
        raise ValueError("pass --accept-terms to declare you accept the weight license "
                         "and that your use is academic and non-commercial")
    return {"accepted_license": get_model(model_id).weight_license, "use": USE}


def repository(model_id: str) -> str:
    return get_model(model_id).weights_url.removeprefix("https://huggingface.co/")


def weight_path(weights_dir, model_id: str) -> Path:
    return Path(weights_dir) / model_id / get_model(model_id).pins[0].filename


def _authorize(model_id: str, accept_terms: bool):
    pin = get_model(model_id).pins[0]
    extra = {"custom_license_reviewed": True} if model_id == "reve" else {}
    return authorize_weights(model_id, revision=pin.revision, sha256=pin.sha256,
                             **terms(model_id, accept_terms), **extra)


def check_mind_source(source_dir) -> Path:
    """Verify the pinned MIND files before any of them is imported."""
    models = Path(source_dir) / "models"
    expected = {f"{name}.py": digest for name, digest in _MIND_SOURCE_HASHES.items()}
    expected["resources/channel_positions_head.json"] = _MIND_GEOMETRY_HASH
    for name, digest in expected.items():
        path = models / name
        if not path.is_file() or sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != digest:
            raise ValueError(f"MIND source does not match the pinned commit: {name}")
    return Path(source_dir)


def fetch_mind_source(target) -> Path:
    target = Path(target)
    if not (target / ".git").is_dir():
        subprocess.run(["git", "clone", "--quiet", MIND_REPOSITORY, str(target)], check=True)
    subprocess.run(["git", "-C", str(target), "checkout", "--quiet", "--detach", MIND_COMMIT], check=True)
    return check_mind_source(target)


def fetch(weights_dir, models=ENCODERS, *, accept_terms: bool) -> dict:
    """Download the pinned files and verify their SHA-256, one model at a time."""
    authorizations = {model: _authorize(model, accept_terms) for model in models}
    download = import_module("huggingface_hub").hf_hub_download
    done = {}
    for model, authorization in authorizations.items():
        files = [authorization.pin.filename] + (["config.json"] if model == "universal-brain" else [])
        try:
            for name in files:
                download(repository(model), name, revision=authorization.pin.revision,
                         local_dir=Path(weights_dir) / model)
            verify_local_artifact(weight_path(weights_dir, model), authorization)
            if model == "mind-eeg":
                fetch_mind_source(Path(weights_dir) / "mind-source")
            done[model] = {"ok": True, "path": str(weight_path(weights_dir, model))}
        except Exception as exc:  # a gated REVE must not block the open models
            done[model] = {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:400]}"}
    return done


def mni_positions(channel_names) -> np.ndarray:
    """MNI305 electrode positions in metres, as Universal Brain's pretraining computes them."""
    mne = import_module("mne")
    montage = mne.channels.make_standard_montage("standard_1005")
    positions = {name.upper(): value for name, value in montage.get_positions()["ch_pos"].items()}
    unknown = [name for name in channel_names if name.upper() not in positions]
    if unknown:
        raise ValueError(f"channels without a standard 10-05 position: {', '.join(unknown[:8])}")
    trans = Path(mne.__file__).parent / "data" / "fsaverage" / "fsaverage-trans.fif"
    head_to_mni = np.array(mne.read_trans(trans)["trans"], dtype=np.float64)
    head = mne.channels.compute_native_head_t(montage)["trans"]
    points = np.array([positions[name.upper()] for name in channel_names])
    return mne.transforms.apply_trans(head_to_mni @ head, points)


def zscore(x: np.ndarray) -> np.ndarray:
    sd = x.std(axis=-1, keepdims=True)
    if np.any(sd <= 0):
        raise ValueError("constant channel in a window")
    return (x - x.mean(axis=-1, keepdims=True)) / sd


def robust_clip(x: np.ndarray) -> np.ndarray:
    """Median and interquartile scaling clipped at 20, here per window."""
    low, median, high = np.percentile(x, (25, 50, 75), axis=-1, keepdims=True)
    if np.any(high - low <= 0):
        raise ValueError("channel without spread in a window")
    return np.clip((x - median) / (high - low), -CLIP, CLIP)


SCALING = {"reve": ("probe_zscore_clip_15", None), "mind-eeg": ("per_window_zscore", zscore),
           "universal-brain": ("per_window_robust_clip_20", robust_clip)}


class ScaledRival:
    """A probe fed the shared epochs, rescaled the way its encoder expects."""

    def __init__(self, probe, scaling: str, transform):
        self.probe, self.scaling, self.transform = probe, scaling, transform

    def manifest_config(self):
        config = self.probe.manifest_config()
        config["parameters"]["shared_input_scaling"] = self.scaling
        return config

    def _input(self, X):
        x = np.asarray(X, dtype=np.float64)
        return x if self.transform is None else self.transform(x)

    def fit(self, X, y, participant_ids, *, channel_ids):
        self.probe.fit(self._input(X), y, participant_ids, channel_ids=channel_ids)
        return self

    def predict(self, X, participant_ids, *, channel_ids):
        return self.probe.predict(self._input(X), participant_ids, channel_ids=channel_ids)


def _load_checkpoint(model, path: Path, *, unused_head) -> None:
    """Load every model tensor from the file; only an unused head may be left over."""
    stored = import_module("safetensors.torch").load_file(str(path), device="cpu")
    state = model.state_dict()
    names = checkpoint_names(stored, getattr(model, "mapping", None))
    missing = sorted(set(state) - set(names))
    extra = sorted(key for key in set(names) - set(state) if not unused_head(key))
    if missing or extra:
        raise ValueError(f"checkpoint does not fit the model: missing {missing[:5]}, extra {extra[:5]}")
    model.load_state_dict({key: stored[names[key]] for key in state})


def _digests(model, identify, architecture_config):
    """Digests of the model exactly as a probe will copy it: on CPU, frozen, in eval mode.

    The weights are vouched for by the pinned file, which the probe compares tensor
    by tensor. These digests record what was built from it and detect later changes.
    """
    frozen = deepcopy(model).cpu().eval()
    frozen.requires_grad_(False)
    return (encoder_state_sha256(frozen),
            identify(frozen, architecture_config=architecture_config)["fingerprint_sha256"])


def _source(model_id: str, implementation: str) -> EncoderSource:
    record = get_model(model_id)
    pin = record.pins[0]
    return EncoderSource(model_id, pin.revision, record.weight_license,
                         checkpoint_sha256=pin.sha256, implementation_sha256=implementation)


def build_reve(weights_dir, channels):
    braindecode_reve = import_module("braindecode.models.reve")
    path = weight_path(weights_dir, "reve")
    positions = braindecode_reve.RevePositionBank()(list(channels)).numpy()
    model = braindecode_reve.REVE(n_outputs=None, n_chans=len(channels), n_times=WINDOW_SAMPLES,
                                  sfreq=200, on_non_divisible="crop")
    # A headless Braindecode 2 model still keeps its discarded head aside, outside
    # the module tree. Features never use it, so drop it before fingerprinting.
    model.__dict__.pop("_head_spec", None)
    _load_checkpoint(model, path, unused_head=is_unused_reve_head)
    config = {"variant": "base", "braindecode": metadata.version("braindecode")}
    state, implementation = _digests(model, encoder_identity, config)

    def probe(reference, units, dataset_id, accept_terms):
        return FrozenREVEProbe(
            model, source=_source("reve", implementation), expected_state_sha256=state,
            channel_ids=channels, positions_xyz=positions, sfreq=200, coordinate_frame="reve-position-bank",
            reference=reference, units=units, architecture_config=config, checkpoint_path=path,
            dataset_id=dataset_id, custom_license_reviewed=True, **terms("reve", accept_terms))
    return probe


def build_mind(weights_dir, channels):
    source_dir = check_mind_source(Path(weights_dir) / "mind-source")
    if str(source_dir.resolve()) not in sys.path:
        sys.path.insert(0, str(source_dir.resolve()))
    module = import_module("models.mind")
    for name in _MIND_SOURCE_HASHES:  # the probe re-checks each of these loaded files
        import_module(f"models.{name}")
    model = module.MIND(variant="base")
    path = weight_path(weights_dir, "mind-eeg")
    safetensors = import_module("safetensors")
    state_dict = model.state_dict()
    with safetensors.safe_open(str(path), framework="pt", device="cpu") as checkpoint:
        model.load_state_dict({key: checkpoint.get_tensor(key)
                               for key in _mind_checkpoint_keys(checkpoint.keys(), state_dict.keys())})
    config = {"variant": "base", "channel_system": "10-5", "pooling": "last"}
    state, implementation = _digests(model, encoder_identity, config)

    def probe(reference, units, dataset_id, accept_terms):
        return FrozenMINDProbe(
            model, source=_source("mind-eeg", implementation), expected_state_sha256=state,
            channel_ids=channels, sfreq=200, reference=reference, units=units, architecture_config=config,
            checkpoint_path=path, dataset_id=dataset_id, **terms("mind-eeg", accept_terms))
    return probe


def build_universal_brain(weights_dir, channels):
    universal_brain = import_module("universal_brain")
    path = weight_path(weights_dir, "universal-brain")
    model = universal_brain.load_encoder(path.parent, device="eeg", progress=False)
    positions = mni_positions(channels)
    config = {"size": "base", "device": "eeg",
              "config_sha256": sha256((path.parent / "config.json").read_bytes()).hexdigest()}
    state, implementation = _digests(model, universal_brain_identity, config)

    def probe(reference, units, dataset_id, accept_terms):
        return FrozenUniversalBrainProbe(
            model, source=_source("universal-brain", implementation), expected_state_sha256=state,
            channel_ids=channels, positions_xyz=positions, sfreq=200, coordinate_frame=COORDINATE_FRAME,
            reference=reference, units=units, architecture_config=config, checkpoint_path=path,
            dataset_id=dataset_id, **terms("universal-brain", accept_terms))
    return probe


BUILDERS = {"reve": build_reve, "mind-eeg": build_mind, "universal-brain": build_universal_brain}


def rival_factories(weights_dir, channels, *, models=ENCODERS, reference: str, units: str,
                    dataset_id: str | None, accept_terms: bool) -> dict:
    """One factory per encoder for ``compare_participant_folds(rivals=...)``."""
    channels = tuple(channels)
    factories = {}
    for name in models:
        _authorize(name, accept_terms)
        build = BUILDERS[name](weights_dir, channels)
        scaling, transform = SCALING[name]
        factories[name] = lambda build=build, scaling=scaling, transform=transform: ScaledRival(
            build(reference, units, dataset_id, accept_terms), scaling, transform)
    return factories


def check(weights_dir, models=ENCODERS, *, accept_terms: bool) -> dict:
    """Load each encoder's released weights and fit and predict on noise."""
    x = np.random.default_rng(0).normal(size=(4, len(CHECK_CHANNELS), WINDOW_SAMPLES))
    report = {}
    for name in models:
        try:
            factory = rival_factories(weights_dir, CHECK_CHANNELS, models=(name,), reference="as_recorded",
                                      units="arbitrary", dataset_id=None, accept_terms=accept_terms)[name]
            rival = factory()
            rival.fit(x, np.array([0, 1, 0, 1]), ["a", "b", "c", "d"], channel_ids=CHECK_CHANNELS)
            predicted = rival.predict(x[:2], ["e", "f"], channel_ids=CHECK_CHANNELS)
            config = rival.manifest_config()["parameters"]
            report[name] = {"ok": True, "embedding_dim": int(rival.probe._features(
                rival._input(x[:1]), CHECK_CHANNELS).shape[1]), "predictions": len(predicted),
                "checkpoint_sha256": config["source"]["checkpoint_sha256"],
                "state_sha256": config["state_sha256"],
                "implementation_sha256": config["source"]["implementation_sha256"]}
        except Exception as exc:  # one encoder failing must not hide the others
            report[name] = {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:400]}"}
    return report


def run(weights_dir, bids_root: str, dataset_id: str, *, models=ENCODERS, accept_terms: bool,
        n_folds: int = 5, seed: int = 0) -> dict:
    """Compare the encoders with the baselines on identical epochs and folds."""
    def rivals(epochs):
        return rival_factories(weights_dir, epochs.channel_ids, models=models, reference="average",
                               units="microvolts", dataset_id=dataset_id, accept_terms=accept_terms)

    report_datasets = import_module(f"{__package__}.report_epochs")
    loader = report_datasets if dataset_id in report_datasets.DATASETS else import_module(
        f"{__package__}.bids_matched")
    return loader.run(bids_root, dataset_id, n_folds=n_folds, seed=seed, rivals=rivals, **SHARED_INPUT)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("fetch", "check", "run"))
    parser.add_argument("--weights-dir", required=True)
    parser.add_argument("--models", default=",".join(ENCODERS))
    parser.add_argument("--accept-terms", action="store_true")
    parser.add_argument("--bids-root")
    parser.add_argument("--dataset")
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    models = tuple(name for name in args.models.split(",") if name)
    if not models or set(models) - set(ENCODERS):
        parser.error(f"--models must name some of {', '.join(ENCODERS)}")
    if not args.accept_terms:
        parser.error("--accept-terms is required")
    if args.command == "run" and not (args.bids_root and args.dataset):
        parser.error("run needs --bids-root and --dataset")
    if args.command == "fetch":
        report = fetch(args.weights_dir, models, accept_terms=args.accept_terms)
    elif args.command == "check":
        report = check(args.weights_dir, models, accept_terms=args.accept_terms)
    else:
        report = run(args.weights_dir, args.bids_root, args.dataset, models=models,
                     accept_terms=args.accept_terms, n_folds=args.folds)
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(text, encoding="utf-8")
    print(text)
    if args.command == "run":
        return 0
    results = [entry["ok"] for entry in report.values()]
    # fetch carries on to the check while anything arrived; check needs every model.
    return 0 if (any if args.command == "fetch" else all)(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
