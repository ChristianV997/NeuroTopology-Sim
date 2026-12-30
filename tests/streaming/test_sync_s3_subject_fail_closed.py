"""Ranged vs fail-closed behaviour for sync_s3_subject (mocked S3, no network)."""
from __future__ import annotations

import ast
import importlib
import importlib.util
import sys
from pathlib import Path

import pytest

from tools.streaming import base_runner
from tests.performance.streaming_optimization.conftest import (
    FakePaginator,
    FakeS3Client,
    ranged_body,
)

_VHDR = """\
Brain Vision Data Exchange Header File Version 1.0
[Common Infos]
DataFile=sub-01_task-awake_eeg.eeg
MarkerFile=sub-01_task-awake_eeg.vmrk
DataFormat=BINARY
NumberOfChannels=2
SamplingInterval=1000
BinaryFormat=IEEE_FLOAT_32
"""
# 1 s * 1e6 us / 1000 us * 2 channels * 4 bytes = 8000
_REQUIRED_EEG_BYTES = 8000
_EEG_OBJECT_SIZE = 80_000
_VHDR_BYTES = _VHDR.encode("utf-8")
_EEG_BYTES = b"E" * _EEG_OBJECT_SIZE


def _contents(*objects: dict) -> list[dict]:
    return [{"Contents": list(objects)}]


def test_ranged_eeg_reuses_prefix_and_promotes_atomic_part(
    tmp_path, fake_s3_modules
):
    subject = "sub-01"
    vhdr_key = f"dsX/{subject}/eeg/sub-01_task-awake_eeg.vhdr"
    eeg_key = f"dsX/{subject}/eeg/sub-01_task-awake_eeg.eeg"
    dest_root = tmp_path / "work"
    eeg_target = dest_root / subject / "eeg" / "sub-01_task-awake_eeg.eeg"
    eeg_target.parent.mkdir(parents=True, exist_ok=True)
    stale = eeg_target.with_name(eeg_target.name + ".part")
    stale.write_bytes(b"NO")
    payloads = {vhdr_key: _VHDR_BYTES, eeg_key: _EEG_BYTES}

    def get_object_impl(**kwargs):
        return ranged_body(payloads[kwargs["Key"]], kwargs["Range"])

    def handler(kwargs):
        return _contents(
            {"Key": vhdr_key, "Size": len(_VHDR_BYTES)},
            {"Key": eeg_key, "Size": _EEG_OBJECT_SIZE},
        )

    client = FakeS3Client(FakePaginator(handler), get_object_impl=get_object_impl)
    fake_s3_modules["client"] = client
    base_runner.sync_s3_subject(
        "openneuro.org",
        "dsX",
        subject,
        dest_root,
        required_duration_seconds=1.0,
        allow_network=True,
    )
    assert eeg_target.read_bytes() == _EEG_BYTES[:_REQUIRED_EEG_BYTES]
    assert not stale.exists()
    assert client.download_calls == []

    client.get_object_calls.clear()
    base_runner.sync_s3_subject(
        "openneuro.org",
        "dsX",
        subject,
        dest_root,
        required_duration_seconds=1.0,
        allow_network=True,
    )
    assert client.get_object_calls == []
    assert client.download_calls == []
    tree = ast.parse(Path(base_runner.__file__).read_text(encoding="utf-8"))
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"download_file", "download_fileobj"}
    ]
    assert calls == []


def test_eeg_uses_ranged_get_object_when_required_bytes_below_size(
    tmp_path, fake_s3_modules
):
    subject = "sub-01"
    vhdr_key = f"dsX/{subject}/eeg/sub-01_task-awake_eeg.vhdr"
    eeg_key = f"dsX/{subject}/eeg/sub-01_task-awake_eeg.eeg"
    payloads = {vhdr_key: _VHDR_BYTES, eeg_key: _EEG_BYTES}

    def get_object_impl(**kwargs):
        return ranged_body(payloads[kwargs["Key"]], kwargs["Range"])

    def handler(kwargs):
        return _contents(
            {"Key": vhdr_key, "Size": len(_VHDR_BYTES)},
            {"Key": eeg_key, "Size": _EEG_OBJECT_SIZE},
        )

    client = FakeS3Client(FakePaginator(handler), get_object_impl=get_object_impl)
    fake_s3_modules["client"] = client
    dest = base_runner.sync_s3_subject(
        "openneuro.org",
        "dsX",
        subject,
        tmp_path,
        required_duration_seconds=1.0,
        allow_network=True,
    )
    eeg_path = dest / "eeg" / "sub-01_task-awake_eeg.eeg"
    assert eeg_path.read_bytes() == _EEG_BYTES[:_REQUIRED_EEG_BYTES]
    assert not eeg_path.with_name(eeg_path.name + ".part").exists()
    assert client.download_calls == []
    eeg_gets = [c for c in client.get_object_calls if c["Key"] == eeg_key]
    assert len(eeg_gets) == 1
    assert eeg_gets[0]["Range"] == f"bytes=0-{_REQUIRED_EEG_BYTES - 1}"


