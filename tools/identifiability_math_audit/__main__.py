"""Print a deterministic synthetic audit; never reads or writes datasets."""
import json

from . import (System, compare_passive, delayed_system, expose_hidden, hankel,
               hidden_twins, rank, schur_audit, similarity)


def main() -> None:
    a, b = hidden_twins()
    twin = similarity(a, ((1, 1), (0, 1)))
    delay = delayed_system(4)
    zero = System(((0,),), ((0,),), ((0,),), ((0,),))
    result = {
        "scope": "exact synthetic discrete-time LTI only",
        "similarity_twin": compare_passive(a, twin, 4),
        "hidden_twins_passive": compare_passive(a, b, 4),
        "hidden_twins_intervened": compare_passive(expose_hidden(a), expose_hidden(b), 4),
        "passive_hankel_rank_3x3": rank(hankel(a, 3, 3)),
        "schur_at_z_1": schur_audit(a, 1, 1),
        "schur_at_hidden_pole": schur_audit(a, a.A[1][1], 1),
        "delay_short": compare_passive(delay, zero, 4),
        "delay_extended": compare_passive(delay, zero, 5),
        "physical_mechanism": "ABSTAIN",
    }
    print(json.dumps(result, indent=2, default=str, allow_nan=False))


if __name__ == "__main__":
    main()
