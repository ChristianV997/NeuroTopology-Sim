# Atlas integration handoff

Base: #705 at 9d717ac1. Scientific inspector: #701 at 56044f7f.
Accessibility: #702 at 9a0c450c. Reference registration modules: #706 at
6227635d. Browser harness: #707 at 23247aef.

The workspace owns navigation and camera commands. The accessibility companion
is mounted inside a disclosure and delegates host shortcuts and motion controls.
The reference context checks the fetched manifest SHA-256 against the pinned
descriptor before showing structure provenance. This checks the manifest only,
not the GLB bytes at runtime or a subject-to-template registration. Scene-local
geometry remains unregistered; no EEG or MNI overlay is authorized by this check.
No GPU performance or physical headset validation is implied.

Run the Node tests in apps/awareness_studio/tests and the browser suite in
apps/awareness_studio/tests/integration with NTS_E2E_REQUIRE_BROWSER=1 and a
local three@0.166.1 directory. Browser tests use synthetic data and the committed
reference geometry. Browser support is separate from clinical or scientific
validation. HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
