"""Experimental synthetic adapter for the local NTS frozen SPD decoder.

The private fields are deliberately checked rather than treated as a stable
API. Caller provides perturbation moments in the decoder's *normalized feature
coordinates*, not covariance/EEG units. No fitting or data access occurs here.
"""
import numpy as np

from tests.gaussian_margin_risk import gaussian_flip_bounds
from tests.moment_margin_risk import moment_flip_bounds


def frozen_margin_risk(decoder, covariances, noise_mean, noise_covariance, *, law):
    if law not in ('gaussian', 'moments_only'):
        raise ValueError('explicit gaussian or moments_only law required')
    if np.ma.isMaskedArray(covariances):
        raise ValueError('masked covariances')
    # The decoder itself checks shape, SPD, numerical range and feature map.
    distances = decoder.distances(covariances)
    if decoder._span <= 0 or decoder._scale <= 0:
        return {'status': 'ABSTAIN_DEGENERATE_TRAINING_SCALE', 'rows': [], 'scientific_pass': False}
    features = decoder._map.transform(covariances)
    if decoder._halved:
        features = features*.5
    with np.errstate(over='raise', invalid='raise', divide='raise'):
        normalized = (features-decoder._origin)/decoder._span
    if not np.isfinite(normalized).all():
        raise ValueError('nonfinite normalized features')
    evaluate = gaussian_flip_bounds if law == 'gaussian' else moment_flip_bounds
    rows = []
    for x, d in zip(normalized, distances):
        result = evaluate(x, decoder._centers, noise_mean, noise_covariance, scale=decoder._scale)
        if result['status'] == 'ABSTAIN_INITIAL_TIE':
            rows.append({'status': 'ABSTAIN_INITIAL_TIE', 'flip_upper': None})
            continue
        if result['winner'] != int(np.argmin(d)):
            rows.append({'status': 'ABSTAIN_DECODER_DISAGREEMENT', 'flip_upper': None})
            continue
        rows.append(result)
    return {'status': 'EXPERIMENTAL_CONDITIONAL_DIAGNOSTIC', 'law': law,
            'decoder_id': decoder.decoder_id, 'estimand_version': decoder.estimand_version,
            'noise_units': 'frozen_normalized_feature_coordinates', 'rows': rows,
            'scientific_pass': False}
