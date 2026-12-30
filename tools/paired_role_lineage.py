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


def main(argv=None):
    """Read a bounded synthetic JSON declaration from stdin; print diagnostics only."""
    import argparse
    import json
    import sys
    from dataclasses import asdict
    from tools.behavioral_measurement.guarded_transfer import Counts, Protocol, no_pretest_contract

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--synthetic-paired-no-pretest", action="store_true", required=True)
    parser.parse_args(argv)

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def exact(value, keys):
        if type(value) is not dict or set(value) != set(keys.split()):
            raise ValueError("unexpected or missing fields")
        return value

    def payload(value):
        if value is None:
            return None
        exact(value, "pair_id participant_id counts")
        counts = exact(value["counts"], "hits false_alarms valued devalued")
        def count(item):
            exact(item, "yes no missing unavailable")
            return Counts(**item)
        return RolePayload(value["pair_id"], value["participant_id"],
                           RoleCounts(*(count(counts[k]) for k in
                                        ("hits", "false_alarms", "valued", "devalued"))))

    try:
        raw = sys.stdin.buffer.read(1_048_577)
        if len(raw) > 1_048_576:
            raise ValueError("input exceeds 1 MiB")
        data = json.loads(raw, object_pairs_hook=unique,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON")))
        exact(data, "synthetic_only assignment_roster observations protocol p_pretest assignment_design role_design opportunities_defined_under_all_roles")
        if data["synthetic_only"] is not True:
            raise ValueError("synthetic-only declaration required")
        roster = [RoleAssignment(**exact(a, "pair_id pretested controller_id replay_id"))
                  for a in data["assignment_roster"]]
        rows = []
        for row in data["observations"]:
            exact(row, "pair_id pretested controller_id replay_id controller replay")
            rows.append(RoleObservation(row["pair_id"], row["pretested"], row["controller_id"],
                                        row["replay_id"], payload(row["controller"]), payload(row["replay"])))
        records = bind_role_observations(rows, assignment_roster=roster)
        protocol = Protocol(**exact(data["protocol"], "signal noise valued devalued"))
        result = no_pretest_contract(
            records, protocol, data["p_pretest"],
            assignment_design=data["assignment_design"], role_design=data["role_design"],
            opportunities_defined_under_all_roles=data["opportunities_defined_under_all_roles"],
            assignment_roster=[PairAssignment(a.pair_id, a.pretested) for a in roster])
        print(json.dumps({"synthetic_only": True, "scientific_pass": False,
                          "asankhata_firewall_intact": True, "diagnostic": result}, allow_nan=False))
        return 0
    except (ValueError, TypeError, KeyError, UnicodeError, OverflowError) as exc:
        print(f"paired-role input rejected: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
