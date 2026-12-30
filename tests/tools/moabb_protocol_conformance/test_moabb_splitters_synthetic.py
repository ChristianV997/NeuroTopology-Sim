"""Optional real MOABB splitters over synthetic metadata only; no datasets."""
import importlib.util
import subprocess

import pytest

from tools.moabb_protocol_conformance.folds import FOLD_SCHEMA_VERSION, assess_fold_manifest

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("moabb") is None, reason="optional MOABB backend not installed"
)


@pytest.fixture(scope="module")
def moabb_splitters():
    # The repository's Windows conftest wraps Popen as a function; asyncio
    # subclasses it on import. Restore the original class for this fixture.
    original = getattr(subprocess.Popen, "__globals__", {}).get("_subprocess_popen")
    with pytest.MonkeyPatch.context() as patch:
        if original is not None:
            patch.setattr(subprocess, "Popen", original)
        from moabb.evaluations import splitters

        yield splitters


def synthetic_metadata(windows=False):
    import numpy as np
    import pandas as pd

    rows = [
        {"subject": subject, "session": session, "trial": trial, "window": window}
        for subject in ("a", "b", "c")
        for session in ("s1", "s2")
        for window in (("w1", "w2") if windows else ("w1",))
        for trial in range(4)
    ]
    return pd.DataFrame(rows), np.array([r["trial"] % 2 for r in rows])


def assess_splits(splitter, metadata, labels, policy):
    def identities(indices):
        return [
            {
                "subject_id": r.subject, "session_id": r.session,
                "trial_id": int(r.trial), "window_id": r.window,
            }
            for r in metadata.loc[indices].itertuples()
        ]

    folds = [
        {"fold_id": str(i), "train": identities(train), "test": identities(test)}
        for i, (train, test) in enumerate(splitter.split(labels, metadata))
    ]
    return assess_fold_manifest(
        {
            "schema_version": FOLD_SCHEMA_VERSION, "dataset_id": "synthetic",
            "expected_fold_ids": [f["fold_id"] for f in folds], "folds": folds,
        },
        split_policy=policy, unit_of_analysis="trial", dataset_id="synthetic",
    )


@pytest.mark.parametrize(("splitter_name", "policy"), [
    ("CrossSubjectSplitter", "cross_subject_leave_one_out"),
    ("CrossSessionSplitter", "cross_session_leave_one_out"),
    ("WithinSessionSplitter", "within_session_kfold"),
    ("WithinSubjectSplitter", "within_subject_session_pooled_kfold"),
])
def test_real_splitters_on_synthetic_metadata(splitter_name, policy, moabb_splitters):
    metadata, labels = synthetic_metadata()
    splitter_class = getattr(moabb_splitters, splitter_name)
    splitter = (
        splitter_class(n_folds=2, shuffle=False)
        if splitter_name.startswith("Within") else splitter_class()
    )
    assert assess_splits(splitter, metadata, labels, policy)["status"] == "ok"


def test_real_within_session_splitter_needs_trial_grouping_for_windows(moabb_splitters):
    from sklearn.model_selection import GroupKFold

    WithinSessionSplitter = moabb_splitters.WithinSessionSplitter
    metadata, labels = synthetic_metadata(windows=True)
    policy = "within_session_kfold"
    ungrouped = assess_splits(WithinSessionSplitter(n_folds=2, shuffle=False), metadata, labels, policy)
    assert ungrouped["status"] == "failed"
    assert any("train_test_trial_overlap" in f for f in ungrouped["findings"])
    grouped = WithinSessionSplitter(n_folds=2, shuffle=False, cv_class=GroupKFold, groups="trial")
    assert assess_splits(grouped, metadata, labels, policy)["status"] == "ok"
