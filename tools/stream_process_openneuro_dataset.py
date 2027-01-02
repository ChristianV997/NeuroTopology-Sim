#!/usr/bin/env python3
"""Stream-process an OpenNeuro BIDS dataset one subject at a time.

For each subject: sync its raw files from the OpenNeuro S3 bucket, run the real
signal-derived Level M + Level T extraction against it, append the resulting
per-window feature rows to a persistent per-subject CSV feature store, then
delete the subject's raw files before moving to the next subject.

This keeps peak local disk usage to ~1 subject's raw files (a few GB) regardless
of total dataset size -- DS005620 alone is 83GB across 21 subjects, well beyond
what fits alongside everything else on a constrained disk budget. A
`manifest.json` in the output directory tracks which subjects are already
processed (and which failed, with the error), so an interrupted run resumes
without re-downloading or re-processing anything already done.

Dataset-agnostic and registry-driven: every dataset listed in
configs/btc_icft/dataset_onboarding_registry.json is streamable with ZERO
per-dataset Python code here. A single generic per-subject processor
(`process_subject_generic`) resolves the dataset's task-to-state map and window
params from the registry; the topology step is already dataset-agnostic. To
onboard a new OpenNeuro EEG dataset of the "simple task-to-state map" shape, add
a registry entry (discover its real task labels with
`tools/discover_openneuro_tasks.py`) -- no new module needed. An unregistered
dataset id exits with a clear error listing the registered ids rather than
silently doing nothing. (ds001787 is intentionally NOT registered here: its
dual-mode/behavioral-file processing has its own dedicated streaming tool,
tools/stream_process_ds001787.py -- see tools/streaming/base_runner.py.)

Downloads from the OpenNeuro S3 bucket run only with --allow-network; without it
the run exits before any network access.

Usage:
    python tools/stream_process_openneuro_dataset.py --dataset-id ds005620 \\
        --allow-network --out outputs/btc_icft/ds005620/stream --work-root data/ds005620

    # Bound how much a single invocation does (e.g. for an overnight run with a
    # hard stop time) -- resuming later just re-runs the same command:
    python tools/stream_process_openneuro_dataset.py --limit 5 --allow-network
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import math
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.streaming import base_runner

_BUCKET = "openneuro.org"


@contextmanager
def _output_owner(out_path: Path):
    """Reserve the output root. Stale locks require explicit manual inspection."""
    out_path.mkdir(parents=True, exist_ok=True)
    lock = out_path / ".generic-stream-owner"
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise RuntimeError("output root already owned; inspect lock before retrying") from exc
    try:
        yield
    finally:
        # Never recursively remove anything, including unexpected lock contents.
        lock.rmdir()


@dataclass(frozen=True)
class GenericStreamPlan:
    """One run's fixed, zero-origin window and transfer contract."""

    window_seconds: float
    max_windows_per_file: int
    max_channels: int
    required_duration_seconds: float

    @classmethod
    def create(cls, window_seconds: float, max_windows_per_file: int, max_channels: int) -> GenericStreamPlan:
        if (type(window_seconds) not in (int, float) or type(max_windows_per_file) is not int
                or type(max_channels) is not int or max_windows_per_file <= 0 or max_channels <= 0):
            raise ValueError("window_seconds, max_windows_per_file and max_channels must be positive numbers "
                             "(counts must be integers)")
        try:
            seconds = float(window_seconds)
            # The actual planner uses w_end = (idx + 1) * window_seconds,
            # not a count of windows across all recordings or subjects.
            end = max_windows_per_file * seconds
            valid = math.isfinite(seconds) and seconds > 0 and math.isfinite(end) and end > 0
        except OverflowError:
            valid = False
        if not valid:
            raise ValueError("window_seconds and the resulting prefix duration must be finite and positive")
        return cls(seconds, max_windows_per_file, max_channels, end)


