"""Held-out distinguishability benchmark for candidate neural-dynamics generators.

What it does: generate synthetic source activity from several non-equivalent candidate models,
push every trial through ONE shared observation/preprocessing pipeline, compute sensor-space
features, fit a nearest-centroid classifier on training trials only, and report accuracy on
trials it has never seen: new seeds, new parameter levels, and new observation perturbations.

What it does not do: it says nothing about real brains, real data, clinical state, or which
model is "true". High held-out accuracy means these synthetic generators leave separable
sensor-space signatures under these specified observation conditions; it is an engineering
check on the analysis chain, not a scientific finding.
"""
from __future__ import annotations

import functools
import hashlib
import inspect
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import scipy

from shared.canonical_json import canonical_json_text

from . import features as feat_mod
from . import generators as gen_mod
from . import observation as obs_mod
from .features import ABLATIONS, FAMILIES, compute_features
from .generators import GENERATORS, PARAM_SPACE, generate
from .observation import NOMINAL, PERTURBATIONS, ObservationConfig, observe, preprocess

SCHEMA = "NeuroTopologySim.SyntheticDistinguishabilityBenchmark.v1"
TRAIN_SEED_BASE = 1_000
TEST_SEED_BASE = 100_000
WATERMARKS = {
    "evidence_class": "synthetic_distinguishability_benchmark",
    "run_mode": "synthetic",
    "metrics_are_empirical": False,
    "scientific_pass": False,
    "metric_kind": "synthetic_sensor_space_distinguishability",
    "space": "sensor_space",
}


@dataclass(frozen=True)
class BenchmarkConfig:
    n_train_seeds: int = 6
    n_test_seeds: int = 6
    n_samples: int = 400
    generators: tuple = tuple(sorted(GENERATORS))
    n_permutations: int = 100  # label-permutation null for the held-out accuracy
    permutation_seed: int = 7
    equivalent_rival_generator: str = "cgl_field"
    n_control_seeds: int = 8  # per pseudo-class and parameter level


@dataclass(frozen=True)
class TrialSpec:
    generator: str
    params: tuple  # sorted (name, value) pairs
    seed: int
    perturbation: str
    split: str  # "train" | "test"
    test_kind: str  # "" | "heldout_seed" | "heldout_params"

    @property
    def trial_id(self) -> str:
        return hashlib.sha256(canonical_json_text(asdict(self)).encode()).hexdigest()[:16]


def _pt(params: Dict[str, float]) -> tuple:
    return tuple(sorted((k, float(v)) for k, v in params.items()))


def build_plan(cfg: BenchmarkConfig) -> List[TrialSpec]:
    """Train: train params x train seeds x nominal observation.
    Test A (heldout_seed): train params x unseen seeds x nominal.
    Test B (heldout_params): unseen params x unseen seeds x {nominal + every perturbation}."""
    plan: List[TrialSpec] = []
    tr = [TRAIN_SEED_BASE + i for i in range(cfg.n_train_seeds)]
    te = [TEST_SEED_BASE + i for i in range(cfg.n_test_seeds)]
    for g in cfg.generators:
        for p in PARAM_SPACE[g]["train"]:
            plan += [TrialSpec(g, _pt(p), s, NOMINAL, "train", "") for s in tr]
            plan += [TrialSpec(g, _pt(p), s, NOMINAL, "test", "heldout_seed") for s in te]
        for p in PARAM_SPACE[g]["heldout"]:
            for pert in PERTURBATIONS:
                plan += [TrialSpec(g, _pt(p), s, pert, "test", "heldout_params") for s in te]
    return plan


def assert_split_integrity(plan: Sequence[TrialSpec]) -> None:
    """Raise AssertionError if any train/test leakage path exists in the plan."""
    train = [t for t in plan if t.split == "train"]
    test = [t for t in plan if t.split == "test"]
    assert train and test, "plan needs both splits"
    assert len({t.trial_id for t in plan}) == len(plan), "duplicate trials"
    assert not {t.seed for t in train} & {t.seed for t in test}, "train/test seeds overlap"
    assert {t.perturbation for t in train} == {NOMINAL}, "training must use the nominal observation only"
    train_cfg = {(t.generator, t.params) for t in train}
    for t in test:
        if t.test_kind == "heldout_params":
            assert (t.generator, t.params) not in train_cfg, "held-out parameters appear in training"
        elif t.test_kind == "heldout_seed":
            assert (t.generator, t.params) in train_cfg and t.perturbation == NOMINAL
        else:
            raise AssertionError(f"unlabelled test trial {t}")
    for g in {t.generator for t in plan}:
        tp = {p for p in map(_pt, PARAM_SPACE[g]["train"])}
        hp = {p for p in map(_pt, PARAM_SPACE[g]["heldout"])}
        assert not tp & hp, f"{g}: train and held-out parameter levels overlap"


