"""Reconcile paired records to an independently supplied assignment roster.

This checks identity and assignment consistency, not randomization provenance,
opportunity validity, or outcomes. It cannot authenticate a caller's roster.
"""
from .guarded_transfer import PairAssignment, PairRecord


def reconcile_paired_roster(records, assignment_roster):
    """Return records in roster order, refusing incomplete or relabeled pairs."""
    if assignment_roster is None:
        raise ValueError("independent assignment roster required")
    assignments = {}
    for item in assignment_roster:
        if (not isinstance(item, PairAssignment) or type(item.pair_id) is not str
                or not item.pair_id or item.pair_id != item.pair_id.strip()
                or type(item.pretested) is not bool or item.pair_id in assignments):
            raise ValueError("invalid or duplicate pair assignment")
        assignments[item.pair_id] = item
    if not assignments:
        raise ValueError("nonempty assignment roster required")
    matched = {}
    for row in records:
        if (not isinstance(row, PairRecord) or type(row.pair_id) is not str
                or row.pair_id not in assignments or row.pair_id in matched
                or type(row.pretested) is not bool
                or row.pretested != assignments[row.pair_id].pretested):
            raise ValueError("unexpected, duplicate or relabeled pair record")
        matched[row.pair_id] = row
    if matched.keys() != assignments.keys():
        raise ValueError("records must cover every assigned pair")
    return tuple(matched[pair_id] for pair_id in assignments)
