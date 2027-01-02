# Bound spatial handoff

Import `createBoundSpatialHandoff` from
`spatial_adapters/bound_spatial_handoff.mjs`. Supply the #768
`connectomeManifest`, optional `fetchImpl` and `baseUrl`. The returned
object exposes `loadConnectome(selector, signal?)`,
`forConnectomeScene(selector)`, `loadVolume(request, signal?)`,
`cancel()` and `dispose()`.

Pass `loadEvidence: handoff.forConnectomeScene(selector)` to
`mountUnifiedConnectome`. That callback is fixed to the supplied selector.
Changing subject/session requires a fresh selector-specific load and remount;
the existing host does not refetch on selection changes. The scene owns its
own renderer disposal. Dispose the handoff when its owner is destroyed.

For volumes pass `{provideBytes, identity, sourceBinding, mask?,
preferredTransform?}`. The caller owns the authorized byte provider
`provideBytes(signal) -> Promise<ArrayBuffer>` and its cancellation. The
identity must match the separately reviewed source binding and its digest.
The native handoff copies bytes before validation. The result contains
`volume` for the existing native-volume adapter. It is not a registered
overlay. Unsupported encodings abstain.

Calls return `AVAILABLE` or `ABSTAIN` with a reason. A new call supersedes
the previous one, even across modalities. Aborting or disposing prevents
late results from being returned as available. An uncooperative provider may
continue its own work; cancellation is not a guarantee of transport teardown.
No bytes are fetched implicitly for volumes. Digests and matching declarations
do not authenticate sources or verify anatomical registration.

This facade requires #768 and #773 in the same tree. It does not modify the
host, establish registration, or permit cross-frame fusion.
HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY.
