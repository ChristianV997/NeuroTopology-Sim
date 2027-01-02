"""Conditional covariance-to-decision bound for the existing frozen AIRM map.

Caller must supply the exact training channel order/reference/units and aligned
paired rows. The bound is analytic in exact arithmetic; float evaluation is not
a certificate. No covariance fitting or real data access is performed.
"""
import numpy as np

from tests.spd_tangent_lipschitz import tangent_bound


def airm_margin_bounds(decoder, measured, reconstructed, *, channel_ids, reference,
                       covariance_units, measured_row_ids, reconstructed_row_ids):
    if decoder.kind != 'airm' or decoder._map.reference is None:
        raise ValueError('frozen AIRM decoder required')
    if (tuple(channel_ids) != decoder.channel_ids or reference != decoder.reference
            or covariance_units != decoder.covariance_units):
        raise ValueError('channel order, reference and units must match decoder')
    ids = tuple(measured_row_ids)
    if (not ids or len(set(ids)) != len(ids) or ids != tuple(reconstructed_row_ids)
            or any(not isinstance(i, str) or not i or i.strip() != i for i in ids)):
        raise ValueError('canonical aligned unique row IDs required')
    before, after = decoder.distances(measured), decoder.distances(reconstructed)
    if before.shape != after.shape or len(before) != len(ids):
        raise ValueError('paired rows must align')
    if decoder._span <= 0 or decoder._scale <= 0:
        return {'status': 'ABSTAIN_DEGENERATE_TRAINING_SCALE', 'rows': [], 'scientific_pass': False}
    ref = decoder._map.reference
    rows = []
    for i, (s, t) in enumerate(zip(measured, reconstructed)):
        bound = tangent_bound(s, t, ref)
        # The map's optional halving and frozen normalization apply to deltas.
        delta_bound = bound['whitened_bound'] * (.5 if decoder._halved else 1.) / decoder._span
        k = int(np.argmin(before[i]))
        j = [j for j in range(len(decoder._centers)) if j != k]
        directions = decoder._centers[j]-decoder._centers[k]
        margins = before[i, j]-before[i, k]
        shifts = 2*np.linalg.norm(directions, axis=1)*delta_bound/decoder._scale
        if not np.isfinite(shifts).all():
            raise ValueError('nonfinite margin bound')
        slack = float(np.min(margins-shifts))
        status = ('ABSTAIN_INITIAL_TIE' if np.any(margins <= 0) else
                  'SUFFICIENT_MARGIN_FLOAT' if slack > 0 else 'INCONCLUSIVE')
        rows.append({'row_id': ids[i], 'status': status, 'normalized_tangent_bound': delta_bound,
                     'minimum_slack': slack, 'observed_flip': int(np.argmin(after[i])) != k})
    return {'status': 'DIAGNOSTIC_FLOAT_ONLY', 'decoder_id': decoder.decoder_id,
            'estimand_version': decoder.estimand_version, 'rows': rows, 'scientific_pass': False}
