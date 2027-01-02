# Atlas integration handoff

Base: #705 at 9d717ac1. Scientific inspector: #701 at 669b7610.
Accessibility: #702 at 9563c6b8. Reference registration modules: #706 at
1681e822. Browser harness: #707 at 989855c6.

The workspace owns navigation and camera commands. The accessibility companion
is mounted inside a disclosure and delegates host shortcuts and motion controls.
The reference context checks the fetched manifest SHA-256 against the pinned
descriptor before showing structure provenance. The optional mesh audit separately
fetches and hashes the GLB and reports the coarse LOD plan and its count source.
Neither check establishes subject-to-template registration. Scene-local geometry
remains unregistered; no EEG or MNI overlay is authorized by these checks.
The shell binds API keys to the configured origin, drops cached backend state on
switch, and leaves local navigation available when the backend is unavailable.
Unaligned GLB/manifest IDs and stale inspector updates fail closed.
No GPU performance or physical headset validation is implied.

Run the Node tests in apps/awareness_studio/tests and the browser suite in
apps/awareness_studio/tests/integration with NTS_E2E_REQUIRE_BROWSER=1 and a
local three@0.166.1 directory. Browser tests use synthetic data and the committed
reference geometry. Browser support is separate from clinical or scientific
validation. HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
