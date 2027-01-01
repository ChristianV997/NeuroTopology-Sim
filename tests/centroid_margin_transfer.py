"""Diagnostic margin bounds for frozen Euclidean/tangent centroid decoders.

Coordinates and centers must already use the *same frozen training transform*.
No data loading, fitting, or numerical certification is performed.
"""
import math


def margin_audit(x, reconstructed, centers, scale=1.0):
    """Bound a class flip using pairwise margins in class-relative distances.

    Distances are ||x-c||²/scale, up to the common cancelled ||x||² term.
    Strict positive slack is sufficient in exact arithmetic. Ties abstain.
    Float results are diagnostics, not certified bounds.
    """
    x, reconstructed = tuple(x), tuple(reconstructed)
    centers = tuple(tuple(c) for c in centers)
    d = len(x)
    if (not d or len(reconstructed) != d or len(centers) < 2
            or any(len(c) != d for c in centers) or not math.isfinite(scale) or scale <= 0
            or not all(math.isfinite(v) for row in (x, reconstructed, *centers) for v in row)):
        raise ValueError("aligned finite vectors and positive finite scale required")
    def dot(a, b):
        return math.fsum(u*v for u, v in zip(a, b))
    def sub(a, b):
        return tuple(u-v for u, v in zip(a, b))
    try:
        delta = sub(reconstructed, x)
        # Pairwise score gaps avoid subtracting large squared test norms.
        def gap(z, j, k):
            diff = sub(centers[j], centers[k])
            return (dot(diff, diff) - 2*dot(sub(z, centers[k]), diff))/scale
        winner = 0
        for j in range(1, len(centers)):
            if gap(x, j, winner) < 0:
                winner = j
        new_winner = 0
        for j in range(1, len(centers)):
            if gap(reconstructed, j, new_winner) < 0:
                new_winner = j
        rows = []
        for j in range(len(centers)):
            if j == winner:
                continue
            direction = sub(centers[j], centers[winner])
            margin = gap(x, j, winner)
            bound = 2*math.hypot(*direction)*math.hypot(*delta)/scale
            shift = 2*dot(delta, direction)/scale
            rows.append({"rival": j, "margin": margin, "perturbation_bound": bound,
                         "directional_shift": shift, "remaining_margin": margin-shift,
                         "slack": margin-bound})
        numbers = [v for row in rows for k, v in row.items() if k != "rival"]
        if not all(map(math.isfinite, numbers)):
            raise ValueError("nonfinite intermediate")
    except (OverflowError, ValueError) as exc:
        raise ValueError("margin arithmetic outside supported range") from exc
    tied = any(r["margin"] <= 0 for r in rows)
    return {"winner": winner, "reconstructed_winner": new_winner,
            "observed_flip": winner != new_winner,
            "status": "ABSTAIN_TIE" if tied else
                      "SUFFICIENT_MARGIN" if all(r["slack"] > 0 for r in rows) else "INCONCLUSIVE",
            "rivals": rows, "evidence_class": "DIAGNOSTIC_FLOAT_ONLY", "scientific_pass": False}


if __name__ == "__main__":
    for x, y in (([.01, 0], [-.01, 0]), ([.01, 0], [.01, 10]), ([2, 0], [1.9, 0])):
        print(margin_audit(x, y, [[-1, 0], [1, 0]]))
