#!/usr/bin/env python3
"""Stream-process ds004541 (EEG-fNIRS general anesthesia) one subject at a time.

Dedicated runner (like ds005555/ds001787): ds004541's state comes from the
real loss/recovery-of-consciousness (loc/roc) event markers in each
recording's events.tsv, windowed by
`sciencer_d/btc_icft/level_m/ds004541_windows_real.py` -- not from a BIDS task
entity, so it can't use the generic registry-driven windower. EEG modality
only (the fNIRS .snirf is ignored -- this repo's real-signal path is EEG).

Subject IDs are non-contiguous (sub-02,03,04,07,08,09,10,11 -- no 01/05/06);
`list_s3_subjects` discovers whatever actually exists, so no assumption of
sequential numbering is baked in. Subjects with no `loc` marker (e.g. sub-11)
process cleanly to zero windows rather than failing.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.streaming import base_runner, legacy_duration  # noqa: E402

_DATASET_ID = "ds004541"
_BUCKET = "openneuro.org"


def sync_dataset_metadata(dest_root: Path, *, allow_network: bool = False) -> None:
    base_runner.sync_s3_dataset_metadata(_BUCKET, _DATASET_ID, dest_root, allow_network=allow_network)


def sync_subject(subject: str, dest_root: Path, *, required_duration_seconds: float | None = None,
                 allow_network: bool = False) -> Path:
    duration = legacy_duration.require_duration(required_duration_seconds)
    return base_runner.sync_s3_subject(_BUCKET, _DATASET_ID, subject, dest_root,
                                       required_duration_seconds=duration, allow_network=allow_network)


def list_s3_subjects() -> list[str]:
    return base_runner.list_s3_subjects(_BUCKET, f"{_DATASET_ID}/")


def process_subject(
    subject_root: Path, subject: str, out_dir: Path,
    window_seconds: float, max_windows_per_state: int, max_channels: int,
    *, coverage: dict | None = None,
) -> dict:
    from sciencer_d.btc_icft.level_m.ds004541_windows_real import build_and_extract_real_windows
    from sciencer_d.btc_icft.level_t.base_real_topology import compute_real_topology_for_window

    bids_root = str(subject_root.parent)
    m_rows = build_and_extract_real_windows(
        bids_root, window_seconds=window_seconds, max_windows_per_state=max_windows_per_state,
        max_channels=max_channels, subject_filter=subject,
    )
    if coverage is not None:
        # The legacy builder skips unreadable headers and can return rows with
        # missing features. Never checkpoint those as a successful extraction.
        if len(m_rows) != coverage["planned_windows"]:
            raise ValueError("fail-closed: ds004541 extracted window count differs from preflight")
        if any(any(w.startswith("window skipped:") for w in r.warnings) for r in m_rows):
            raise ValueError("fail-closed: ds004541 has unreadable windows")
    m_dicts = [asdict(r) for r in m_rows]
    t_rows = [compute_real_topology_for_window(row, max_channels=max_channels) for row in m_dicts]
    if coverage is not None and any(r.missingness_state in {
        "failed_read", "missing_source_file", "missing_companion_file", "partial_run"
    } for r in t_rows):
        raise ValueError("fail-closed: ds004541 has unreadable topology windows")
    base_runner.write_rows_csv(out_dir / f"{subject}_features_m.csv", m_dicts, write_empty_marker=True)
    base_runner.write_rows_csv(out_dir / f"{subject}_features_t.csv", [asdict(r) for r in t_rows], write_empty_marker=True)

    stats = {"n_m_rows": len(m_dicts), "n_t_rows": len(t_rows)}
    if coverage is not None:
        missing = Counter(r.missingness_state for r in t_rows if not r.is_valid)
        stats.update(status="partial" if missing else ("processed_with_skips" if coverage["skipped_recordings"] else "processed"),
                     n_t_valid=len(t_rows) - sum(missing.values()), topology_missingness=dict(missing),
                     skipped_recordings=coverage["skipped_recordings"])
    return stats


def run(
    out_dir: str, work_root: str,
    window_seconds: float = 10.0, max_windows_per_state: int = 10, max_channels: int = 16,
    limit: int | None = None, subjects: list[str] | None = None, keep_raw: bool = False,
    allow_network: bool = False, *, required_duration_seconds: float | None = None,
) -> int:
    base_runner.require_network_opt_in(allow_network, "run()")
    duration = legacy_duration.require_plan(required_duration_seconds, window_seconds, max_windows_per_state)
    out_path = Path(out_dir)
    work_path = Path(work_root)
    work_path.mkdir(parents=True, exist_ok=True)

    if not (work_path / "participants.tsv").exists():
        print("Syncing dataset-level metadata...")
        sync_dataset_metadata(work_path, allow_network=allow_network)

    all_subjects = subjects if subjects is not None else list_s3_subjects()

    def _sync(subject: str, work_path: Path) -> Path:
        return sync_subject(subject, work_path, required_duration_seconds=duration, allow_network=allow_network)

    def _process(subject_root: Path, subject: str, out_path: Path) -> dict:
        coverage = legacy_duration.check_subject_coverage(subject_root, subject, _DATASET_ID, "anesthesia",
                                                          duration, window_seconds, max_windows_per_state)
        if coverage["planned_windows"] == 0:
            return {"status": "skipped", "n_m_rows": 0, "n_t_rows": 0,
                    "skipped_recordings": coverage["skipped_recordings"]}
        return process_subject(subject_root, subject, out_path, window_seconds, max_windows_per_state,
                               max_channels, coverage=coverage)

    manifest = base_runner.run_streaming_loop(
        all_subjects, out_path, work_path, _sync, _process, limit=limit, keep_raw=keep_raw,
        record={
            "source": "tools/stream_process_ds004541.py", "dataset_id": _DATASET_ID, "data_mode": "openneuro",
            "params": {"required_duration_seconds": duration, "window_seconds": window_seconds, "max_windows_per_state": max_windows_per_state,
                   "max_channels": max_channels, "limit": limit, "subjects": subjects},
        },
    )
    return 1 if manifest["failed_subjects"] else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default="outputs/btc_icft/ds004541/stream")
    p.add_argument("--work-root", default="data/ds004541")
    p.add_argument("--window-seconds", type=float, default=10.0)
    p.add_argument("--required-duration-seconds", type=float, required=True,
                   help="Recording-relative BrainVision prefix covering loc/roc intervals; not a window budget.")
    p.add_argument("--max-windows-per-state", type=int, default=10)
    p.add_argument("--max-channels", type=int, default=16)
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--subjects", nargs="*", default=None)
    p.add_argument("--keep-raw", action="store_true")
    p.add_argument("--allow-network", action="store_true", help="Permit downloads from the OpenNeuro S3 bucket. Without it the run stops before any network access.")
    a = p.parse_args()
    if not a.allow_network:
        p.error("downloads from the OpenNeuro S3 bucket need --allow-network")
    try:
        legacy_duration.require_plan(a.required_duration_seconds, a.window_seconds, a.max_windows_per_state)
    except ValueError as exc:
        p.error(str(exc))
    return run(
        a.out, a.work_root, a.window_seconds, a.max_windows_per_state,
        a.max_channels, a.limit, a.subjects, a.keep_raw,
        allow_network=a.allow_network, required_duration_seconds=a.required_duration_seconds,
    )


if __name__ == "__main__":
    raise SystemExit(main())
