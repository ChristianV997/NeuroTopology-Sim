"""Shared streaming skeleton for per-subject OpenNeuro dataset processing.

Used by both `tools/stream_process_openneuro_dataset.py` (ds005620/ds003969,
generic `DATASET_PROCESSORS` dispatch) and `tools/stream_process_ds001787.py`
(dedicated script -- different per-subject processor shape: a shared
dataset-level behavioral file parsed once, two window-building modes per
subject; see that module's own docstring for why it isn't folded into the
generic dispatch). Both scripts confirmed >80% identical download/checkpoint/
delete logic before this consolidation.

`run_streaming_loop` takes `sync_subject_fn`/`process_fn` as explicit
parameters rather than importing and calling its own copies -- this mirrors
the dependency-injection pattern in
`sciencer_d/btc_icft/level_m/base_windows_real.py` (Phase 2c): each caller
module keeps its own module-level `sync_subject`/`sync_dataset_metadata`
names (imported here only as the *default* implementation via
`sync_s3_subject`/`sync_s3_dataset_metadata`), so existing tests can keep
monkeypatching those names directly on the caller's own module
(`monkeypatch.setattr(mod, "sync_subject", ...)`) without this shared loop
silently bypassing the patch.
"""
from __future__ import annotations

import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PureWindowsPath
from typing import Callable

from tools.streaming.brainvision_refs import (
    _comparison_path,
    _reject_link,
    validate_brainvision_references,
)

# Explicit bound for the dataset-metadata AWS CLI sync. Missing timeouts on
# this subprocess previously let a hung `aws s3 sync` stall an entire run.
S3_METADATA_SYNC_TIMEOUT_S = 300.0
# Hard cap for non-EEG sidecar/metadata objects. Size is checked before any
# body is materialized; this is not a data-payload download path.
S3_METADATA_MAX_BYTES = 8 * 1024 * 1024
S3_OBJECT_READ_CHUNK_BYTES = 8 * 1024 * 1024
# Only these sidecar types may take the metadata transfer path. Unknown types
# fail closed too: an unfamiliar signal must never be mistaken for metadata.
_SUBJECT_METADATA_SUFFIXES = frozenset({".json", ".tsv", ".csv", ".txt", ".vhdr", ".vmrk", ".bval", ".bvec", ".pos", ".elc"})
# Known non-EEG companions are outside this EEG-only transfer path. Do not
# treat them as metadata or add a general unknown-extension bypass.
_SUBJECT_SKIPPED_SUFFIXES = frozenset({".snirf"})


class StreamConfigurationError(ValueError):
    """A caller cannot safely run with the supplied streaming contract."""


class NetworkDisabledError(RuntimeError):
    """A download was requested without the explicit network opt-in."""


def _subject_target(dest: Path, rel: str, key: str) -> Path:
    """Validate a listed key and its local components before using it for I/O."""
    parts = rel.split("/")
    if (not rel or any(not part or part.endswith((" ", "."))
                       or any(ord(c) < 32 or c in '\\:<>"|?*' for c in part)
                       or PureWindowsPath(part).is_reserved() for part in parts)):
        raise ValueError(f"fail-closed: S3 key contains invalid or escaping path component: {key}")
    _reject_link(dest, key)
    target = dest
    for part in parts:
        target = target / part
        _reject_link(target, key)
    try:
        relative = _comparison_path(target.resolve()).relative_to(_comparison_path(dest.resolve()))
    except (OSError, RuntimeError, ValueError) as exc:
        raise ValueError(f"fail-closed: S3 object key escapes target directory: {key}") from exc
    if relative.parts != tuple(parts):
        raise ValueError(f"fail-closed: S3 object key is not the exact local path: {key}")
    # Use the original spelling for I/O; resolved extended paths need not be
    # accepted by every Windows filesystem operation or sandbox.
    return target


def require_network_opt_in(allow_network: bool, operation: str) -> None:
    """Refuse before any S3 request, subprocess, or directory creation unless the caller opted in.

    Only the boolean ``True`` opts in, so a config string such as "false" cannot.
    """
    if allow_network is not True:
        raise NetworkDisabledError(
            f"{operation} downloads from S3 only with allow_network=True (CLI: --allow-network); nothing was requested"
        )


def _aws_command() -> list[str]:
    """Resolve AWS CLI across POSIX shells and Windows subprocesses.

    Prefer the installed Python module: Windows/WSL interop can resolve a
    `.cmd` console launcher to a path that subprocess cannot reliably wait on
    with `shell=False`, especially for long S3 transfers. The executable path
    remains a fallback for environments that only install the standalone CLI.
    """
    if importlib.util.find_spec("awscli") is not None:
        return [sys.executable, "-m", "awscli"]
    for name in ("aws", "aws.cmd"):
        executable = shutil.which(name)
        if executable:
            return [executable]
    return ["aws"]


def list_s3_subjects(bucket: str, prefix: str) -> list[str]:
    """List `sub-*` prefixes under `prefix` in `bucket` via unsigned S3 listing."""
    import boto3
    from botocore import UNSIGNED
    from botocore.config import Config

    s3 = boto3.client("s3", config=Config(signature_version=UNSIGNED))
    paginator = s3.get_paginator("list_objects_v2")
    subjects: set[str] = set()
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix, Delimiter="/"):
        for p in page.get("CommonPrefixes", []):
            name = p["Prefix"].rstrip("/").split("/")[-1]
            if name.startswith("sub-"):
                subjects.add(name)
    return sorted(subjects)


