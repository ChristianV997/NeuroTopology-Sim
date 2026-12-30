"""Synthetic containment checks for bounded subject transfers."""
import stat
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace

import pytest

from tools.streaming import base_runner
from tests.performance.streaming_optimization.conftest import FakePaginator, FakeS3Client


@pytest.mark.parametrize("root,extended", [
    (r"C:\audit\sub-01", r"\\?\C:\audit\sub-01"),
    (r"\\server\share\sub-01", r"\\?\UNC\server\share\sub-01"),
])
@pytest.mark.parametrize("extended_target", [False, True])
def test_subject_target_compares_equivalent_windows_spellings(
        tmp_path, monkeypatch, root, extended, extended_target):
    dest = tmp_path / "sub-01"
    dest.mkdir()
    target = dest / "eeg" / "a.json"
    resolve = Path.resolve

    def spelling(path, *args, **kwargs):
        if path == dest:
            return PureWindowsPath(root if extended_target else extended)
        if path == target:
            base = extended if extended_target else root
            return PureWindowsPath(base) / "eeg" / "a.json"
        return resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", spelling)
    assert base_runner._subject_target(dest, "eeg/a.json", "key") == target


def test_subject_target_still_rejects_resolved_escape(tmp_path, monkeypatch):
    dest = tmp_path / "sub-01"
    dest.mkdir()
    target = dest / "a.json"
    resolve = Path.resolve

    def redirected(path, *args, **kwargs):
        return tmp_path / "elsewhere.json" if path == target else resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", redirected)
    with pytest.raises(ValueError, match="escapes target directory"):
        base_runner._subject_target(dest, "a.json", "key")


@pytest.mark.parametrize("rel", ["../x.json", "eeg/CON.json", "eeg/a:b.json", "eeg//x.json",
                                  "eeg/a\\b.json", "eeg/a?.json"])
def test_unsafe_listed_key_rejected_before_any_transfer(tmp_path, fake_s3_modules, rel):
    objects = [{"Key": "dsX/sub-01/good.json", "Size": 2},
               {"Key": "dsX/sub-01/" + rel, "Size": 2}]
    client = FakeS3Client(FakePaginator(lambda _: [{"Contents": objects}]))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="invalid or escaping"):
        base_runner.sync_s3_subject("fake", "dsX", "sub-01", tmp_path,
                                    required_duration_seconds=1, allow_network=True)
    assert client.get_object_calls == []


@pytest.mark.parametrize("attribute", [0, 0x400])
def test_local_link_or_reparse_rejected_before_any_transfer(tmp_path, monkeypatch, fake_s3_modules, attribute):
    dest = tmp_path / "sub-01"
    link = dest / "eeg"
    link.mkdir(parents=True)
    lstat = Path.lstat

    def linked(path, *args, **kwargs):
        if path == link:
            return SimpleNamespace(st_mode=stat.S_IFDIR if attribute else stat.S_IFLNK,
                                   st_file_attributes=attribute)
        return lstat(path, *args, **kwargs)

    monkeypatch.setattr(Path, "lstat", linked)
    objects = [{"Key": "dsX/sub-01/good.json", "Size": 2},
               {"Key": "dsX/sub-01/eeg/a.json", "Size": 2}]
    client = FakeS3Client(FakePaginator(lambda _: [{"Contents": objects}]))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="exact sibling"):
        base_runner.sync_s3_subject("fake", "dsX", "sub-01", tmp_path,
                                    required_duration_seconds=1, allow_network=True)
    assert client.get_object_calls == []


def test_exact_zero_byte_subject_marker_is_skipped(tmp_path, fake_s3_modules):
    from tests.performance.streaming_optimization.conftest import ranged_body

    payload = b"{}"
    objects = [{"Key": "dsX/sub-01/", "Size": 0},
               {"Key": "dsX/sub-01/good.json", "Size": len(payload)}]
    client = FakeS3Client(FakePaginator(lambda _: [{"Contents": objects}]),
                          get_object_impl=lambda **kw: ranged_body(payload, kw["Range"]))
    fake_s3_modules["client"] = client
    dest = base_runner.sync_s3_subject("fake", "dsX", "sub-01", tmp_path,
                                       required_duration_seconds=1, allow_network=True)
    assert (dest / "good.json").read_bytes() == payload
    assert [call["Key"] for call in client.get_object_calls] == ["dsX/sub-01/good.json"]


@pytest.mark.parametrize("markers", [
    [{"Key": "dsX/sub-01/", "Size": 1}],
    [{"Key": "dsX/sub-01/"}],
    [{"Key": "dsX/sub-01/", "Size": False}],
    [{"Key": "dsX/sub-01/", "Size": 0}] * 2,
    [{"Key": "dsX/sub-01/eeg/", "Size": 0}],
])
def test_invalid_or_duplicate_markers_fail_before_transfer(tmp_path, fake_s3_modules, markers):
    objects = [{"Key": "dsX/sub-01/good.json", "Size": 2}, *markers]
    client = FakeS3Client(FakePaginator(lambda _: [{"Contents": objects}]))
    fake_s3_modules["client"] = client
    with pytest.raises(ValueError, match="fail-closed"):
        base_runner.sync_s3_subject("fake", "dsX", "sub-01", tmp_path,
                                    required_duration_seconds=1, allow_network=True)
    assert client.get_object_calls == []
