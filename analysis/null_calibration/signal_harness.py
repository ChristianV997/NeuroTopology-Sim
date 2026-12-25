"""Run signal measurements against noise and against known synthetic effects.

A *detection* case asks two questions of a measurement. How often does it
"fire" on input that contains no effect (false-positive rate), and how often
does it find a planted effect (sensitivity)? If the measurement has its own
decision rule, that rule is used. Otherwise the threshold is set on separate
draws from the first null, so the question becomes whether a threshold set on
simple noise still holds on the other nulls (THRESHOLD_NOT_TRANSFERABLE).
FIRES_ON_NULL is reserved for a measurement's own rule.

A *recovery* case checks that a measurement returns a known value.

Everything is synthetic and seeded. No result here is a scientific PASS.
"""

from __future__ import annotations

import hashlib
import importlib
import math
import warnings
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping, Optional

import numpy as np

SCHEMA_ID = "NeuroTopology.SignalCalibration.v1"
MIN_SENSITIVITY = 0.8
MIN_RECOVERY = 0.9

Generator = Callable[[np.random.Generator], Any]


@dataclass(frozen=True)
class Case:
    name: str
    target: str  # "module.path:function"
    score: Callable[[Callable, Any], float]  # higher means more of the effect
    nulls: Mapping[str, Generator] = field(default_factory=dict)  # first one calibrates
    effects: Mapping[str, Generator] = field(default_factory=dict)  # weakest to strongest
    confounds: Mapping[str, Generator] = field(default_factory=dict)  # mimics; reported only
    rule: Optional[float] = None  # the measurement's own rule: fires if score > rule
    recovery: Mapping[str, tuple] = field(default_factory=dict)  # name -> (generator, truth)
    tolerance: float = 0.0
    note: str = ""


def resolve(target: str) -> Callable:
    module, name = target.split(":")
    return getattr(importlib.import_module(module), name)


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    low = 0.0 if successes == 0 else max(0.0, centre - half)
    high = 1.0 if successes == n else min(1.0, centre + half)
    return low, high


def _rng(seed: int, *labels: Any) -> np.random.Generator:
    key = "|".join(str(x) for x in (seed, *labels)).encode("utf-8")
    return np.random.default_rng(int.from_bytes(hashlib.sha256(key).digest()[:8], "big"))


class _Scorer:
    def __init__(self, case: Case, seed: int):
        self.case, self.seed, self.fn = case, seed, resolve(case.target)
        self.n_errors, self.first_error = 0, None

    def scores(self, label: str, generator: Generator, n: int) -> list[float]:
        out = []
        for i in range(n):
            data = generator(_rng(self.seed, self.case.name, label, i))
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    value = float(self.case.score(self.fn, data))
                if not math.isfinite(value):
                    raise ValueError(f"non-finite score {value}")
            except Exception as exc:  # a failing measurement is a result, not a crash
                self.n_errors += 1
                self.first_error = self.first_error or f"{label}[{i}]: {type(exc).__name__}: {exc}"
                continue
            out.append(value)
        return out


def _rate(hits: int, n: int) -> dict[str, Any]:
    low, high = wilson_interval(hits, n)
    return {"hits": hits, "n": n, "rate": hits / n if n else None, "ci95": [low, high]}


