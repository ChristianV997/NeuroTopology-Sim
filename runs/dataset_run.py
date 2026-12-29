"""One ``RunRecord.json`` for each dataset script run.

The record is run accounting: what ran, with which settings, and where every
subject stands. It carries no verdict and no empirical claim. It goes in its own
``dataset_run`` folder under the run's output folder, so it never overwrites the
result record that a pipeline or analysis writes there. The next run replaces it.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Optional

from runs.run_record import RunRecordV1

FILENAME = "RunRecord.json"
FOLDER = "dataset_run"


def write_dataset_run(
    out_dir: str | Path,
    *,
    source: str,
    dataset_id: str,
    data_mode: str,
    params: Mapping[str, Any],
    total: int,
    succeeded: int,
    failed: int,
    this_run: Optional[int] = None,
    status: Optional[str] = None,
    artifacts: Optional[Mapping[str, str]] = None,
) -> Path:
    """Write the record for one run and return its path.

    The counts describe every subject the output folder knows about, not only
    this invocation: ``total`` of them, ``succeeded``, ``failed`` and the rest
    not run yet. ``this_run`` is how many this invocation attempted.

    ``params`` are the settings that define the run, without output or cache
    folders, so the same request gives the same ``run_id``.
    """
    not_run = total - succeeded - failed
    if min(succeeded, failed, not_run) < 0:
        raise ValueError("succeeded and failed cannot exceed the total")
    if status is None:
        if not total:
            status = "nothing_to_do"
        elif failed:
            status = "failed" if failed == total else "has_failures"
        else:
            status = "partial" if not_run else "completed"
    settings = json.loads(json.dumps(dict(params), sort_keys=True, default=str))
    identity = json.dumps({"source": source, "dataset_id": dataset_id, "params": settings},
                          sort_keys=True, separators=(",", ":"))
    record = RunRecordV1.make(
        hashlib.sha256(identity.encode()).hexdigest()[:16],
        "dataset",
        data_mode=data_mode,
        dataset_id=dataset_id,
        source=source,
        metrics={"status": status, "total": total, "succeeded": succeeded, "failed": failed,
                 "not_run": not_run, "attempted_this_run": this_run, "params": settings},
        artifacts=dict(artifacts or {}),
        evidence_class="dataset_run_unvalidated",
        run_mode="dataset_script",
        metrics_are_empirical=False,
        scientific_pass=False,
        metric_kind="run_accounting",
    )
    return record.write_json(Path(out_dir) / FOLDER / FILENAME)