def list_s3_task_labels(bucket: str, dataset_id: str, max_subjects: int = 3) -> list[str]:
    """Structurally discover the distinct BIDS `task-<label>` entities in a dataset
    by scanning object keys under its first few subjects, via unsigned S3 listing.

    This is STRUCTURAL discovery only (which task entities physically exist) --
    it never assigns semantic state labels. The task->state mapping for the
    onboarding registry must still be authored by a human (no_label_inference).
    Scanning a few subjects (default 3) is enough: BIDS task entities are shared
    across subjects, and this keeps discovery fast without listing the whole bucket.
    """
    import re

    import boto3
    from botocore import UNSIGNED
    from botocore.config import Config

    s3 = boto3.client("s3", config=Config(signature_version=UNSIGNED))
    # Stop after `max_subjects` prefixes. Listing every subject in the bucket
    # just to slice the first N is a redundant metadata scan: BIDS task
    # entities are shared, and S3 CommonPrefixes are lexicographic.
    prefix = f"{dataset_id}/"
    subjects: list[str] = []
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix, Delimiter="/"):
        for p in page.get("CommonPrefixes", []):
            name = p["Prefix"].rstrip("/").split("/")[-1]
            if name.startswith("sub-"):
                subjects.append(name)
                if len(subjects) >= max_subjects:
                    break
        if len(subjects) >= max_subjects:
            break
    task_re = re.compile(r"task-([A-Za-z0-9]+)")
    tasks: set[str] = set()
    for subject in subjects:
        for page in paginator.paginate(Bucket=bucket, Prefix=f"{dataset_id}/{subject}/"):
            for obj in page.get("Contents", []) or []:
                m = task_re.search(obj["Key"])
                if m:
                    tasks.add(m.group(1))
    return sorted(tasks)


