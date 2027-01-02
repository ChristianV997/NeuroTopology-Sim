# Native topology and Mapper adapters

`static/native_topology/adapter.mjs` consumes the existing
`/vortex-field/data` and `/mapper-graph/data` payload shapes. It does not
fetch, estimate topology, project coordinates or register subjects.

Call `adaptSensorTopology(payload, {subject,condition}, binding)`.
The binding must contain `source` equal to the export's source string,
`sourceId` identifying the independently verified recording set, and
`frame: {kind:'sensor-2d', id, unit}` with an explicitly verified unit
(`mm`, `m` or `normalized`). The current export alone does not establish
that unit or a participant-specific anatomical frame. Without a verified
binding the adapter abstains. It returns the original 2D coordinates and
triangle indices, signed winding on the condition's sensor triangles, and
the finite H1 birth/death pairs from the last exported window. These scopes
are different. Winding sign depends on triangle orientation and phase
convention. H1 pairs describe persistence, not spatial trajectories.

Call `adaptMapperGraph(payload, binding)` with the same verified source ID
and the Mapper's own source string and
`frame: {kind:'feature-space', id}`. Node members are exported window
identities. An edge must connect distinct existing nodes with a shared
member. The result has no anatomical positions. Layout coordinates, if
chosen by the host, are for display only. These checks do not authenticate
the source or prove the graph was generated correctly.

`TOPOLOGY_LIMITS` bounds input lengths, total members and the conservative
sum of smaller endpoint membership sizes across edges. These are display
resource budgets. Over-budget exports abstain rather than truncate.

`createTopologySelection()` exposes `replace(mapper,sensor)`,
`select(ticket,nodeId,mapperMemberKey(member))`, and `destroy()`.
Replace invalidates old tickets. A selection links only matching source,
subject and condition; `h1MatchesWindow` distinguishes the last-window
diagram from condition-level winding. No spatial overlay is authorized.
The host must verify binding and provenance and clear its own display on
unavailable or stale results. These pure adapters have no network or DOM
side effects.

Run the synthetic tests with `node --test
apps/awareness_studio/tests/test_native_topology_contract.mjs`.
HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY. No real-data or browser validation is claimed.
