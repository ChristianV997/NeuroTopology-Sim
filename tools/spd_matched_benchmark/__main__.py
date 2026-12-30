"""Print the deterministic synthetic comparison, without loading data."""

import json

from .benchmark import synthetic_benchmark


if __name__ == "__main__":
    print(json.dumps(synthetic_benchmark(), indent=2, sort_keys=True, allow_nan=False))
