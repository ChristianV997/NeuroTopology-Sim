"""S3 listing and atomic partial-file transfer behaviour (fully mocked)."""
from __future__ import annotations

from tools.streaming import base_runner

from tests.performance.streaming_optimization.conftest import FakePaginator, FakeS3Client, ranged_body


def test_task_label_listing_stops_after_max_subjects(fake_s3_modules):
    prefixes = [{"Prefix": f"dsX/sub-{i:02d}/"} for i in range(1, 21)]

    def handler(kwargs):
        prefix = kwargs.get("Prefix", "")
        if kwargs.get("Delimiter") == "/":
            return [{"CommonPrefixes": prefixes}]
        # Per-subject object listing
        subject = prefix.rstrip("/").split("/")[-1]
        return [{"Contents": [{"Key": f"dsX/{subject}/eeg/{subject}_task-awake_eeg.edf"}]}]

    paginator = FakePaginator(handler)
    fake_s3_modules["client"] = FakeS3Client(paginator)
    labels = base_runner.list_s3_task_labels("openneuro.org", "dsX", max_subjects=3)
    assert labels == ["awake"]
    prefix_scans = [c for c in paginator.calls if c.get("Delimiter") == "/"]
    assert len(prefix_scans) == 1
    subject_scans = [c for c in paginator.calls if c.get("Delimiter") != "/"]
    assert len(subject_scans) == 3
    scanned_subjects = [c["Prefix"].rstrip("/").split("/")[-1] for c in subject_scans]
    assert scanned_subjects == ["sub-01", "sub-02", "sub-03"]


def test_empty_download_batches_do_not_spawn_a_pool(tmp_path, fake_s3_modules, monkeypatch):
    spawned = {"n": 0}
    real_pool = base_runner.ThreadPoolExecutor

    class CountingPool(real_pool):
        def __init__(self, *args, **kwargs):
            spawned["n"] += 1
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(base_runner, "ThreadPoolExecutor", CountingPool)

    def handler(kwargs):
        return [{"Contents": []}]

    fake_s3_modules["client"] = FakeS3Client(FakePaginator(handler))
    dest = base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path, required_duration_seconds=1., allow_network=True)
    assert dest == tmp_path / "sub-01"
    assert spawned["n"] == 0


def test_atomic_partial_is_not_promoted_and_foreign_part_is_preserved(
    tmp_path, fake_s3_modules
):
    dest_root = tmp_path / "work"
    subject = "sub-01"
    key = f"dsX/{subject}/file.json"
    payload = b"DATA"
    target = dest_root / subject / "file.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    stale = target.with_name(target.name + ".part")
    stale.write_bytes(b"NO")  # truncated leftover must not be treated as complete

    attempts = {"n": 0}

    def get_object_impl(**kwargs):
        attempts["n"] += 1
        assert kwargs["Key"] == key
        assert kwargs["Range"] == "bytes=0-3"
        return ranged_body(payload, kwargs["Range"])

    def handler(kwargs):
        return [{"Contents": [{"Key": key, "Size": 4}]}]

    client = FakeS3Client(FakePaginator(handler), get_object_impl=get_object_impl)
    fake_s3_modules["client"] = client
    dest = base_runner.sync_s3_subject("openneuro.org", "dsX", subject, dest_root, required_duration_seconds=1., allow_network=True)
    assert dest == dest_root / subject
    assert target.read_bytes() == payload
    assert stale.read_bytes() == b"NO"  # another writer's partial is not ours to delete
    assert attempts["n"] == 1
    assert client.download_calls == []


def test_matching_size_reuses_existing_file_without_redownload(tmp_path, fake_s3_modules):
    dest_root = tmp_path / "work"
    subject = "sub-01"
    key = f"dsX/{subject}/file.json"
    target = dest_root / subject / "file.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"DATA")

    def get_object_impl(**kwargs):
        raise AssertionError("must not re-transfer a complete object")

    def handler(kwargs):
        return [{"Contents": [{"Key": key, "Size": 4}]}]

    client = FakeS3Client(FakePaginator(handler), get_object_impl=get_object_impl)
    fake_s3_modules["client"] = client
    base_runner.sync_s3_subject("openneuro.org", "dsX", subject, dest_root, required_duration_seconds=1., allow_network=True)
    assert target.read_bytes() == b"DATA"
    assert client.download_calls == []
    assert client.get_object_calls == []
