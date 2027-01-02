"""No-network and lifecycle tests for the DANDI 000458 caller."""
from __future__ import annotations

import hashlib
import json
from dataclasses import replace

import pytest

from data.dandi_nwb_ingest import DandiAsset, IngestionContractError
from tools import stream_process_dandi000458 as stream


def _asset() -> DandiAsset:
    return DandiAsset(
        "000458",
        "0.230317.0039",
        "sub-01/sub-01_behavior+ecephys.nwb",
        "sub-01",
        "https://example.invalid/blobs/fake",
        128,
        "a" * 64,
    )


def _write_fixture_outputs(asset, out_dir, *_args, **_kwargs):
    stem = asset.path.rsplit("/", 1)[-1].replace("_behavior+ecephys.nwb", "")
    names = [f"{stem}_features_m.csv", f"{stem}_features_t.csv"]
    hashes = {}
    for name in names:
        data = f"fixture,{name}\n".encode()
        (out_dir / name).write_bytes(data)
        hashes[name] = hashlib.sha256(data).hexdigest()
    return {"success": True, "output_paths": names, "output_sha256": hashes}


def test_run_requires_permission_before_dandi_resolution(tmp_path):
    with pytest.raises(IngestionContractError, match="explicit network permission"):
        stream.run(
            str(tmp_path / "outputs" / "run"),
            1.0,
            1,
            2,
            None,
            None,
            output_root=str(tmp_path / "outputs"),
        )


def test_run_resumes_completed_asset_and_keeps_output_contained(tmp_path, monkeypatch):
    root = tmp_path / "outputs"
    out = root / "run"
    calls: list[str] = []
    monkeypatch.setattr(stream, "resolve_asset_blobs", lambda *args, **kwargs: [_asset()])

    def fake_process(asset, out_dir, *_args, **kwargs):
        calls.append(asset.path)
        assert kwargs["network_permission"] is True
        return _write_fixture_outputs(asset, out_dir)

    monkeypatch.setattr(stream, "process_asset", fake_process)
    assert stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root)) == 0
    assert stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root)) == 0
    assert calls == [_asset().path]
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["processed"][_asset().path]["success"] is True


def test_output_escape_is_rejected_before_resolution(tmp_path, monkeypatch):
    monkeypatch.setattr(stream, "resolve_asset_blobs", lambda *_args, **_kwargs: pytest.fail("resolution should not run"))
    with pytest.raises(IngestionContractError, match="inside output_root"):
        stream.run(
            str(tmp_path / "outside"),
            1.0,
            1,
            2,
            None,
            None,
            network_permission=True,
            output_root=str(tmp_path / "outputs"),
        )


def test_rejected_resume_does_not_replace_access_manifest(tmp_path, monkeypatch):
    root, out = tmp_path / "outputs", tmp_path / "outputs" / "run"
    monkeypatch.setattr(stream, "resolve_asset_blobs", lambda *a, **k: [_asset()])
    monkeypatch.setattr(stream, "process_asset", _write_fixture_outputs)
    stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root))
    access = out / "access_manifest.json"
    before = access.read_bytes()
    with pytest.raises(ValueError, match="run request differs"):
        stream.run(str(out), 2.0, 1, 2, None, None, network_permission=True, output_root=str(root))
    assert access.read_bytes() == before


@pytest.mark.parametrize("kind", ["unbound", "foreign", "invalid"])
def test_access_manifest_collision_rejected_before_checkpoint(tmp_path, monkeypatch, kind):
    root, out = tmp_path / "outputs", tmp_path / "outputs" / "run"
    monkeypatch.setattr(stream, "resolve_asset_blobs", lambda *a, **k: [_asset()])
    monkeypatch.setattr(stream, "process_asset", _write_fixture_outputs)
    if kind == "unbound":
        out.mkdir(parents=True)
        stream._write_manifest(out, [stream._access_contract(_asset(), allow_network=True)], allow_network=True)
    else:
        stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root))
        access = out / "access_manifest.json"
        access.write_text('{"foreign": true}' if kind == "foreign" else '{broken', encoding="utf-8")
    before = (out / "access_manifest.json").read_bytes()
    checkpoint = out / "manifest.json"
    checkpoint_before = checkpoint.read_bytes() if checkpoint.exists() else None
    with pytest.raises(ValueError, match="DANDI access manifest"):
        stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root))
    assert (out / "access_manifest.json").read_bytes() == before
    assert (checkpoint.read_bytes() if checkpoint.exists() else None) == checkpoint_before