def clear_cache() -> None:
    _trial_features.cache_clear()


@functools.lru_cache(maxsize=None)
def _trial_features(spec: TrialSpec, n_samples: int) -> tuple:
    """Pure function of (spec, n_samples); cached so repeated analyses of one plan are cheap."""
    return tuple(sorted(run_trial(spec, n_samples).items()))


def run_trial(spec: TrialSpec, n_samples: int) -> Dict[str, float]:
    params = dict(spec.params)
    src = generate(spec.generator, params, spec.seed, n_samples)
    obs_rng = np.random.default_rng([spec.seed, n_samples, 99, sorted(PERTURBATIONS).index(spec.perturbation)])
    sensors = observe(src, ObservationConfig().with_perturbation(spec.perturbation), obs_rng)
    phase, signal = preprocess(sensors)
    return compute_features(phase, signal)


def _matrix(rows: List[Dict[str, float]], names: Sequence[str]) -> np.ndarray:
    return np.array([[r[n] for n in names] for r in rows], dtype=float)


class NearestCentroid:
    """Z-scoring and class centroids are fitted on training rows only."""

    def fit(self, x: np.ndarray, y: Sequence[str]) -> "NearestCentroid":
        self.mu_, self.sd_ = x.mean(0), x.std(0) + 1e-12
        z = (x - self.mu_) / self.sd_
        self.classes_ = sorted(set(y))
        yy = np.asarray(y)
        self.centroids_ = np.stack([z[yy == c].mean(0) for c in self.classes_])
        return self

    def predict(self, x: np.ndarray) -> List[str]:
        z = (x - self.mu_) / self.sd_
        d = ((z[:, None, :] - self.centroids_[None]) ** 2).sum(-1)
        return [self.classes_[i] for i in d.argmin(1)]


EQUIV_SEED_BASES = {"A": 300_000, "B": 400_000}


def run_equivalent_rival_control(cfg: BenchmarkConfig) -> Dict[str, Any]:
    """Null case: two pseudo-classes from the SAME generator drawn from disjoint seed pools.
    They are equivalent by construction, so leave-one-out accuracy must sit near 0.5. A value
    well above that would mean the pipeline or the seed pools carry information that is not in
    the dynamics (a leakage path)."""
    g = cfg.equivalent_rival_generator
    rows, labels = [], []
    for cls, base in EQUIV_SEED_BASES.items():
        for p in PARAM_SPACE[g]["train"]:
            for k in range(cfg.n_control_seeds):
                spec = TrialSpec(g, _pt(p), base + k, NOMINAL, "train", "")
                rows.append(dict(_trial_features(spec, cfg.n_samples)))
                labels.append(cls)
    x = _matrix(rows, FAMILIES["all"])
    hits = []
    for i in range(len(rows)):
        keep = np.arange(len(rows)) != i
        pred = NearestCentroid().fit(x[keep], [labels[j] for j in np.flatnonzero(keep)]).predict(x[i:i + 1])[0]
        hits.append(pred == labels[i])
    return {"generator": g, "pseudo_classes": sorted(EQUIV_SEED_BASES), "n": len(rows),
            "loo_accuracy": round(float(np.mean(hits)), 4), "chance_accuracy": 0.5}


def _code_digest() -> str:
    src = "".join(inspect.getsource(m) for m in (gen_mod, obs_mod, feat_mod)) + inspect.getsource(
        __import__(__name__, fromlist=["x"])
    )
    return hashlib.sha256(src.encode()).hexdigest()[:16]


