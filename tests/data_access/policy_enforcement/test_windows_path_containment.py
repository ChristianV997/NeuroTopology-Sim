"""Lexical Windows containment checks, including on non-Windows hosts."""

import pytest

from tools.data_access.policy_enforcement.paths import check_path_containment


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
])
def test_windows_containment(root, candidate, expected):
    assert check_path_containment(root, candidate).contained is expected


def test_extended_root_equality_is_not_a_child():
    assert not check_path_containment(r"C:\cache", r"\\?\C:\cache").contained
    assert check_path_containment(r"C:\cache", r"\\?\C:\cache", allow_equal=True).contained
