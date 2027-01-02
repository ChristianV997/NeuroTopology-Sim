"""Declared fMRI graph destinations and labels participate in resume identity."""
import pytest

from tools import stream_process_ds005917 as m917
from tools import stream_process_ds006644 as m644
from tools.streaming import base_runner


def test_graph_destinations_and_group_labels_are_bound(tmp_path, monkeypatch):
    captured = []

    class Captured(Exception):
        pass

    def capture(*args, **kwargs):
        captured.append(kwargs["record"])
        raise Captured

    monkeypatch.setattr(base_runner, "run_manifest_loop", capture)
    monkeypatch.setattr(m644, "load_group_labels", lambda **kw: {"sub-01": "verum"})
    monkeypatch.setattr(m644, "_real_schaefer_labels", lambda: ["fixture"])
    for module in (m917, m644):
        for destination in (tmp_path / "first", tmp_path / "second"):
            with pytest.raises(Captured):
                module.run(str(tmp_path / "out"), str(tmp_path / "work"), None,
                           ["sub-01"], save_graph_structure_dir=str(destination))
    assert captured[0]["params"]["graph_output_dir"] != captured[1]["params"]["graph_output_dir"]
    assert captured[2]["params"]["graph_output_dir"] != captured[3]["params"]["graph_output_dir"]
    assert captured[2]["params"]["group_labels"] == [("sub-01", "verum")]
