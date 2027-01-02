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

An explicit EEG prefix duration and positive transfer budget are required for
the strict ranged sync. All declared pulse epochs must fit; filtering uses that
prefix, not the full recording, so edge behavior may differ. Existing subject
directories are never reused or deleted.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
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
_CHECKPOINT_SCHEMA = "NTS.DS004917SubjectRows.v2"
_SUBJECT = re.compile(r"sub-[A-Za-z0-9]+\Z")
_SITES = frozenset(("ips", "ppc", "vertex"))
_EVENT_COLUMNS = {"ips": "TMSips", "ppc": "TMSppc", "vertex": "TMSvertex"}


def _subjects_checked(subjects) -> list[str]:
    subjects = list(subjects)
    if any(type(s) is not str or not _SUBJECT.fullmatch(s) for s in subjects):
        raise ValueError("fail-closed: expected safe BIDS subject IDs")
    if len(set(subjects)) != len(subjects):
        raise ValueError("fail-closed: duplicate subject IDs")
    return subjects


def _validated_events(events: Path) -> dict[str, list[float]]:
    """Do not turn absent/malformed event fields into zero observed pulses."""
    onsets: dict[str, list[float]] = {site: [] for site in _EVENT_COLUMNS}
    with events.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t", strict=True)
        fields = reader.fieldnames or []
        required = {"onset", "value", *_EVENT_COLUMNS.values()}
        if len(fields) != len(set(fields)) or not required.issubset(fields):
            raise ValueError(f"fail-closed: invalid TMS event schema: {events}")
        seen = set()
        for row in reader:
            value = row.get("value")
            if None in row or value is None or (value != "n/a" and not re.fullmatch(r"-?[0-9]+", value)):
                raise ValueError(f"fail-closed: invalid TMS event value: {events}")
            if value != "n/a" and str(int(value)) != value:
                raise ValueError(f"fail-closed: noncanonical TMS event value: {events}")
            if value != "10":
                if any(row.get(col) == "1" for col in _EVENT_COLUMNS.values()):
                    raise ValueError(f"fail-closed: TMS site marker without pulse value: {events}")
                continue
            flags = [row.get(col) for col in _EVENT_COLUMNS.values()]
            if any(flag not in ("0", "1") for flag in flags) or flags.count("1") != 1:
                raise ValueError(f"fail-closed: invalid TMS site markers: {events}")
            try:
                onset = float(row["onset"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"fail-closed: invalid TMS onset: {events}") from exc
            if not math.isfinite(onset) or onset < 0 or onset in seen:
                raise ValueError(f"fail-closed: invalid or duplicate TMS onset: {events}")
            seen.add(onset)
            site = next(site for site, col in _EVENT_COLUMNS.items() if row[col] == "1")
            onsets[site].append(onset)
    if not any(onsets.values()):
        raise ValueError(f"fail-closed: no declared TMS pulses: {events}")
    return onsets


def _check_recording_readable(source: str, duration: float) -> None:
    """Read in bounded chunks when the producer would otherwise skip the reader."""
    from sciencer_d.btc_icft.level_m import ds004917_pcist_real as pcist

    raw = None
    try:
        raw = pcist._read_raw_any(source)
        sfreq = float(raw.info["sfreq"])
        if (raw.n_times < 1 or not raw.ch_names or not math.isfinite(sfreq) or sfreq <= 0
                or raw.n_times + 1 < duration * sfreq):
            raise ValueError("empty recording")
        for start in range(0, raw.n_times, 100_000):
            stop = min(start + 100_000, raw.n_times)
            if raw.get_data(start=start, stop=stop).shape != (len(raw.ch_names), stop - start):
                raise ValueError("incomplete recording")
    except (ValueError, OSError) as exc:
        raise RuntimeError(f"could not read recording: {source}: {exc}") from exc
    finally:
        if raw is not None:
            raw.close()


def _check_pulse_prefix(subject_root: Path, subject: str, duration: float,
                        min_trials: int = 5) -> list[str]:
    """Check complete extraction epochs against the requested recording prefix."""
    from data.bids_ingest import discover_bids_eeg
    from sciencer_d.btc_icft.level_m import ds004917_pcist_real as builder

    sources: list[str] = []
    for rec in discover_bids_eeg(str(subject_root.parent)):
        if rec.subject_id != subject or not rec.is_eeg_candidate or rec.task_label != "pdm":
            continue
        if Path(rec.path).suffix.lower() != ".vhdr":
            raise ValueError(f"fail-closed: {subject}: bounded streaming requires BrainVision .vhdr recordings")
        source = str(Path(rec.path).resolve())
        if source in sources:
            raise ValueError(f"fail-closed: {subject}: duplicate recording")
        sources.append(source)
        events = builder._events_tsv_path(rec.path)
        if not events.is_file():
            raise ValueError(f"fail-closed: {subject}: missing events for {rec.path}")
        onsets_by_site = _validated_events(events)
        for onsets in onsets_by_site.values():
            # build_evoked_response defaults to 0.4 s pre and 0.3 s post.
            if any(not math.isfinite(t) or t < 0.4 or t + 0.3 > duration for t in onsets):
                raise ValueError(f"fail-closed: {subject}: pulse epoch exceeds requested prefix")
        # The producer opens the recording only when a site has enough
        # declared pulses. Otherwise verify it here before checkpointing.
        if all(len(onsets) < min_trials for onsets in onsets_by_site.values()):
            _check_recording_readable(source, duration)
    if not sources:
        raise ValueError(f"fail-closed: {subject}: no matching task-pdm recordings")
    return sorted(sources)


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
    _subjects_checked([subject])
    duration = legacy_duration.require_duration(required_duration_seconds, _MIN_EPOCH_SECONDS)
    if type(max_transfer_bytes) is not int or max_transfer_bytes <= 0:
        raise base_runner.StreamConfigurationError("fail-closed: positive max_transfer_bytes required")
    work_path = Path(work_root).resolve()
    subject_dir = work_path / subject
    # Reserve a fresh directory. The shared sync may reuse a longer existing
    # file; filtering that file would violate the declared prefix bound.
    # Never remove pre-existing user data or share a subject with another run.
    try:
        subject_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise RuntimeError(
            f"{subject}: existing raw directory {subject_dir}; preserve it and move it "
            "to a separate location manually before retrying"
        ) from exc
    try:
        base_runner.sync_s3_subject(_BUCKET, _DATASET_ID, subject, work_path,
                                    required_duration_seconds=duration, allow_network=allow_network,
                                    eeg_task="pdm", max_transfer_bytes=max_transfer_bytes)
        sources = sorted(_check_pulse_prefix(subject_dir, subject, duration, min_trials))
        rows = compute_pcist_by_site(
            str(work_path), subject_filter=subject,
            max_channels=max_channels, min_trials=min_trials,
        )
        unreadable = [row for row in rows if row.get("read_error")]
        if unreadable:
            # A broken download must stay retryable, so none of this subject's
            # rows are kept and the parent records it as failed.
            raise RuntimeError(f"{unreadable[0]['source_file']}: {unreadable[0]['warnings'][-1]}")
        return {"subject": subject, "source_files": sources, "rows": rows}
    finally:
        if not keep_raw:
            shutil.rmtree(subject_dir, ignore_errors=True)


def _json(value) -> str:
    def encode(obj):
        if isinstance(obj, Path):
            return str(obj)
        raise TypeError(f"unsupported checkpoint value: {type(obj).__name__}")

    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False, default=encode)


