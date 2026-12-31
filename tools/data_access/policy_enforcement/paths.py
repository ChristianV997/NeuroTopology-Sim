"""Cross-platform lexical path-containment checks.

The check is intentionally lexical and deterministic.  Runtime callers that
open files should additionally resolve symlinks before opening them.
"""

from __future__ import annotations

import ntpath
import posixpath
import re
from dataclasses import dataclass
from pathlib import PureWindowsPath


@dataclass(frozen=True)
class PathContainment:
    root: str
    candidate: str
    contained: bool
    style: str
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "root": self.root,
            "candidate": self.candidate,
            "contained": self.contained,
            "style": self.style,
            "reason": self.reason,
        }


_WINDOWS_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{n}" for n in "123456789"} | {f"LPT{n}" for n in "123456789"}
    | {f"{prefix}{sup}" for prefix in ("COM", "LPT") for sup in "\u00b9\u00b2\u00b3"}
)


def _is_reserved_windows_name(component: str) -> bool:
    """True for device names such as CON, nul.txt or COM1.log, which Win32 maps to devices."""
    return component.split(".", 1)[0].rstrip(" ").upper() in _WINDOWS_RESERVED_NAMES


def _style(root: str, candidate: str) -> str:
    """Choose the lexical rules for a pair of paths.

    A forward-slash UNC prefix ("//server/share") uses Windows rules, so a POSIX-looking
    path that starts with "//" is checked as Windows too. That is fail-closed: for
    example "//srv/data/a." is refused while "/srv/data/a." is accepted.
    """
    if re.match(r"^[A-Za-z]:", root) or re.match(r"^[A-Za-z]:", candidate):
        return "windows"
    if "\\" in root or "\\" in candidate or root.startswith("//") or candidate.startswith("//"):
        return "windows"
    return "posix"


def _normalize_windows_absolute(path: str) -> str:
    """Normalize ordinary and extended drive/UNC paths into one lexical form.

    Reject device namespaces, drive-relative paths and ambiguous Win32
    components instead of resolving them against a process-specific cwd.
    """
    path = path.replace("/", "\\")
    if path[:8].lower() == "\\\\?\\unc\\":
        path = "\\\\" + path[8:]
    elif path.startswith("\\\\?\\"):
        path = path[4:]
        if not re.match(r"^[A-Za-z]:\\", path):
            raise ValueError("unsupported extended device path")
    if path.startswith(("\\\\.\\", "\\\\?\\")):
        raise ValueError("unsupported device path")
    drive, tail = ntpath.splitdrive(path)
    if re.fullmatch(r"[A-Za-z]:", drive):
        if not tail.startswith("\\"):
            raise ValueError("drive-relative path")
    elif drive.startswith("\\\\"):
        parts = drive[2:].split("\\")
        if len(parts) != 2 or any(not p or p.endswith((" ", ".")) or "?" in p or ":" in p for p in parts):
            raise ValueError("invalid UNC root")
        if any(_is_reserved_windows_name(p) for p in parts):
            raise ValueError("reserved Windows device name in UNC root")
        if not tail:
            path += "\\"
    else:
        raise ValueError("absolute Windows path required")
    if any(p not in ("", ".", "..") and
           (p.endswith((" ", ".")) or any(c in '<>:"|?*' or ord(c) < 32 for c in p)
            or PureWindowsPath(p).is_reserved()) for p in tail.split("\\")):
        raise ValueError("ambiguous Windows component")
    if any(_is_reserved_windows_name(p) for p in tail.split("\\")):
        raise ValueError("reserved Windows device name")
    return ntpath.normcase(ntpath.normpath(path))


def check_path_containment(root: str, candidate: str, *, allow_equal: bool = False) -> PathContainment:
    """Check that ``candidate`` is a strict child of ``root`` by path style."""
    if not isinstance(root, str) or not isinstance(candidate, str) or not root or not candidate:
        return PathContainment(str(root), str(candidate), False, "unknown", "root and candidate are required")
    style = _style(root, candidate)
    module = ntpath if style == "windows" else posixpath
    try:
        if "\x00" in root or "\x00" in candidate:
            raise ValueError("NUL in path")
        if style == "windows":
            root_norm = _normalize_windows_absolute(root)
            candidate_norm = _normalize_windows_absolute(candidate)
        else:
            root_norm = module.normpath(module.abspath(root))
            candidate_norm = module.normpath(module.abspath(candidate))
        common = module.commonpath([root_norm, candidate_norm])
    except ValueError:
        return PathContainment(root, candidate, False, style, "invalid path or different roots")
    same = candidate_norm == root_norm
    contained = common == root_norm and (allow_equal or not same)
    if contained:
        reason = "candidate is contained"
    elif same:
        reason = "candidate equals root; a distinct child is required"
    else:
        reason = "candidate escapes configured root"
    return PathContainment(root, candidate, contained, style, reason)
