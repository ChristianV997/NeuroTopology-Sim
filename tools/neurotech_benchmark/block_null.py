"""Synthetic block permutation utilities for topology benchmark diagnostics.

The caller must justify exchangeability of whole blocks within each stratum.
No null distribution or scientific verdict is inferred from block identifiers.
"""
from __future__ import annotations

import numpy as np


def permute_blocks(features, participants, strata, blocks, *, seed: int):
    """Return permuted rows and source indices, preserving within-block order.

    Block IDs are scoped to participant and stratum. Rows must already be in
    chronological order within each participant/stratum. Blocks must be
    contiguous in that subsequence and equally sized. Every stratum must
    contain at least two blocks. This checks declarations, not exchangeability.
    """
    if any(np.ma.isMaskedArray(v) and np.ma.getmaskarray(v).any()
           for v in (features, participants, strata, blocks)):
        raise ValueError("masked entries are not supported")
    x = np.asarray(features)
    ids = [np.asarray(v) for v in (participants, strata, blocks)]
    if x.ndim < 1 or not len(x) or any(v.shape != (len(x),) for v in ids):
        raise ValueError("nonempty aligned rows and identifiers required")
    if any(v.dtype.kind not in 'iuUS' for v in ids):
        raise ValueError("identifiers must be integer or string arrays")
    if any(v.dtype.kind in 'US' and np.any(np.char.strip(v) != v) for v in ids):
        raise ValueError("noncanonical identifier")
    if any(v.dtype.kind in 'US' and np.any(np.char.str_len(v) == 0) for v in ids):
        raise ValueError("empty identifier")
    groups = {}
    last_block = {}
    for i, (person, stratum, block) in enumerate(zip(*ids)):
        key = (person, stratum)
        members = groups.setdefault(key, {})
        if key in last_block and last_block[key] != block and block in members:
            raise ValueError("block reappears in participant/stratum order")
        members.setdefault(block, []).append(i)
        last_block[key] = block
    rng = np.random.default_rng(seed)
    source = np.arange(len(x))
    for members in groups.values():
        rows = list(members.values())
        if len(rows) < 2:
            raise ValueError("at least two blocks per participant/stratum required")
        if len({len(row) for row in rows}) != 1:
            raise ValueError("blocks must have equal length within each stratum")
        for dest, index in zip(rows, rng.permutation(len(rows))):
            source[dest] = rows[index]
    return x[source], source
