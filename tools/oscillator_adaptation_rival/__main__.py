import argparse
import json

from .experiment import ExperimentConfig, run_experiment


def main():
    parser = argparse.ArgumentParser(description="Synthetic frozen, adaptive and yoked oscillator rival")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    print(json.dumps(run_experiment(ExperimentConfig(seed=args.seed)), allow_nan=False))


if __name__ == "__main__":
    main()
