# Site-held-out SPD comparison

`tools.spd_site_transfer.compare_site_holdout` extends the matched comparison
to leave-one-declared-site-out folds. It accepts SPD stacks, labels, globally
consistent participant IDs and site IDs. `compare_epoch_site_holdout` first
uses the fixed-shrinkage in-memory epoch bridge. No files or weights are read.
Predeclare edges and shrinkage before evaluating held-out sites.

All feature fitting is restricted to training sites. A participant appearing
at multiple sites blocks the run; resolve identity/grouping before evaluation.
Each site is scored as an equal mean of its participants, then sites receive
equal weight. Failed folds are retained and suppress aggregate scores. This
differs from an epoch-weighted or participant-weighted pooled estimate.
The training sets overlap across folds; no independent-fold p-value is given.

Site and participant identities, units, reference, montage and provenance
are caller declarations, not independently verified. Different site labels do
not prove independent acquisition. Site transfer does not establish clinical
validity or a sheaf advantage. No actual EEG or model weights are accessed.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY.
