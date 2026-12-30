# Aligned epoch → matched SPD comparison

`tools.spd_epoch_bridge` connects caller-supplied in-memory arrays of shape
`(trial, channel, time)` to the descriptive participant-held-out comparison
in #577. It computes each epoch's centered sample covariance with denominator
`T-1`, applies caller-fixed trace shrinkage, and delegates all feature fitting
and evaluation to the matched benchmark. No file readers or learned cleaning
are invoked. Example:

```python
from tools.spd_epoch_bridge import compare_epoch_loso

result = compare_epoch_loso(epochs, labels, participant_ids,
    channel_ids=("C1", "C2", "P1", "P2"), reference="average", unit="V",
    shrinkage=0.1, edges=(((0, 1, 2), (1, 2, 3)),))
```

The caller must establish common montage order, reference and units across
all epochs and predeclare shrinkage and edges. These declarations are not
verified provenance. Masked, nonfinite, zero-variance, malformed and non-SPD
results are rejected; no automatic imputation or channel dropping occurs.
Rank deficiency from a reference is handled only by the declared shrinkage.
No site independence, artifact removal or clinical validity is established.
LOSO results are descriptive; overlapping training folds do not support naive
independent-fold inference. Failed folds remain visible and suppress aggregate
scores. No raw recording access, weights or downloads are included.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY. This is an engineering bridge, not empirical validation.
