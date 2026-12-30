import json
from pathlib import Path
from core.topology import Q_SIGN_CONVENTION
from scripts.run_eeg_topology_analysis import parser, run


def test_synthetic_eeg_stream_produces_strict_artifacts(tmp_path: Path) -> None:
    args = parser().parse_args(["--synthetic-samples", "1000", "--chunk-samples", "250", "--output-dir", str(tmp_path)])
    payload = run(args)
    assert payload["source"] == "synthetic_eeg_demo"
    assert len(payload["metrics"]) == 4
    assert all(record["beta1"] >= 0 for record in payload["metrics"])
    assert (tmp_path / "eeg_topology_results.json").is_file()


def test_synthetic_eeg_vortex_is_counter_clockwise_and_the_file_says_so(tmp_path: Path) -> None:
    """The made-up stream plants a +1 vortex in the windows before its half-way point."""
    args = parser().parse_args(["--synthetic-samples", "1000", "--chunk-samples", "250", "--output-dir", str(tmp_path)])
    run(args)
    saved = json.loads((tmp_path / "eeg_topology_results.json").read_text(encoding="utf-8"))
    assert [record["q_spatial"] for record in saved["metrics"][:2]] == [1.0, 1.0]
    assert saved["q_sign_convention"] == Q_SIGN_CONVENTION
