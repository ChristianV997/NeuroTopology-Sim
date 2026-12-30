from __future__ import annotations
import csv, json, math, subprocess, sys
from pathlib import Path
import pytest
from sciencer_d.btc_icft.io.mne_signal_block_conversion import *


def _fixture(tmp_path: Path, extraction_status="extracted", bad=None):
    d=tmp_path/"in"; d.mkdir(exist_ok=True)
    meta={"dataset_id":"DS005620","source_file":"file.edf","extraction_status":extraction_status,
          "first_samp":0,"sample_index_origin":"raw_relative","time_reference":"raw_relative"}
    windows=[{"dataset_id":"DS005620","row_id":"r0","source_file":"file.edf","window_id":"win-000","window_start_s":0.0,"window_end_s":1.0,"sample_start":0,"sample_end":10,"sample_rate_hz":10.0,"n_channels":2,"n_samples":10,"channel_names":["C3","C4"],"warnings":[]},]
    values={"dataset_id":"DS005620","source_file":"file.edf","windows":[{"row_id":"r0","window_id":"win-000","channel_names":["C3","C4"],"signal_values":[[0.0]*10,[1.0]*10]}]}
    if bad=="missing_values": values["windows"]=[]
    if bad=="channel_mismatch": values["windows"][0]["channel_names"]=["X","Y"]
    if bad=="n_channels": values["windows"][0]["signal_values"]=[[0.0]*10]
    if bad=="n_samples": values["windows"][0]["signal_values"][0]=[0.0]*9
    if bad=="non_numeric": values["windows"][0]["signal_values"][0][0]="x"
    if bad=="nan": values["windows"][0]["signal_values"][0][0]=math.nan
    if bad=="inf": values["windows"][0]["signal_values"][0][0]=math.inf
    (d/"mne_signal_metadata.json").write_text(json.dumps(meta))
    with open(d/"mne_signal_windows.csv","w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["dataset_id","row_id","source_file","window_id","window_start_s","window_end_s","sample_start","sample_end","sample_rate_hz","n_channels","n_samples","channel_names","warnings"]);w.writeheader();row=windows[0].copy();row["channel_names"]="C3|C4";row["warnings"]="";w.writerow(row)
    (d/"mne_signal_window_values.json").write_text(json.dumps(values, allow_nan=True))
    return d, meta, windows, values


def test_all(tmp_path):
    d, meta, windows, values = _fixture(tmp_path)
    assert load_mne_signal_metadata(str(d/"mne_signal_metadata.json"))["dataset_id"]=="DS005620"
    assert len(load_mne_signal_windows(str(d/"mne_signal_windows.csv")))==1
    assert load_mne_signal_window_values(str(d/"mne_signal_window_values.json"))["dataset_id"]=="DS005620"
    r=convert_mne_windows_to_canonical_blocks(meta,windows,values,"DS005620"); assert r.conversion_status=="converted" and r.ready_for_level_m_signal and r.ready_for_level_t_signal
    r=convert_mne_windows_to_canonical_blocks({**meta,"extraction_status":"dependency_missing"},windows,values,"DS005620"); assert r.conversion_status=="blocked_input_not_extracted"
    assert convert_mne_windows_to_canonical_blocks(meta,windows,_fixture(tmp_path,"extracted","missing_values")[3],"DS005620").n_rejected_windows==1
    assert convert_mne_windows_to_canonical_blocks(meta,windows,_fixture(tmp_path,"extracted","channel_mismatch")[3],"DS005620").n_rejected_windows==1
    assert convert_mne_windows_to_canonical_blocks(meta,windows,_fixture(tmp_path,"extracted","n_channels")[3],"DS005620").n_rejected_windows==1
    assert convert_mne_windows_to_canonical_blocks(meta,windows,_fixture(tmp_path,"extracted","n_samples")[3],"DS005620").n_rejected_windows==1
    assert convert_mne_windows_to_canonical_blocks(meta,windows,_fixture(tmp_path,"extracted","non_numeric")[3],"DS005620").n_rejected_windows==1
    assert convert_mne_windows_to_canonical_blocks(meta,windows,_fixture(tmp_path,"extracted","nan")[3],"DS005620").n_rejected_windows==1
    assert convert_mne_windows_to_canonical_blocks(meta,windows,_fixture(tmp_path,"extracted","inf")[3],"DS005620").n_rejected_windows==1
    r=convert_mne_windows_to_canonical_blocks(meta,windows,values,"DS005620");
    for k in STRICT_JOIN_KEYS: assert k in r.windows[0]
    assert r.windows[0]["row_id"]=="r0"
    w2=[{**windows[0]}]; w2[0].pop("row_id"); r2=convert_mne_windows_to_canonical_blocks(meta,w2,{**values,"windows":[{**values["windows"][0],"row_id":"file__win_0"}]},"DS005620"); assert r2.windows[0]["row_id"].startswith("file__win_")
    r3=convert_mne_windows_to_canonical_blocks(meta,windows,_fixture(tmp_path,"extracted","missing_values")[3],"DS005620"); assert not r3.ready_for_level_m_signal and not r3.ready_for_level_t_signal
    out=tmp_path/"out"; files=write_mne_signal_block_outputs(r,out); assert len(files)==7
    for n in files: assert Path(files[n]).exists()
    json.loads((out/"signal_block_inventory.json").read_text());json.loads((out/"window_signal_values.json").read_text());json.loads((out/"reader_alignment_report.json").read_text());json.loads((out/"rejected_windows.json").read_text());json.loads((out/"omega_event.json").read_text())
    hdr=next(csv.DictReader(open(out/"window_inventory.csv"))); assert "dataset_id" in hdr and "conversion_status" in hdr
    assert json.loads((out/"reader_alignment_report.json").read_text())["p8_2_compatible"] is True
    assert "without inferring labels or targets" in json.loads((out/"omega_event.json").read_text())["safe_claim"].lower()
    md=(out/"report.md").read_text().lower(); assert "canonical signal-block artifacts" in md and "without inferring labels or targets" in md and "readiness for level m and level t" in md
    for p in BANNED_PHRASES: assert p not in md
    cmd=[sys.executable,"-m","sciencer_d.btc_icft.pipelines.convert_mne_to_signal_blocks","--dataset-id","DS005620","--mock-fixture","--out",str(tmp_path/"cli1")]; assert subprocess.run(cmd).returncode==0
    assert json.loads((tmp_path/"cli1"/"signal_block_inventory.json").read_text())["run_mode"] == "mock"
    cmd=[sys.executable,"-m","sciencer_d.btc_icft.pipelines.convert_mne_to_signal_blocks","--dataset-id","DS005620","--mock-blocked-input","--out",str(tmp_path/"cli2")]; assert subprocess.run(cmd).returncode==0
    cmd=[sys.executable,"-m","sciencer_d.btc_icft.pipelines.convert_mne_to_signal_blocks","--dataset-id","DS005620"]; assert subprocess.run(cmd).returncode!=0
    cmd=[sys.executable,"-m","sciencer_d.btc_icft.pipelines.convert_mne_to_signal_blocks","--dataset-id","DS005620","--mne-extract",str(tmp_path/"none")]; assert subprocess.run(cmd,capture_output=True,text=True).returncode!=0
    cfg=(Path("configs/btc_icft/mne_signal_block_conversion.yaml").read_text()); assert "required_inputs" in cfg and "required_outputs" in cfg and "strict_join_keys" in cfg and "guardrails" in cfg
    alltxt="\n".join([(out/f).read_text(errors="ignore") for f in ["signal_block_inventory.json","window_signal_values.json","reader_alignment_report.json","omega_event.json","report.md"]]); assert '"y"' not in alltxt
    assert "label" in cfg  # guardrail declaration only
    imports=Path("sciencer_d/btc_icft/pipelines/convert_mne_to_signal_blocks.py").read_text(); assert "run_eeg_level_m_signal" not in imports and "run_eeg_level_t_signal" not in imports and "run_eeg_signal_mt" not in imports
    assert "p11" not in imports.lower() and "p12" not in imports.lower() and "p13" not in imports.lower() and "p17" not in imports.lower() and "p20" not in imports.lower()
    assert "mt_real" not in imports.lower()
    cmd=[sys.executable,"-m","sciencer_d.btc_icft.pipelines.convert_mne_to_signal_blocks","--dataset-id","DS005620","--mock-fixture","--max-windows","1","--out",str(tmp_path/"cli3")]; assert subprocess.run(cmd).returncode==0
    inv=csv.DictReader(open(tmp_path/"cli3"/"window_inventory.csv")); assert len(list(inv))==1


@pytest.mark.parametrize("sample_origin", ["raw_relative", "mne_absolute"])
@pytest.mark.parametrize("time_reference", ["raw_relative", "mne_absolute"])
def test_nonzero_first_samp_preserves_source_clock_and_normalizes(tmp_path, sample_origin, time_reference):
    _, meta, windows, values = _fixture(tmp_path)
    meta.update(first_samp=1000, sample_index_origin=sample_origin, time_reference=time_reference)
    w = windows[0]
    w.update(sample_rate_hz=100.0, window_end_s=0.1)
    if sample_origin == "mne_absolute":
        w.update(sample_start=1000, sample_end=1010)
    if time_reference == "mne_absolute":
        w.update(window_start_s=10.0, window_end_s=10.1)
    result = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    assert result.ready_for_level_m_signal
    canonical = result.windows[0]
    assert (canonical["sample_start"], canonical["sample_end"]) == (0, 10)
    assert (canonical["window_start_s"], canonical["window_end_s"]) == (0.0, 0.1)
    assert canonical["source_first_samp"] == 1000
    assert canonical["source_sample_index_origin"] == sample_origin
    assert canonical["source_time_reference"] == time_reference
    assert canonical["canonical_clock_reference"] == "raw_relative"
    out = tmp_path / "out"
    write_mne_signal_block_outputs(result, out)
    assert json.loads((out / "signal_block_inventory.json").read_text())["clock_provenance"]["first_samp"] == 1000
    assert json.loads((out / "window_signal_values.json").read_text())["clock_provenance"]["time_reference"] == time_reference


def test_clock_offset_mismatch_and_missing_provenance_fail_closed(tmp_path):
    _, meta, windows, values = _fixture(tmp_path)
    # MNE absolute time is 10 s at first_samp=1000, sfreq=100 Hz.
    meta["first_samp"] = 1000
    windows[0].update(sample_rate_hz=100.0, window_start_s=10.0, window_end_s=10.1)
    mismatch = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    assert not mismatch.ready_for_level_t_signal
    assert mismatch.rejected_windows[0]["reason"] == "inconsistent_window_clock"
    del meta["first_samp"]
    missing = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    assert missing.conversion_status == "blocked_clock_provenance"
    assert missing.rejected_windows[0]["reason"] == "missing_or_invalid_clock_provenance"


def test_later_absolute_window_is_not_shifted_twice(tmp_path):
    _, meta, windows, values = _fixture(tmp_path)
    meta.update(first_samp=1000, sample_index_origin="mne_absolute", time_reference="mne_absolute")
    windows[0].update(sample_start=1020, sample_end=1030, sample_rate_hz=100.0,
                      window_start_s=10.2, window_end_s=10.3)
    result = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    assert (result.windows[0]["sample_start"], result.windows[0]["sample_end"]) == (20, 30)
    assert (result.windows[0]["window_start_s"], result.windows[0]["window_end_s"]) == (0.2, 0.3)
    assert result.windows[0]["signal_values"] == values["windows"][0]["signal_values"]


@pytest.mark.parametrize("first", [True, 1000.0, "1000", None])
def test_first_samp_must_be_authoritative_integer(tmp_path, first):
    _, meta, windows, values = _fixture(tmp_path)
    result = convert_mne_windows_to_canonical_blocks({**meta, "first_samp": first}, windows, values, "DS005620")
    assert result.conversion_status == "blocked_clock_provenance"
    assert not result.windows


@pytest.mark.parametrize("field", ["dataset_id", "source_file"])
def test_foreign_source_cannot_be_joined_by_matching_window_id(tmp_path, field):
    _, meta, windows, values = _fixture(tmp_path)
    values[field] = "foreign"
    result = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    assert result.conversion_status == "blocked_source_identity"
    assert not result.windows and not result.ready_for_level_m_signal


@pytest.mark.parametrize("change", ["foreign_row", "wrong_window", "foreign_row_source", "duplicate_row", "duplicate_window"])
def test_window_join_requires_unique_matching_identities(tmp_path, change):
    _, meta, windows, values = _fixture(tmp_path)
    row = values["windows"][0]
    if change == "foreign_row":
        row["row_id"] = "foreign"
    elif change == "wrong_window":
        row["window_id"] = "foreign"
    elif change == "foreign_row_source":
        row["source_file"] = "foreign.edf"
    elif change == "duplicate_row":
        values["windows"].append({**row, "window_id": "other"})
    else:
        values["windows"].append({**row, "row_id": "other"})
    result = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    assert result.n_rejected_windows == 1 and not result.windows
    assert not result.ready_for_level_t_signal


@pytest.mark.parametrize("names", [[], ["C3", "C3"], ["C3", " "]])
def test_empty_or_ambiguous_channel_inventory_is_not_signal(tmp_path, names):
    _, meta, windows, values = _fixture(tmp_path)
    windows[0].update(n_channels=len(names), channel_names=names)
    values["windows"][0].update(channel_names=names, signal_values=[[0.0] * 10 for _ in names])
    result = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    assert result.rejected_windows[0]["reason"] == "invalid_channel_inventory"
    assert not result.ready_for_level_m_signal and not result.ready_for_level_t_signal


def test_mock_provenance_survives_all_outputs(tmp_path):
    _, meta, windows, values = _fixture(tmp_path)
    marks = {"evidence_class": "mock_mne_extract_fixture", "run_mode": "mock", "metrics_are_empirical": False}
    meta.update(marks)
    values.update(marks)
    result = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    assert result.ready_for_level_m_signal  # structural readiness, not scientific evidence
    assert result.windows[0]["run_mode"] == "mock"
    out = tmp_path / "out"
    write_mne_signal_block_outputs(result, out)
    for name in ("signal_block_inventory.json", "window_signal_values.json", "reader_alignment_report.json", "omega_event.json"):
        artifact = json.loads((out / name).read_text())
        assert artifact["run_mode"] == "mock"
        assert artifact["metrics_are_empirical"] is False and artifact["scientific_pass"] is False
        assert artifact["source_evidence"]["declared"] == marks
    with (out / "window_inventory.csv").open(newline="") as f:
        row = next(csv.DictReader(f))
    assert row["run_mode"] == "mock" and row["metrics_are_empirical"] == "False"
    assert "Run mode: mock" in (out / "report.md").read_text()


def test_conflicting_mock_evidence_is_blocked(tmp_path):
    _, meta, windows, values = _fixture(tmp_path)
    meta.update(run_mode="mock", metrics_are_empirical=True)
    result = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    assert result.conversion_status == "blocked_source_evidence" and not result.windows


def test_undeclared_input_is_never_promoted_to_empirical(tmp_path):
    _, meta, windows, values = _fixture(tmp_path)
    result = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    assert result.windows[0]["run_mode"] == "unverified"
    assert result.signal_block_inventory["metrics_are_empirical"] is False
    values["windows"][0]["run_mode"] = "mock"
    result = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    assert not result.windows and result.rejected_windows[0]["reason"] == "conflicting_source_evidence"


@pytest.mark.parametrize("location", ["inventory", "values"])
@pytest.mark.parametrize("mark", [{"run_mode": "live"}, {"metrics_are_empirical": True}, {"scientific_pass": True}])
def test_contradictory_window_watermarks_rejected(tmp_path, location, mark):
    _, meta, windows, values = _fixture(tmp_path)
    marks = {"evidence_class": "mock_mne_extract_fixture", "run_mode": "mock", "metrics_are_empirical": False}
    meta.update(marks); values.update(marks)
    (windows[0] if location == "inventory" else values["windows"][0]).update(mark)
    result = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    assert not result.windows
    assert result.rejected_windows[0]["reason"] == "conflicting_source_evidence"


def test_synthetic_cli_to_both_loaders_use_window_payload(tmp_path, monkeypatch):
    from sciencer_d.btc_icft.level_m import eeg_signal_features as m
    from sciencer_d.btc_icft.level_t import eeg_signal_topology as t

    d, meta, windows, values = _fixture(tmp_path)
    marks = {"evidence_class": "mock_mne_extract_fixture", "run_mode": "mock", "metrics_are_empirical": False}
    meta.update(**marks, first_samp=1000, sample_index_origin="mne_absolute", time_reference="mne_absolute")
    windows[0].update(sample_start=1000, sample_end=1010, window_start_s=100.0, window_end_s=101.0,
                      n_channels=3, channel_names=["C3", "C4", "Cz"])
    windows.append({**windows[0], "row_id": "r1", "window_id": "win-001", "sample_start": 1020,
                    "sample_end": 1030, "window_start_s": 102.0, "window_end_s": 103.0})
    channels = [[float(i) for i in range(10)], [float(i % 3) for i in range(10)], [float(9-i) for i in range(10)]]
    values.update(marks)
    values["windows"] = [{"row_id": w["row_id"], "window_id": w["window_id"],
                          "channel_names": w["channel_names"], "signal_values": [[scale*x for x in ch] for ch in channels]}
                         for w, scale in zip(windows, (1, 2))]
    (d/"mne_signal_metadata.json").write_text(json.dumps(meta))
    (d/"mne_signal_window_values.json").write_text(json.dumps(values))
    with (d/"mne_signal_windows.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(windows[0])); writer.writeheader()
        for w in windows:
            writer.writerow({**w, "channel_names": "|".join(w["channel_names"]), "warnings": ""})
    out = tmp_path/"canonical"
    subprocess.run([sys.executable, "-m", "sciencer_d.btc_icft.pipelines.convert_mne_to_signal_blocks",
                    "--dataset-id", "DS005620", "--mne-extract", str(d), "--out", str(out)], check=True)
    def forbidden(*args, **kwargs):
        raise AssertionError("must not reopen the original source")
    monkeypatch.setattr(m, "parse_fixture_signal_file", forbidden)
    monkeypatch.setattr(t, "parse_fixture_signal_file", forbidden)
    for mod in (m, t):
        loaded = mod.load_signal_window_inventory(str(out))
        assert loaded[1]["signal_values"] == [[2*x for x in ch] for ch in channels]
        assert int(loaded[1]["sample_start"]) == 20
        assert loaded[1]["source_file"] == "file.edf" and loaded[1]["run_mode"] == "mock"
    mr = m.extract_signal_window_features("DS005620", m.load_signal_window_inventory(str(out)))
    tr, skipped = t.compute_signal_topology_rows("DS005620", t.load_signal_window_inventory(str(out)))
    assert not mr.skipped_windows and not skipped and len(tr) == 2
    assert mr.feature_rows[1]["spectral_power_proxy"] == pytest.approx(4 * mr.feature_rows[0]["spectral_power_proxy"])
    assert tr[1].mean_diff_proxy_abs is not None
    for row in [*mr.feature_rows, *(vars(r) for r in tr)]:
        assert row["run_mode"] == "mock" and row["metrics_are_empirical"] is False
        assert row["scientific_pass"] is False and row["source_evidence"]["synthetic_declared"] is True
    m.write_level_m_signal_outputs(mr, tmp_path/"m")
    t.write_level_t_signal_outputs(t.EEGLevelTSignalTopologyResult("DS005620", 2, len(tr), 0,
                                   topology_rows=[vars(r) for r in tr]), tmp_path/"t")
    for file in (tmp_path/"m"/"features_m_signal.csv", tmp_path/"t"/"features_t_signal.csv"):
        with file.open(newline="") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 2 and all(r["run_mode"] == "mock" and r["metrics_are_empirical"] == "False" for r in rows)


@pytest.mark.parametrize("tamper", [
    "csv_watermark", "csv_clock", "csv_header", "csv_shift", "csv_rate", "csv_rejected",
    "json_watermark", "source", "clock", "payload_missing", "channel_order", "inventory",
    "payload_clock", "signal_values", "manifest", "coherent_shift", "old_schema",
])
def test_canonical_bundle_conflicts_fail_closed_in_both_loaders(tmp_path, tamper):
    from sciencer_d.btc_icft.level_m.eeg_signal_features import load_signal_window_inventory as load_m
    from sciencer_d.btc_icft.level_t.eeg_signal_topology import load_signal_window_inventory as load_t
    from sciencer_d.btc_icft.pipelines.convert_mne_to_signal_blocks import _mock_extracted

    meta, windows, values = _mock_extracted("DS005620")
    result = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620")
    out = tmp_path/"canonical"; write_mne_signal_block_outputs(result, out)
    if tamper in ("csv_watermark", "csv_clock", "csv_header", "csv_shift", "csv_rate", "csv_rejected", "coherent_shift"):
        path = out/"window_inventory.csv"
        with path.open(newline="") as f:
            reader = csv.DictReader(f); fields = reader.fieldnames; rows = list(reader)
        if tamper == "csv_watermark":
            rows[0]["metrics_are_empirical"] = "True"
        elif tamper == "csv_clock":
            rows[0]["window_start_s"] = "10"
        elif tamper in ("csv_shift", "coherent_shift"):
            rows[0].update(sample_start="1000", sample_end="1200", window_start_s="10.0", window_end_s="12.0")
        elif tamper == "csv_rate":
            rows[0].update(sample_rate_hz="200.0", window_end_s="1.0")
        elif tamper == "csv_rejected":
            rows[0]["conversion_status"] = "rejected"
        else:
            fields = [k for k in fields if k not in ("source_file", "conversion_status")]
            rows = [{k: v for k, v in row.items() if k in fields} for row in rows]
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
        if tamper == "coherent_shift":
            path = out/"window_signal_values.json"
            obj = json.loads(path.read_text())
            obj["windows"][0]["window_metadata"].update(sample_start=1000, sample_end=1200,
                                                       window_start_s=10.0, window_end_s=12.0)
            path.write_text(json.dumps(obj))
    elif tamper == "payload_missing":
        (out/"window_signal_values.json").unlink()
    else:
        path = out/("signal_block_inventory.json" if tamper in ("inventory", "manifest") else "window_signal_values.json")
        obj = json.loads(path.read_text())
        if tamper == "json_watermark": obj["windows"][0]["scientific_pass"] = True
        elif tamper == "source": obj["windows"][0]["source_file"] = "other.edf"
        elif tamper == "clock": obj["clock_provenance"]["first_samp"] = 123
        elif tamper == "channel_order": obj["windows"][0]["channel_names"].reverse()
        elif tamper == "payload_clock": obj["windows"][0]["window_metadata"]["sample_start"] = 1
        elif tamper == "signal_values": obj["windows"][0]["signal_values"][0][0] = 12345.0
        elif tamper == "manifest": obj["window_binding_manifest_sha256"] = "0" * 64
        elif tamper == "old_schema": obj["signal_storage"] = "canonical_window_json_v2"
        else: obj["run_mode"] = "live"
        path.write_text(json.dumps(obj))
    for loader in (load_m, load_t):
        with pytest.raises(ValueError):
            loader(str(out))


def test_manifest_binds_evidence_declarations(tmp_path):
    from sciencer_d.btc_icft.io.canonical_signal_reader import load_canonical_windows
    from sciencer_d.btc_icft.pipelines.convert_mne_to_signal_blocks import _mock_extracted

    meta, windows, values = _mock_extracted("DS005620")
    out = tmp_path/"canonical"
    write_mne_signal_block_outputs(convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS005620"), out)
    # Rewrite every visible declaration consistently, but leave the manifest
    # digest unchanged. The previous manifest did not bind this evidence.
    declared = {"evidence_class": None, "run_mode": None, "metrics_are_empirical": None}
    evidence = {"declared": declared, "synthetic_declared": False,
                "metrics_are_empirical": False, "scientific_pass": False}
    marks = {"evidence_class": "mne_signal_block_conversion_unverified", "run_mode": "unverified",
             "metrics_are_empirical": False, "scientific_pass": False}
    for name in ("signal_block_inventory.json", "window_signal_values.json"):
        path = out/name
        obj = json.loads(path.read_text())
        obj.update(**marks, source_evidence=evidence)
        for row in obj.get("windows", []):
            row.update(marks)
        path.write_text(json.dumps(obj))
    path = out/"window_inventory.csv"
    with path.open(newline="") as f:
        reader = csv.DictReader(f); fields = reader.fieldnames; rows = list(reader)
    for row in rows:
        row.update({k: str(v) for k, v in marks.items()})
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    with pytest.raises(ValueError, match="manifest"):
        load_canonical_windows(str(out))


@pytest.mark.parametrize("bad", [b'{"broken":', b'[]', b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":1e999}', b'\xff'])
@pytest.mark.parametrize("sidecar", ["signal_block_inventory.json", "window_signal_values.json"])
def test_malformed_sidecars_never_fall_back_to_legacy(tmp_path, bad, sidecar):
    from sciencer_d.btc_icft.io.canonical_signal_reader import load_canonical_windows

    (tmp_path/"window_inventory.csv").write_text("file_path,row_id,window_id,status\nmissing.csv,r,w,ok\n")
    (tmp_path/"signal_block_inventory.json").write_text('{"signal_blocks":[]}')
    (tmp_path/"window_signal_values.json").write_text('{"windows":[]}')
    (tmp_path/sidecar).write_bytes(bad)
    with pytest.raises(ValueError, match="sidecar"):
        load_canonical_windows(str(tmp_path))


@pytest.mark.parametrize("marker", [
    "conversion_status", "source_first_samp", "source_sample_index_origin",
    "source_time_reference", "canonical_clock_reference", "signal_storage", "window_binding_manifest_sha256",
])
def test_canonical_only_csv_markers_cannot_use_legacy_reader(tmp_path, marker):
    from sciencer_d.btc_icft.level_m.eeg_signal_features import load_signal_window_inventory as load_m
    from sciencer_d.btc_icft.level_t.eeg_signal_topology import load_signal_window_inventory as load_t

    (tmp_path/"window_inventory.csv").write_text(f"file_path,row_id,window_id,status,{marker}\nmissing.csv,r,w,ok,x\n")
    (tmp_path/"signal_block_inventory.json").write_text('{"signal_blocks":[]}')
    (tmp_path/"window_signal_values.json").write_text('{"windows":[]}')
    for loader in (load_m, load_t):
        with pytest.raises(ValueError, match="canonical inventory columns"):
            loader(str(tmp_path))


def test_legacy_source_file_column_is_not_a_canonical_marker(tmp_path):
    from sciencer_d.btc_icft.level_m.eeg_signal_features import load_signal_window_inventory as load_m
    from sciencer_d.btc_icft.level_t.eeg_signal_topology import load_signal_window_inventory as load_t

    header = "file_path,source_file,row_id,window_id,window_start_s,window_end_s,sample_start,sample_end,n_channels,n_samples,sample_rate_hz,status"
    (tmp_path/"window_inventory.csv").write_text(header + "\nlocal.csv,local.csv,r,w,0,1,0,10,1,10,10,ok\n")
    (tmp_path/"signal_block_inventory.json").write_text('{"signal_blocks":[]}')
    (tmp_path/"window_signal_values.json").write_text('{"windows":[]}')
    assert load_m(str(tmp_path))[0]["file_path"] == "local.csv"
    assert load_t(str(tmp_path))[0]["file_path"] == "local.csv"


@pytest.mark.parametrize("marker", ["window_metadata", "signal_sha256"])
@pytest.mark.parametrize("sidecar", ["signal_block_inventory.json", "window_signal_values.json"])
def test_nested_canonical_markers_prevent_legacy_fallback(tmp_path, marker, sidecar):
    from sciencer_d.btc_icft.level_m.eeg_signal_features import load_signal_window_inventory as load_m
    from sciencer_d.btc_icft.level_t.eeg_signal_topology import load_signal_window_inventory as load_t

    # Strip top-level canonical markers and disguise the CSV as a legacy
    # inventory. A surviving nested binding must still prevent source rereads.
    source = tmp_path/"source.csv"
    source.write_text("1,2,3\n4,5,6\n")
    header = "file_path,row_id,window_id,window_start_s,window_end_s,sample_start,sample_end,n_channels,n_samples,sample_rate_hz,status"
    (tmp_path/"window_inventory.csv").write_text(header + f"\n{source},r,w,0,1,0,2,3,2,2,ok\n")
    for name in ("signal_block_inventory.json", "window_signal_values.json"):
        obj = {"windows": [{marker: {}}]} if name == sidecar else {"windows": []}
        (tmp_path/name).write_text(json.dumps(obj))
    for loader in (load_m, load_t):
        with pytest.raises(ValueError, match="canonical inventory columns"):
            loader(str(tmp_path))