def _checked_source(subject: str, work_root: Path, source: object) -> str:
    if type(source) is not str:
        raise ValueError(f"{subject}: source_file required")
    path = Path(source)
    if not path.is_absolute() or path != path.resolve():
        raise ValueError(f"{subject}: source_file must be an absolute canonical path")
    try:
        parts = path.relative_to(work_root.resolve()).parts
    except ValueError as exc:
        raise ValueError(f"{subject}: source_file outside work root") from exc
    name = path.name
    if (len(parts) not in (3, 4) or parts[0] != subject or parts[-2] != "eeg"
            or (len(parts) == 4 and not re.fullmatch(r"ses-[A-Za-z0-9]+", parts[1]))
            or not name.startswith(subject + "_") or not name.endswith("_eeg.vhdr")
            or "task-pdm" not in name.split("_")):
        raise ValueError(f"{subject}: source_file does not match subject/task BrainVision path")
    return str(path)


def _checked_rows(subject: str, rows: object, *, work_root: Path, min_trials: int,
                  source_files: object) -> list[dict]:
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{subject}: expected nonempty site rows")
    if not isinstance(source_files, list) or not source_files:
        raise ValueError(f"{subject}: recording lineage required")
    sources = [_checked_source(subject, work_root, s) for s in source_files]
    if len(set(sources)) != len(sources):
        raise ValueError(f"{subject}: duplicate recording")
    seen = set()
    checked = []
    for row in rows:
        if (not isinstance(row, dict) or row.get("subject_id") != subject
                or type(row.get("site")) is not str or row["site"] not in _SITES):
            raise ValueError(f"{subject}: invalid or misassigned site row")
        # #543 reports unreadable recordings as rows, not exceptions. They
        # remain retryable failures even when n_trials is zero.
        if "read_error" in row:
            if type(row["read_error"]) is not bool:
                raise ValueError(f"{subject}: invalid read_error flag")
            if row["read_error"]:
                raise ValueError(f"{subject}: unreadable recording: {row.get('source_file')} {row.get('warnings')}")
        source = _checked_source(subject, work_root, row.get("source_file"))
        key = (source, row["site"])
        if source not in sources or key in seen:
            raise ValueError(f"{subject}: unknown or duplicate recording/site row")
        seen.add(key)
        n, value, warnings = row.get("n_trials"), row.get("pcist"), row.get("warnings")
        if (type(n) is not int or n < 0 or "pcist" not in row or not isinstance(warnings, list)
                or any(type(w) is not str for w in warnings)):
            raise ValueError(f"{subject}: invalid trial count, value or warnings")
        if any("pcist() failed" in w.lower() for w in warnings):
            raise ValueError(f"{subject}: PCIst computation failed at {row['site']}")
        if value is None:
            allowed = (f"only {n} trials, need >= {min_trials}", f"only {n} usable trials after filtering")
            if n >= min_trials or not any(w in allowed for w in warnings):
                raise ValueError(f"{subject}: missing PCIst without insufficient-trials evidence")
            status = "INSUFFICIENT_TRIALS"
        else:
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0 or n < min_trials:
                raise ValueError(f"{subject}: invalid PCIst value or trial count")
            status = "OK"
        if "status" in row and row["status"] != status:
            raise ValueError(f"{subject}: inconsistent site status")
        checked.append({**row, "source_file": source, "status": status})
    if seen != {(source, site) for source in sources for site in _SITES}:
        raise ValueError(f"{subject}: incomplete recording/site rows (recording output roster differs from preflight)")
    return json.loads(_json(checked))