@pytest.mark.parametrize("field,value", [
    ("subject_id", "sub-02"), ("blob_url", "https://example.invalid/other"),
    ("content_size", 256), ("checksum_sha256", "b" * 64),
])
def test_asset_descriptor_change_rejects_resume(tmp_path, monkeypatch, field, value):
    root, out = tmp_path / "outputs", tmp_path / "outputs" / "run"
    asset = _asset()
    monkeypatch.setattr(stream, "resolve_asset_blobs", lambda *a, **k: [asset])
    monkeypatch.setattr(stream, "process_asset", _write_fixture_outputs)
    stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root))
    before = (out / "access_manifest.json").read_bytes()
    asset = replace(asset, **{field: value})
    with pytest.raises(ValueError, match="run request differs"):
        stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root))
    assert (out / "access_manifest.json").read_bytes() == before


def test_process_asset_records_source_and_output_checksums(tmp_path, monkeypatch):
    import importlib

    windower = importlib.import_module("sciencer_d.btc_icft.level_m.dandi000458_windows_real")
    monkeypatch.setattr(windower, "build_and_extract_real_windows", lambda *args, **kwargs: ([], []))
    out = tmp_path / "out"
    out.mkdir()

    result = stream.process_asset(_asset(), out, 1.0, 1, 2, network_permission=True)

    assert result["source_checksum_sha256"] == "a" * 64
    assert result["source_checksum_status"] == "declared_unverified"
    assert set(result["output_paths"]) == {
        "sub-01_features_m.csv",
        "sub-01_features_t.csv",
    }
    assert all(len(value) == 64 for value in result["output_sha256"].values())
    stream._validate_completed_asset(_asset(), result, out)


@pytest.mark.parametrize(
    "checksum,status,expected",
    [(None, "unknown", None), ("A" * 64, "declared_unverified", "a" * 64)],
)
def test_bounded_access_checksum_is_never_full_object_verified(tmp_path, checksum, status, expected):
    asset = replace(_asset(), checksum_sha256=checksum)
    contract = stream._access_contract(asset, allow_network=False)
    stream._write_manifest(tmp_path, [contract], allow_network=False)
    manifest = json.loads((tmp_path / "access_manifest.json").read_text(encoding="utf-8"))
    entry = manifest["assets"][0]
    assert entry["checksum_status"] == status
    assert entry["expected_checksum"] == expected
    assert manifest["checksum_policy"] == "declared_sha256_unverified_no_full_object_read"
    with pytest.raises(ValueError, match="cannot verify"):
        replace(contract, checksum_status="verified").validate()


def test_invalid_declared_checksum_and_inconsistent_status_rejected():
    with pytest.raises(ValueError, match="SHA-256"):
        stream._access_contract(replace(_asset(), checksum_sha256="not-a-digest"), allow_network=True)
    contract = stream._access_contract(_asset(), allow_network=True)
    with pytest.raises(ValueError, match="status must match"):
        replace(contract, expected_checksum=None).validate()
    with pytest.raises(ValueError, match="status must match"):
        replace(contract, checksum_status="unknown").validate()


