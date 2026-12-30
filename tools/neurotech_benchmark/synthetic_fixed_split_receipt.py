"""Check synthetic fixed-split lineage declarations, without running a model.

This is not an execution interface. A matching receipt only establishes
consistency with the supplied review plan; it cannot establish what a fit
actually saw, the origin of data, or permission to execute.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import re

from .guarded_neuralbench import plan_guarded_neuralbench

SCHEMA = "NTS.SyntheticFixedSplitReceipt.v1"
ROLES = ("preprocess_fit_window_ids", "fit_window_ids", "selection_window_ids",
         "prediction_window_ids", "score_window_ids")


def _synthetic_id(value):
    # A namespace convention, not proof that a source is synthetic.
    return type(value) is str and value.startswith("synthetic:") and len(value) > 10


def verify_synthetic_fixed_split_receipt(*, plan_inputs, receipt, expected_model_config_sha256):
    """Recompute the review plan and check exact ordered window-role claims.

    Only metadata is accepted. NTS dataset, participant, window and recording
    IDs and crosswalk subject IDs must use the synthetic: namespace; the
    NeuralBench dataset name must start with synthetic-. One receipt covers every test fold;
    preprocessing and model fitting use only train, selection only validation,
    and prediction/scoring only that fold's test windows. Window order matters.
    The caller supplies a separate expected configuration digest. Matching
    declarations do not verify the configuration bytes or model identity.
    """
    inputs = deepcopy(plan_inputs)
    if type(inputs) is not dict or not _synthetic_id(inputs.get("nts_dataset_id")):
        raise ValueError("synthetic NTS dataset namespace required")
    pre = inputs.get("preflight_inputs")
    if type(pre) is not dict or pre.get("nts_dataset_id") != inputs["nts_dataset_id"]:
        raise ValueError("synthetic dataset binding required")
    identity = pre.get("identity")
    if (type(identity) not in (tuple, list) or len(identity) != 3 or
            type(identity[2]) is not str or not identity[2].startswith("synthetic-")):
        raise ValueError("synthetic NeuralBench dataset namespace required")
    crosswalk = pre.get("crosswalk")
    pairs = crosswalk.get("pairs") if type(crosswalk) is dict else None
    if (type(pairs) not in (list, tuple) or not pairs or
            any(type(pair) not in (list, tuple) or len(pair) != 2 or
                not all(_synthetic_id(v) for v in pair) for pair in pairs)):
        raise ValueError("synthetic crosswalk namespace required")
    splits = pre.get("nts_splits")
    if (type(splits) is not dict or set(splits) != {"train", "val", "test"}
            or any(type(group) not in (list, tuple) or
                   not all(_synthetic_id(p) for p in group) for group in splits.values())):
        raise ValueError("synthetic participant namespace required")
    windows = inputs.get("windows")
    if (type(windows) not in (list, tuple) or not windows or
            any(type(row) is not dict or not all(_synthetic_id(row.get(k)) for k in
                ("dataset_id", "participant", "window_id", "recording")) for row in windows)):
        raise ValueError("synthetic window namespace required")

    plan = plan_guarded_neuralbench(**inputs)
    if plan["status"] != "REVIEW_ONLY" or plan["execution_authorized"] is not False:
        raise ValueError("review-only plan required")
    if (type(receipt) is not dict or
            set(receipt) != {"schema", "plan_sha256", "model_config_sha256", "folds"}
            or receipt["schema"] != SCHEMA
            or receipt["plan_sha256"] != plan["declaration_sha256"]
            or type(receipt["model_config_sha256"]) is not str
            or not re.fullmatch(r"[0-9a-f]{64}", receipt["model_config_sha256"])
            or type(expected_model_config_sha256) is not str
            or not re.fullmatch(r"[0-9a-f]{64}", expected_model_config_sha256)
            or receipt["model_config_sha256"] != expected_model_config_sha256):
        raise ValueError("receipt schema, plan or config digest mismatch")
    folds = receipt["folds"]
    if type(folds) is not dict or set(folds) != set(plan["fold_checks"]):
        raise ValueError("receipt must cover exactly the planned folds")

    def window_ids(people):
        people = set(people)
        return [r["window_id"] for r in windows if r["participant"] in people]

    train = window_ids(plan["training_ids"])
    val = window_ids(plan["validation_ids"])
    for fold, check in plan["fold_checks"].items():
        claims = folds[fold]
        test = window_ids(check["test_ids"])
        expected = dict(zip(ROLES, (train, train, val, test, test)))
        if type(claims) is not dict or set(claims) != set(ROLES):
            raise ValueError("exact receipt roles required")
        for role, ids in expected.items():
            if type(claims[role]) is not list or claims[role] != ids:
                raise ValueError(f"{fold}: {role} differs from fixed split")
    encoded = json.dumps(receipt, sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode()
    return {
        "schema": "NTS.SyntheticFixedSplitReceiptCheck.v1",
        "status": "DECLARATIONS_CONSISTENT_ONLY",
        "plan_sha256": plan["declaration_sha256"],
        "receipt_sha256": sha256(encoded).hexdigest(),
        "execution_verified": False, "provenance_verified": False,
        "execution_authorized": False, "scientific_pass": False,
    }