def run_benchmark(cfg: Optional[BenchmarkConfig] = None) -> Dict[str, Any]:
    cfg = cfg or BenchmarkConfig()
    plan = build_plan(cfg)
    assert_split_integrity(plan)
    feats = [dict(_trial_features(t, cfg.n_samples)) for t in plan]
    train_idx = [i for i, t in enumerate(plan) if t.split == "train"]
    test_idx = [i for i, t in enumerate(plan) if t.split == "test"]
    y_train = [plan[i].generator for i in train_idx]
    y_test = [plan[i].generator for i in test_idx]
    perm_rng = np.random.default_rng(cfg.permutation_seed)
    perms = [list(perm_rng.permutation(y_train)) for _ in range(cfg.n_permutations)]

    results: Dict[str, Any] = {}
    confusion: Dict[str, Dict[str, int]] = {}
    for fam, names in {**FAMILIES, **ABLATIONS}.items():
        x_tr = _matrix([feats[i] for i in train_idx], names)
        x_te = _matrix([feats[i] for i in test_idx], names)
        pred = NearestCentroid().fit(x_tr, y_train).predict(x_te)
        cells: Dict[str, List[bool]] = {}
        for i, p in zip(test_idx, pred):
            t = plan[i]
            key = "heldout_seed/nominal" if t.test_kind == "heldout_seed" else f"heldout_params/{t.perturbation}"
            cells.setdefault(key, []).append(p == t.generator)
        results[fam] = {k: round(float(np.mean(v)), 4) for k, v in sorted(cells.items())}
        obs = float(np.mean([p == y for p, y in zip(pred, y_test)]))
        results[fam]["heldout_all"] = round(obs, 4)
        null = np.array([np.mean([p == y for p, y in zip(NearestCentroid().fit(x_tr, yp).predict(x_te), y_test)])
                         for yp in perms]) if perms else np.array([])
        if null.size and fam in FAMILIES:
            results[fam]["permutation_null"] = {
                "n": int(null.size), "mean": round(float(null.mean()), 4),
                "p95": round(float(np.quantile(null, 0.95)), 4),
                "p_value": round(float((1 + np.sum(null >= obs)) / (1 + null.size)), 4),
            }
        if fam == "all":
            for i, p in zip(test_idx, pred):
                row = confusion.setdefault(plan[i].generator, {})
                row[p] = row.get(p, 0) + 1

    return {
        "schema": SCHEMA,
        "space": "sensor_space",
        **{k: v for k, v in WATERMARKS.items() if k != "space"},
        "config": asdict(cfg),
        "chance_accuracy": round(1.0 / len(cfg.generators), 4),
        "n_train": len(train_idx),
        "n_test": len(test_idx),
        "plan_digest": hashlib.sha256(canonical_json_text([t.trial_id for t in plan]).encode()).hexdigest()[:16],
        "provenance": {
            "code_digest": _code_digest(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "train_seed_base": TRAIN_SEED_BASE,
            "test_seed_base": TEST_SEED_BASE,
            "observation_band_hz": list(obs_mod.BAND_HZ),
            "sensor_lattice": [obs_mod.SENS_N, obs_mod.SENS_N],
            "perturbations_train": [NOMINAL],
            "perturbations_heldout": sorted(PERTURBATIONS),
            "tii_definition": "operational stand-in (see features.py); no canonical TII exists in this repository",
        },
        "heldout_accuracy_by_feature_family": results,
        "controls": {"equivalent_rival": run_equivalent_rival_control(cfg)},
        "confusion_all_features_heldout": {k: dict(sorted(v.items())) for k, v in sorted(confusion.items())},
        "feature_families": {k: list(v) for k, v in {**FAMILIES, **ABLATIONS}.items()},
        "ablation_note": "all_minus_* are descriptive; features were fixed in advance and not selected on held-out accuracy",
        "claims": {
            "establishes": "separability of these synthetic generators in sensor space under the stated observation chain",
            "does_not_establish": "anything about real data, biological systems, clinical state, or model truth",
        },
    }


def write_report(report: Dict[str, Any], out_dir: Path, elapsed_s: Optional[float] = None) -> Dict[str, Path]:
    from runs.run_record import RunRecordV1

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rep = out_dir / "benchmark_report.json"
    rep.write_text(canonical_json_text(report, strict=True) + "\n", encoding="utf-8")
    run_id = hashlib.sha256((report["plan_digest"] + report["provenance"]["code_digest"]).encode()).hexdigest()[:16]
    rec = RunRecordV1.make(
        run_id=run_id,
        run_kind="synthetic_distinguishability_benchmark",
        elapsed_s=elapsed_s,
        data_mode="synthetic",
        verdict=None,
        metrics={"chance_accuracy": report["chance_accuracy"],
                 "heldout_all_accuracy": report["heldout_accuracy_by_feature_family"]["all"]["heldout_all"]},
        artifacts={"benchmark_report.json": str(rep)},
        source="tools.neural_dynamics_benchmark",
        evidence_class=WATERMARKS["evidence_class"],
        run_mode=WATERMARKS["run_mode"],
        metrics_are_empirical=False,
        scientific_pass=False,
        metric_kind=WATERMARKS["metric_kind"],
    )
    rec_path = out_dir / "RunRecord.json"
    rec.write_json(rec_path)
    return {"report": rep, "run_record": rec_path}


def main(argv: Optional[Sequence[str]] = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--train-seeds", type=int, default=BenchmarkConfig.n_train_seeds)
    ap.add_argument("--test-seeds", type=int, default=BenchmarkConfig.n_test_seeds)
    a = ap.parse_args(argv)
    t0 = time.monotonic()
    rep = run_benchmark(BenchmarkConfig(n_train_seeds=a.train_seeds, n_test_seeds=a.test_seeds))
    paths = write_report(rep, a.out, elapsed_s=round(time.monotonic() - t0, 3))
    print(json.dumps({"chance": rep["chance_accuracy"], "accuracy": rep["heldout_accuracy_by_feature_family"],
                      "paths": {k: str(v) for k, v in paths.items()}}, indent=2))
    return 0
