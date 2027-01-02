"""Conservative bounded-difference envelope for a balanced crossed design.

Input cells are (yes, no, missing) counts. Each participant x stimulus-bundle
cell has equal weight and a positive assigned count. Independent latent
participant, stimulus and cell-noise blocks are assumed; no interference.
"""
from math import log, sqrt
from clustered_sdt_bounds import response_envelope


def crossed_envelope(cells, *, alpha=.05, groups=2, endpoints_per_cell=4):
    """One stimulus class; input is a balanced participant-by-bundle grid.

    groups and endpoints_per_cell must cover the entire prespecified family.
    No repeated looks or data-dependent stimulus selection are covered.
    """
    cells = tuple(tuple(row) for row in cells)
    if (not cells or not cells[0] or any(len(row) != len(cells[0]) for row in cells)
            or type(groups) is not int or groups < 1
            or type(endpoints_per_cell) is not int or endpoints_per_cell < 1
            or not 0 < alpha < 1):
        raise ValueError('balanced nonempty grid and valid family required')
    n, j = len(cells), len(cells[0])
    envelopes = [response_envelope(cell) for row in cells for cell in row]
    # A participant changes at most 1/n, a stimulus at most 1/j, and
    # independent cell noise at most 1/(n*j). Sum squared influences.
    radius = sqrt(.5 * (1/n + 1/j + 1/(n*j))
                  * log(groups * endpoints_per_cell / alpha))
    lo = sum(x[0] for x in envelopes) / (n*j)
    hi = sum(x[1] for x in envelopes) / (n*j)
    return max(0., lo-radius), min(1., hi+radius)
