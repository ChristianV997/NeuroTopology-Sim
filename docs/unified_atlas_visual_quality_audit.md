# Unified Atlas visual-quality audit (diagnostic, HOLD / CONDITIONAL)

Governance: scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY. Synthetic fixtures only; pinned local three@0.166.1; external requests blocked.

Base: `claude/merge-all-integration-v2` (#758) @ `556b50babb2b2bbad3f8fd4a5f7365aa42df392f`.
Surfaces: `integrated_as_shipped` (#758 as is) and `integrated_with_polish` (#761/#770 `workstation_polish` mounted in-page, because #758 does not wire it).

Viewports: 1440x900, 1280x800, 900x800, 390x844, 320x640.
States: anatomy, EEG, topology, connectome, mapper, unavailable.

## Run
```
$env:NTS_VISUAL_AUDIT_REQUIRE_BROWSER=1
pytest apps/awareness_studio/tests/integration/test_visual_quality_audit.py -c apps/awareness_studio/pyproject.toml -v
```
Without Chrome / three root, browser cases skip (they are not passes).

## Latest observed result (after harness fix, Windows, real Chrome, software WebGL)
7 failed, 3 passed. Failures are reported product defects, intentionally not weakened. Screenshots/JSON reports are written outside the repo (artifacts dir).

## Defects (owner)
| ID | Owner |
|---|---|
| NTS-VIS-758-TABLET-900-NARROW-VIEWPORT (3D viewport 419px at 900x800) | Codex A |
| NTS-VIS-758-ANATOMY-FOOTER-STALE ("Loading reference anatomy…") | Codex A |
| NTS-VIS-758-DEFAULT-EEG-REJECTS-SYNTHETIC ("Source unavailable") | Codex B |
| NTS-VIS-758-UNPOLISHED-GROUPS-DOMINATE-INSPECTOR (polish unwired) | Codex A / #761 |
| NTS-VIS-LEGEND-HIDDEN-WHEN-EEG-CHECKED-IN-TOPOLOGY (with polish) | #761/#770 |
| NTS-VIS-COLORBAR-SHOWN-WHEN-EEG-UNAVAILABLE | Codex A / #761 |
| NTS-VIS-LONG-LABEL-CLIP-laptop_1280x800 (`.measure-row` lacks min-width:0 / wrap) | Codex A / #761 |

## Not tested
Physical GPU, WebXR hardware, screen readers, #752/#776 heads directly.