def _rows_digest(rows: list[dict]) -> str:
    return hashlib.sha256(_json(rows).encode("utf-8")).hexdigest()


def _checkpoint_rows(manifest: dict, subjects: list[str], work_root: Path,
                     min_trials: int) -> dict[str, list[dict]]:
    if manifest.get("ds004917_rows_schema") != _CHECKPOINT_SCHEMA:
        raise ValueError("missing or incompatible ds004917 row checkpoint; use a fresh output directory")
    done, failed = manifest["processed_subjects"], manifest["failed_subjects"]
    if (set(done) | set(failed)) - set(subjects) or set(done) & set(failed):
        raise ValueError("checkpoint subjects disagree with request; use a fresh output directory")
    result = {}
    for subject, entry in done.items():
        if not isinstance(entry, dict) or base_runner._has_error(entry):
            raise ValueError(f"{subject}: invalid row checkpoint")
        rows = _checked_rows(subject, entry.get("rows"), work_root=work_root, min_trials=min_trials,
                             source_files=entry.get("source_files"))
        if (type(entry.get("n_site_rows")) is not int or entry["n_site_rows"] != len(rows)
                or entry.get("rows_sha256") != _rows_digest(rows)):
            raise ValueError(f"{subject}: row checkpoint digest/count mismatch")
        result[subject] = rows
    return result


