"""Bind independently recorded pair-role assignments to #557-style count records.

This is a declaration-consistency boundary, not proof of randomization,
participant identity, opportunity validity or observation provenance. It does
not change the full-roster no-pretest estimand.
"""
from dataclasses import dataclass

from tools.behavioral_measurement.guarded_transfer import PairAssignment, PairRecord, RoleCounts
from tools.behavioral_measurement.paired_roster import reconcile_paired_roster


@dataclass(frozen=True)
class RoleAssignment:
    pair_id: str
    pretested: bool
    controller_id: str
    replay_id: str


@dataclass(frozen=True)
class RolePayload:
    """Identity carried with the independently extracted count payload."""
    pair_id: str
    participant_id: str
    counts: RoleCounts


@dataclass(frozen=True)
class RoleObservation:
    pair_id: str
    pretested: bool
    controller_id: str
    replay_id: str
    controller: RolePayload | None = None
    replay: RolePayload | None = None


def _id(value):
    return type(value) is str and bool(value) and value == value.strip()


def bind_role_observations(observations, *, assignment_roster):
    """Return roster-ordered PairRecords only after checking both role identities.

    The role roster must come from the assignment system, independently of
    the observations. Unique participant IDs are required across pairs.
    Pretested pairs retain their assignment but have no counts in this view.
    """
    if assignment_roster is None:
        raise ValueError("independent role assignment roster required")
    assignments = {}
    people = set()
    for a in assignment_roster:
        if (not isinstance(a, RoleAssignment) or not _id(a.pair_id)
                or type(a.pretested) is not bool or a.pair_id in assignments
                or not _id(a.controller_id) or not _id(a.replay_id)
                or a.controller_id == a.replay_id
                or a.controller_id in people or a.replay_id in people):
            raise ValueError("unique canonical pair and participant assignments required")
        assignments[a.pair_id] = a
        people.update((a.controller_id, a.replay_id))
    if not assignments:
        raise ValueError("nonempty role assignment roster required")
    records = []
    for row in observations:
        if (not isinstance(row, RoleObservation) or not _id(row.pair_id)
                or row.pair_id not in assignments or type(row.pretested) is not bool):
            raise ValueError("invalid role observation")
        a = assignments[row.pair_id]
        if (row.pretested != a.pretested or row.controller_id != a.controller_id
                or row.replay_id != a.replay_id):
            raise ValueError("observation contradicts assigned participant roles")
        if a.pretested:
            if row.controller is not None or row.replay is not None:
                raise ValueError("pretested counts do not belong in the no-pretest view")
        else:
            for payload, participant in ((row.controller, a.controller_id), (row.replay, a.replay_id)):
                if (not isinstance(payload, RolePayload) or payload.pair_id != a.pair_id
                        or payload.participant_id != participant or not isinstance(payload.counts, RoleCounts)):
                    raise ValueError("count payload contradicts assigned participant or pair")
        records.append(PairRecord(row.pair_id, row.pretested,
                                  row.controller.counts if row.controller is not None else None,
                                  row.replay.counts if row.replay is not None else None))
    roster = [PairAssignment(a.pair_id, a.pretested) for a in assignments.values()]
    return reconcile_paired_roster(records, roster)
