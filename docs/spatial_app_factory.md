# Optional spatial evidence app

The default `awareness_studio.web.app:app` has no spatial evidence routes.
Deployments with an independently reviewed evidence source can construct a
separate app with `create_app(spatial_authorize=authorize,
spatial_provider=provider)`. Both callbacks are required together. The router
factory is imported only for an explicit opt-in. The repository root must be
importable for the `tools.spatial_evidence_transport` module.

The installed package owns `awareness_studio.web.spatial_evidence_transport`.
The repository `tools.spatial_evidence_transport` module re-exports it for
existing checkout callers. The opt-in app does not require a repository root.

The callbacks follow the #777 transport contract. Authorization must return
exactly True for the request and identity, including every subject in a
connectome artifact. The provider returns a bound record or None. No provider,
credentials, data discovery or registration is installed by this factory.
The existing app's API routes, static mount and middleware are retained.
Use the factory's returned app when deploying the opt-in configuration.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY. Synthetic tests exercise actual app construction.
