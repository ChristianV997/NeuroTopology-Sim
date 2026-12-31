# Precomputed research input bundle

`tools.research_input_bundle.build_bundle` accepts finite epoch × channel × sample arrays, integer labels, participant and channel IDs, reference, units, sampling frequency, dataset ID, explicit valid-row mask and half-open sample windows bound to recording and clock IDs. Invalid rows are rejected; filter upstream with a separate attrition ledger.

Call `args, kwargs = bundle.runner_args()` then pass these to the matched runner with an explicit held-out plan. No raw loading, preprocessing, authorization or provenance verification occurs. Bind the same recording clock and channel order upstream. Labels and windows are declarations only. This adapter does not establish sensitivity or scientific validity.

Synthetic tests: `python -m unittest discover -s tests/research_input_bundle`.
HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
