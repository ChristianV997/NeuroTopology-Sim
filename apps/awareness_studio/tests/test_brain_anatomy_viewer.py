"""The reference brain anatomy viewer: files, credits and licence travel together."""

from __future__ import annotations

import hashlib
import json
import re
import struct
from collections import Counter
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


REMOVED_LABELS = {
    "White matter of telencephalon",
    "Fornix",
    "Anterior commissure",
    "Hippocampal commissure",
    "Posterior commissure",
    "Septum pellucidum",
    "Stria medullaris thalami",
}


def test_removed_structures_are_not_in_the_shipped_model() -> None:
    glb = _glb_json()
    nodes = [node["extras"] for node in glb["nodes"] if "mesh" in node]
    assert len(nodes) == len(glb["meshes"]) == 373
    assert not any(n["bx_cat"] == "tracts" or n["bx_source"].startswith("HCP1065") for n in nodes)
    # The unlicensed source is identified by its material, so neither may come back.
    assert "White matter" not in {material["name"] for material in glb["materials"]}
    manifest = json.loads((ANATOMY / "manifest.json").read_text(encoding="utf-8"))
    names = {n["bx_label"] for n in nodes} | {n["label"] for n in manifest["nodes"]}
    names |= {re.sub(r"\.[lr]$", "", item["name"]) for item in glb["nodes"] + glb["meshes"] + manifest["nodes"]}
    assert not {name.strip().lower() for name in names} & {label.lower() for label in REMOVED_LABELS}


def test_manifest_counts_match_the_remaining_structures() -> None:
    manifest = json.loads((ANATOMY / "manifest.json").read_text(encoding="utf-8"))
    counts = Counter(n["category"] for n in manifest["nodes"])
    assert {name: c["count"] for name, c in manifest["categories"].items()} == dict(counts)


def test_viewer_says_white_matter_tracts_are_not_included() -> None:
    page = (STATIC / "brain_anatomy.html").read_text(encoding="utf-8")
    assert '<p class="note">White-matter tracts are not included' in page
    script = page.split('<script type="module"', 1)[1].lower()
    assert not [label for label in REMOVED_LABELS if label.lower() in script]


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


def test_every_hcp_derived_atlas_is_credited_with_its_mesh_count() -> None:
    attribution = (ANATOMY / "ATTRIBUTION.md").read_text(encoding="utf-8")
    sources = Counter(node["extras"]["bx_source"] for node in _glb_json()["nodes"])
    rows = {
        "CIT168 (Pauli 2018)": "CIT168 subcortical (Pauli 2018)",
        "CIT168 amygdala (Tyszka 2016)": "CIT168 amygdala (Tyszka 2016)",
        "Najdenovska 2018": "Thalamic (Najdenovska 2018)",
        "Neudorfer 2020": "Hypothalamic (Neudorfer 2020)",
    }
    assert set(sources) == {*rows, "Z-Anatomy / BodyParts3D"}
    for source, row in rows.items():
        assert f"| {row} | {sources[source]} | " in attribution, source
    assert f"these {sum(sources[s] for s in rows)} meshes are HCP-derived" in attribution
    page = (STATIC / "brain_anatomy.html").read_text(encoding="utf-8")
    assert "Najdenovska) and hypothalamic (Neudorfer) atlases were all built from Human Connectome Project" in page
    for text in (attribution, page):
        assert "HCP Open Access Data Use" in " ".join(text.split())


def test_viewer_reports_when_the_3d_library_cannot_be_loaded() -> None:
    # A failed import stops the whole module, so the handler must be on the script tag itself.
    page = (STATIC / "brain_anatomy.html").read_text(encoding="utf-8")
    tag = re.search(r'<script type="module"([^>]*)>', page)
    assert tag and "onerror=" in tag[1]
    assert "getElementById('status').textContent" in tag[1]
    assert "could not start" in tag[1]
    assert "Check the local renderer assets" in tag[1]
    assert "https://" not in tag[1]
