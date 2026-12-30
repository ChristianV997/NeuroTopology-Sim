"""The reference brain anatomy viewer: files, credits and licence travel together."""

from __future__ import annotations

import hashlib
import json
import re
import struct
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "awareness_studio" / "web" / "static"
ANATOMY = STATIC / "anatomy"


def _glb_json() -> dict:
    data = (ANATOMY / "brain.glb").read_bytes()
    assert data[:4] == b"glTF"
    length = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20 : 20 + length])


def test_model_files_match_the_checksums_in_the_attribution() -> None:
    attribution = (ANATOMY / "ATTRIBUTION.md").read_text(encoding="utf-8")
    for name in ("brain.glb", "manifest.json"):
        digest = hashlib.sha256((ANATOMY / name).read_bytes()).hexdigest()
        assert re.search(rf"`{re.escape(name)}` \| `{digest}`", attribution), name


def test_every_mesh_is_named_and_matches_the_manifest() -> None:
    manifest = json.loads((ANATOMY / "manifest.json").read_text(encoding="utf-8"))
    nodes = [node["extras"] for node in _glb_json()["nodes"] if "mesh" in node]
    assert {n["bx_id"] for n in nodes} == {n["id"] for n in manifest["nodes"]}
    assert all(n["bx_label"] and n["bx_cat"] in manifest["categories"] for n in nodes)
    for region in ("cortex", "deep_grey", "diencephalon", "brainstem", "cerebellum", "ventricles", "tracts"):
        assert any(n["bx_cat"] == region for n in nodes), region


def test_viewer_shows_licence_and_is_reachable_from_the_unified_atlas() -> None:
    page = (STATIC / "brain_anatomy.html").read_text(encoding="utf-8")
    assert "CC BY-SA 4.0" in page
    assert "/static/anatomy/LICENSE-CC-BY-SA-4.0.txt" in page
    assert "Attribution-ShareAlike 4.0" in (ANATOMY / "LICENSE-CC-BY-SA-4.0.txt").read_text(encoding="utf-8")
    atlas = (STATIC / "unified_atlas.html").read_text(encoding="utf-8")
    assert '"/static/brain_anatomy.html"' in atlas