def list_s3_subjects(openneuro_id: str) -> list[str]:
    """List subject prefixes for a dataset via unsigned S3 listing."""
    return base_runner.list_s3_subjects(_BUCKET, f"{openneuro_id}/")


def sync_subject(openneuro_id: str, subject: str, dest_root: Path, *,
                 required_duration_seconds: float | None = None, allow_network: bool = False) -> Path:
    return base_runner.sync_s3_subject(
        _BUCKET, openneuro_id, subject, dest_root,
        required_duration_seconds=required_duration_seconds, allow_network=allow_network,
    )


def sync_dataset_metadata(openneuro_id: str, dest_root: Path, *, allow_network: bool = False) -> None:
    """Top-level BIDS files needed for inspection (participants.tsv etc), synced once."""
    base_runner.sync_s3_dataset_metadata(_BUCKET, openneuro_id, dest_root, allow_network=allow_network)


def _write_rows_csv(path: Path, rows: list[dict]) -> None:
    base_runner.write_rows_csv(path, rows)


def _result_has_error(result: object) -> bool:
    """Extend the shared work-unit check to errors inside result sequences."""
    if base_runner._has_error(result):
        return True

    def sequence_failure(value: object) -> bool:
        if isinstance(value, dict):
            return (bool(value) and not base_runner._is_valid_work_unit(value)
                    or any(sequence_failure(v) for v in value.values()))
        if isinstance(value, (list, tuple)):
            return any(sequence_failure(v) for v in value)
        return False

    return sequence_failure(result)


def process_subject_generic(
    dataset_id: str,
    subject_root: Path, subject: str, out_dir: Path,
    window_seconds: float, max_windows_per_file: int, max_channels: int,
) -> dict:
    """Run real Level M + Level T for one subject of ANY registered dataset;
    write per-subject CSVs.

    This single generic processor replaced three byte-identical
    `process_ds{05620,03969,03816}_subject` functions that differed only in which
    dataset's `_windows_real`/`_real_topology` module they imported -- that
    coupling is now expressed as a `dataset_id` string resolved through the
    onboarding registry (`generic_windows_real.build_and_extract_real_windows`),
    and the topology step (`compute_real_topology_for_window`) was already
    dataset-agnostic. A newly registered dataset is streamable immediately with
    no new Python code here.

    `subject_root` is `<dataset_root>/<subject>` (where sync_subject placed this
    subject's files); `build_and_extract_real_windows` needs the DATASET root
    (mne_bids misparses a root that looks like a subject directory itself), so we
    pass its parent and filter to this subject via `subject_filter`.
    """
    from sciencer_d.btc_icft.level_m.generic_windows_real import build_and_extract_real_windows
    from sciencer_d.btc_icft.level_t.base_real_topology import (
        _is_eligible_topology_row, compute_real_topology_for_window,
    )

    m_rows = build_and_extract_real_windows(
        dataset_id, str(subject_root.parent), window_seconds=window_seconds,
        max_windows_per_file=max_windows_per_file, max_channels=max_channels,
        subject_filter=subject,
    )
    m_dicts = [asdict(r) for r in m_rows]
    if not m_dicts or any(
        any(row.get(key) is None for key in ("spectral_power_proxy", "entropy_proxy", "lzc_proxy", "artifact_score"))
        or any("window skipped:" in str(w) for w in row.get("warnings", []))
        for row in m_dicts
    ):
        raise ValueError("missing or unreadable feature windows; subject not completed")
    t_rows = [compute_real_topology_for_window(row, max_channels=max_channels) for row in m_dicts]
    if any(not _is_eligible_topology_row(row) for row in t_rows):
        raise ValueError("invalid topology windows; subject not completed")
    t_dicts = [asdict(r) for r in t_rows]
    _write_rows_csv(out_dir / f"{subject}_features_m.csv", m_dicts)
    _write_rows_csv(out_dir / f"{subject}_features_t.csv", t_dicts)

    return {"n_m_rows": len(m_dicts), "n_t_rows": len(t_dicts)}


