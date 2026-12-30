"""Print the synthetic audit as JSON; never load or write datasets."""

import json

from .geometry import synthetic_report


if __name__ == "__main__":
    print(json.dumps(synthetic_report(), indent=2, sort_keys=True, allow_nan=False))
