"""Ranged vs fail-closed behaviour for sync_s3_subject (mocked S3, no network)."""
from __future__ import annotations

import ast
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
DataOrientation=MULTIPLEXED
NumberOfChannels=2
SamplingInterval=1000
BinaryFormat=IEEE_FLOAT_32
"""
# 1 s * 1e6 us / 1000 us * 2 channels * 4 bytes = 8000
_REQUIRED_EEG_BYTES = 8000
_EEG_OBJECT_SIZE = 80_000
_VHDR_BYTES = _VHDR.encode("utf-8")
_EEG_BYTES = b"E" * _EEG_OBJECT_SIZE


@pytest.mark.parametrize("orientation", ["VECTORIZED", "UNKNOWN", "", None, "MULTIPLEXED\nDataOrientation=VECTORIZED"])
def test_bounded_eeg_rejects_unsafe_orientation_before_any_eeg_transfer(tmp_path, fake_s3_modules, orientation):
    (tmp_path / "sub-01" / "eeg").mkdir(parents=True)
    good = "dsX/sub-01/eeg/sub-01_run-1_eeg"
    bad = "dsX/sub-01/eeg/sub-01_run-2_eeg"
    invalid = _VHDR.replace("DataOrientation=MULTIPLEXED\n", "" if orientation is None else f"DataOrientation={orientation}\n")
    payloads = {good + ".vhdr": _VHDR_BYTES, bad + ".vhdr": invalid.encode()}
    objects = [{"Key": key, "Size": len(value)} for key, value in payloads.items()]
    objects += [{"Key": key + ".eeg", "Size": _EEG_OBJECT_SIZE} for key in (good, bad)]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(payloads[kw["Key"]], kw["Range"]))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="fail-closed.*DataOrientation"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path, required_duration_seconds=1.0)
    assert {c["Key"] for c in client.get_object_calls} == set(payloads)
    assert not list(tmp_path.rglob("*.eeg"))


@pytest.mark.parametrize("fmt,expected", [("INT_16", 4000), ("INT_32", 8000), ("IEEE_FLOAT_32", 8000)])
def test_multiplexed_binary_sample_sizes(tmp_path, fake_s3_modules, fmt, expected):
    stem = "dsX/sub-01/eeg/sub-01_eeg"
    header = _VHDR.replace("IEEE_FLOAT_32", fmt).encode()
    payloads = {stem + ".vhdr": header, stem + ".eeg": _EEG_BYTES}
    objects = [{"Key": k, "Size": len(v)} for k, v in payloads.items()]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(payloads[kw["Key"]], kw["Range"]))
    fake_s3_modules["client"] = client
    dest = base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path, required_duration_seconds=1.0)
    assert (dest / "eeg/sub-01_eeg.eeg").read_bytes() == _EEG_BYTES[:expected]
    assert [c["Range"] for c in client.get_object_calls if c["Key"].endswith(".eeg")] == [f"bytes=0-{expected - 1}"]


@pytest.mark.parametrize("before,after", [
    ("BinaryFormat=IEEE_FLOAT_32", "BinaryFormat=INT_24"),
    ("BinaryFormat=IEEE_FLOAT_32", ""),
    ("DataFormat=BINARY", "DataFormat=ASCII"),
    ("NumberOfChannels=2", "NumberOfChannels=0"),
    ("SamplingInterval=1000", "SamplingInterval=NaN"),
    ("SamplingInterval=1000", "SamplingInterval=0"),
])
def test_invalid_binary_header_never_fetches_eeg(tmp_path, fake_s3_modules, before, after):
    stem = "dsX/sub-01/eeg/sub-01_eeg"
    header = _VHDR.replace(before, after).encode()
    objects = [{"Key": stem + ".vhdr", "Size": len(header)}, {"Key": stem + ".eeg", "Size": _EEG_OBJECT_SIZE}]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(header, kw["Range"]))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="fail-closed"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path, required_duration_seconds=1.0)
    assert [c["Key"] for c in client.get_object_calls] == [stem + ".vhdr"]


def test_multiplexed_object_with_partial_frame_never_fetches_eeg(tmp_path, fake_s3_modules):
    stem = "dsX/sub-01/eeg/sub-01_eeg"
    objects = [{"Key": stem + ".vhdr", "Size": len(_VHDR_BYTES)},
               {"Key": stem + ".eeg", "Size": _EEG_OBJECT_SIZE + 1}]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(_VHDR_BYTES, kw["Range"]))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="fail-closed.*sampling parameters"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path, required_duration_seconds=1.0)
    assert [c["Key"] for c in client.get_object_calls] == [stem + ".vhdr"]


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
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path)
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
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path)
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
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path)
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
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path)
    # Ensure no .part file was left behind
    part_files = list((tmp_path / subject).glob("*.part*"))
    assert part_files == [], f"stale partial files found: {part_files}"
