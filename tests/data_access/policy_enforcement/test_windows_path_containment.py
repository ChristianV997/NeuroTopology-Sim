"""Lexical Windows containment checks, including on non-Windows hosts."""

import importlib.util
import os
import sys
from pathlib import Path

import pytest

from tools.data_access.policy_enforcement.paths import check_path_containment
from tools.fetch_ds000245 import BoundedAccessError


def _load_fetch_script():
    """Load scripts/fetch_real_datasets.py by path; it is a script, not a package module."""
    path = Path(__file__).resolve().parents[3] / "scripts" / "fetch_real_datasets.py"
    spec = importlib.util.spec_from_file_location("fetch_real_datasets_under_test", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def fetch_script(monkeypatch):
    script = _load_fetch_script()
    # Only the containment decision is under test; the request object validates itself.
    monkeypatch.setattr(script, "BoundedObjectRequest", lambda **fields: fields)
    return script


def _arguments(destination, output_root):
    return dict(
        destination=Path(destination),
        dataset_id="ds000245",
        bids_path="sub-01/eeg/sub-01_task-rest_eeg.edf",
        source_uri="https://example.invalid/sub-01_task-rest_eeg.edf",
        expected_size_bytes=1,
        source_sha256="0" * 64,
        cache_root=Path("cache"),
        output_root=Path(output_root),
        max_cache_bytes=1,
        chunk_range=object(),
        allow_network=False,
        final_consumer="test",
        eviction_metadata={"owner": "test"},
        chunk_sha256=None,
    )


def test_containment_check_receives_absolute_paths_for_relative_arguments(tmp_path, monkeypatch, fetch_script):
    monkeypatch.chdir(tmp_path)
    seen = []
    real_check = fetch_script.check_path_containment

    def record(root, candidate):
        seen.append((root, candidate))
        return real_check(root, candidate)

    monkeypatch.setattr(fetch_script, "check_path_containment", record)

    request = fetch_script._request_from_arguments(**_arguments("out/eeg/sub-01.edf", "out"))

    assert seen == [(str(Path.cwd() / "out"), str(Path.cwd() / "out" / "eeg" / "sub-01.edf"))]
    # The request stores the resolved root that was checked, not the relative argument.
    assert request["output_root"] == Path(os.path.realpath(Path.cwd() / "out"))


def test_relative_destination_that_escapes_the_root_is_still_refused(tmp_path, monkeypatch, fetch_script):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(BoundedAccessError, match="distinct child of output_root"):
        fetch_script._request_from_arguments(**_arguments("../outside/sub-01.edf", "out"))


def test_symlink_then_parent_is_resolved_before_check(tmp_path, fetch_script):
    root = tmp_path / "out"
    root.mkdir()
    target = tmp_path / "target" / "deep"
    target.mkdir(parents=True)
    try:
        (root / "link").symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks unavailable on this host")
    with pytest.raises(BoundedAccessError, match="distinct child of output_root"):
        fetch_script._request_from_arguments(**_arguments(root / "link" / ".." / "x.edf", root))


@pytest.mark.parametrize("root,candidate,expected", [
    (r"C:\cache", r"\\?\C:\cache\data\x", True),
    (r"\\?\C:\cache", "c:/CACHE/data/x", True),
    (r"C:\cache", r"\\?\C:\cache\..\secret", False),
    (r"\\?\C:\cache", r"C:\cache\..\secret", False),
    (r"C:\cache", r"C:\cache-other\x", False),
    (r"\\server\share\cache", r"\\?\UNC\SERVER\SHARE\cache\x", True),
    (r"\\server\share", r"\\?\UNC\SERVER\SHARE\x", True),
    (r"\\?\unc\server\share\cache", r"\\server\share\cache\..\secret", False),
    ("//?/C:/cache", "//?/C:/cache/../secret", False),
    (r"C:\cache", r"\\?\D:\cache\x", False),
    (r"C:\cache", r"\\?\GLOBALROOT\Device\x", False),
    (r"C:\cache", r"\\.\C:\cache\x", False),
    (r"C:\cache", r"C:cache\x", False),
    ("/cache", "C:relative", False),
    (r"\\server\share", r"\\server\share.\x", False),
    (r"C:\cache", r"C:\cache\.. \secret", False),
    (r"C:\cache", r"C:\cache\x:stream", False),
    (r"C:\cache", r"C:\cache\CON\x", False),
    (r"C:\cache", r"C:\cache\NUL.txt", False),
    (r"C:\cache", r"C:\cache\COM1.txt", False),
    (r"C:\cache", r"C:\cache\LPT1", False),
    (r"C:\cache", r"C:\cache\bad?name", False),
    (r"C:\cache", r"C:\cache\com1", False),
    (r"C:\cache", r"C:\cache\lpt9.log\x", False),
    (r"C:\cache", r"C:\cache\CONFIG\x", True),
    (r"C:\cache", r"C:\cache\NULLABLE.txt", True),
    (r"\\server\CON", r"\\server\CON\x", False),
    ("//srv/data", "//srv/data/a.", False),
    ("/srv/data", "/srv/data/a.", True),
])
def test_windows_containment(root, candidate, expected):
    assert check_path_containment(root, candidate).contained is expected


def test_extended_root_equality_is_not_a_child():
    assert not check_path_containment(r"C:\cache", r"\\?\C:\cache").contained
    assert check_path_containment(r"C:\cache", r"\\?\C:\cache", allow_equal=True).contained


def test_destination_reached_through_a_symlink_and_dotdot_is_refused(tmp_path, fetch_script):
    out = tmp_path / "out"
    target = tmp_path / "target" / "deep"
    target.mkdir(parents=True)
    out.mkdir()
    try:
        (out / "link").symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable on this host")
    # Lexically this is out/x.edf; physically it is target/x.edf, outside out/.
    with pytest.raises(BoundedAccessError, match="distinct child of output_root"):
        fetch_script._request_from_arguments(**_arguments(out / "link" / ".." / "x.edf", out))