@pytest.mark.parametrize("damage", ["missing", "corrupt", "unsafe_path", "missing_hash", "bad_hash"])
def test_resume_rejects_invalid_outputs_before_rewriting_checkpoint(tmp_path, monkeypatch, damage):
    root, out = tmp_path / "outputs", tmp_path / "outputs" / "run"
    monkeypatch.setattr(stream, "resolve_asset_blobs", lambda *a, **k: [_asset()])
    monkeypatch.setattr(stream, "process_asset", _write_fixture_outputs)
    stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root))
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    result = manifest["processed"][_asset().path]
    name = result["output_paths"][0]
    if damage == "missing":
        (out / name).unlink()
    elif damage == "corrupt":
        (out / name).write_bytes(b"corrupted")
    elif damage == "unsafe_path":
        result["output_paths"][0] = "../outside.csv"
    elif damage == "missing_hash":
        del result["output_sha256"][name]
    else:
        result["output_sha256"][name] = "not-a-digest"
    if damage in {"unsafe_path", "missing_hash", "bad_hash"}:
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    before = manifest_path.read_bytes()
    access_before = (out / "access_manifest.json").read_bytes()
    monkeypatch.setattr(stream, "process_asset", lambda *a, **k: pytest.fail("must not process"))
    with pytest.raises(ValueError):
        stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root))
    assert manifest_path.read_bytes() == before
    assert (out / "access_manifest.json").read_bytes() == access_before


def test_resume_rejects_output_symlink(tmp_path, monkeypatch):
    asset = _asset()
    out = tmp_path / "out"
    out.mkdir()
    result = _write_fixture_outputs(asset, out)
    name = result["output_paths"][0]
    (out / name).unlink()
    target = tmp_path / "outside.csv"
    target.write_bytes(b"outside")
    try:
        (out / name).symlink_to(target)
    except (OSError, NotImplementedError):
        # Exercise the rejection branch on hosts without symlink privileges.
        # This fallback does not establish filesystem symlink behavior.
        link_path = out / name
        original_is_symlink = type(link_path).is_symlink
        monkeypatch.setattr(type(link_path), "is_symlink",
                            lambda path: path == link_path or original_is_symlink(path))
    with pytest.raises(ValueError, match="symlink"):
        stream._validate_completed_asset(asset, result, out)


def test_resume_rejects_declared_symlink_without_os_privileges(tmp_path, monkeypatch):
    """Exercise the rejection branch; the separate test covers real links."""
    from pathlib import Path

    asset = _asset()
    out = tmp_path / "out"
    out.mkdir()
    result = _write_fixture_outputs(asset, out)
    link_path = out / result["output_paths"][0]
    original_is_symlink = Path.is_symlink

    def declared_symlink(path):
        return path == link_path or original_is_symlink(path)

    monkeypatch.setattr(Path, "is_symlink", declared_symlink)
    with pytest.raises(ValueError, match="unsafe DANDI output symlink"):
        stream._validate_completed_asset(asset, result, out)


def test_colliding_asset_output_names_rejected_before_processing(tmp_path, monkeypatch):
    asset = _asset()
    other = replace(asset, path="other/sub-01_behavior+ecephys.nwb")
    monkeypatch.setattr(stream, "resolve_asset_blobs", lambda *a, **k: [asset, other])
    monkeypatch.setattr(stream, "process_asset", lambda *a, **k: pytest.fail("must not process"))
    with pytest.raises(ValueError, match="colliding output names"):
        stream.run(str(tmp_path / "outputs" / "run"), 1.0, 1, 2, None, None,
                   network_permission=True, output_root=str(tmp_path / "outputs"))


@pytest.mark.parametrize("manifest_kind", ["absent", "unbound", "failed"])
def test_existing_unowned_csv_is_never_overwritten(tmp_path, monkeypatch, manifest_kind):
    root, out = tmp_path / "outputs", tmp_path / "outputs" / "run"
    out.mkdir(parents=True)
    csv_path = out / "sub-01_features_m.csv"
    csv_path.write_bytes(b"keep existing data")
    manifest_path = out / "manifest.json"
    if manifest_kind == "unbound":
        manifest_path.write_text(json.dumps({"processed": {_asset().path: {"success": True}}}), encoding="utf-8")
    elif manifest_kind == "failed":
        manifest_path.write_text(json.dumps({
            "run_request_binding": {"schema": "fixture"},
            "processed": {_asset().path: {"error": "failed"}},
        }), encoding="utf-8")
    before = manifest_path.read_bytes() if manifest_path.exists() else None
    monkeypatch.setattr(stream, "resolve_asset_blobs", lambda *a, **k: [_asset()])
    monkeypatch.setattr(stream, "process_asset", lambda *a, **k: pytest.fail("must not process"))
    with pytest.raises(ValueError, match="unbound"):
        stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root))
    assert csv_path.read_bytes() == b"keep existing data"
    assert (manifest_path.read_bytes() if manifest_path.exists() else None) == before
    assert not (out / "access_manifest.json").exists()
    assert not (out / "dataset_run").exists()


