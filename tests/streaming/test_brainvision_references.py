"""Synthetic S3 reference preflight: no network or EEG readers."""
import pytest

from tools.streaming import base_runner
from tests.performance.streaming_optimization.conftest import FakePaginator, FakeS3Client, ranged_body


STEM = "dsX/sub-01/eeg/sub-01_task-awake_eeg"
NAME = STEM.rsplit("/", 1)[-1]
HEADER = ("Brain Vision Data Exchange Header File Version 1.0\n"
          "[Common Infos]\nCodepage=UTF-8\n"
          f"DataFile={NAME}.eeg\nMarkerFile={NAME}.vmrk\n"
          "DataFormat=BINARY\nDataOrientation=MULTIPLEXED\n"
          "NumberOfChannels=2\nSamplingInterval=1000\n"
          "[Binary Infos]\nBinaryFormat=IEEE_FLOAT_32\n")
MARKER = ("Brain Vision Data Exchange Marker File, Version 1.0\n"
          f"[Common Infos]\nCodepage=UTF-8\nDataFile={NAME}.eeg\n[Marker Infos]\n")


def _sync(tmp_path, fake_s3_modules, header=HEADER, marker=MARKER, extras=None):
    payloads = {STEM + ".vhdr": header.encode(), STEM + ".eeg": b"E" * 80_000}
    if marker is not None:
        payloads[STEM + ".vmrk"] = marker.encode()
    payloads.update(extras or {})
    objects = [{"Key": key, "Size": len(data)} for key, data in payloads.items()]
    client = FakeS3Client(FakePaginator(lambda _: [{"Contents": objects}]),
                          get_object_impl=lambda **kw: ranged_body(payloads[kw["Key"]], kw["Range"]))
    fake_s3_modules["client"] = client
    try:
        dest = base_runner.sync_s3_subject("openneuro.org", "dsX", "sub-01", tmp_path,
                                           required_duration_seconds=1., allow_network=True)
    except Exception as exc:
        exc.calls = client.get_object_calls
        raise
    return dest, client


def test_exact_listed_triplet_and_absent_marker(tmp_path, fake_s3_modules):
    dest, client = _sync(tmp_path / "triplet", fake_s3_modules)
    assert (dest / "eeg" / (NAME + ".eeg")).stat().st_size == 8000
    assert {c["Key"] for c in client.get_object_calls} == {STEM + ext for ext in (".vhdr", ".vmrk", ".eeg")}
    header = HEADER.replace(f"MarkerFile={NAME}.vmrk\n", "")
    _, client = _sync(tmp_path / "no-marker", fake_s3_modules, header, None)
    assert any(c["Key"] == STEM + ".eeg" for c in client.get_object_calls)


@pytest.mark.parametrize("ref", [
    "../outside.eeg", r"..\outside.eeg", "/outside.eeg", r"C:\outside.eeg",
    "C:outside.eeg", r"\\server\share\outside.eeg", "other.eeg", "", "CON.eeg",
    "sub-01.eeg:stream", "./sub-01.eeg", "sub-01.eeg ",
])
@pytest.mark.parametrize("field", ["header", "marker"])
def test_unsafe_or_wrong_datafile_never_fetches_eeg(tmp_path, fake_s3_modules, ref, field):
    original = f"DataFile={NAME}.eeg"
    header = HEADER.replace(original, f"DataFile={ref}") if field == "header" else HEADER
    marker = MARKER.replace(original, f"DataFile={ref}") if field == "marker" else MARKER
    # Platform path validation may reject the request before reference parsing.
    with pytest.raises(ValueError, match="fail-closed") as err:
        _sync(tmp_path, fake_s3_modules, header, marker)
    assert all(not c["Key"].endswith(".eeg") for c in err.value.calls)


@pytest.mark.parametrize("ref", ["../outside.vmrk", r"..\outside.vmrk", "/outside.vmrk",
                                  r"C:\outside.vmrk", "other.vmrk", "CON.vmrk"])
def test_unsafe_or_unlisted_marker_never_fetches_eeg(tmp_path, fake_s3_modules, ref):
    header = HEADER.replace(f"MarkerFile={NAME}.vmrk", f"MarkerFile={ref}")
    with pytest.raises(ValueError, match="fail-closed.*BrainVision reference") as err:
        _sync(tmp_path, fake_s3_modules, header)
    assert all(not c["Key"].endswith(".eeg") for c in err.value.calls)


