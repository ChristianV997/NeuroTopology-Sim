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