def _make_dataset_processors() -> dict:
    """Build the {dataset_id: processor} map from the onboarding registry.

    Every registered dataset gets the same generic processor with its dataset_id
    pre-bound. Still a plain mutable dict, so tests can inject a fake processor
    via `monkeypatch.setitem(DATASET_PROCESSORS, "fake_ds", ...)`.
    """
    from functools import partial

    from sciencer_d.btc_icft.datasets.onboarding_registry import registered_dataset_ids

    return {
        ds_id: partial(process_subject_generic, ds_id)
        for ds_id in registered_dataset_ids()
    }


DATASET_PROCESSORS = _make_dataset_processors()


def load_manifest(path: Path) -> dict:
    return base_runner.load_manifest(path)


def save_manifest(path: Path, manifest: dict) -> None:
    base_runner.save_manifest(path, manifest)


def run(
    openneuro_id: str,
    out_dir: str,
    work_root: str,
    window_seconds: float = 4.0,
    max_windows_per_file: int = 5,
    max_channels: int = 8,
    limit: int | None = None,
    subjects: list[str] | None = None,
    keep_raw: bool = False,
    allow_network: bool = False,
) -> int:
    if openneuro_id not in DATASET_PROCESSORS:
        print(
            f"Dataset {openneuro_id!r} is not registered for streaming. "
            f"Registered: {sorted(DATASET_PROCESSORS)}. Add an entry to "
            f"configs/btc_icft/dataset_onboarding_registry.json to onboard it "
            f"(discover its real task labels with tools/discover_openneuro_tasks.py).",
            file=sys.stderr,
        )
        return 2

    base_runner.require_network_opt_in(allow_network, f"run({openneuro_id!r})")
    plan = GenericStreamPlan.create(window_seconds, max_windows_per_file, max_channels)
    out_path = Path(out_dir)
    work_path = Path(work_root)
    with _output_owner(out_path):
        record = {
            "source": "tools/stream_process_openneuro_dataset.py", "dataset_id": openneuro_id, "data_mode": "openneuro",
            "params": {**asdict(plan), "window_plan": "fixed_zero_origin_v1", "limit": limit, "subjects": subjects},
        }
        return _run_owned(openneuro_id, out_path, work_path, plan, limit, subjects, keep_raw, allow_network,
                          record=record)


