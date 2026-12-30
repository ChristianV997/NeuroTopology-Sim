from __future__ import annotations
from typing import Iterable, Tuple
import numpy as np
import pandas as pd
from core.topology import compute_Qz, compute_f_dress

COLUMNS = ["t", "z", "Q", "Qabs", "f_dress", "status", "reason"]


def refusal_reason(psi) -> str:
    """Why a checkpoint cannot be measured, or "" if it can."""
    return "" if np.all(np.isfinite(psi)) else "field contains non-finite values"


def compute_qzt(checkpoints: Iterable[Tuple[float, object]]) -> pd.DataFrame:
    """Compute per-slice topological summaries Q(z,t), Qabs(z,t), and f_dress(t).

    A checkpoint with non-finite values gives one row with status "refused", a
    reason, and no z, Q, Qabs or f_dress. The other checkpoints are unaffected.
    """
    rows = []
    for t, psi in checkpoints:
        reason = refusal_reason(psi)
        if reason:
            rows.append({"t": float(t), "status": "refused", "reason": reason})
            continue
        Qz, Qabs = compute_Qz(psi)
        f_dress = compute_f_dress(Qz, Qabs)
        for z in range(len(Qz)):
            rows.append({
                "t": float(t),
                "z": int(z),
                "Q": int(Qz[z]),
                "Qabs": float(Qabs[z]),
                "f_dress": float(f_dress),
                "status": "measured",
                "reason": "",
            })
    df = pd.DataFrame(rows, columns=COLUMNS)
    if (df["status"] == "refused").any():
        # Nullable integers: a blank cell, without turning measured Q into floats.
        df = df.astype({"z": "Int64", "Q": "Int64", "Qabs": float, "f_dress": float})
    return df