def sync_s3_subject(
    bucket: str,
    dataset_id: str,
    subject: str,
    dest_root: Path,
    required_duration_seconds: float | None = None,
    *,
    allow_network: bool = False,
    eeg_task: str | None = None,
    max_transfer_bytes: int | None = None,
) -> Path:
    """Download one subject with bounded concurrent, atomic object transfers.

    Requires ``allow_network=True``; without it the call raises
    NetworkDisabledError before any S3 request or directory creation.

    Using boto3 here avoids Windows/WSL console-launcher behavior from the AWS
    CLI and lets independent EEG objects transfer concurrently. EEG data
    objects fail closed unless a strict byte range can be computed
    (``required_bytes < Size``); they never use ``download_file``. Metadata
    sidecars use an explicit hard byte cap and a size check before
    materialization. Each allowed object is written to a temporary sibling and
    atomically renamed only after the expected byte count is present, so a
    resumed run never mistakes a partial file for raw data. Existing files
    with the expected size are reused. Optional eeg_task selects task-labelled
    objects. max_transfer_bytes, when supplied, bounds planned payload bytes
    for this subject, reserving up to three attempts per object.
    """
    require_network_opt_in(allow_network, "sync_s3_subject")
    if eeg_task is not None and (not isinstance(eeg_task, str) or not re.fullmatch(r"[A-Za-z0-9]+", eeg_task)):
        raise StreamConfigurationError("fail-closed: invalid EEG task selector")
    if max_transfer_bytes is not None and (type(max_transfer_bytes) is not int or max_transfer_bytes <= 0):
        raise StreamConfigurationError("fail-closed: max_transfer_bytes must be a positive integer")
    try:
        valid_duration = (type(required_duration_seconds) in (int, float)
                          and math.isfinite(required_duration_seconds) and required_duration_seconds > 0)
    except OverflowError:
        valid_duration = False
    if not valid_duration:
        raise StreamConfigurationError("fail-closed: sync_s3_subject requires a finite positive required_duration_seconds; "
                         "legacy unbounded downloads are disabled")
    if not isinstance(subject, str) or not re.fullmatch(r"sub-[A-Za-z0-9]+", subject):
        raise ValueError("fail-closed: subject must be a single BIDS sub-<label> component")
    dest = dest_root / subject
    _reject_link(dest, str(dest))
    try:
        subject_parts = _comparison_path(dest.resolve()).relative_to(
            _comparison_path(dest_root.resolve())).parts
    except (OSError, RuntimeError, ValueError) as exc:
        raise ValueError("fail-closed: subject directory escapes destination root") from exc
    if subject_parts != (subject,):
        raise ValueError("fail-closed: subject directory escapes destination root")
    dest.mkdir(parents=True, exist_ok=True)
    import boto3
    from botocore import UNSIGNED
    from botocore.config import Config

    client = boto3.client(
        "s3",
        config=Config(
            signature_version=UNSIGNED,
            max_pool_connections=32,
            connect_timeout=20,
            read_timeout=60,
            retries={"max_attempts": 5, "mode": "adaptive"},
        ),
    )
    prefix = f"{dataset_id}/{subject}/"
    objects = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        objects.extend(page.get("Contents", []))
    # Preflight the entire listing before transferring even metadata. In
    # particular EDF/BDF/FIF/SET/FDT are signal payloads, not sidecars. Only
    # BrainVision .eeg currently has a supported bounded range implementation.
    metadata_objects = []
    eeg_objects = []
    seen_keys: set[str] = set()
    for obj in objects:
        key = obj.get("Key")
        if not isinstance(key, str) or not key.startswith(prefix):
            raise ValueError(f"fail-closed: invalid S3 subject key: {key}")
        # Exact zero-byte subject directory markers have no local payload.
        if key == prefix:
            if type(obj.get("Size")) is not int or obj["Size"] != 0:
                raise ValueError(f"fail-closed: invalid S3 subject prefix marker: {key}")
            if key in seen_keys:
                raise ValueError(f"fail-closed: duplicate S3 subject key: {key}")
            seen_keys.add(key)
            continue
        rel = key[len(prefix):]
        if (not rel or "\\" in rel or ":" in rel or "\x00" in rel
                or any(not part or part.endswith((" ", ".")) for part in rel.split("/"))):
            raise ValueError(f"fail-closed: S3 key contains invalid or escaping path component: {key}")
        if key in seen_keys:
            raise ValueError(f"fail-closed: duplicate S3 subject key: {key}")
        seen_keys.add(key)
        suffix = Path(rel).suffix.lower()
        if eeg_task is not None:
            entities = Path(rel).stem.split("_")
            tasks = [entity[5:] for entity in entities if entity.startswith("task-")]
            if len(tasks) > 1 or (suffix in {".eeg", ".vhdr"} and not tasks):
                raise ValueError(f"fail-closed: missing or ambiguous EEG task: {key}")
            if tasks and tasks[0] != eeg_task:
                continue
        if suffix in _SUBJECT_SKIPPED_SUFFIXES:
            continue
        if suffix == ".eeg":
            if type(obj.get("Size")) is not int or obj["Size"] <= 0:
                raise ValueError(f"fail-closed: invalid EEG object size: {key}")
            eeg_objects.append(obj)
        elif suffix in _SUBJECT_METADATA_SUFFIXES:
            size = obj.get("Size")
            if type(size) is not int or size <= 0 or size > S3_METADATA_MAX_BYTES:
                raise ValueError(f"fail-closed: metadata object {key} has invalid size or exceeds byte cap "
                                 f"{S3_METADATA_MAX_BYTES} (size={size})")
            metadata_objects.append(obj)
        else:
            raise ValueError(f"fail-closed: unsupported signal or object type: {key}; "
                             "no bounded transfer implementation")
    headers = {}
    for obj in metadata_objects:
        key = obj["Key"]
        if key.lower().endswith(".vhdr"):
            stem = key[:-5]
            if stem in headers:
                raise ValueError(f"fail-closed: duplicate BrainVision header for {stem}")
            headers[stem] = key
    for obj in eeg_objects:
        if obj["Key"][:-4] not in headers:
            raise ValueError(f"fail-closed: missing listed .vhdr for EEG object {obj['Key']}")
    eeg_stems = {obj["Key"][:-4] for obj in eeg_objects}
    for stem, key in headers.items():
        if stem not in eeg_stems:
            raise ValueError(f"fail-closed: unpaired BrainVision header: {key}")
    bv_keys = [key for key in seen_keys if Path(key).suffix.lower() in {".eeg", ".vhdr", ".vmrk"}]
    if len({key.casefold() for key in bv_keys}) != len(bv_keys):
        raise ValueError("fail-closed: ambiguous case-colliding BrainVision keys")
    # Check local components only after listing-level ambiguity checks, and
    # before scheduling any transfer, including metadata.
    for key in seen_keys - {prefix}:
        _subject_target(dest, key[len(prefix):], key)

    # BrainVision .eeg byte ranges depend on the accompanying .vhdr header.
    # Download metadata in a completed phase before scheduling any EEG bytes;
    # queue ordering alone does not establish that dependency with a pool.
    def _required_eeg_bytes(key: str, size: int) -> int | None:
        if required_duration_seconds is None or not key.lower().endswith(".eeg"):
            return None
        header = dest / Path(headers[key[:-4]][len(prefix):])
        if not header.exists():
            return None
        text = header.read_text(encoding="utf-8-sig", errors="replace")

        def field(name: str) -> str:
            values = re.findall(rf"^{name}[ \t]*=[ \t]*([^\r\n]*)", text, re.MULTILINE | re.IGNORECASE)
            if len(values) != 1:
                raise ValueError(f"fail-closed: missing or duplicate {name} in {header}")
            return values[0].strip()

        # A byte prefix contains all channels only for multiplexed data.
        # Vectorized data stores complete channel blocks, so truncation changes
        # the channel offsets when the local reader infers the sample count.
        # Legacy headers may omit DataType; reject non-time-domain declarations.
        data_types = re.findall(r"^DataType[ \t]*=[ \t]*([^\r\n]*)", text, re.MULTILINE | re.IGNORECASE)
        if len(data_types) > 1 or (data_types and data_types[0].strip().upper() != "TIMEDOMAIN"):
            raise ValueError(f"fail-closed: bounded EEG requires TIMEDOMAIN DataType: {header}")
        if field("DataOrientation") != "MULTIPLEXED":
            raise ValueError(f"fail-closed: bounded EEG requires MULTIPLEXED DataOrientation: {header}")
        if field("DataFormat") != "BINARY":
            raise ValueError(f"fail-closed: bounded EEG requires BINARY DataFormat: {header}")
        # Older headers may omit DataType; an explicit non-time domain cannot
        # be treated as a stream of time samples. Reject duplicate declarations.
        domains = re.findall(r"^DataType[ \t]*=[ \t]*([^\r\n]*)", text, re.MULTILINE)
        if len(domains) > 1 or (domains and domains[0].strip() != "TIMEDOMAIN"):
            raise ValueError(f"fail-closed: bounded EEG requires time-domain DataType: {header}")
        sample_sizes = {"INT_16": 2, "INT_32": 4, "IEEE_FLOAT_32": 4}
        bytes_per_sample = sample_sizes.get(field("BinaryFormat"))
        if bytes_per_sample is None:
            raise ValueError(f"fail-closed: unsupported BinaryFormat in {header}")
        try:
            channel_text = field("NumberOfChannels")
            if not re.fullmatch(r"[0-9]+", channel_text):
                raise ValueError("invalid channel count")
            channels = int(channel_text)
            interval_us = float(field("SamplingInterval"))
            if (channels <= 0 or not math.isfinite(interval_us) or interval_us <= 0
                    or type(required_duration_seconds) not in (int, float)
                    or not math.isfinite(required_duration_seconds) or required_duration_seconds <= 0):
                raise ValueError("invalid sampling parameters")
            if type(size) is not int or size <= 0 or size % (channels * bytes_per_sample):
                raise ValueError("EEG object size is not a whole number of frames")
            samples = math.ceil(required_duration_seconds * 1_000_000 / interval_us)
        except (ValueError, OverflowError, ZeroDivisionError) as exc:
            raise ValueError(f"fail-closed: invalid bounded EEG sampling parameters in {header}") from exc
        return channels * samples * bytes_per_sample

    eeg_byte_counts: dict[str, int] = {}

    def _transfer_byte_count(key: str, object_size: object, required_bytes: int | None) -> int:
        is_eeg = key.lower().endswith(".eeg")
        if is_eeg:
            if required_bytes is None:
                raise ValueError(
                    "fail-closed: ranged required_bytes unavailable for EEG object "
                    f"{key}; refusing unbounded full-object download"
                )
            if not isinstance(object_size, int) or required_bytes <= 0 or required_bytes >= object_size:
                raise ValueError(
                    "fail-closed: EEG object "
                    f"{key} requires a strict byte range below object size "
                    f"(required_bytes={required_bytes}, size={object_size})"
                )
            return required_bytes
        if not isinstance(object_size, int) or object_size <= 0:
            raise ValueError(f"fail-closed: metadata object size unknown or invalid: {key}")
        if object_size > S3_METADATA_MAX_BYTES:
            raise ValueError(
                f"fail-closed: metadata object {key} exceeds "
                f"{S3_METADATA_MAX_BYTES} byte cap (size={object_size})"
            )
        return object_size

    def download(obj: dict) -> None:
        key = obj["Key"]
        rel = key[len(prefix):]
        target = _subject_target(dest, rel, key)
        target.parent.mkdir(parents=True, exist_ok=True)
        object_size = obj["Size"]
        required_bytes = eeg_byte_counts.get(key)
        transfer_bytes = _transfer_byte_count(key, object_size, required_bytes)
        if target.exists():
            if not target.is_file() or target.stat().st_size != transfer_bytes:
                raise ValueError(f"fail-closed: existing {key} does not match the requested "
                                 f"bounded size {transfer_bytes}; use a fresh destination")
            # Size-only reuse is not a source authenticity check.
            return
        # Own exactly one temporary file. Never glob-delete another process's
        # partials or unrelated user files, even on a failed transfer.
        fd, tmp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".part", dir=target.parent)
        os.close(fd)
        partial = Path(tmp_name)
        try:
            for attempt in range(3):
                try:
                    response = client.get_object(
                        Bucket=bucket, Key=key, Range=f"bytes=0-{transfer_bytes - 1}",
                    )
                    remaining = transfer_bytes
                    with partial.open("wb") as out:
                        while remaining > 0:
                            chunk = response["Body"].read(min(S3_OBJECT_READ_CHUNK_BYTES, remaining))
                            if not chunk:
                                break
                            if len(chunk) > remaining:
                                raise IOError(f"oversized response for {key}")
                            out.write(chunk)
                            remaining -= len(chunk)
                    if remaining:
                        raise IOError(f"incomplete S3 object {key}: {transfer_bytes - remaining} != {transfer_bytes}")
                    break
                except Exception:
                    if attempt == 2:
                        raise
            # Do not overwrite an independently created destination.
            if os.name == "nt":
                # Windows rename refuses an existing destination. Hard links
                # may be unavailable on the destination filesystem/sandbox.
                os.rename(partial, target)
            else:
                os.link(partial, target)
        finally:
            partial.unlink(missing_ok=True)



    def _download_batch(batch: list[dict]) -> None:
        if not batch:
            return
        with ThreadPoolExecutor(max_workers=12, thread_name_prefix="s3-subject") as pool:
            futures = [pool.submit(download, obj) for obj in batch]
            for future in as_completed(futures):
                future.result()

    if eeg_task is not None and not eeg_objects:
        raise ValueError("fail-closed: no EEG objects for requested task")
    if max_transfer_bytes is not None and 3 * sum(obj["Size"] for obj in metadata_objects) > max_transfer_bytes:
        raise ValueError("fail-closed: metadata exceeds max_transfer_bytes")
    _download_batch(metadata_objects)
    # Validate every reference and range before scheduling any EEG transfer.
    listed = {obj["Key"]: obj for obj in metadata_objects + eeg_objects}
    for obj in eeg_objects:
        key = obj["Key"]
        validate_brainvision_references(key, headers[key[:-4]], listed, dest, prefix, S3_METADATA_MAX_BYTES)
        required_bytes = _required_eeg_bytes(key, obj["Size"])
        eeg_byte_counts[key] = _transfer_byte_count(key, obj["Size"], required_bytes)
    if max_transfer_bytes is not None:
        # Metadata must be available to compute EEG ranges. Check its total
        # before its transfer, and the combined planned total before EEG.
        planned_bytes = sum(obj["Size"] for obj in metadata_objects) + sum(eeg_byte_counts.values())
        if 3 * planned_bytes > max_transfer_bytes:
            raise ValueError("fail-closed: planned subject transfer exceeds max_transfer_bytes")
    _download_batch(eeg_objects)
    return dest


