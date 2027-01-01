# Unified spatial atlas

Open **Unified 3D Atlas** from the Command Centre, or visit
`/static/unified_spatial.html`. The workspace reuses the existing named GLB
anatomy and Holo-Atlas renderers; it does not manufacture a subject-specific brain.

## Views and provenance

- **Anatomy**: reference GLB, selectable named structures, category/hemisphere
  filters and cortex opacity. See [model attribution](/static/anatomy/ATTRIBUTION.md)
  for CC BY-SA and HCP data-use terms. Deep atlas structures are approximate.
- **EEG**: ds005620 per-subject, per-condition relative scalp-zone band power,
  projected illustratively onto fsaverage5; not cortical source localization.
  The legend spans 0–1 relative power. No interpolated condition is a recording.
- **Connectome**: ds006644 declares Schaefer parcel centroids in atlas space.
  Legacy exports may omit the coordinate-frame declaration; atlas registration,
  ordered labels, centroid correspondence and source identity are unverified.
  Contradictory declared frames are rejected. Edges are thresholded correlation
  connectivity, not tracts or causal connections. The slider can only further threshold exported edges
  (the export retains |r| ≥ 0.3). It cannot recover omitted edges.
- **Topology**: ds005620 derived winding rings and H1 birth-cell electrode
  pairs. A pair is not a traced cycle. Optional phase arrows are display glyphs.
- **Mapper**: force-directed feature-space graph, not an anatomical location.

The template, GLB, and MNI graph are not co-registered; views are deliberately
separate. No cross-dataset subject match is inferred. Data availability depends on
the existing exported artifacts and access rules; missing exports must remain
unavailable. The 3D renderers use pinned Three.js/Draco modules from jsDelivr
and require WebGL and network access, as do the existing atlas pages. No raw
recordings are fetched by this workspace.

Run `node --test apps/awareness_studio/tests/test_unified_spatial.mjs` for the
offline contract checks. Test browser rendering with the application serving
the static assets and its existing read-only endpoints. This is a research
visualization, not a diagnostic or consciousness measurement.