def _check_exports(out_path: Path, rows_by_subject: dict[str, list[dict]]) -> None:
    """Exports may lag a checkpoint after interruption, but may not contradict it."""
    for name, lines in (("pcist_by_site.jsonl", True), ("pcist_by_site.json", False)):
        path = out_path / name
        if not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8")
            rows = [json.loads(line) for line in text.splitlines()] if lines else json.loads(text)
            if not isinstance(rows, list):
                raise ValueError("expected a row list")
            groups: dict[str, list[dict]] = {}
            for row in rows:
                if not isinstance(row, dict) or row.get("subject_id") not in rows_by_subject:
                    raise ValueError("unknown subject in export")
                groups.setdefault(row["subject_id"], []).append(row)
            if any(_json(rows) != _json(rows_by_subject[s]) for s, rows in groups.items()):
                raise ValueError("export differs from checkpoint")
        except (OSError, ValueError, TypeError) as exc:
            raise ValueError(f"inconsistent {name}; use a fresh output directory: {exc}") from exc


def _atomic_text(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def _write_exports(out_path: Path, rows_by_subject: dict[str, list[dict]]) -> None:
    rows = [row for subject in sorted(rows_by_subject) for row in rows_by_subject[subject]]
    _atomic_text(out_path / "pcist_by_site.jsonl", "".join(_json(row) + "\n" for row in rows))
    _atomic_text(out_path / "pcist_by_site.json", json.dumps(rows, indent=2, sort_keys=True,
                 ensure_ascii=False, allow_nan=False) + "\n")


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
    if any(type(v) is not int or v < 1 for v in (min_trials, max_channels, workers)):
        raise ValueError("min_trials, max_channels and workers must be positive integers")
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("limit must be a positive integer or None")
    requested = None if subjects is None else _subjects_checked(subjects)
    all_subjects = _subjects_checked(requested if requested is not None else
                                     base_runner.list_s3_subjects(_BUCKET, f"{_DATASET_ID}/"))
    if not all_subjects:
        raise ValueError("at least one subject is required")
    out_path = Path(out_dir)
    # source_file in each result includes the local recording path. Bind the
    # resolved root as well as processing parameters to avoid mixed provenance.
    work_path = Path(work_root).resolve()
    manifest_path = out_path / "manifest.json"
    recovered = base_runner._recover_json_manifest(manifest_path, promote=False)
    if recovered is None and (manifest_path.exists() or manifest_path.with_suffix(".json.tmp").exists()):
        raise ValueError("invalid manifest; use a fresh output directory")
    exports_exist = any((out_path / name).exists() for name in ("pcist_by_site.jsonl", "pcist_by_site.json"))
    if recovered is None and exports_exist:
        raise ValueError("exports without a manifest; use a fresh output directory")
    manifest = dict(recovered) if recovered is not None else {}
    manifest.setdefault("processed_subjects", {})
    manifest.setdefault("failed_subjects", {})
    request = dict(
        source="tools/stream_process_ds004917.py",
        dataset_id=_DATASET_ID,
        data_mode="openneuro",
        params={
            "required_duration_seconds": duration,
            "max_transfer_bytes": max_transfer_bytes,
            "min_trials": min_trials,
            "max_channels": max_channels,
            "limit": limit,
            "subjects": None if requested is None else sorted(requested),
            "work_root": str(work_path),
            "coverage_policy": "all_pulse_epochs_in_bounded_recording_v1",
            "filter_scope": "bounded_brainvision_prefix_v1",
        },
    )
    # Check the recovered manifest before binding can add an identity to it.
    base_runner._validate_existing_run_record(out_path, recovered, request)
    base_runner._bind_run_request(manifest, request, loop_kind="ds004917_pcist_pool", work_ids=all_subjects)
    if manifest.get("processed"):
        raise ValueError("incompatible manifest; use a fresh output directory")
    if "ds004917_rows_schema" not in manifest and not (
            manifest["processed_subjects"] or manifest["failed_subjects"] or exports_exist):
        manifest["ds004917_rows_schema"] = _CHECKPOINT_SCHEMA
    rows_by_subject = _checkpoint_rows(manifest, all_subjects, work_path, min_trials)
    _check_exports(out_path, rows_by_subject)

    todo = [s for s in all_subjects if s not in manifest["processed_subjects"]]
    if limit is not None:
        todo = todo[:limit]
    # Reserve a disjoint share for each subject in this invocation. No worker
    # may borrow another's share, including on retries within the sync helper.
    subject_budget = max_transfer_bytes // max(1, len(todo))
    if todo and subject_budget <= 0:
        raise base_runner.StreamConfigurationError("fail-closed: transfer budget cannot cover requested subjects")
    print(f"{len(all_subjects)} subjects total, {len(todo)} to process this run ({workers} workers).")

    def record(finished: bool) -> None:
        base_runner.write_run_record(
            out_path, all_subjects, manifest["processed_subjects"], manifest["failed_subjects"],
            this_run=len(todo), finished=finished, request_binding=manifest["run_request_binding"], **request,
        )

    # The manifest is authoritative. Exports are atomic, reconstructible views;
    # an interruption between these writes is reconciled on the next run.
    base_runner.save_manifest(manifest_path, manifest)
    record(finished=False)
    _write_exports(out_path, rows_by_subject)
    if todo:
        work_path.mkdir(parents=True, exist_ok=True)
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futures = {
                ex.submit(_process_one_subject, s, str(work_path), min_trials, max_channels,
                          keep_raw, allow_network, duration, subject_budget): s
                for s in todo
            }
            for fut in as_completed(futures):
                subject = futures[fut]
                try:
                    result = fut.result()
                    if not isinstance(result, dict) or result.get("subject") != subject:
                        raise ValueError("worker returned a different subject")
                    source_files = result.get("source_files")
                    rows = _checked_rows(subject, result.get("rows"), work_root=work_path,
                                         min_trials=min_trials, source_files=source_files)
                except (base_runner.StreamConfigurationError, base_runner.NetworkDisabledError):
                    raise
                except Exception as e:  # one bad subject shouldn't kill the pool
                    print(f"  FAILED: {subject}: {e}", file=sys.stderr)
                    manifest["failed_subjects"][subject] = str(e)
                else:
                    manifest["processed_subjects"][subject] = {
                        "n_site_rows": len(rows), "rows_sha256": _rows_digest(rows), "rows": rows,
                        "source_files": sorted(_checked_source(subject, work_path, s) for s in source_files),
                    }
                    manifest["failed_subjects"].pop(subject, None)
                    rows_by_subject[subject] = rows
                    print(f"  done: {subject} ({len(rows)} site rows)")
                # Never classify a checkpoint/export write failure as a subject failure.
                base_runner.save_manifest(manifest_path, manifest)
                _write_exports(out_path, rows_by_subject)

    record(finished=True)
    print(f"Wrote {sum(map(len, rows_by_subject.values()))} total site rows across "
          f"{len(manifest['processed_subjects'])} subjects "
          f"({len(manifest['failed_subjects'])} failed).")
    # A deliberately limited run may be incomplete without failing. Recorded
    # subject failures, including failures from a prior checkpoint, must not
    # be reported as success to shell automation.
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
    p.add_argument("--allow-network", action="store_true",
                   help="Permit downloads from the OpenNeuro S3 bucket. Without it the run stops before any network access.")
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
