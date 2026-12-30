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
    for region in ("cortex", "deep_grey", "diencephalon", "brainstem", "cerebellum", "ventricles"):
        assert any(n["bx_cat"] == region for n in nodes), region


def test_removed_structures_are_not_in_the_shipped_model() -> None:
    nodes = [node["extras"] for node in _glb_json()["nodes"] if "mesh" in node]
    assert len(nodes) == 381
    assert not any(n["bx_cat"] == "tracts" or n["bx_source"].startswith("HCP1065") for n in nodes)
    assert not any(n["bx_label"] == "White matter of telencephalon" for n in nodes)


def test_viewer_shows_licence_and_is_reachable_from_the_unified_atlas() -> None:
    page = (STATIC / "brain_anatomy.html").read_text(encoding="utf-8")
    assert "CC BY-SA 4.0" in page
    assert "/static/anatomy/LICENSE-CC-BY-SA-4.0.txt" in page
    assert "Attribution-ShareAlike 4.0" in (ANATOMY / "LICENSE-CC-BY-SA-4.0.txt").read_text(encoding="utf-8")
    atlas = (STATIC / "unified_atlas.html").read_text(encoding="utf-8")
    assert '"/static/brain_anatomy.html"' in atlas


HCP_ACKNOWLEDGMENT = (
    "Data were provided [in part] by the Human Connectome Project, WU-Minn Consortium "
    "(Principal Investigators: David Van Essen and Kamil Ugurbil; 1U54MH091657) funded by the "
    "16 NIH Institutes and Centers that support the NIH Blueprint for Neuroscience Research; and "
    "by the McDonnell Center for Systems Neuroscience at Washington University."
)


def test_credits_cover_hcp_terms_and_the_models_z_anatomy_lists() -> None:
    for path in (ANATOMY / "ATTRIBUTION.md", STATIC / "brain_anatomy.html"):
        text = " ".join(path.read_text(encoding="utf-8").split())
        assert HCP_ACKNOWLEDGMENT in text, path.name
        assert "wu-minn-hcp-consortium-open-access-data-use-terms" in text, path.name
        assert "redistribut" in text, path.name
        for credit in ("Brainder", "CC BY-SA 3.0", "University of Washington", "University of Dundee"):
            assert credit in text, (path.name, credit)


def test_viewer_reports_when_the_3d_library_cannot_be_loaded() -> None:
    # A failed import stops the whole module, so the handler must be on the script tag itself.
    page = (STATIC / "brain_anatomy.html").read_text(encoding="utf-8")
    tag = re.search(r'<script type="module"([^>]*)>', page)
    assert tag and "onerror=" in tag[1]
    assert "getElementById('status').textContent" in tag[1]
    assert "could not be loaded" in tag[1]