def sync_s3_dataset_metadata(
    bucket: str,
    dataset_id: str,
    dest_root: Path,
    extra_includes: list[str] | None = None,
    timeout_s: float | None = S3_METADATA_SYNC_TIMEOUT_S,
    *,
    allow_network: bool = False,
) -> None:
    """Top-level BIDS files needed for inspection (participants.tsv etc), synced once.

    Requires ``allow_network=True``; without it the call raises
    NetworkDisabledError before the AWS CLI runs.

    `extra_includes` lets a caller pull additional dataset-level files (e.g.
    ds001787's behavioral zip) into the same single sync call.
    `timeout_s` bounds the AWS CLI subprocess (default
    `S3_METADATA_SYNC_TIMEOUT_S`). A missing/``None`` override retains the
    finite default; metadata acquisition is never intentionally unbounded.
    """
    require_network_opt_in(allow_network, "sync_s3_dataset_metadata")
    if timeout_s is None:
        timeout_s = S3_METADATA_SYNC_TIMEOUT_S
    if timeout_s <= 0:
        raise ValueError("timeout_s must be finite and positive")
    cmd = _aws_command() + [
        "s3", "sync", "--no-sign-request", "--only-show-errors",
        f"s3://{bucket}/{dataset_id}", str(dest_root),
        "--exclude", "*", "--include", "*.json", "--include", "*.tsv",
        "--include", "CHANGES", "--include", "README*",
    ]
    for inc in extra_includes or []:
        cmd += ["--include", inc]
    cmd += ["--exclude", "sub-*/*"]
    try:
        subprocess.run(cmd, check=True, timeout=timeout_s)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(
            f"s3 dataset metadata sync exceeded {timeout_s}s for {dataset_id}"
        ) from exc


