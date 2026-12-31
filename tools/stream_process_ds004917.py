#!/usr/bin/env python3
"""Stream-process ds004917 (parietal-inhibition TMS-EEG) with bounded parallelism.

Dedicated runner: ds004917's unit of analysis is not a fixed-interval window
but a TMS-pulse-locked evoked response per stimulation site, computed by
`sciencer_d/btc_icft/level_m/ds004917_pcist_real.py::compute_pcist_by_site`
into real PCIst (Comolatti et al. 2019). No generic windower fits that shape,
and no existing tool wraps that library function -- this is that wrapper.

Why a bespoke pool instead of `tools/streaming/base_runner.run_streaming_loop`
(used by every other streamer): that loop is strictly sequential, and
ds004917 is the compute-heavy dataset (each subject: read a ~1.3 GB
BrainVision recording, bandpass-filter it, trial-average 80 pulses x 3 sites,
run PCIst). With 4 cores / ~15 GB RAM and one subject peaking ~5 GB, running
TWO subjects concurrently roughly halves the ~53-subject wall-clock at safe
memory headroom. The parent process owns the manifest and resume logic
entirely; each worker only syncs -> computes -> deletes its OWN subject's raw
files, so there is no cross-process manifest contention (workers return
results; the parent checkpoints). Peak disk stays at ~2 subjects' raw at once.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.streaming import base_runner, legacy_duration  # noqa: E402

_DATASET_ID = "ds004917"
_BUCKET = "openneuro.org"
# Must match build_evoked_response's default epoch, in recording seconds.
_MIN_EPOCH_SECONDS = 0.4 + 0.3


def _check_pulse_prefix(subject_root: Path, subject: str, duration: float) -> set[str]:
    """Check the complete extraction epochs against the requested recording prefix."""
    from data.bids_ingest import discover_bids_eeg
    from sciencer_d.btc_icft.level_m import ds004917_pcist_real as builder

    records = [r for r in discover_bids_eeg(str(subject_root.parent))
               if r.subject_id == subject and r.is_eeg_candidate and r.task_label == "pdm"]
    if not records:
        raise ValueError("fail-closed: ds004917 has no matching recordings")
    sources = {str(rec.path) for rec in records}
    if len(sources) != len(records):
        raise ValueError("fail-closed: ds004917 duplicate recording")
    for rec in records:
        if Path(rec.path).suffix.lower() != ".vhdr":
            raise ValueError("fail-closed: ds004917 bounded streaming requires BrainVision")
        events = builder._events_tsv_path(rec.path)
        count = 0
        with events.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            columns = tuple(builder._SITE_COLUMNS.values())
            if not {"onset", "value", *columns} <= set(reader.fieldnames or ()):
                raise ValueError("fail-closed: ds004917 missing pulse event columns")
            for row in reader:
                if row.get("value") != builder._TMS_PULSE_VALUE:
                    continue
                if [row.get(col) for col in columns].count("1") != 1:
                    raise ValueError("fail-closed: ds004917 ambiguous pulse site")
                try:
                    onset = float(row["onset"])
                except (ValueError, TypeError) as exc:
                    raise ValueError("fail-closed: ds004917 invalid pulse onset") from exc
                # build_evoked_response defaults to 0.4 s pre and 0.3 s post.
                if not math.isfinite(onset) or onset < 0.4 or onset + 0.3 > duration:
                    raise ValueError("fail-closed: ds004917 pulse window exceeds requested prefix")
                count += 1
        if not count:
            raise ValueError("fail-closed: ds004917 has no pulse events")
    return sources
def _process_one_subject(subject: str, work_root: str, min_trials: int, max_channels: int, keep_raw: bool,
                         allow_network: bool = False, required_duration_seconds: float | None = None,
                         max_transfer_bytes: int | None = None) -> dict:
    """Worker: sync one subject's raw, compute PCIst-by-site, delete raw.

    Runs in a separate process (ProcessPoolExecutor). Returns a plain-dict
    result the parent serializes into the manifest and per-subject JSON. Any
    exception propagates to the parent's future, which records it in
    `failed_subjects` without killing the pool. A recording that could not be
    read is raised here, so the subject is retried on the next run.
    """
    from sciencer_d.btc_icft.level_m.ds004917_pcist_real import compute_pcist_by_site

    base_runner.require_network_opt_in(allow_network, "_process_one_subject()")
    duration = legacy_duration.require_duration(required_duration_seconds, _MIN_EPOCH_SECONDS)
    if type(max_transfer_bytes) is not int or max_transfer_bytes <= 0:
        raise base_runner.StreamConfigurationError("fail-closed: positive max_transfer_bytes required")
    if not isinstance(subject, str) or not re.fullmatch(r"sub-[A-Za-z0-9]+", subject):
        raise ValueError("fail-closed: invalid BIDS subject")
    work_path = Path(work_root)
    subject_dir = work_path / subject
    # The worker may delete only the directory it created for this invocation.
    subject_dir.mkdir(parents=True, exist_ok=False)
    try:
        base_runner.sync_s3_subject(_BUCKET, _DATASET_ID, subject, work_path,
                                    required_duration_seconds=duration, allow_network=allow_network,
                                    eeg_task="pdm", max_transfer_bytes=max_transfer_bytes)
        expected_sources = _check_pulse_prefix(subject_dir, subject, duration)
        rows = compute_pcist_by_site(
            str(work_path), subject_filter=subject,
            max_channels=max_channels, min_trials=min_trials,
        )
        unreadable = [row for row in rows if row.get("read_error")]
        if unreadable:
            # A broken download must stay retryable, so none of this subject's
            # rows are kept and the parent records it as failed.
            raise RuntimeError(f"{unreadable[0]['source_file']}: {unreadable[0]['warnings'][-1]}")
        # The builder also returns rows for insufficient trials and failed PCIst
        # calculations. Those rows must not be checkpointed as completed work.
        if not rows:
            raise RuntimeError("fail-closed: ds004917 returned no site rows")
        sites_by_file = {}
        for row in rows:
            value = row.get("pcist")
            n_trials = row.get("n_trials")
            source = row.get("source_file")
            site = row.get("site")
            if (type(value) not in (int, float) or not math.isfinite(value) or value < 0
                    or type(n_trials) is not int or n_trials < min_trials
                    or not isinstance(source, str) or not source or site not in {"ips", "ppc", "vertex"}
                    or row.get("subject_id") != subject):
                raise RuntimeError("fail-closed: ds004917 invalid or incomplete site output")
            seen = sites_by_file.setdefault(source, set())
            if site in seen:
                raise RuntimeError("fail-closed: ds004917 duplicate site output")
            seen.add(site)
        if any(sites != {"ips", "ppc", "vertex"} for sites in sites_by_file.values()):
            raise RuntimeError("fail-closed: ds004917 missing site output")
        if set(sites_by_file) != expected_sources:
            raise RuntimeError("fail-closed: ds004917 recording output roster differs from preflight")
        return {"subject": subject, "rows": rows}
    finally:
        if not keep_raw:
            shutil.rmtree(subject_dir, ignore_errors=True)


def run(
    out_dir: str, work_root: str,
    min_trials: int = 5, max_channels: int = 16, workers: int = 2,
    limit: int | None = None, subjects: list[str] | None = None, keep_raw: bool = False,
    allow_network: bool = False, *, required_duration_seconds: float | None = None,
    max_transfer_bytes: int | None = None,
) -> int:
    base_runner.require_network_opt_in(allow_network, "run()")
    duration = legacy_duration.require_duration(required_duration_seconds, _MIN_EPOCH_SECONDS)
    if type(max_transfer_bytes) is not int or max_transfer_bytes <= 0:
        raise base_runner.StreamConfigurationError("fail-closed: positive max_transfer_bytes required")
    if subjects is not None and (any(not isinstance(s, str) or not re.fullmatch(r"sub-[A-Za-z0-9]+", s)
                                     for s in subjects) or len(set(subjects)) != len(subjects)):
        raise ValueError("fail-closed: invalid or duplicate BIDS subjects")
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    work_path = Path(work_root)
    work_path.mkdir(parents=True, exist_ok=True)
    manifest_path = out_path / "manifest.json"
    recovered = base_runner._recover_json_manifest(manifest_path, promote=False)
    if recovered is None and (manifest_path.exists() or manifest_path.with_suffix(".json.tmp").exists()):
        raise ValueError("invalid manifest; use a fresh output directory")
    manifest = dict(recovered) if recovered is not None else {}

    all_subjects = subjects if subjects is not None else base_runner.list_s3_subjects(_BUCKET, f"{_DATASET_ID}/")
    manifest.setdefault("processed_subjects", {})
    manifest.setdefault("failed_subjects", {})
    record_request = {"source": "tools/stream_process_ds004917.py", "dataset_id": _DATASET_ID,
                      "data_mode": "openneuro", "params": {"required_duration_seconds": duration,
                      "max_transfer_bytes": max_transfer_bytes,
                      "min_trials": min_trials, "max_channels": max_channels, "limit": limit, "subjects": subjects}}
    base_runner._bind_run_request(manifest, record_request, loop_kind="streaming", work_ids=all_subjects)
    base_runner._validate_existing_run_record(out_path, recovered, record_request)
    todo = [s for s in all_subjects if base_runner._has_error(manifest["processed_subjects"].get(s))]
    if limit:
        todo = todo[:limit]
    # Reserve a disjoint share for each subject in this invocation. No worker
    # may borrow another's share, including on retries within the sync helper.
    subject_budget = max_transfer_bytes // max(1, len(todo))
    if todo and subject_budget <= 0:
        raise base_runner.StreamConfigurationError("fail-closed: transfer budget cannot cover requested subjects")
    base_runner.save_manifest(manifest_path, manifest)
    print(f"{len(all_subjects)} subjects total, {len(todo)} to process this run ({workers} workers).")

    def record(finished: bool) -> None:
        base_runner.write_run_record(
            out_path, all_subjects, manifest["processed_subjects"], manifest["failed_subjects"],
            this_run=len(todo), source="tools/stream_process_ds004917.py", dataset_id=_DATASET_ID,
            data_mode="openneuro", finished=finished,
            params=record_request["params"], request_binding=manifest.get("run_request_binding"),
        )

    record(finished=False)
    all_rows: list[dict] = []
    # Preserve rows already written on a resumed run.
    rows_path = out_path / "pcist_by_site.jsonl"
    if rows_path.exists():
        all_rows = [json.loads(line) for line in rows_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    with ProcessPoolExecutor(max_workers=workers) as ex:
        futures = {
            ex.submit(_process_one_subject, s, work_root, min_trials, max_channels, keep_raw, allow_network, duration, subject_budget): s
            for s in todo
        }
        for fut in as_completed(futures):
            subject = futures[fut]
            try:
                result = fut.result()
                rows = result["rows"]
                manifest["processed_subjects"][subject] = {"n_site_rows": len(rows)}
                manifest["failed_subjects"].pop(subject, None)
                all_rows.extend(rows)
                with rows_path.open("a", encoding="utf-8") as f:
                    for r in rows:
                        f.write(json.dumps(r, default=str) + "\n")
                print(f"  done: {subject} ({len(rows)} site rows)")
            except (base_runner.StreamConfigurationError, base_runner.NetworkDisabledError):
                raise
            except Exception as e:  # one bad subject shouldn't kill the pool
                print(f"  FAILED: {subject}: {e}", file=sys.stderr)
                manifest["failed_subjects"][subject] = str(e)
            finally:
                base_runner.save_manifest(manifest_path, manifest)

    (out_path / "pcist_by_site.json").write_text(json.dumps(all_rows, indent=2, default=str), encoding="utf-8")
    record(finished=True)
    print(f"Wrote {len(all_rows)} total site rows across "
          f"{len(manifest['processed_subjects'])} subjects "
          f"({len(manifest['failed_subjects'])} failed).")
    return 1 if manifest["failed_subjects"] else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default="outputs/btc_icft/ds004917/stream")
    p.add_argument("--work-root", default="data/ds004917")
    p.add_argument("--min-trials", type=int, default=5)
    p.add_argument("--max-channels", type=int, default=16)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--subjects", nargs="*", default=None)
    p.add_argument("--keep-raw", action="store_true")
    p.add_argument("--required-duration-seconds", type=float, required=True,
                   help="Recording-relative BrainVision prefix covering every complete TMS epoch.")
    p.add_argument("--max-transfer-bytes", type=int, required=True,
                   help="Maximum planned object payload bytes across this invocation, including retry reservations.")
    p.add_argument("--allow-network", action="store_true", help="Permit downloads from the OpenNeuro S3 bucket. Without it the run stops before any network access.")
    a = p.parse_args()
    if not a.allow_network:
        p.error("downloads from the OpenNeuro S3 bucket need --allow-network")
    try:
        legacy_duration.require_duration(a.required_duration_seconds, _MIN_EPOCH_SECONDS)
        if a.max_transfer_bytes <= 0:
            raise ValueError("max_transfer_bytes must be positive")
    except ValueError as exc:
        p.error(str(exc))
    return run(
        a.out, a.work_root, a.min_trials, a.max_channels, a.workers,
        a.limit, a.subjects, a.keep_raw,
        allow_network=a.allow_network, required_duration_seconds=a.required_duration_seconds,
        max_transfer_bytes=a.max_transfer_bytes,
    )


if __name__ == "__main__":
    raise SystemExit(main())
