"""Validate BrainVision references before any bounded EEG transfer is scheduled.

Only literal, listed sibling basenames are accepted. In particular, never rely
on a reader's missing-file fallback or on platform-specific path normalization.
"""
from __future__ import annotations

import configparser
import re
from pathlib import Path, PureWindowsPath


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


def validate_brainvision_references(eeg_key: str, header_key: str, listed: dict[str, dict],
                                    dest: Path, prefix: str, max_bytes: int) -> None:
    """Check exact S3 keys and local sidecars; never open an unlisted reference."""
    root = dest.resolve()
    directory = eeg_key.rsplit("/", 1)[0]

    def local(key: str, *, sidecar: bool) -> Path:
        if key not in listed or not key.startswith(prefix):
            raise _fail(f"not a listed sibling: {key}")
        path = root / key[len(prefix):]
        # Reject symlinks/junctions, including intermediate directories. For
        # EEG the leaf need not exist yet, but its parent must be contained.
        if path.resolve() != path:
            raise _fail(f"local path is not the exact sibling: {key}")
        if sidecar and (not path.is_file() or path.stat().st_size != listed[key]["Size"]):
            raise _fail(f"missing or incorrectly sized local sidecar: {key}")
        return path

    local(eeg_key, sidecar=False)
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
