"""Validate BrainVision references before any bounded EEG transfer is scheduled.

Only literal, listed sibling basenames are accepted. In particular, never rely
on a reader's missing-file fallback or on platform-specific path normalization.
"""
from __future__ import annotations

import configparser
import re
import stat
from pathlib import Path, PurePath, PureWindowsPath


def _fail(message: str) -> ValueError:
    return ValueError(f"fail-closed: BrainVision reference: {message}")


def _common_infos(path: Path, max_bytes: int) -> configparser.SectionProxy:
    # MNE accepts UTF-8 and legacy ANSI/Latin-1 BrainVision files. Restrict
    # explicit codepages to ASCII-compatible encodings so its interpretation
    # of reference names cannot differ from ours.
    with path.open("rb") as stream:
        raw = stream.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise _fail(f"sidecar exceeds byte cap: {path}")
    codepages = re.findall(rb"Codepage=([^\r\n]+)", raw, re.IGNORECASE)
    if len(codepages) > 1 or any(cp.strip().upper() not in {
        b"UTF-8", b"UTF8", b"ANSI", b"CP1252", b"ISO-8859-1", b"LATIN-1", b"LATIN1",
    } for cp in codepages):
        raise _fail(f"unsupported or ambiguous Codepage in {path}")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    lines = text.splitlines()
    if lines and lines[0].startswith("Brain Vision "):
        lines = lines[1:]
    # Free-form comments and marker entries are not configuration fields.
    body = "\n".join(lines)
    body = re.split(r"(?m)^\[(?:Comment|Marker Infos)\][ \t]*$", body, maxsplit=1)[0]
    cfg = configparser.ConfigParser(interpolation=None, strict=True)
    try:
        cfg.read_string(body)
    except configparser.Error as exc:
        raise _fail(f"invalid or duplicate fields in {path}") from exc
    sections = [s for s in cfg.sections() if s in ("Common Infos", "Common infos")]
    if len(sections) != 1 or cfg.defaults():
        raise _fail(f"missing or ambiguous Common Infos in {path}")
    return cfg[sections[0]]


def _basename(value: str | None, suffix: str, field: str) -> str:
    if (not value or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", value)
            or value.endswith(".") or PureWindowsPath(value).is_reserved()
            or not value.lower().endswith(suffix)):
        raise _fail(f"invalid {field} basename")
    return value


def _comparison_path(path: PurePath) -> PurePath:
    """Unify only equivalent Windows drive/UNC extended-path spellings."""
    if isinstance(path, PureWindowsPath):
        value = str(path)
        if value.startswith("\\\\?\\"):
            tail = value[4:]
            if tail[:4].upper() == "UNC\\":
                return PureWindowsPath("\\\\" + tail[4:])
            if re.match(r"^[A-Za-z]:\\", tail):
                return PureWindowsPath(tail)
    return path


def _reject_link(path: Path, key: str) -> None:
    # lstat also detects dangling links. Windows junctions are reparse points,
    # including on Python versions without Path.is_junction().
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise _fail(f"cannot inspect local sibling: {key}") from exc
    if (stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)):
        raise _fail(f"local path is not the exact sibling: {key}")


def validate_brainvision_references(eeg_key: str, header_key: str, listed: dict[str, dict],
                                    dest: Path, prefix: str, max_bytes: int) -> None:
    """Check exact S3 keys and local sidecars; never open an unlisted reference."""
    _reject_link(dest, str(dest))
    root = dest.resolve()
    comparison_root = _comparison_path(root)
    directory = eeg_key.rsplit("/", 1)[0]

    def local(key: str, *, sidecar: bool) -> Path:
        if key not in listed or not key.startswith(prefix):
            raise _fail(f"not a listed sibling: {key}")
        parts = key[len(prefix):].split("/")
        if any(not part or part.endswith((" ", ".")) or "\\" in part or ":" in part
               or "\x00" in part or PureWindowsPath(part).is_reserved() for part in parts):
            raise _fail(f"local path is not the exact sibling: {key}")
        path = root
        for part in parts:
            path = path / part
            _reject_link(path, key)
        # Compare resolved paths after removing only equivalent Windows
        # prefixes. The EEG leaf may not exist yet. Require containment and
        # exact relative spelling, not merely case-insensitive Path equality.
        try:
            relative = _comparison_path(path.resolve()).relative_to(comparison_root)
        except (OSError, RuntimeError, ValueError) as exc:
            raise _fail(f"local path is not the exact sibling: {key}") from exc
        if relative.parts != tuple(parts):
            raise _fail(f"local path is not the exact sibling: {key}")
        if sidecar and (not path.is_file() or path.stat().st_size != listed[key]["Size"]):
            raise _fail(f"missing or incorrectly sized local sidecar: {key}")
        return path

    local(eeg_key, sidecar=False)
    if header_key[:-5] != eeg_key[:-4] or header_key[-5:].lower() != ".vhdr":
        raise _fail(f"header is not the listed EEG sibling: {header_key}")
    header = local(header_key, sidecar=True)
    common = _common_infos(header, max_bytes)
    data = _basename(common.get("DataFile"), ".eeg", "DataFile")
    if f"{directory}/{data}" != eeg_key:
        raise _fail(f"DataFile does not name the listed bounded EEG for {header_key}")
    marker = common.get("MarkerFile")
    if marker is None or marker == "":
        # A missing marker is allowed only when no same-stem marker was
        # listed. Never let a reader discover or substitute a local file.
        stem = header_key[:-5].casefold()
        if any(key[:-5].casefold() == stem and key.lower().endswith(".vmrk") for key in listed):
            raise _fail(f"listed marker without MarkerFile in {header_key}")
        return
    marker = _basename(marker, ".vmrk", "MarkerFile")
    marker_key = f"{directory}/{marker}"
    marker_path = local(marker_key, sidecar=True)
    marker_data = _basename(_common_infos(marker_path, max_bytes).get("DataFile"), ".eeg", "marker DataFile")
    if marker_data != data:
        raise _fail(f"marker DataFile does not name the listed bounded EEG for {marker_key}")
