"""Empty-but-existing input directories must be loud, not silently produce empty results."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_qzt_warns_on_empty_checkpoint_dir(tmp_path: Path) -> None:
    from pipelines import run_qzt

    empty = tmp_path / "ckpt"
    empty.mkdir()
    with pytest.warns(RuntimeWarning, match="no psi.npy checkpoints"):
        run_qzt.run(empty, tmp_path / "out")


def test_eeg_warns_on_empty_input_dir(tmp_path: Path) -> None:
    pytest.importorskip("mne")
    from pipelines import run_eeg

    empty = tmp_path / "eeg"
    empty.mkdir()
    with pytest.warns(RuntimeWarning, match="no EEG recordings"):
        run_eeg.run(empty, "x", tmp_path / "out.csv")


def test_neural_mass_without_neurolib_is_a_clean_cli_error(tmp_path: Path) -> None:
    try:
        import neurolib  # noqa: F401
        pytest.skip("neurolib installed")
    except ImportError:
        pass
    res = subprocess.run(
        [sys.executable, "main.py", "--mode", "neural_mass", "--n-nodes", "4", "--t-max", "1",
         "--output", str(tmp_path / "nm.csv")],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    )
    assert res.returncode == 2
    assert "neurolib is required" in res.stderr
    assert "Traceback" not in res.stderr