@pytest.mark.parametrize("header,marker", [
    (HEADER.replace(f"DataFile={NAME}.eeg", f"DataFile={NAME}.eeg\ndatafile=other.eeg"), MARKER),
    (HEADER.replace(f"MarkerFile={NAME}.vmrk", f"MarkerFile={NAME}.vmrk\nmarkerfile=other.vmrk"), MARKER),
    (HEADER, MARKER.replace(f"DataFile={NAME}.eeg", "")),
    (HEADER, MARKER.replace(f"DataFile={NAME}.eeg", f"DataFile={NAME}.eeg\ndatafile=other.eeg")),
    (HEADER.replace(f"MarkerFile={NAME}.vmrk\n", ""), MARKER),
    (HEADER.replace("Codepage=UTF-8", "Codepage=UTF-7"), MARKER),
    (HEADER, None),
])
def test_missing_or_ambiguous_references_fail_before_eeg(tmp_path, fake_s3_modules, header, marker):
    with pytest.raises(ValueError, match="fail-closed.*BrainVision reference") as err:
        _sync(tmp_path, fake_s3_modules, header, marker)
    assert all(not c["Key"].endswith(".eeg") for c in err.value.calls)


def test_all_recordings_checked_before_any_eeg(tmp_path, fake_s3_modules):
    other = "dsX/sub-01/eeg/sub-01_run-02_eeg"
    extras = {other + ".vhdr": HEADER.replace(NAME, other.rsplit("/", 1)[-1]).encode(),
              other + ".vmrk": MARKER.replace(NAME, other.rsplit("/", 1)[-1]).replace("DataFile=", "DataFile=../").encode(),
              other + ".eeg": b"E" * 80_000}
    with pytest.raises(ValueError, match="BrainVision reference|fail-closed: S3 object key escapes target directory") as err:
        _sync(tmp_path, fake_s3_modules, extras=extras)
    assert all(not c["Key"].endswith(".eeg") for c in err.value.calls)


def test_case_collisions_rejected_before_transfer(tmp_path, fake_s3_modules):
    with pytest.raises(ValueError, match="duplicate BrainVision header|ambiguous case-colliding") as err:
        _sync(tmp_path, fake_s3_modules, extras={STEM + ".VHDR": HEADER.encode()})
    assert err.value.calls == []


def test_orphan_header_rejected_before_transfer(tmp_path, fake_s3_modules):
    orphan = "dsX/sub-01/eeg/sub-01_orphan.vhdr"
    with pytest.raises(ValueError, match="unpaired BrainVision header") as err:
        _sync(tmp_path, fake_s3_modules, extras={orphan: HEADER.encode()})
    assert err.value.calls == []


def test_unlisted_local_marker_is_not_a_fallback(tmp_path, fake_s3_modules):
    folder = tmp_path / "sub-01" / "eeg"
    folder.mkdir(parents=True)
    (folder / (NAME + ".vmrk")).write_text(MARKER, encoding="utf-8")
    with pytest.raises(ValueError, match="not a listed sibling") as err:
        _sync(tmp_path, fake_s3_modules, marker=None)
    assert all(not c["Key"].endswith(".eeg") for c in err.value.calls)


def test_listed_marker_may_have_a_different_basename_if_it_points_to_eeg(tmp_path, fake_s3_modules):
    marker_key = "dsX/sub-01/eeg/alternate.vmrk"
    header = HEADER.replace(NAME + ".vmrk", "alternate.vmrk")
    dest, client = _sync(tmp_path, fake_s3_modules, header, None, {marker_key: MARKER.encode()})
    assert (dest / "eeg" / "alternate.vmrk").is_file()
    assert any(c["Key"] == STEM + ".eeg" for c in client.get_object_calls)


def test_local_sidecar_symlink_rejected(tmp_path):
    from tools.streaming.brainvision_refs import validate_brainvision_references

    root = tmp_path / "subject"
    folder = root / "eeg"
    folder.mkdir(parents=True)
    outside = tmp_path / "outside.vmrk"
    outside.write_text(MARKER, encoding="utf-8")
    (folder / (NAME + ".vhdr")).write_text(HEADER, encoding="utf-8")
    try:
        (folder / (NAME + ".vmrk")).symlink_to(outside)
    except OSError:
        pytest.skip("symlink creation unavailable")
    listed = {STEM + ext: {"Size": len(data.encode())}
              for ext, data in ((".vhdr", HEADER), (".vmrk", MARKER))}
    listed[STEM + ".eeg"] = {"Size": 80_000}
    with pytest.raises(ValueError, match="exact sibling"):
        validate_brainvision_references(STEM + ".eeg", STEM + ".vhdr", listed,
                                        root, "dsX/sub-01/", 1024 * 1024)
