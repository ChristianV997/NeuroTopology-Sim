# ZUNA-style mask accounting

The offline `plan_zuna_mask` helper operates on explicitly aligned 256 Hz
channel-by-sample boolean masks. The [upstream pipeline](https://github.com/Zyphra/zuna/blob/main/src/zuna/pipeline.py)
uses 32-sample tokens and marks a token if any sample is bad. The helper
separately records requested measured targets, measured samples included only
because of token expansion, and targets without a measured reference. The last
category must not be scored as ground truth. Padding is excluded from scores.

The digest binds the declared masks and dimensions, not the authenticity of the
recording. This is an independent planning contract, not ZUNA preprocessing or
inference. It does not resample, infer electrode positions, load weights, or
authorize network access. Compare requested and collateral reconstruction
errors separately against measured holdouts and a simple interpolation
baseline. [ZUNA1.1's model card](https://huggingface.co/Zyphra/ZUNA1.1) describes
generated channels as reconstructions, not clinical measurements.

## Sample-mask scoring

`audit_zuna_sample_reconstruction` in
`tools.neurotech_benchmark.zuna_sample_reconstruction` calls the planner on
the supplied masks. Supply aligned real channel-by-sample measured references
and predictions, matching ordered channel IDs, 256 Hz, reference and units,
and explicit `ReconstructionProvenance`. References must be finite wherever
declared measured; predictions must be finite on expanded targets. Other
cells may be NaN. The declared `model_input_mask` must equal measured samples
outside the expanded mask, so requested and collateral targets cannot be
declared as model inputs. This checks declarations, not actual model execution
or training/test isolation.

Pass ordinary arrays with explicit masks, not NumPy masked arrays. Lossy
conversion to float64 is rejected. Measurement and reconstruction IDs must
differ; possibly overlapping signal memory is conservatively rejected.
Distinct IDs and separate buffers do not establish independent acquisition,
held-out inference, checkpoint identity, or absence of leakage. Those require
external provenance and split checks.

RMSE and MAE pool measured target cells separately for requested and
collateral targets, in the supplied units. Unmeasured targets are counted but
never scored, even if a finite reference value is supplied there. Empty
categories have count zero and undefined (`None`) errors. The plan digest
identifies the masks, not the authenticity of the measurements. This helper
does not infer geometry, load models, establish scientific validity, or
replace the existing channel-level audit.

## Winding after reconstruction

`tools.neurotech_benchmark.reconstruction_topology` withholds measured channels,
fills them with MNE spherical splines and any supplied array (for example a ZUNA
output), and counts sensor-space triangle windings that appear, disappear or flip
on triangles touching a filled channel. A defect seen only after reconstruction
is not an observed defect. It loads no model and has been tested on synthetic
signals only.
