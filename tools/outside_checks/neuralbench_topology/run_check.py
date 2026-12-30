"""Let NeuralBench judge whether topology adds anything, on made-up data.

NeuralBench does the loading, preprocessing, participant split and scoring.
Three models run on the same split: its own covariance baseline, that baseline
plus topology columns, and the same with each trial given the topology row of another trial
of the same participant.

    python tools/outside_checks/neuralbench_topology/run_check.py --output-dir OUT

Run it from the repository root in the environment from ``requirements.txt``.
Nothing is downloaded. No result here is evidence about recordings or awareness.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from copy import copy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MODELS = {
    "baseline": {"name": "CovTsLR"},
    "with_topology": {"name": "TopologyCovTsLR"},
    "shuffled_topology": {"name": "TopologyCovTsLR"},  # plus its donor rows, per split
}


def _configure(output: Path) -> None:
    """Keep NeuralBench's folders inside ``output``: no prompt, no cluster, no tracking."""
    output.mkdir(parents=True, exist_ok=True)
    config = {
        "USER": "local", "ENTITY_NAME": "local", "PROJECT_NAME": "nts",
        "DATA_DIR": str(output / "data"), "CACHE_DIR": str(output / "cache"),
        "SAVE_DIR": str(output / "save"), "CLUSTER": None, "N_CPUS": 0, "WANDB_HOST": "",
    }
    path = output / "neuralbench_config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    os.environ["NEURALBENCH_CONFIG"] = str(path)


def _experiment(scenario: str, model: str, model_config: dict, split_seed: int, output: Path):
    from neuralbench.experiment_config import merge_task_config
    from neuralbench.main import Experiment

    # A two-class, participant-split task as the template; only the data is swapped.
    config = merge_task_config("eeg", "mental_arithmetic")
    from planted_study import STUDIES

    config.update({"data.study.source.name": STUDIES[scenario].__name__})
    for key, value in {
        "data.study.split.valid_random_state": split_seed,
        "data.study.split.test_random_state": split_seed,
        "data.target.event_types": "Stimulus",
        "data.target.event_field": "description",
        "data.trigger_event_type": "Stimulus",
        "data.duration": 8.0,
        "data.stride": None,
        "data.summary_columns": ["description"],
        "data.neuro.clamp": None,  # as NeuralBench's own covariance baseline sets it
        "data.num_workers": 0,
        "brain_model_name": model,
        "brain_model_config": {"=replace=": True, **model_config},
        "eval_only": True,
        "trainer_config.n_epochs": 1,
        "trainer_config.limit_train_batches": 1,
        "infra.gpus_per_node": 0,
        "infra.cluster": None,
        "infra.folder": str(output / "save"),
        "wandb_config": None,
    }.items():
        config[key] = value
    return Experiment(**config)


def _donor_rows(scenario: str, split_seed: int, output: Path) -> Path:
    """Fix the control's donor rows from the preprocessed trials, before anything is scored."""
    from tools.neurotech_benchmark.topology_increment import topology_features
    from tools.outside_checks.neuralbench_topology.plain_checks import donor_table

    experiment = _experiment(scenario, "shuffled_topology", MODELS["shuffled_topology"], split_seed, output)
    trials, people, splits = [], [], []
    for split, loader in experiment.data.prepare().items():
        dataset = copy(loader.dataset)  # read every trial once, in order
        for batch in dataset.build_dataloader(batch_size=loader.batch_size, num_workers=0):
            neuro = batch.data["neuro"].numpy()
            trials.extend(neuro)
            people.extend(batch.data["subject_id"].numpy().reshape(-1).tolist())
            splits.extend([split] * len(neuro))
    if len(set(zip(people, splits))) != len(set(people)):
        raise RuntimeError("a participant is in more than one split")
    trials = np.asarray(trials, dtype=np.float64)
    table = donor_table(trials, people, topology_features(trials), seed=split_seed)
    keys = sorted(table)
    rows = np.stack([table[key] for key in keys])
    # The name carries the content, so NeuralBench's cache cannot hand back another table's score.
    digest = hashlib.sha256("".join(keys).encode() + rows.tobytes()).hexdigest()[:12]
    path = output / f"donors-{scenario}-{split_seed}-{digest}.npz"
    np.savez(path, keys=np.asarray(keys), rows=rows)
    return path


def _score(scenario: str, model: str, split_seed: int, output: Path) -> float:
    """Balanced accuracy on NeuralBench's held-out participants."""
    model_config = dict(MODELS[model])
    if model == "shuffled_topology":
        model_config["donor_rows"] = str(_donor_rows(scenario, split_seed, output))
    experiment = _experiment(scenario, model, model_config, split_seed, output)
    return float(experiment.run()["test/bal_acc"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--split-seeds", type=int, default=5)
    args = parser.parse_args(argv)
    if args.split_seeds < 1:
        parser.error("at least one split seed required")
    output = args.output_dir.resolve()
    _configure(output)
    sys.path[:0] = [str(ROOT), str(HERE)]
    import planted_study  # registers the made-up study with NeuralSet
    import topology_baseline  # noqa: F401  registers TopologyCovTsLR

    report: dict = {"data": "made-up", "metric": "test balanced accuracy", "scientific_pass": False,
                    "split_seeds": args.split_seeds, "scenarios": {}}
    for scenario in planted_study.STUDIES:
        scores = {m: [_score(scenario, m, seed, output) for seed in range(args.split_seeds)] for m in MODELS}
        gain = np.subtract(scores["with_topology"], scores["baseline"])
        report["scenarios"][scenario] = {
            "scores": scores,
            "mean": {m: float(np.mean(v)) for m, v in scores.items()},
            "gain_over_baseline_per_split": [float(g) for g in gain],
        }
    text = json.dumps(report, indent=2, sort_keys=True)
    (output / "report.json").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
