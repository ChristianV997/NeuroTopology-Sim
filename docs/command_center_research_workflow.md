# Command Center research workflow

Open the Awareness Studio Command Center using the existing web app. From
the repository root, in its configured environment, start the development
server with `uvicorn awareness_studio.web.app:app --reload --port 8000`.
Open `http://127.0.0.1:8000/command-center`. The research view is an inventory
of stages, lanes and gates. Refresh the view to read
`GET /command-center/research-workflow` from the same server.

## Reading the inventory

The response schema is `nts-research-workflow-ui/v1`. Stages describe the
workflow, lanes identify the available code paths and requirements, and gates
describe unresolved conditions. `CODE_PRESENT` and `NOT_IN_CHECKOUT` refer
only to source presence in this checkout. They do not indicate execution,
successful tests, data permission, or scientific validation. This endpoint
does not launch a job.

The default Spatial Deck offers an orbitable procedural mesh and a conceptual
workflow map. Drag to orbit, focus the canvas before scrolling to zoom, or use
the zoom buttons. Touch orbit is opt-in so the page can still scroll. Use Home
to reset when the canvas has focus. Arrow keys orbit; Enter selects the next
workflow stage. Stage buttons provide a non-canvas navigation alternative.
The mesh is synthetic, not a subject scan or a connectivity measurement.
Where WebXR immersive VR is available in a secure context, Enter VR opens a
user-initiated session. Desktop navigation remains available without WebXR.
The headset path requires separate device testing.

Keep the six conditioned readouts distinct. Neural response, perturbation
response, objective sensitivity, confidence, report and consequential action
require their own measurements. A synthetic matched comparison supplies
descriptive benchmark scores, not all six readouts. The HCP protocol has
separate family and acquisition gates; participant-only EEG splits cannot
establish family independence.

## Authorization and handoff

The unified runner and optional lanes are available on the referenced main
snapshot. A visible module does not establish that its dependencies or optional
backends work. Use the runner's doctor for dependency discovery and its demo
for synthetic execution:

    python -m tools.research_workflow doctor
    python -m tools.research_workflow demo

Missing matched dependencies cause demo to exit 3. Run the integrated
`tests/research_workflow` and `tests/research_workflow_e2e` tests in the
approved environment after integration. Optional backend checks require
their own installed dependencies and synthetic tests. Check actual CI job
steps for skips. No dashboard action authorizes recordings, checkpoints,
restricted family fields, services or live streams. Verify data terms,
source identity, split and preprocessing independently before any separately
authorized work. Never publish participant identifiers or credentials.

Standing remains HOLD / CONDITIONAL, `scientific_pass=false`,
`asankhata_firewall_intact=true`, `DIAGNOSTIC_FLOAT_ONLY`. Neither inventory
nor benchmark results establish subjective experience, awakening or Nibbāna.

For an optional offline browser smoke test, set `CHROME_BIN` to a local Chrome
executable and run `node apps/awareness_studio/tests/spatial_browser_smoke.mjs`
with a Node version providing WebSocket. It serves synthetic fixtures on
loopback. Set `NTS_SMOKE_SCREENSHOT` to an output path to capture the deck.
The smoke test does not validate an immersive headset or real scientific data.
