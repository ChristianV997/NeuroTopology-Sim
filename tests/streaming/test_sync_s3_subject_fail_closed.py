"""Ranged vs fail-closed behaviour for sync_s3_subject (mocked S3, no network)."""
from __future__ import annotations

import ast
import importlib
import importlib.util
import sys
import types
from concurrent.futures import ThreadPoolExecutor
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
DataFormat=BINARY
DataOrientation=MULTIPLEXED
NumberOfChannels=2
SamplingInterval=1000
[Binary Infos]
BinaryFormat=IEEE_FLOAT_32
"""


def _vhdr(stem: str) -> str:
    return _VHDR.replace("sub-01_task-awake_eeg", stem)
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
    invalid = _vhdr(bad.rsplit("/", 1)[-1]).replace("DataOrientation=MULTIPLEXED\n", "" if orientation is None else f"DataOrientation={orientation}\n")
    payloads = {good + ".vhdr": _vhdr(good.rsplit("/", 1)[-1]).encode(), bad + ".vhdr": invalid.encode()}
    objects = [{"Key": key, "Size": len(value)} for key, value in payloads.items()]
    objects += [{"Key": key + ".eeg", "Size": _EEG_OBJECT_SIZE} for key in (good, bad)]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(payloads[kw["Key"]], kw["Range"]))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="fail-closed.*(DataOrientation|duplicate fields)"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path, required_duration_seconds=1.0, allow_network=True)
    assert {c["Key"] for c in client.get_object_calls} == set(payloads)
    assert not list(tmp_path.rglob("*.eeg"))


@pytest.mark.parametrize("declaration,accepted", [
    ("", True), ("DataType=TIMEDOMAIN\n", True),
    ("DataType=FREQUENCYDOMAIN\n", False), ("DataType=\n", False),
    ("DataType=TIMEDOMAIN\nDataType=TIMEDOMAIN\n", False),
    ("datatype=FREQUENCYDOMAIN\n", False),
    ("DATATYPE=FREQUENCYDOMAIN\n", False),
    ("DataType=TIMEDOMAIN\ndatatype=TIMEDOMAIN\n", False),
    ("datatype=timedomain\n", True),
])
def test_bounded_eeg_requires_time_domain_if_declared(tmp_path, fake_s3_modules, declaration, accepted):
    stem = "dsX/sub-01/eeg/sub-01_eeg"
    header = _vhdr("sub-01_eeg").replace("DataFormat=BINARY", declaration + "DataFormat=BINARY").encode()
    payloads = {stem + ".vhdr": header, stem + ".eeg": _EEG_BYTES}
    objects = [{"Key": k, "Size": len(v)} for k, v in payloads.items()]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(payloads[kw["Key"]], kw["Range"]))
    fake_s3_modules["client"] = client
    if accepted:
        dest = base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path,
                                          required_duration_seconds=1.0, allow_network=True)
        assert (dest / "eeg/sub-01_eeg.eeg").read_bytes() == _EEG_BYTES[:_REQUIRED_EEG_BYTES]
    else:
        with pytest.raises(ValueError, match="fail-closed.*(TIMEDOMAIN|duplicate fields)"):
            base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path,
                                       required_duration_seconds=1.0, allow_network=True)
        assert [c["Key"] for c in client.get_object_calls] == [stem + ".vhdr"]


@pytest.mark.parametrize("fmt,expected", [("INT_16", 4000), ("INT_32", 8000), ("IEEE_FLOAT_32", 8000)])
def test_multiplexed_binary_sample_sizes(tmp_path, fake_s3_modules, fmt, expected):
    stem = "dsX/sub-01/eeg/sub-01_eeg"
    header = _vhdr("sub-01_eeg").replace("IEEE_FLOAT_32", fmt).encode()
    payloads = {stem + ".vhdr": header, stem + ".eeg": _EEG_BYTES}
    objects = [{"Key": k, "Size": len(v)} for k, v in payloads.items()]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(payloads[kw["Key"]], kw["Range"]))
    fake_s3_modules["client"] = client
    dest = base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path, required_duration_seconds=1.0, allow_network=True)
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
    header = _vhdr("sub-01_eeg").replace(before, after).encode()
    objects = [{"Key": stem + ".vhdr", "Size": len(header)}, {"Key": stem + ".eeg", "Size": _EEG_OBJECT_SIZE}]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(header, kw["Range"]))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="fail-closed"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path, required_duration_seconds=1.0, allow_network=True)
    assert [c["Key"] for c in client.get_object_calls] == [stem + ".vhdr"]


def test_multiplexed_object_with_partial_frame_never_fetches_eeg(tmp_path, fake_s3_modules):
    stem = "dsX/sub-01/eeg/sub-01_eeg"
    header = _vhdr("sub-01_eeg").encode()
    objects = [{"Key": stem + ".vhdr", "Size": len(header)},
               {"Key": stem + ".eeg", "Size": _EEG_OBJECT_SIZE + 1}]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(header, kw["Range"]))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="fail-closed.*sampling parameters"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path, required_duration_seconds=1.0, allow_network=True)
    assert [c["Key"] for c in client.get_object_calls] == [stem + ".vhdr"]


def _contents(*objects: dict) -> list[dict]:
    return [{"Contents": list(objects)}]


def test_bounded_eeg_accepts_uppercase_header_but_rejects_ambiguous_pair(tmp_path, fake_s3_modules):
    stem = "dsX/sub-01/eeg/sub-01_task-awake_eeg"
    payloads = {stem + ".VHDR": _VHDR_BYTES, stem + ".eeg": _EEG_BYTES}
    objects = [{"Key": k, "Size": len(v)} for k, v in payloads.items()]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(payloads[kw["Key"]], kw["Range"]))
    fake_s3_modules["client"] = client
    dest = base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path,
                                       required_duration_seconds=1., allow_network=True)
    assert (dest / "eeg/sub-01_task-awake_eeg.eeg").read_bytes() == _EEG_BYTES[:_REQUIRED_EEG_BYTES]
    objects.append({"Key": stem + ".vhdr", "Size": len(_VHDR_BYTES)})
    client.get_object_calls.clear()
    with pytest.raises(ValueError, match="duplicate BrainVision header"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path,
                                    required_duration_seconds=1., allow_network=True)
    assert not client.get_object_calls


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
    assert stale.read_bytes() == b"NO"  # A pre-existing partial is not ours to delete.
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


def test_existing_oversized_eeg_is_never_reused(tmp_path, fake_s3_modules):
    stem = "dsX/sub-01/eeg/sub-01_task-awake_eeg"
    payloads = {stem + ".vhdr": _VHDR_BYTES, stem + ".eeg": _EEG_BYTES}
    objects = [{"Key": k, "Size": len(v)} for k, v in payloads.items()]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(payloads[kw["Key"]], kw["Range"]))
    fake_s3_modules["client"] = client
    existing = tmp_path / "sub-01" / "eeg" / "sub-01_task-awake_eeg.eeg"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(_EEG_BYTES)
    with pytest.raises(ValueError, match="existing.*bounded size"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path,
                                    required_duration_seconds=1., allow_network=True)
    assert existing.read_bytes() == _EEG_BYTES
    assert all(not c["Key"].endswith(".eeg") for c in client.get_object_calls)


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
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path,
                                    required_duration_seconds=1.0, allow_network=True)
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
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path,
                                    required_duration_seconds=1.0, allow_network=True)
    assert client.download_calls == []
    assert client.get_object_calls == []


@pytest.mark.parametrize("suffix", [".edf", ".BDF", ".fif", ".fif.gz", ".set", ".fdt", ".gdf", ".unknown"])
def test_unsupported_payload_rejected_before_any_transfer(tmp_path, fake_s3_modules, suffix):
    stem = "dsX/sub-01/eeg/sub-01_eeg"
    objects = [{"Key": stem + ".vhdr", "Size": len(_VHDR_BYTES)},
               {"Key": stem + ".eeg", "Size": _EEG_OBJECT_SIZE},
               {"Key": stem + suffix, "Size": 100}]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="unsupported signal or object type"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path,
                                    required_duration_seconds=1.0, allow_network=True)
    assert client.get_object_calls == []
    assert client.download_calls == []


@pytest.mark.parametrize("suffix", [".snirf", ".SNIRF"])
def test_multimodal_subject_skips_snirf_without_transfer(tmp_path, fake_s3_modules, suffix):
    prefix = "ds004541/sub-02/"
    stem = prefix + "eeg/sub-02_eeg"
    companion = prefix + "nirs/sub-02_nirs" + suffix
    header = _vhdr("sub-02_eeg").encode()
    payloads = {stem + ".vhdr": header, stem + ".eeg": _EEG_BYTES}
    pages = [
        {"Contents": [{"Key": companion, "Size": 100_000_000}]},
        {"Contents": [{"Key": key, "Size": len(value)} for key, value in payloads.items()]},
    ]

    def get_object(**kw):
        # A companion fetch is a test failure, even if it is ranged.
        assert kw["Key"] in payloads
        return ranged_body(payloads[kw["Key"]], kw["Range"])

    client = FakeS3Client(FakePaginator(lambda _: pages), get_object_impl=get_object)
    fake_s3_modules["client"] = client
    dest = base_runner.sync_s3_subject("openneuro.org", "ds004541", "sub-02", tmp_path,
                                      required_duration_seconds=1.0, allow_network=True)
    assert {call["Key"] for call in client.get_object_calls} == set(payloads)
    assert [call["Range"] for call in client.get_object_calls if call["Key"] == stem + ".eeg"] == [
        f"bytes=0-{_REQUIRED_EEG_BYTES - 1}"
    ]
    assert client.download_calls == []
    assert not (dest / "nirs" / ("sub-02_nirs" + suffix)).exists()
    assert (dest / "eeg/sub-02_eeg.eeg").read_bytes() == _EEG_BYTES[:_REQUIRED_EEG_BYTES]


@pytest.mark.parametrize("bad_key", [
    "ds004541/sub-02/nirs/sub-02_nirs.snirf.gz",
    "ds004541/sub-02/nirs/sub-02_nirs.unknown",
    "ds004541/sub-02/nirs/../sub-02_nirs.snirf",
    "ds004541/sub-02/nirs/sub-02_nirs.snirf",  # duplicate of listed companion
])
def test_snirf_skip_does_not_bypass_preflight(tmp_path, fake_s3_modules, bad_key):
    objects = [
        {"Key": "ds004541/sub-02/eeg/sub-02_eeg.vhdr", "Size": len(_VHDR_BYTES)},
        {"Key": "ds004541/sub-02/eeg/sub-02_eeg.eeg", "Size": _EEG_OBJECT_SIZE},
        {"Key": "ds004541/sub-02/nirs/sub-02_nirs.snirf", "Size": 100},
        {"Key": bad_key, "Size": 100},
    ]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="unsupported signal or object type|invalid or escaping|duplicate S3"):
        base_runner.sync_s3_subject("openneuro.org", "ds004541", "sub-02", tmp_path,
                                    required_duration_seconds=1.0, allow_network=True)
    assert client.get_object_calls == []
    assert client.download_calls == []


@pytest.mark.parametrize("duration", [None, 0, -1, float("nan"), float("inf"), True, "1", 10**1000])
def test_duration_required_before_any_s3_or_directory_creation(tmp_path, fake_s3_modules, duration):
    # No fake client is installed: any attempted S3 access would fail differently.
    with pytest.raises(ValueError, match="finite positive required_duration_seconds"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path / "work",
                                    required_duration_seconds=duration, allow_network=True)
    assert not (tmp_path / "work").exists()


@pytest.mark.parametrize("relative", ["eeg/../escape.json", r"eeg\..\escape.json", "C:/escape.json", "eeg//x.json",
                                      "eeg/.. /escape.json", "eeg/./x.json"])
def test_invalid_keys_rejected_before_metadata_transfer(tmp_path, fake_s3_modules, relative):
    objects = [{"Key": "dsX/sub-01/good.json", "Size": 2},
               {"Key": "dsX/sub-01/" + relative, "Size": 2}]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="invalid or escaping"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path,
                                    required_duration_seconds=1.0, allow_network=True)
    assert client.get_object_calls == []


@pytest.mark.parametrize("subject", ["../sub-01", r"sub-01\..\other", "C:/sub-01", "sub-01/other"])
def test_subject_must_not_escape_root(tmp_path, fake_s3_modules, subject):
    with pytest.raises(ValueError, match="single BIDS"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path / "work",
                                    required_duration_seconds=1.0, allow_network=True)
    assert not (tmp_path / "work").exists()


def test_path_traversal_key_rejected_fail_closed(tmp_path, fake_s3_modules):
    subject = "sub-01"
    escape_key = f"dsX/{subject}/../../escaped.json"

    def handler(kwargs):
        return _contents({"Key": escape_key, "Size": 100})

    client = FakeS3Client(FakePaginator(handler))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="escape|traversal|invalid"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path,
                                    required_duration_seconds=1.0, allow_network=True)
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
        base_runner.sync_s3_subject("openneuro.org", "dsX", subject, tmp_path,
                                    required_duration_seconds=1.0, allow_network=True)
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


NOT_AN_OPT_IN = ["false", "0", "no", "true", 1, 0, None]


@pytest.mark.parametrize("value", NOT_AN_OPT_IN)
def test_only_the_boolean_true_opts_in(value, tmp_path, monkeypatch):
    def no_subprocess(*args, **kwargs):
        raise AssertionError("the AWS CLI must not run")

    monkeypatch.setattr(base_runner.subprocess, "run", no_subprocess)
    with pytest.raises(base_runner.NetworkDisabledError):
        base_runner.require_network_opt_in(value, "x")
    with pytest.raises(base_runner.NetworkDisabledError):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path, allow_network=value)
    with pytest.raises(base_runner.NetworkDisabledError):
        base_runner.sync_s3_dataset_metadata("openneuro.org", "dsX", tmp_path, allow_network=value)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("value", NOT_AN_OPT_IN)
def test_only_the_boolean_true_opts_in_to_the_aws_inventory(value, monkeypatch):
    script = _load_script("launch_aws_campaigns")

    def no_request(*args, **kwargs):
        raise AssertionError("OpenNeuro must not be queried")

    monkeypatch.setattr(script, "urlopen", no_request)
    with pytest.raises(RuntimeError, match="allow_network"):
        script.dataset_inventory("ds000000", "1.0.0", allow_network=value)


# ── flag wiring ─────────────────────────────────────────────────────────────
# Each entry point is driven from main() (or run()) down to a recording stand-in
# for the two S3 functions, so a dropped flag at any layer in between shows up.

STREAMERS = [
    # module, dataset syncs top-level metadata before the first subject
    ("tools.stream_process_openneuro_dataset", True),
    ("tools.stream_process_ds001787", True),
    ("tools.stream_process_ds004040", True),
    ("tools.stream_process_ds004541", True),
    ("tools.stream_process_ds005555", True),
    ("tools.stream_process_ds004917", False),
    ("scripts/run_transition_development", True),
]


@pytest.fixture
def recorded_syncs(monkeypatch):
    """Record (function, allow_network) instead of touching S3."""
    seen = []

    def metadata(bucket, dataset_id, dest_root, extra_includes=None, timeout_s=None, *, allow_network=False):
        seen.append(("metadata", allow_network))
        (dest_root / "participants.tsv").write_text("participant_id\n", encoding="utf-8")
        (dest_root / "code").mkdir()
        (dest_root / "code" / "MW_Current_TextFileBIDS.zip").write_bytes(b"made up")

    def subject(bucket, dataset_id, subject, dest_root, required_duration_seconds=None, *, allow_network=False,
                eeg_task=None, max_transfer_bytes=None):
        seen.append(("subject", allow_network))
        raise RuntimeError("stop here: nothing to process")

    monkeypatch.setattr(base_runner, "sync_s3_dataset_metadata", metadata)
    monkeypatch.setattr(base_runner, "sync_s3_subject", subject)
    return seen


def _load_streamer(name, monkeypatch):
    if name.startswith("scripts/"):
        return _load_script(name.removeprefix("scripts/"))
    module = importlib.import_module(name)
    if name.endswith("ds001787"):
        from sciencer_d.btc_icft.level_m import ds001787_behavioral
        monkeypatch.setattr(ds001787_behavioral, "parse_behavioral_zip", lambda _bytes: {})
    if name.endswith("ds004917"):
        # Threads, so the worker sees the stand-ins; the PCIst builder is never reached.
        monkeypatch.setattr(module, "ProcessPoolExecutor", ThreadPoolExecutor)
        builder = types.ModuleType("ds004917_pcist_real")
        builder.compute_pcist_by_site = None
        monkeypatch.setitem(sys.modules, "sciencer_d.btc_icft.level_m.ds004917_pcist_real", builder)
    return module


@pytest.mark.parametrize("name,has_metadata", STREAMERS)
def test_allow_network_flag_reaches_every_s3_call(name, has_metadata, monkeypatch, tmp_path, recorded_syncs):
    module = _load_streamer(name, monkeypatch)
    argv = [
        name, "--out", str(tmp_path / "out"), "--work-root", str(tmp_path / "work"),
        "--subjects", "sub-01", "--allow-network",
    ]
    if name.endswith(("ds001787", "ds005555")):
        with pytest.raises(ValueError, match="fail-closed"):
            module.run(str(tmp_path / "out"), str(tmp_path / "work"), allow_network=True)
        assert recorded_syncs == []
        return
    if name.endswith(("ds004040", "ds004541", "ds004917")):
        argv += ["--required-duration-seconds", "60"]
    if name.endswith("ds004917"):
        argv += ["--max-transfer-bytes", "1000000"]
    monkeypatch.setattr(sys, "argv", argv)
    module.main()
    assert recorded_syncs == ([("metadata", True)] if has_metadata else []) + [("subject", True)]


@pytest.mark.parametrize("name", [name for name, _ in STREAMERS])
def test_run_refuses_before_it_creates_or_requests_anything(name, monkeypatch, tmp_path, recorded_syncs):
    module = _load_streamer(name, monkeypatch)
    out, work = tmp_path / "out", tmp_path / "work"
    if name.startswith("scripts/"):
        args, kwargs = (["sub-01"], out, work), {}
    elif name.endswith("openneuro_dataset"):
        args, kwargs = ("ds005620", str(out), str(work)), {"subjects": ["sub-01"]}
    else:
        args, kwargs = (str(out), str(work)), {"subjects": ["sub-01"]}
    for flag in ({}, {"allow_network": "false"}):
        with pytest.raises(base_runner.NetworkDisabledError, match=r"^run\("):
            module.run(*args, **kwargs, **flag)
    assert recorded_syncs == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("name", [n for n, has_metadata in STREAMERS if has_metadata and n.startswith("tools.")])
def test_sync_wrappers_pass_the_flag_and_default_to_off(name, monkeypatch, tmp_path, recorded_syncs):
    module = _load_streamer(name, monkeypatch)
    prefix = ("ds005620",) if name.endswith("openneuro_dataset") else ()
    for flag, expected in (({}, False), ({"allow_network": True}, True)):
        dest = tmp_path / str(expected)
        dest.mkdir()
        recorded_syncs.clear()
        if name.endswith(("ds001787", "ds005555")):
            with pytest.raises((base_runner.NetworkDisabledError, ValueError)):
                module.sync_dataset_metadata(dest, **flag)
            with pytest.raises((base_runner.NetworkDisabledError, ValueError)):
                module.sync_subject("sub-01", dest, **flag)
            with pytest.raises(ValueError, match="fail-closed"):
                module.list_s3_subjects()
            assert recorded_syncs == []
            continue
        module.sync_dataset_metadata(*prefix, dest, **flag)
        duration = {"required_duration_seconds": 60} if name.endswith(("ds004040", "ds004541")) else {}
        with pytest.raises(RuntimeError, match="stop here"):
            module.sync_subject(*prefix, "sub-01", dest, **duration, **flag)
        assert recorded_syncs == [("metadata", expected), ("subject", expected)]


def test_aws_inventory_flag_reaches_the_query(monkeypatch, tmp_path):
    script = _load_script("launch_aws_campaigns")
    seen = []

    def inventory(dataset, snapshot, *, allow_network=False):
        seen.append(allow_network)
        return {}

    monkeypatch.setattr(script, "dataset_inventory", inventory)
    monkeypatch.setattr(sys, "argv", [
        "launch_aws_campaigns", "inventory", "--datasets", "ds000000",
        "--output-dir", str(tmp_path), "--allow-network",
    ])
    script.main()
    assert seen == [True]

@pytest.mark.parametrize("canonical,invalid", [
    ("DataOrientation=MULTIPLEXED", "DataOrientation=multiplexed"),
    ("DataFormat=BINARY", "DataFormat=binary"),
    ("BinaryFormat=IEEE_FLOAT_32", "BinaryFormat=ieee_float_32"),
])
def test_bounded_eeg_rejects_reader_incompatible_value_case(tmp_path, fake_s3_modules, canonical, invalid):
    stem = "dsX/sub-01/eeg/sub-01_eeg"
    header = _vhdr("sub-01_eeg").replace(canonical, invalid).encode()
    payloads = {stem + ".vhdr": header, stem + ".eeg": _EEG_BYTES}
    objects = [{"Key": k, "Size": len(v)} for k, v in payloads.items()]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(payloads[kw["Key"]], kw["Range"]))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="fail-closed"):
        base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path,
                                    required_duration_seconds=1.0, allow_network=True)
    assert {c["Key"] for c in client.get_object_calls} == {stem + ".vhdr"}
    assert not list(tmp_path.rglob("*.eeg"))


def test_bounded_eeg_field_names_remain_case_insensitive(tmp_path, fake_s3_modules):
    stem = "dsX/sub-01/eeg/sub-01_eeg"
    header = _vhdr("sub-01_eeg").replace("DataOrientation=", "dataorientation=").replace(
        "DataFormat=", "dataformat=").replace("BinaryFormat=", "binaryformat=").encode()
    payloads = {stem + ".vhdr": header, stem + ".eeg": _EEG_BYTES}
    objects = [{"Key": k, "Size": len(v)} for k, v in payloads.items()]
    client = FakeS3Client(FakePaginator(lambda _: _contents(*objects)),
                          get_object_impl=lambda **kw: ranged_body(payloads[kw["Key"]], kw["Range"]))
    fake_s3_modules["client"] = client
    base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path,
                                required_duration_seconds=1.0, allow_network=True)
    assert list(tmp_path.rglob("*.eeg"))
