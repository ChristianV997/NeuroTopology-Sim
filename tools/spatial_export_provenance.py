"""Optional, declarative provenance for spatial exports.

Call at the computation boundary with actual input metadata. These helpers do
not inspect recordings, infer registration, authenticate sources or change the
legacy exporter fields. IDs should be portable identifiers, not local paths.
"""
from __future__ import annotations

import math
import re

SCHEMA = 'nts.spatial-export-provenance/v1'
SENSOR_FRAME = 'sensor_2d_projection_of_standard_1020_montage'
_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}\Z')
_SHA = re.compile(r'[0-9a-fA-F]{64}\Z')


def _id(value, name, *, optional=False):
    if value is None and optional:
        return None
    if not isinstance(value, str) or not _ID.fullmatch(value) or re.match(r'^[A-Za-z]:', value):
        raise ValueError(f'{name} must be a portable identifier')
    return value


def _source(source_id, source_sha256):
    if source_sha256 is not None and (not isinstance(source_sha256, str) or not _SHA.fullmatch(source_sha256)):
        raise ValueError('source_sha256 must be a SHA-256 hex digest or None')
    return {'source_id': _id(source_id, 'source_id', optional=True),
            'source_sha256': source_sha256.lower() if source_sha256 else None}


def _frame(frame, units, orientation, evidence_id):
    # A name is a declaration, never independent verification of registration.
    if frame is None:
        if any(v is not None for v in (units, orientation, evidence_id)):
            raise ValueError('frame metadata requires an explicit frame')
        return {'coordinate_frame': None, 'coordinate_units': None, 'orientation': None,
                'frame_evidence_id': None, 'registration_verified': False}
    if not isinstance(units, str) or units not in ('mm', 'm', 'unknown'):
        raise ValueError('coordinate units must be mm, m or unknown')
    if orientation not in ('RAS+', 'LPS+', None):
        raise ValueError('unsupported orientation')
    return {'coordinate_frame': _id(frame, 'coordinate_frame'), 'coordinate_units': units,
            'orientation': orientation, 'frame_evidence_id': _id(evidence_id, 'frame_evidence_id', optional=True),
            'registration_verified': False}


def connectome_metadata(*, dataset_id, subject_id, session, group, source_id=None, source_sha256=None,
                        coordinate_frame=None, coordinate_units=None, orientation=None,
                        frame_evidence_id=None, connectivity_kind=None, edge_threshold=None):
    """Describe one exported graph using explicit computation inputs.

    The atlas name or dataset ID alone cannot establish a coordinate frame.
    Connectivity units are only declared for the actual correlation estimator.
    """
    if connectivity_kind not in (None, 'correlation', 'partial correlation'):
        raise ValueError('unsupported connectivity kind')
    if edge_threshold is not None and (isinstance(edge_threshold, bool) or
            not isinstance(edge_threshold, (int, float)) or not math.isfinite(edge_threshold) or not 0 <= edge_threshold <= 1):
        raise ValueError('invalid edge threshold')
    return {'schema_version': SCHEMA, 'kind': 'connectome', 'dataset_id': _id(dataset_id, 'dataset_id'),
            'subject_id': _id(subject_id, 'subject_id'), 'session': _id(session, 'session'),
            'group': _id(group, 'group'), **_source(source_id, source_sha256),
            **_frame(coordinate_frame, coordinate_units, orientation, frame_evidence_id),
            'connectivity_kind': connectivity_kind,
            'edge_units': 'correlation' if connectivity_kind else None,
            'edge_threshold': edge_threshold, 'edge_selection': 'absolute_magnitude' if edge_threshold is not None else None,
            'aggregation_scope': 'session'}


def scalp_metadata(*, dataset_id, subject_id, condition, n_samples, sfreq_hz, source_id=None,
                   source_sha256=None, coordinate_frame=None, coordinate_units=None, montage_id=None,
                   complete_window_count=None, window_samples=None, winding_snapshot=False):
    """Describe the analyzed sample array and optional separate topology window.

    Zone power uses the entire analyzed array. The H1 window and optional
    winding snapshot follow separate exporter conventions. Declare winding
    only when the final analyzed sample was actually used for that snapshot.
    """
    if isinstance(n_samples, bool) or not isinstance(n_samples, int) or n_samples <= 0:
        raise ValueError('n_samples must be positive')
    if isinstance(sfreq_hz, bool) or not isinstance(sfreq_hz, (int, float)) or not math.isfinite(sfreq_hz) or sfreq_hz <= 0:
        raise ValueError('sfreq_hz must be finite and positive')
    if coordinate_frame not in (None, SENSOR_FRAME):
        raise ValueError('unsupported scalp coordinate frame')
    if coordinate_units not in (None, 'm', 'mm', 'unknown') or (coordinate_frame is None and coordinate_units is not None):
        raise ValueError('invalid scalp coordinate units')
    if (complete_window_count is None) != (window_samples is None):
        raise ValueError('window count and size must be supplied together')
    if not isinstance(winding_snapshot, bool):
        raise ValueError('winding_snapshot must be boolean')
    topology = None
    if complete_window_count is not None:
        if (isinstance(complete_window_count, bool) or not isinstance(complete_window_count, int) or complete_window_count < 0 or
                isinstance(window_samples, bool) or not isinstance(window_samples, int) or window_samples <= 0 or
                complete_window_count != n_samples // window_samples):
            raise ValueError('invalid complete window extent')
        if complete_window_count:
            topology = {'scope': 'last_complete_h1_window', 'start_sample': (complete_window_count - 1) * window_samples,
                        'stop_sample_exclusive': complete_window_count * window_samples}
    return {'schema_version': SCHEMA, 'kind': 'scalp_zone', 'dataset_id': _id(dataset_id, 'dataset_id'),
            'subject_id': _id(subject_id, 'subject_id'), 'condition': _id(condition, 'condition'),
            **_source(source_id, source_sha256), 'coordinate_frame': coordinate_frame,
            'coordinate_units': coordinate_units, 'montage_id': _id(montage_id, 'montage_id', optional=True),
            'registration_verified': False, 'value_units': 'relative_power',
            'band_power_scope': 'analyzed_recording', 'analyzed_samples': n_samples, 'sfreq_hz': sfreq_hz,
            'topology_window': topology,
            'winding_snapshot': {'scope': 'final_analyzed_sample', 'sample_index': n_samples - 1} if winding_snapshot else None}