def test_eeg_fail_closed_without_computable_range_never_calls_download_file(
    tmp_path, fake_s3_modules
):
    subject = "sub-01"
    eeg_key = f"dsX/{subject}/eeg/sub-01_task-awake_eeg.eeg"

    def get_object_impl(**kwargs):
        raise AssertionError("EEG without a range must not materialize bytes")

    def handler(kwargs):
        return _contents({"Key": eeg_key, "Size": _EEG_OBJECT_SIZE})

    client = FakeS3Client(FakePaginator(handler), get_object_impl=get_object_impl)
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="fail-closed"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path, allow_network=True)
    assert client.download_calls == []
    assert client.get_object_calls == []
    assert not (tmp_path / subject / "eeg" / "sub-01_task-awake_eeg.eeg").exists()


def test_eeg_fail_closed_when_required_bytes_covers_full_object(
    tmp_path, fake_s3_modules
):
    subject = "sub-01"
    vhdr_key = f"dsX/{subject}/eeg/sub-01_task-awake_eeg.vhdr"
    eeg_key = f"dsX/{subject}/eeg/sub-01_task-awake_eeg.eeg"
    payloads = {vhdr_key: _VHDR_BYTES}

    def get_object_impl(**kwargs):
        assert kwargs["Key"] == vhdr_key
        return ranged_body(payloads[kwargs["Key"]], kwargs["Range"])

    def handler(kwargs):
        return _contents(
            {"Key": vhdr_key, "Size": len(_VHDR_BYTES)},
            {"Key": eeg_key, "Size": _REQUIRED_EEG_BYTES},
        )

    client = FakeS3Client(FakePaginator(handler), get_object_impl=get_object_impl)
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="fail-closed"):
        base_runner.sync_s3_subject(
            "openneuro.org",
            "dsX",
            subject,
            tmp_path,
            required_duration_seconds=1.0,
            allow_network=True,
        )
    assert client.download_calls == []
    assert [c["Key"] for c in client.get_object_calls] == [vhdr_key]
    assert not (tmp_path / subject / "eeg" / "sub-01_task-awake_eeg.eeg").exists()


def test_metadata_over_cap_fail_closed_before_get_object(tmp_path, fake_s3_modules):
    subject = "sub-01"
    key = f"dsX/{subject}/too_big.json"

    def get_object_impl(**kwargs):
        raise AssertionError("over-cap metadata must not be materialized")

    def handler(kwargs):
        return _contents({"Key": key, "Size": base_runner.S3_METADATA_MAX_BYTES + 1})

    client = FakeS3Client(FakePaginator(handler), get_object_impl=get_object_impl)
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="byte cap"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path, allow_network=True)
    assert client.download_calls == []
    assert client.get_object_calls == []


def test_path_traversal_key_rejected_fail_closed(tmp_path, fake_s3_modules):
    subject = "sub-01"
    escape_key = f"dsX/{subject}/../../escaped.json"

    def handler(kwargs):
        return _contents({"Key": escape_key, "Size": 100})

    client = FakeS3Client(FakePaginator(handler))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="escape|traversal|invalid"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path, allow_network=True)
    assert not (tmp_path.parent / "escaped.json").exists()


def test_incomplete_transfer_cleans_up_partial_file(tmp_path, fake_s3_modules):
    subject = "sub-01"
    key = f"dsX/{subject}/test_meta.json"

    class TruncatedBody:
        def __init__(self):
            self._called = False

        def read(self, amt):
            if not self._called:
                self._called = True
                return b"12345"
            return b""


    def get_object_impl(**kwargs):
        return {"Body": TruncatedBody()}

    def handler(kwargs):
        return _contents({"Key": key, "Size": 10})

    client = FakeS3Client(FakePaginator(handler), get_object_impl=get_object_impl)
    fake_s3_modules["client"] = client
    with pytest.raises(IOError, match="incomplete S3 object"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path, allow_network=True)
    # Ensure no .part file was left behind
    part_files = list((tmp_path / subject).glob("*.part*"))
    assert part_files == [], f"stale partial files found: {part_files}"