def test_direct_asset_writer_never_truncates_existing_output(tmp_path):
    existing = tmp_path / "sub-01_features_t.csv"
    existing.write_bytes(b"preserve")
    with pytest.raises(ValueError, match="existing DANDI output"):
        stream.process_asset(_asset(), tmp_path, 1.0, 1, 2, network_permission=True)
    assert existing.read_bytes() == b"preserve"
    assert not (tmp_path / "sub-01_features_m.csv").exists()


def test_exclusive_csv_creation_does_not_truncate_late_collision(tmp_path):
    first, second = tmp_path / "first.csv", tmp_path / "second.csv"
    second.write_bytes(b"preserve")
    with pytest.raises(FileExistsError):
        stream._write_new_csvs([first, second], [[{"x": 1}], [{"x": 2}]])
    assert second.read_bytes() == b"preserve"


def _manifest_payload(**overrides) -> dict:
    payload = {
        "schema_version": "NeuroTopology.DandiBoundedAccessManifest.v1",
        "dataset_id": "000458",
        "version": "0.230317.0039",
        "assets": [],
    }
    payload.update(overrides)
    return payload


def test_manifest_refuses_to_replace_a_manifest_from_another_dandiset(tmp_path):
    manifest = tmp_path / "access_manifest.json"
    foreign = _manifest_payload(dataset_id="000001")
    manifest.write_text(json.dumps(foreign), encoding="utf-8")

    with pytest.raises(IngestionContractError, match="refusing to overwrite"):
        stream._write_manifest(tmp_path, [], allow_network=True)

    assert json.loads(manifest.read_text(encoding="utf-8")) == foreign


def test_manifest_refuses_to_replace_a_manifest_from_another_version(tmp_path):
    manifest = tmp_path / "access_manifest.json"
    foreign = _manifest_payload(version="0.000000.0001")
    manifest.write_text(json.dumps(foreign), encoding="utf-8")

    with pytest.raises(IngestionContractError, match="refusing to overwrite"):
        stream._write_manifest(tmp_path, [], allow_network=False)

    assert json.loads(manifest.read_text(encoding="utf-8")) == foreign


def test_manifest_refuses_to_replace_an_unreadable_file(tmp_path):
    manifest = tmp_path / "access_manifest.json"
    manifest.write_text("{not json", encoding="utf-8")

    with pytest.raises(IngestionContractError, match="refusing to overwrite"):
        stream._write_manifest(tmp_path, [], allow_network=False)

    assert manifest.read_text(encoding="utf-8") == "{not json"


def test_manifest_rerun_with_different_settings_is_refused_not_overwritten(tmp_path):
    manifest = tmp_path / "access_manifest.json"
    earlier = _manifest_payload(network_accessed=False)
    manifest.write_text(json.dumps(earlier), encoding="utf-8")

    with pytest.raises(ValueError, match="unbound DANDI access manifest"):
        stream._write_manifest(tmp_path, [], allow_network=True)

    assert json.loads(manifest.read_text(encoding="utf-8")) == earlier



def test_run_reports_failed_asset_until_successful_retry(tmp_path, monkeypatch):
    root, out = tmp_path / "outputs", tmp_path / "outputs" / "run"
    monkeypatch.setattr(stream, "resolve_asset_blobs", lambda *a, **k: [_asset()])

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(stream, "process_asset", fail)
    assert stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root)) == 1
    monkeypatch.setattr(stream, "process_asset", _write_fixture_outputs)
    assert stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root)) == 0
    assert stream.run(str(out), 1.0, 1, 2, None, None, network_permission=True, output_root=str(root)) == 0