def _run_owned(openneuro_id, out_path, work_path, plan, limit, subjects, keep_raw, allow_network, *, record):
    # The resolved roster is bound separately as sorted work IDs. Selection
    # mode and order describe this invocation, not the processing identity.
    all_subjects = list(subjects) if subjects is not None else list(list_s3_subjects(openneuro_id))
    binding_record = {**record, "params": {**record["params"], "subjects": None}}
    legacy_binding_subjects = None
    manifest_path = out_path / "manifest.json"
    previous = base_runner._recover_json_manifest(manifest_path, promote=False)
    if previous is None and (manifest_path.exists() or manifest_path.with_suffix(".json.tmp").exists()):
        raise ValueError("invalid manifest; use a fresh output directory")
    if previous is not None:
        try:
            base_runner._bind_run_request(dict(previous), binding_record, loop_kind="streaming", work_ids=all_subjects)
        except ValueError as canonical_error:
            # Older bound runs included the original subjects declaration.
            # Reuse it only if it reproduces the existing binding; never rewrite
            # the binding or infer membership from the run record alone.
            from runs.dataset_run import FILENAME, FOLDER
            prior = base_runner._read_json_object(out_path / FOLDER / FILENAME) or {}
            metrics = prior.get("metrics")
            params = metrics.get("params") if isinstance(metrics, dict) else None
            if "stream_subject_binding_v1" in previous:
                legacy_subjects = previous["stream_subject_binding_v1"]
            elif isinstance(params, dict) and "subjects" in params:
                legacy_subjects = params["subjects"]
            else:
                raise canonical_error
            if not isinstance(legacy_subjects, list):
                raise canonical_error
            legacy = {**record, "params": {**record["params"], "subjects": legacy_subjects}}
            try:
                base_runner._bind_run_request(dict(previous), legacy, loop_kind="streaming", work_ids=all_subjects)
            except ValueError:
                raise canonical_error
            binding_record = legacy
            legacy_binding_subjects = legacy_subjects
        base_runner._validate_existing_run_record(out_path, previous, record)
        # Older checkpoints may contain nested sequence failures that the
        # shared runner's dict-only predicate would otherwise skip. Requeue
        # only after validating the original request and run record.
        processed = previous.get("processed_subjects", {})
        invalid = [subject for subject, result in processed.items() if _result_has_error(result)]
        if invalid:
            repaired = dict(previous)
            repaired["processed_subjects"] = dict(processed)
            repaired["failed_subjects"] = dict(previous.get("failed_subjects", {}))
            for subject in invalid:
                del repaired["processed_subjects"][subject]
                repaired["failed_subjects"][subject] = "checkpoint contains failed or incomplete processor result"
            base_runner.save_manifest(manifest_path, repaired)
    else:
        base_runner._bind_run_request({}, binding_record, loop_kind="streaming", work_ids=all_subjects)
        base_runner._validate_existing_run_record(out_path, None, record)
    work_path.mkdir(parents=True, exist_ok=True)

    if not any(work_path.glob("*.tsv")):
        print("Syncing dataset-level metadata...")
        sync_dataset_metadata(openneuro_id, work_path, allow_network=allow_network)

    processor = DATASET_PROCESSORS[openneuro_id]
    def _sync(subject: str, work_path: Path) -> Path:
        return sync_subject(openneuro_id, subject, work_path,
                            required_duration_seconds=plan.required_duration_seconds, allow_network=allow_network)

    def _process(subject_root: Path, subject: str, out_path: Path) -> dict:
        result = processor(subject_root, subject, out_path, plan.window_seconds,
                           plan.max_windows_per_file, plan.max_channels)
        if _result_has_error(result):
            raise ValueError("processor returned a failed or incomplete result")
        return result

    manifest = base_runner.run_streaming_loop(
        all_subjects, out_path, work_path, _sync, _process, limit=limit, keep_raw=keep_raw,
        record=record, binding_record=binding_record, legacy_binding_subjects=legacy_binding_subjects,
    )
    return 1 if manifest["failed_subjects"] else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dataset-id", default="ds005620", help="OpenNeuro accession, e.g. ds005620")
    p.add_argument("--out", default="outputs/btc_icft/ds005620/stream")
    p.add_argument("--work-root", default="data/ds005620")
    p.add_argument("--window-seconds", type=float, default=4.0)
    p.add_argument("--max-windows-per-file", type=int, default=5)
    p.add_argument("--max-channels", type=int, default=8)
    p.add_argument("--limit", type=int, default=None, help="Max subjects to process this run")
    p.add_argument("--subjects", nargs="*", default=None, help="Explicit subject list (else discover via S3)")
    p.add_argument("--keep-raw", action="store_true", help="Do not delete raw files after processing (debug only)")
    p.add_argument("--allow-network", action="store_true", help="Permit downloads from the OpenNeuro S3 bucket. Without it the run stops before any network access.")
    a = p.parse_args()
    if not a.allow_network:
        p.error("downloads from the OpenNeuro S3 bucket need --allow-network")
    try:
        GenericStreamPlan.create(a.window_seconds, a.max_windows_per_file, a.max_channels)
    except ValueError as exc:
        p.error(str(exc))
    return run(
        a.dataset_id, a.out, a.work_root, a.window_seconds,
        a.max_windows_per_file, a.max_channels, a.limit, a.subjects, a.keep_raw,
        allow_network=a.allow_network,
    )


if __name__ == "__main__":
    raise SystemExit(main())