def write_rows_csv(path: Path, rows: list[dict], write_empty_marker: bool = False) -> None:
    """Write `rows` to `path` as CSV, joining list-valued `warnings` into a string.

    `write_empty_marker`: ds001787's probe_locked mode can legitimately produce
    zero rows for a subject; writing an empty marker file (rather than nothing)
    distinguishes "ran, found nothing" from "never ran" when inspecting output.
    """
    if not rows:
        if write_empty_marker:
            path.write_text("", encoding="utf-8")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            row = dict(row)
            if isinstance(row.get("warnings"), list):
                row["warnings"] = "; ".join(row["warnings"])
            w.writerow(row)


def _read_json_object(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def _atomic_write_json(path: Path, payload: dict) -> None:
    """Write JSON with fsync + os.replace so a crash cannot truncate dest."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    encoded = json.dumps(payload, indent=2)
    with tmp.open("w", encoding="utf-8") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def _recover_json_manifest(path: Path, *, promote: bool = True) -> dict | None:
    """Prefer the dest file; if it is missing/corrupt, recover a complete tmp."""
    data = _read_json_object(path) if path.exists() else None
    if data is not None:
        return data
    tmp = path.with_suffix(path.suffix + ".tmp")
    recovered = _read_json_object(tmp) if tmp.exists() else None
    if recovered is None:
        return None
    if not promote:
        return recovered
    try:
        os.replace(tmp, path)
    except OSError:
        return recovered
    return recovered


def load_manifest(path: Path) -> dict:
    data = _recover_json_manifest(path)
    if data is None:
        return {"processed_subjects": {}, "failed_subjects": {}}
    data.setdefault("processed_subjects", {})
    data.setdefault("failed_subjects", {})
    return data


def _validate_existing_run_record(out_path: Path, manifest: dict | None, record: dict | None) -> None:
    """Do not replace an orphan or foreign run record with a new run's accounting.

    Check the *recovered* manifest before _bind_run_request can add a binding.
    A tracked writer derives run_id from the same binding in write_dataset_run.
    """
    from runs.dataset_run import FILENAME, FOLDER

    path = out_path / FOLDER / FILENAME
    if not path.exists() and not path.is_symlink():
        return
    binding = manifest.get("run_request_binding") if manifest is not None else None
    previous = _read_json_object(path)
    if (path.is_symlink() or (out_path / FOLDER).is_symlink() or not isinstance(binding, dict)
            or not isinstance(record, dict) or previous is None):
        raise ValueError("unbound or invalid run record; use a fresh output directory")
    identity = {"source": record.get("source"), "dataset_id": record.get("dataset_id"),
                "params": {"stream_request_binding": binding}}
    encoded = json.dumps(identity, sort_keys=True, separators=(",", ":"))
    expected_id = hashlib.sha256(encoded.encode()).hexdigest()[:16]
    artifacts = previous.get("artifacts")
    manifest_ref = artifacts.get("manifest") if isinstance(artifacts, dict) else None
    try:
        same_manifest = isinstance(manifest_ref, str) and Path(manifest_ref).resolve() == (out_path / "manifest.json").resolve()
    except (OSError, ValueError):
        same_manifest = False
    if (previous.get("run_id") != expected_id or previous.get("source") != record.get("source")
            or previous.get("dataset_id") != record.get("dataset_id")
            or previous.get("data_mode") != record.get("data_mode") or not same_manifest):
        raise ValueError("run record differs from manifest binding; use a fresh output directory")


def _validate_manifest_roster(manifest: dict, work_ids: list[str], loop_kind: str) -> None:
    """Reject entries that cannot belong to this loop before publishing anything."""
    roster = set(work_ids)
    allowed = {"processed"} if loop_kind == "manifest" else {"processed_subjects", "failed_subjects"}
    for key in ("processed", "processed_subjects", "failed_subjects"):
        entries = manifest.get(key, {})
        if set(entries) - roster:
            raise ValueError(f"foreign manifest keys in {key}; use a fresh output directory")
        if key not in allowed and entries:
            raise ValueError(f"incompatible manifest entries in {key}; use a fresh output directory")


def _bind_run_request(manifest: dict, record: dict | None, *, loop_kind: str, work_ids: list[str]) -> None:
    """Bind resumed results to declared processing settings, before any work.

    ``limit`` controls scheduling only. Other parameters (including a requested
    subject selection) are deliberately not assumed interchangeable. This is
    a consistency check on declarations, not authentication of inputs or code.
    Legacy nonempty manifests need a fresh output directory, not an inferred
    binding. Untracked callers cannot resume a bound manifest.
    """
    for key in ("processed", "processed_subjects", "failed_subjects"):
        if key in manifest and not isinstance(manifest[key], dict):
            raise ValueError("invalid manifest entries; use a fresh output directory")
    if any(not isinstance(key, str) or not key.strip() for key in work_ids) or len(set(work_ids)) != len(work_ids):
        raise ValueError("run request requires unique nonempty work IDs")
    binding = manifest.get("run_request_binding")
    populated = any(manifest.get(key) for key in ("processed", "processed_subjects", "failed_subjects"))
    if record is None:
        if binding is not None:
            raise ValueError("run request required to resume a bound manifest")
        _validate_manifest_roster(manifest, work_ids, loop_kind)
        return
    if not isinstance(record, dict) or not isinstance(record.get("params"), dict):
        raise ValueError("run request must declare source, dataset_id, data_mode and params")
    for key in ("source", "dataset_id", "data_mode"):
        if not isinstance(record.get(key), str) or not record[key].strip():
            raise ValueError(f"run request requires nonempty {key}")
    request = {key: record[key] for key in ("source", "dataset_id", "data_mode")}
    request["loop_kind"] = loop_kind
    request["work_ids"] = sorted(work_ids)
    request["params"] = {k: v for k, v in record["params"].items() if k != "limit"}
    try:
        encoded = json.dumps(request, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("run request must be finite JSON data") from exc
    expected = {"schema": "NTS.StreamRequestBinding.v1", "loop_kind": loop_kind,
                "sha256": hashlib.sha256(encoded).hexdigest()}
    if binding is not None and binding != expected:
        raise ValueError("run request differs from manifest binding; use a fresh output directory")
    _validate_manifest_roster(manifest, work_ids, loop_kind)
    if binding is None and populated:
        raise ValueError("unbound legacy manifest; use a fresh output directory")
    if binding is None:
        manifest["run_request_binding"] = expected


def save_manifest(path: Path, manifest: dict) -> None:
    # Replace atomically so an interrupted write cannot leave a valid-looking
    # but truncated checkpoint and force the whole run to be repeated.
    _atomic_write_json(path, manifest)


def _is_valid_work_unit(result: object) -> bool:
    """True when a manifest entry is a completed success and must not be rerun.

    Missing entries and `{"error": ...}` records are invalid: resume retries
    those units without touching already-valid results.
    """
    if not isinstance(result, dict) or not result:
        return False
    if result.get("error"):
        return False
    for key in ("status", "state", "outcome"):
        value = str(result.get(key, "")).strip().upper()
        if value in {"FAILED", "FAILURE", "ERROR", "PARTIAL", "INCOMPLETE", "BLOCKED", "TIMEOUT", "NOT_RUN"}:
            return False
    if result.get("success") is False or result.get("complete") is False or result.get("ok") is False:
        return False
    return True


def _has_error(result: object) -> bool:
    """True for a failed item, including one whose error sits in a nested part."""
    if not _is_valid_work_unit(result):
        return True
    def nested_failure(part: object) -> bool:
        if not isinstance(part, dict):
            return False
        if part and not _is_valid_work_unit(part):
            return True
        return any(nested_failure(value) for value in part.values())

    return any(nested_failure(part) for part in result.values())


def write_run_record(
    out_path: Path, items: list, done: dict, failures: dict, *, this_run: int,
    source: str, dataset_id: str, data_mode: str, params: dict, finished: bool = True,
    request_binding: dict | None = None,
) -> Path | None:
    """One RunRecord.json for this run, counted from the whole manifest.

    ``items`` are the keys asked for now. Keys an earlier run left in ``done``
    or ``failures`` are counted too, so a later, smaller run cannot hide them.

    Call it with ``finished=False`` before the first item: an interrupted run then
    leaves an incomplete record, not the previous run's "completed" one.
    """
    from runs.dataset_run import INCOMPLETE, write_dataset_run

    keys = set(items) | set(done) | set(failures)
    succeeded = {key for key in keys if key in done and not _has_error(done[key])}
    failed = {key for key in keys - succeeded if key in failures or key in done}
    return write_dataset_run(
        out_path, source=source, dataset_id=dataset_id, data_mode=data_mode, params=params,
        total=len(keys), succeeded=len(succeeded), failed=len(failed), this_run=this_run,
        status=None if finished else INCOMPLETE,
        artifacts={"manifest": str(Path(out_path) / "manifest.json")},
        identity_params={"stream_request_binding": request_binding} if request_binding is not None else None,
    )


def run_manifest_loop(
    items: list,
    out_path: Path,
    key_fn: Callable[[object], str],
    process_fn: Callable[[object], dict],
    limit: int | None = None,
    label_fn: Callable[[object], str] | None = None,
    record: dict | None = None,
    on_validated: Callable[[], None] | None = None,
    validate_completed: Callable[[object, dict, Path], None] | None = None,
) -> dict:
    """Resume/checkpoint loop for streamers that do NOT sync a per-subject
    directory to disk — either they download a single file per item (the fMRI
    streamers) or read remotely with no download at all (the DANDI/NWB
    streamer). Shared shape: a flat `{"processed": {key: result_dict}}`
    manifest in `out_path`, one entry per item, written after every item so an
    interrupted run resumes cleanly.

    `key_fn(item) -> stable str` identifies an item in the manifest (subject id,
    asset path, ...). `process_fn(item) -> result dict` does the real work and
    may raise; a raise is caught and recorded as `{"error": ...}` so one bad
    item never aborts the cohort. `label_fn(item)` is an optional pretty label
    for the progress line (defaults to the key). Returns the manifest.

    This is the download/lazy-read counterpart to `run_streaming_loop` (which
    owns the sync-to-disk-then-delete discipline for the OpenNeuro S3 EEG
    streamers); both keep the resume/checkpoint contract in one place instead
    of re-implemented per dataset.
    """
    if limit is not None and (type(limit) is not int or limit < 0):
        raise ValueError("limit must be a non-negative integer or None")
    out_path.mkdir(parents=True, exist_ok=True)
    manifest_path = out_path / "manifest.json"
    recovered = _recover_json_manifest(manifest_path, promote=False)
    if recovered is None and (manifest_path.exists() or manifest_path.with_suffix(manifest_path.suffix + ".tmp").exists()):
        raise ValueError("invalid manifest; use a fresh output directory")
    manifest = dict(recovered) if recovered is not None else {"processed": {}}
    manifest.setdefault("processed", {})
    _bind_run_request(manifest, record, loop_kind="manifest", work_ids=[key_fn(item) for item in items])
    _validate_existing_run_record(out_path, recovered, record)
    # A caller with external output artifacts must verify them before a
    # previously successful entry is skipped or any checkpoint is rewritten.
    if validate_completed is not None:
        for item in items:
            previous = manifest["processed"].get(key_fn(item))
            if not _has_error(previous):
                validate_completed(item, previous, out_path)
    if record is not None or (not manifest_path.exists() and manifest_path.with_suffix(".json.tmp").exists()):
        save_manifest(manifest_path, manifest)

    # Resume skips only *valid* work units. Error dicts are retried so a
    # transient failure does not permanently burn the item; successful
    # results are never re-executed.
    todo = [it for it in items if _has_error(manifest["processed"].get(key_fn(it)))]
    if limit is not None:
        todo = todo[:limit]

    n_valid = sum(1 for value in manifest["processed"].values() if not _has_error(value))
    print(f"{len(items)} items total, {n_valid} done, {len(todo)} to process this run.")
    if record is not None:
        write_run_record(out_path, [key_fn(item) for item in items], manifest["processed"], {},
                         this_run=len(todo), finished=False,
                         request_binding=manifest.get("run_request_binding"), **record)
    if on_validated is not None:
        on_validated()
    for item in todo:
        key = key_fn(item)
        print(f"--- {label_fn(item) if label_fn else key} ---")
        try:
            result = process_fn(item)
            print(f"  done: {result}")
        except (StreamConfigurationError, NetworkDisabledError):
            raise
        except Exception as exc:  # keep going: one bad item shouldn't kill the run
            result = {"error": str(exc) or type(exc).__name__}
            print(f"  ERROR: {exc}", file=sys.stderr)
        manifest["processed"][key] = result
        save_manifest(manifest_path, manifest)

    if record is not None:
        write_run_record(out_path, [key_fn(item) for item in items], manifest["processed"], {},
                         this_run=len(todo), request_binding=manifest.get("run_request_binding"), **record)

    return manifest


def run_streaming_loop(
    all_subjects: list[str],
    out_path: Path,
    work_path: Path,
    sync_subject_fn: Callable[[str, Path], Path],
    process_fn: Callable[[Path, str, Path], dict],
    limit: int | None = None,
    keep_raw: bool = False,
    record: dict | None = None,
    binding_record: dict | None = None,
    legacy_binding_subjects: list[str] | None = None,
) -> dict:
    """Sync -> process -> delete -> checkpoint one subject at a time, resumable
    via a `manifest.json` in `out_path`.

    `sync_subject_fn(subject, work_path) -> subject_root` and
    `process_fn(subject_root, subject, out_path) -> stats dict` are injected
    by the caller (already bound to that dataset's id/window params/behavioral
    data/etc via a closure) -- this function only owns the resume/checkpoint/
    delete discipline, not any dataset-specific logic. One subject failing
    (network error, corrupt file, ...) logs to `failed_subjects` and the loop
    continues rather than aborting the whole run.
    """
    if limit is not None and (type(limit) is not int or limit < 0):
        raise ValueError("limit must be a non-negative integer or None")
    # Subject IDs are also used as directory names, including in the cleanup
    # path. Reject traversal, absolute/drive paths and Windows device names
    # before syncing or touching any output, even for untracked callers.
    from pathlib import PureWindowsPath

    if any(not isinstance(s, str) or not s or s in {".", ".."}
           or any(c in '/\\:<>"|?*' or ord(c) < 32 for c in s) or s != s.strip() or s.endswith(".")
           or PureWindowsPath(s).is_reserved() for s in all_subjects):
        raise ValueError("streaming subject IDs must be safe single directory names")
    out_path.mkdir(parents=True, exist_ok=True)
    manifest_path = out_path / "manifest.json"
    recovered = _recover_json_manifest(manifest_path, promote=False)
    if recovered is None and (manifest_path.exists() or manifest_path.with_suffix(manifest_path.suffix + ".tmp").exists()):
        raise ValueError("invalid manifest; use a fresh output directory")
    manifest = dict(recovered) if recovered is not None else {}
    manifest.setdefault("processed_subjects", {})
    manifest.setdefault("failed_subjects", {})
    # Only the subject-selection declaration may differ from the binding;
    # all processing settings and source identity must remain identical.
    if binding_record is not None:
        if (not isinstance(record, dict) or not isinstance(binding_record, dict)
                or not isinstance(record.get("params"), dict)
                or not isinstance(binding_record.get("params"), dict)
                or {k: v for k, v in record.items() if k != "params"} !=
                   {k: v for k, v in binding_record.items() if k != "params"}
                or {k: v for k, v in record["params"].items() if k != "subjects"} !=
                   {k: v for k, v in binding_record["params"].items() if k != "subjects"}):
            raise ValueError("binding record differs beyond subject selection")
    _bind_run_request(manifest, binding_record if binding_record is not None else record,
                      loop_kind="streaming", work_ids=all_subjects)
    _validate_existing_run_record(out_path, recovered, record)
    if legacy_binding_subjects is not None:
        if binding_record is None or binding_record.get("params", {}).get("subjects") != legacy_binding_subjects:
            raise ValueError("legacy subject declaration must match the verified binding")
        manifest["stream_subject_binding_v1"] = legacy_binding_subjects
    if record is not None or (not manifest_path.exists() and manifest_path.with_suffix(".json.tmp").exists()):
        save_manifest(manifest_path, manifest)

    todo = [
        s for s in all_subjects
        if _has_error(manifest["processed_subjects"].get(s))
    ]
    if limit is not None:
        todo = todo[:limit]

    print(f"{len(all_subjects)} subjects total, {len(todo)} to process this run.")
    if record is not None:
        write_run_record(out_path, all_subjects, manifest["processed_subjects"],
                         manifest["failed_subjects"], this_run=len(todo), finished=False,
                         request_binding=manifest.get("run_request_binding"), **record)

    for subject in todo:
        print(f"--- {subject} ---")
        subject_dir = work_path / subject
        # Never delete or reuse an existing directory: its contents may not
        # belong to this request. A fresh work root is required for raw data
        # retained by a previous run.
        work_path.mkdir(parents=True, exist_ok=True)
        try:
            subject_dir.mkdir(exist_ok=False)
        except FileExistsError:
            manifest["failed_subjects"][subject] = "subject directory already exists; use a fresh work root"
            save_manifest(manifest_path, manifest)
            continue
        try:
            subject_root = sync_subject_fn(subject, work_path)
            stats = process_fn(subject_root, subject, out_path)
            manifest["processed_subjects"][subject] = stats
            manifest["failed_subjects"].pop(subject, None)
            print(f"  done: {stats}")
        except (StreamConfigurationError, NetworkDisabledError):
            raise
        except Exception as e:  # keep going: one bad subject shouldn't kill the run
            print(f"  FAILED: {e}", file=sys.stderr)
            manifest["failed_subjects"][subject] = str(e)
        finally:
            # Release MNE file handles and bounded window samples before the
            # subject directory is removed on disk, especially on Windows.
            try:
                from data.bids_ingest import clear_raw_cache
                clear_raw_cache()
            except ImportError:
                pass
            if not keep_raw and not subject_dir.is_symlink():
                shutil.rmtree(subject_dir, ignore_errors=True)
            save_manifest(manifest_path, manifest)  # checkpoint after every subject

    if record is not None:
        write_run_record(out_path, all_subjects, manifest["processed_subjects"],
                         manifest["failed_subjects"], this_run=len(todo),
                         request_binding=manifest.get("run_request_binding"), **record)

    return manifest
