"""Project-local default paths, explicit overrides and output isolation."""

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from projects.coursework_sqnl.simulations import export_paths


def test_output_root_belongs_to_project():
    root = Path(__file__).resolve().parents[1]
    assert export_paths.PROJECT_ROOT == root / "projects" / "coursework_sqnl"
    assert export_paths.PROJECT_TMP_PATH == export_paths.PROJECT_ROOT / "tmp"
    assert export_paths.SCDEVICE_ROOT == root


PATH_CASES = [
    ("double_pads_sqnl_capacitance", None, "double_pads_sqnl_capacitance_elmer_coarse"),
    ("double_pads_sqnl_epr_sim", None, "double_pads_sqnl_epr_sim_coarse"),
    ("double_pads_sqnl_eigenmode", "fast", "double_pads_sqnl_eigenmode_fast_coarse"),
    ("sqnl_chip_v1_eigenmode", "fast", "sqnl_chip_v1_eigenmode_fast_eigenmode"),
    ("sqnl_chip_v2_eigenmode", "pyepr", "sqnl_chip_v2_eigenmode_pyepr_eigenmode"),
]


@pytest.mark.parametrize("module_name,mode,directory", PATH_CASES)
def test_default_paths_stay_inside_project_tmp(tmp_path, monkeypatch, module_name, mode, directory):
    module = importlib.import_module(f"projects.coursework_sqnl.simulations.{module_name}")
    output_root = tmp_path / "project" / "tmp"
    monkeypatch.setattr(export_paths, "PROJECT_TMP_PATH", output_root)
    monkeypatch.chdir(tmp_path)
    args = SimpleNamespace(export_dir=None, backend="elmer", sweep="coarse", mode="both")
    path = module.prepare_export_path(args) if mode is None else module.prepare_export_path(args, mode)
    assert path == output_root / directory
    assert path.is_dir()
    assert not (tmp_path / "tmp").exists()


@pytest.mark.parametrize("module_name,mode,directory", PATH_CASES)
def test_explicit_export_path_is_preserved(tmp_path, module_name, mode, directory):
    module = importlib.import_module(f"projects.coursework_sqnl.simulations.{module_name}")
    sentinel = tmp_path / "previous-result.txt"
    sentinel.write_text("keep")
    args = SimpleNamespace(export_dir=tmp_path, backend="elmer", sweep="coarse", mode="both")
    path = module.prepare_export_path(args) if mode is None else module.prepare_export_path(args, mode)
    assert path == (tmp_path if mode is None else tmp_path / mode)
    assert sentinel.read_text() == "keep"


def test_refinement_looks_for_project_local_coarse_report():
    from projects.coursework_sqnl.simulations.double_pads_sqnl_capacitance import default_refine_source

    assert default_refine_source() == (
        export_paths.PROJECT_TMP_PATH
        / "double_pads_sqnl_capacitance_elmer_coarse"
        / "transmon_target_report.csv"
    )


def test_reexport_only_clears_its_selected_analysis_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(export_paths, "PROJECT_TMP_PATH", tmp_path)
    sibling = tmp_path / "another_analysis"
    sibling.mkdir()
    sentinel = sibling / "result.txt"
    sentinel.write_text("keep")
    path = export_paths.create_or_empty_project_tmp_directory("selected_analysis")
    (path / "old-result.txt").write_text("replace")
    assert export_paths.create_or_empty_project_tmp_directory("selected_analysis") == path
    assert list(path.iterdir()) == []
    assert sentinel.read_text() == "keep"


@pytest.mark.parametrize("name", ["", ".", "../outside"])
def test_default_export_cannot_clear_root_or_escape_project(tmp_path, monkeypatch, name):
    monkeypatch.setattr(export_paths, "PROJECT_TMP_PATH", tmp_path)
    sentinel = tmp_path / "keep.txt"
    sentinel.write_text("keep")
    with pytest.raises(ValueError, match="must be a subdirectory"):
        export_paths.create_or_empty_project_tmp_directory(name)
    assert sentinel.read_text() == "keep"
