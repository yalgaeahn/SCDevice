"""Guard project-specific defaults and discovery while sharing implementation."""

import importlib
import sys

import pytest

from projects.coursework_sqnl.util.chip_base import SqnlChipBase
from projects.coursework_sqnl.chips.sqnl_chip_v1 import SqnlSingle
from projects.coursework_sqnl.chips.sqnl_chip_v2 import SqnlSingleV2


def test_discovery_exposes_concrete_chips_without_the_shared_base():
    from kqcircuits.util.library_helper import _get_all_pcell_classes

    classes = _get_all_pcell_classes(path="chips")
    assert SqnlSingle in classes
    assert SqnlSingleV2 in classes
    assert SqnlChipBase not in classes
    assert SqnlSingle.build is SqnlSingleV2.build is SqnlChipBase.build
    assert SqnlSingle._produce_readout_resonator is not SqnlSingleV2._produce_readout_resonator


@pytest.mark.parametrize("version,default_mode,fast_passes", [(1, "fast", 10), (2, "pyepr", 6)])
def test_eigenmode_keeps_variant_defaults_and_local_overrides(monkeypatch, version, default_mode, fast_passes):
    module = importlib.import_module(f"projects.coursework_sqnl.simulations.sqnl_chip_v{version}_eigenmode")
    monkeypatch.setattr(sys, "argv", [module.__file__])
    args = module.parse_args()
    assert args.mode == default_mode
    assert module.mode_settings(args, "fast")["maximum_passes"] == fast_passes
    assert module.mode_settings(args, "pyepr")["simulation_flags"] == ["pyepr"]
    args.n_modes = 7
    assert module.mode_settings(args, "fast")["n_modes"] == 7
    assert module.mode_settings(args, "pyepr")["n_modes"] == 7
    assert module.EIGENMODE_DEFAULTS["fast"]["n_modes"] == 3


@pytest.mark.parametrize("chip,coupling,gap", [(SqnlSingle, 700, 27), (SqnlSingleV2, 500, 25)])
def test_shared_chip_parameters_keep_variant_coupling_defaults(chip, coupling, gap):
    schema = chip.get_schema()
    assert schema["readout_res_lengths"].default == [4900]
    assert schema["readout_coupling_lengths"].default == [coupling]
    assert schema["readout_feedline_gap"].default == gap
    assert schema["readout_turn_radius"].default == 50
    assert schema["feedline_y"].default == 5000


@pytest.mark.parametrize("chip", [SqnlSingle, SqnlSingleV2])
def test_readout_without_qubit_reports_error_before_layout_creation(chip, monkeypatch):
    from kqcircuits.pya_resolver import pya
    from kqcircuits.util.error_on_cell import formatted_errors_on_cells

    def unexpected_launcher_creation(self):
        pytest.fail("Invalid parameters must be rejected before creating chip geometry")

    monkeypatch.setattr(chip, "_produce_launchers", unexpected_launcher_creation)
    layout = pya.Layout()
    chip.create(layout, use_qubits=False, use_readout_resonators=True)
    errors = formatted_errors_on_cells(layout)
    assert "use_readout_resonators=True requires use_qubits=True" in errors
    assert "Enable use_qubits or disable use_readout_resonators" in errors


def test_laser_layout_rejects_readout_without_coupler_footprint():
    from kqcircuits.pya_resolver import pya
    from kqcircuits.util.error_on_cell import formatted_errors_on_cells
    from projects.coursework_sqnl.chips.sqnl_chip_v1_laser_no_qubit import SqnlSingleLaserNoQubit

    layout = pya.Layout()
    SqnlSingleLaserNoQubit.create(layout, use_qubits=False, use_readout_resonators=True)
    assert "use_readout_resonators=True requires use_qubits=True" in formatted_errors_on_cells(layout)