# ── download opt-in ─────────────────────────────────────────────────────────
# Byte transfers from S3 run only with an explicit allow_network=True. Without
# it the call refuses before any S3 request, subprocess, or directory creation.


def test_sync_s3_subject_refuses_without_opt_in_and_makes_no_s3_call(tmp_path, fake_s3_modules):
    subject = "sub-01"
    vhdr_key = f"dsX/{subject}/eeg/sub-01_task-awake_eeg.vhdr"
    eeg_key = f"dsX/{subject}/eeg/sub-01_task-awake_eeg.eeg"
    payloads = {vhdr_key: _VHDR_BYTES, eeg_key: _EEG_BYTES}
    client = FakeS3Client(
        FakePaginator(lambda kwargs: _contents(
            {"Key": vhdr_key, "Size": len(_VHDR_BYTES)},
            {"Key": eeg_key, "Size": _EEG_OBJECT_SIZE},
        )),
        get_object_impl=lambda **kwargs: ranged_body(payloads[kwargs["Key"]], kwargs["Range"]),
    )
    fake_s3_modules["client"] = client
    with pytest.raises(RuntimeError, match="allow_network"):
        base_runner.sync_s3_subject(
            "openneuro.org", "dsX", subject, tmp_path, required_duration_seconds=1.0,
        )
    assert client.get_object_calls == []
    assert list(tmp_path.iterdir()) == []


def test_sync_s3_dataset_metadata_refuses_without_opt_in_and_runs_no_aws_cli(tmp_path, monkeypatch):
    def no_subprocess(*args, **kwargs):
        raise AssertionError("the AWS CLI must not run without allow_network=True")

    monkeypatch.setattr(base_runner.subprocess, "run", no_subprocess)
    with pytest.raises(RuntimeError, match="allow_network"):
        base_runner.sync_s3_dataset_metadata("openneuro.org", "ds000000", tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("module_name", [
    "tools.stream_process_openneuro_dataset",
    "tools.stream_process_ds001787",
    "tools.stream_process_ds004040",
    "tools.stream_process_ds004541",
    "tools.stream_process_ds005555",
    "tools.stream_process_ds004917",
])
def test_stream_cli_refuses_to_download_without_allow_network(module_name, monkeypatch, tmp_path):
    module = importlib.import_module(module_name)
    runs = []
    monkeypatch.setattr(module, "run", lambda *args, **kwargs: runs.append(args))
    monkeypatch.setattr(sys, "argv", [
        module_name, "--out", str(tmp_path / "out"), "--work-root", str(tmp_path / "work"), "--subjects", "sub-01",
    ])
    with pytest.raises(SystemExit) as refused:
        module.main()
    assert refused.value.code == 2
    assert runs == []


def _load_script(name):
    path = Path(__file__).resolve().parents[2] / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"script_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_transition_script_refuses_to_download_without_allow_network(monkeypatch, tmp_path):
    script = _load_script("run_transition_development")
    runs = []
    monkeypatch.setattr(
        script, "run",
        lambda *args, **kwargs: runs.append(args) or {"processed_subjects": {}, "failed_subjects": {}},
    )
    monkeypatch.setattr(sys, "argv", [
        "run_transition_development", "--subjects", "sub-01",
        "--out", str(tmp_path / "out"), "--work-root", str(tmp_path / "work"),
    ])
    with pytest.raises(SystemExit) as refused:
        script.main()
    assert refused.value.code == 2
    assert runs == []


def test_aws_inventory_refuses_to_query_openneuro_without_allow_network(monkeypatch, tmp_path):
    script = _load_script("launch_aws_campaigns")

    def no_request(*args, **kwargs):
        raise AssertionError("OpenNeuro must not be queried without --allow-network")

    monkeypatch.setattr(script, "urlopen", no_request)
    monkeypatch.setattr(sys, "argv", ["launch_aws_campaigns", "inventory", "--output-dir", str(tmp_path)])
    with pytest.raises(SystemExit) as refused:
        script.main()
    assert isinstance(refused.value.code, str) and "--allow-network" in refused.value.code
