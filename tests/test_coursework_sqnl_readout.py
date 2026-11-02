"""Regression coverage for the readout summary retained from the old workflow."""

import csv
import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from projects.coursework_sqnl.simulations.post_process.readout_summary import estimate_notch_metrics


def write_notch_results(folder):
    folder.mkdir(parents=True, exist_ok=True)
    frequency = np.linspace(5.99, 6.01, 10001)
    ql, qc = 50000, 75000
    s21 = 1 - (ql / qc) / (1 + 2j * ql * (frequency / 6 - 1))
    name = "chip_case"
    snp = folder / f"{name}_project_SMatrix.s2p"
    with snp.open("w") as file:
        file.write("# GHZ S RI R 50\n")
        for freq, value in zip(frequency, s21):
            file.write(f"{freq:.12g} 0 0 {value.real:.12g} {value.imag:.12g} {value.real:.12g} {value.imag:.12g} 0 0\n")
    (folder / f"{name}.json").write_text(json.dumps({"parameters": {"extra_json_data": {
        "resonator_index": 0, "resonator_length": 4900,
        "coupling_length": 500, "feedline_resonator_gap": 25,
    }}}))
    (folder / "simulation.bat").write_text("original solver command\n")
    return {path: path.read_bytes() for path in folder.iterdir()}


@pytest.mark.parametrize("version", ["", "_v2"])
@pytest.mark.parametrize("explicit_path", [False, True])
def test_summary_only_preserves_solver_inputs(tmp_path, monkeypatch, version, explicit_path):
    module = importlib.import_module(
        f"projects.coursework_sqnl.simulations.readout_res_sqnl{version}_sim"
    )
    folder = tmp_path / (Path(module.__file__).stem + "_hfss")
    originals = write_notch_results(folder)
    monkeypatch.setattr(module, "PROJECT_TMP_PATH", tmp_path)

    def unexpected_export(*args, **kwargs):
        pytest.fail("Summary mode must not clear the folder or generate simulations")

    monkeypatch.setattr(module, "create_or_empty_project_tmp_directory", unexpected_export)
    monkeypatch.setattr(module, "make_simulations", unexpected_export)
    command = [module.__file__, "--summarize-only", "--qc-min", "70000", "--qc-max", "80000"]
    if explicit_path:
        command.extend(["--export-dir", str(folder)])
    monkeypatch.setattr(sys, "argv", command)
    module.main()

    assert all(path.read_bytes() == content for path, content in originals.items())
    rows = json.loads((folder / "readout_resonator_summary.json").read_text())
    assert len(rows) == 1
    row = rows[0]
    assert row["simulation_name"] == "chip_case"
    assert row["resonator_length"] == 4900
    assert row["coupling_length"] == 500
    assert row["feedline_resonator_gap"] == 25
    assert row["f0_ghz"] == pytest.approx(6)
    assert row["ql"] == pytest.approx(50000, rel=0.005)
    assert row["qc_estimate"] == pytest.approx(75000, rel=0.005)
    assert row["qc_in_target"] is True
    with (folder / "readout_resonator_summary.csv").open() as file:
        assert len(list(csv.DictReader(file))) == 1


@pytest.mark.parametrize("version", ["", "_v2"])
def test_missing_results_do_not_create_or_clear_output(tmp_path, monkeypatch, version):
    module = importlib.import_module(
        f"projects.coursework_sqnl.simulations.readout_res_sqnl{version}_sim"
    )
    monkeypatch.setattr(module, "PROJECT_TMP_PATH", tmp_path)
    monkeypatch.setattr(sys, "argv", [module.__file__, "--summarize-only"])
    with pytest.raises(FileNotFoundError, match="No .*SMatrix"):
        module.main()
    assert list(tmp_path.iterdir()) == []


def test_unresolved_notch_has_no_q_estimate():
    frequency = np.linspace(6, 6.01, 100)
    # The notch is at the boundary, so one half-depth crossing is unavailable.
    s21 = 1 - (2 / 3) / (1 + 100000j * (frequency / 6 - 1))
    metrics = estimate_notch_metrics(frequency, s21, 50000, 100000)
    assert metrics["ql"] is None
    assert metrics["qc_estimate"] is None
    assert metrics["qc_in_target"] is False
