# Unified atlas integration candidate

This draft stacks on #704 and incorporates pinned, isolated UI components from
#700, #701 and #702. #703 remains the independent E2E harness; its integration
checks should be rerun against the combined candidate. The source PRs remain independently reviewable;
do not merge both copies of the same files. Reconcile their owners before
retargeting or superseding any PR.

The atlas uses distinct reference-anatomy, scalp-projection, MNI correlation,
sensor-topology and feature-space views. The workflow graph is a repository
inventory, not an anatomical or evidential network. The inspector receives
only same-origin, active-frame, selection-checked messages. This is not
authentication of source recordings. The viewer requires per-snapshot
subject and condition metadata. Existing unbound snapshots remain unavailable;
exporter changes and any re-export require a separate owner review and data
authorization. No raw recording access is performed by this integration.

The scientific panel overview is inventory context: missing measurement
surfaces are not imputed. Browser smoke uses synthetic API fixtures and local
reference assets, with WebGL and pinned external Three.js/Draco dependencies.
Hardware XR, assistive technology and real recordings require separate checks.

Governance remains HOLD / CONDITIONAL, scientific_pass=false,
asankhata_firewall_intact=true, DIAGNOSTIC_FLOAT_ONLY.

Run the Node atlas and research-panel tests. The browser smoke accepts
CHROME_BIN and requires Node WebSocket support.
The #703 FastAPI E2E suite should be run against the combined tree; optional CDN 3D
checks remain explicitly opt-in. A passing digest, fixture or UI test is not a
scientific validation.
