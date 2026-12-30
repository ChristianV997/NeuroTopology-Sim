"""Read MNE metadata without applying transformations or guessing references."""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence


def channel_units(chs: Sequence[Mapping[str, Any]]) -> list[str | None]:
    """Map only known FIFF physical unit codes; get_data returns MNE SI values.

    Unknown codes remain unknown. The separately recorded unit_mul is not
    applied again to the data returned by MNE.
    """
    try:
        from mne.io.constants import FIFF

        known = {
            int(FIFF.FIFF_UNIT_V): "V",
            int(FIFF.FIFF_UNIT_V_M2): "V/m^2",
            int(FIFF.FIFF_UNIT_T): "T",
            int(FIFF.FIFF_UNIT_T_M): "T/m",
        }
    except (ImportError, AttributeError, TypeError, ValueError):
        known = {}
    result = []
    for ch in chs:
        unit = ch.get("unit")
        if isinstance(unit, str):
            result.append(unit.strip() or None)
        else:
            result.append(known.get(int(unit)) if isinstance(unit, int) and not isinstance(unit, bool) else None)
    return result


def unit_multipliers(chs: Sequence[Mapping[str, Any]]) -> tuple[int | None, ...]:
    return tuple(
        int(ch["unit_mul"]) if isinstance(ch.get("unit_mul"), int)
        and not isinstance(ch.get("unit_mul"), bool) else None for ch in chs
    )


def montage_metadata(
    obj: Any, names: Sequence[str]
) -> tuple[str | None, list[list[float] | None] | None, str | None]:
    """Return declared montage name, ordered positions in metres, and frame.

    A DigMontage does not generally retain the original template name. Never
    infer one from the channel labels or from the Python class name.
    """
    try:
        montage = obj.get_montage() if hasattr(obj, "get_montage") else None
        if montage is None:
            return None, None, None
        name = getattr(montage, "kind", None)
        name = name if isinstance(name, str) and name.strip() else None
        if not hasattr(montage, "get_positions"):
            return name, None, None
        positions = montage.get_positions()
        frame = positions.get("coord_frame")
        frame = str(frame) if frame is not None else None
        ch_pos = positions.get("ch_pos") or {}
        rows = []
        for name_ in names:
            xyz = ch_pos.get(name_)
            try:
                row = [float(v) for v in xyz] if xyz is not None else []
                valid = len(row) == 3 and all(math.isfinite(v) for v in row) and any(row)
            except (TypeError, ValueError, OverflowError):
                valid = False
            rows.append(row if valid else None)
        return name, rows, frame
    except (AttributeError, KeyError, TypeError, ValueError):
        return None, None, None
