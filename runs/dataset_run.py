"""One ``RunRecord.json`` for each dataset script run.

The record is run accounting: what ran, with which settings, over how many
subjects and how many failed. It carries no verdict and no empirical claim.
It is written into the run's output folder and replaced by the next run there.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Optional

from runs.run_record import RunRecordV1

FILENAME = "RunRecord.json"


def write_dataset_run(
    out_dir: str | Path,
    *,
    source: str,
    dataset_id: str,
    data_mode: str,
    params: Mapping[str, Any],
    attempted: int,
    succeeded: int,
    status: Optional[str] = None,
    artifacts: Optional[Mapping[str, str]] = None,
) -> Path:
    """Write the record for one run and return its path.

    ``params`` are the settings that define the run, without output or cache
    folders, so the same request gives the same ``run_id``.
    """
    failed = attempted - succeeded
    if status is None:
        if not attempted:
            status = "nothing_to_do"
        elif not failed:
            status = "completed"
        else:
            status = "completed_with_failures" if succeeded else "failed"
    settings = json.loads(json.dumps(dict(params), sort_keys=True, default=str))
    identity = json.dumps({"source": source, "dataset_id": dataset_id, "params": settings},
                          sort_keys=True, separators=(",", ":"))
    record = RunRecordV1.make(
        hashlib.sha256(identity.encode()).hexdigest()[:16],
        "dataset",
        data_mode=data_mode,
        dataset_id=dataset_id,
        source=source,
        metrics={"status": status, "attempted": attempted, "succeeded": succeeded,
                 "failed": failed, "params": settings},
        artifacts=dict(artifacts or {}),
        evidence_class="dataset_run_unvalidated",
        run_mode="dataset_script",
        metrics_are_empirical=False,
        scientific_pass=False,
        metric_kind="run_accounting",
    )
    return record.write_json(Path(out_dir) / FILENAME)