def run_case(case: Case, *, seed: int = 0, n_calibration: int = 199, n_trials: int = 200,
             alpha: float = 0.05) -> dict[str, Any]:
    scorer = _Scorer(case, seed)
    result: dict[str, Any] = {"name": case.name, "target": case.target, "note": case.note}
    if case.recovery:
        result["kind"] = "recovery"
        result["recovery"] = {}
        for label, (generator, truth) in case.recovery.items():
            values = scorer.scores(f"recovery:{label}", generator, n_trials)
            hits = sum(abs(v - truth) <= case.tolerance for v in values)
            result["recovery"][label] = {
                **_rate(hits, len(values)),
                "truth": truth,
                "median": float(np.median(values)) if values else None,
            }
        poor = [k for k, r in result["recovery"].items() if (r["rate"] or 0.0) < MIN_RECOVERY]
        verdict = "INACCURATE" if poor else "OK"
    else:
        result["kind"] = "detection"
        threshold, source = case.rule, "own rule"
        if threshold is None:
            # Conformal order statistic: at most alpha false positives on
            # further draws from the same null.
            rank = math.ceil((n_calibration + 1) * (1 - alpha))
            if rank > n_calibration:
                raise ValueError(f"{n_calibration} calibration draws are too few for alpha={alpha}")
            null_name, generator = next(iter(case.nulls.items()))
            values = sorted(scorer.scores(f"calibration:{null_name}", generator, n_calibration))
            threshold = values[min(rank, len(values)) - 1] if values else math.inf
            source = f"calibrated on {null_name}"
        result.update(threshold=threshold if math.isfinite(threshold) else None, threshold_source=source)

        def fire_rates(group: str, generators: Mapping[str, Generator]) -> dict[str, Any]:
            rates = {}
            for label, generator in generators.items():
                values = scorer.scores(f"{group}:{label}", generator, n_trials)
                rates[label] = _rate(sum(v > threshold for v in values), len(values))
            return rates

        result["false_positive"] = fire_rates("null", case.nulls)
        result["sensitivity"] = fire_rates("effect", case.effects)
        result["confounds"] = fire_rates("confound", case.confounds)
        result["confounded_by"] = [k for k, r in result["confounds"].items() if r["ci95"][0] > alpha]
        strongest = list(result["sensitivity"].values())[-1]
        # A calibrated threshold is met on its own null by construction, so only
        # the other nulls can show that it does not carry over.
        nulls = list(result["false_positive"].values())
        firing = [r["ci95"][0] > alpha for r in (nulls if case.rule is not None else nulls[1:])]
        if case.rule is not None and any(firing):
            verdict = "FIRES_ON_NULL"
        elif strongest["ci95"][1] < MIN_SENSITIVITY:
            verdict = "MISSES_EFFECT"
        elif any(firing):
            verdict = "THRESHOLD_NOT_TRANSFERABLE"
        else:
            verdict = "OK"
    result.update(n_errors=scorer.n_errors, first_error=scorer.first_error,
                  verdict="ERROR" if scorer.n_errors else verdict)
    return result


def run_all(cases: Iterable[Case], *, seed: int = 0, n_calibration: int = 199, n_trials: int = 200,
            alpha: float = 0.05, not_covered: Optional[Mapping[str, str]] = None) -> dict[str, Any]:
    results = [run_case(c, seed=seed, n_calibration=n_calibration, n_trials=n_trials, alpha=alpha)
               for c in cases]
    verdicts = [r["verdict"] for r in results]
    return {
        "schema": SCHEMA_ID,
        "scientific_pass": False,
        "synthetic_only": True,
        "seed": seed,
        "alpha": alpha,
        "n_calibration": n_calibration,
        "n_trials": n_trials,
        "n_cases": len(results),
        "verdict_counts": {v: verdicts.count(v) for v in sorted(set(verdicts))},
        "results": results,
        "not_covered": dict(not_covered or {}),
    }


def _cell(rates: Mapping[str, Any]) -> str:
    return "; ".join(f"{k} {r['rate']:.2f}" for k, r in rates.items() if r["rate"] is not None) or "-"


def to_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Signal measurement calibration (synthetic data only)",
        "",
        f"Seed {report['seed']}, alpha {report['alpha']}, {report['n_calibration']} calibration draws, "
        f"{report['n_trials']} trials per condition. No result here is a scientific PASS.",
        "",
        "Verdicts: " + ", ".join(f"{k} {v}" for k, v in report["verdict_counts"].items()),
        "",
        "## Detection",
        "",
        "| Measurement | Verdict | Threshold | False-positive rate by null | Sensitivity by effect | Confound firing rate |",
        "|---|---|---|---|---|---|",
    ]
    for r in report["results"]:
        if r["kind"] == "detection":
            lines.append(
                f"| {r['name']} | {r['verdict']} | {r['threshold_source']} | {_cell(r['false_positive'])} "
                f"| {_cell(r['sensitivity'])} | {_cell(r['confounds'])} |"
            )
    lines += ["", "## Recovery of a known value", "",
              "| Measurement | Verdict | Fraction within tolerance (median returned / truth) |", "|---|---|---|"]
    for r in report["results"]:
        if r["kind"] == "recovery":
            cells = "; ".join(
                f"{k} {v['rate']:.2f} ({v['median']:.3g} / {v['truth']:.3g})"
                for k, v in r["recovery"].items() if v["rate"] is not None
            )
            lines.append(f"| {r['name']} | {r['verdict']} | {cells} |")
    noted = [r for r in report["results"] if r["note"] or r["first_error"]]
    if noted:
        lines += ["", "## Notes", ""]
        lines += [f"- **{r['name']}** (`{r['target']}`): {r['first_error'] or r['note']}" for r in noted]
    if report["not_covered"]:
        lines += ["", "## Not covered", ""]
        lines += [f"- `{k}`: {v}" for k, v in sorted(report["not_covered"].items())]
    return "\n".join(lines) + "\n"
