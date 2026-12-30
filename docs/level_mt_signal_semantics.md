# Level M/T signal metric semantics

The signal-window paths retain their legacy CSV names. Quality reports include
versioned feature-semantics metadata. These definitions apply to the signal
window modules, not every similarly named feature elsewhere in the repository.

* Level M `spectral_power_proxy` is the mean of squared finite values pooled
  across samples and channels. Its units are squared input units. It has no
  frequency decomposition. Use the separate Welch-based real_features module
  when a PSD or band power is required.
* `entropy_proxy` is normalized Shannon entropy of a 10-bin, window-range
  amplitude histogram. Level M v2 treats only an exactly zero range as
  constant; representable variation around a large offset is no longer
  suppressed by a relative tolerance. Entropy discards temporal order.
  The `lzc_proxy`
  thresholds pooled values at their median and divides the Lempel-Ziv (1976)
  phrase count by the number of values. Numbers written before semantics v3 came
  from a different parser and are not comparable.
  Pooling traverses each sample row across channels, so the result depends on
  ordering and channel boundaries are not represented. It is not a validated
  estimate of temporal or multichannel complexity.
* Level T sorts channel means for the signed cyclic-difference proxy and
  averages absolute pairwise mean differences for the absolute proxy. The
  excess is the nonnegative difference between the latter and the absolute
  signed proxy. Legacy q_net, q_abs and f_dress are aliases respectively.
  These quantities have input units and are sensitive to channel offsets.
* A valid triangle has mean absolute pairwise Pearson correlation above 0.1.
  Channels are centered and normalized before pairwise dot products, so the
  decision does not depend on a fixed variance threshold in input units.
  A channel-local midpoint is removed before scaling to preserve small
  representable variations around a large offset.
  Constant or shorter-than-two-sample channels contribute zero correlation.
  The Level T semantics version is now v2: low-amplitude windows may differ
  from v1, which applied an absolute denominator cutoff of `1e-12`.
  Consequently `n_valid_triangles`, `topology_quality` and `defect_density`
  can change even though CSV names and mean-difference definitions remain
  unchanged; this is a computation change, not just a metadata rename.
  topology_quality is the fraction of channel triples meeting that rule.
  defect_density divides the absolute mean-difference proxy by at least one
  valid triangle. These operational quantities are not spatial winding or
  topological invariants.

The tests use synthetic signals only. Metadata describes computations without
promoting them to scientific validation.
