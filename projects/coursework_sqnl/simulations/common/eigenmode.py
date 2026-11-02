"""Shared junction model and export pipeline for chip eigenmode analysis."""

from pathlib import Path

from kqcircuits.pya_resolver import pya
from kqcircuits.simulations.port import InternalPort
from kqcircuits.simulations.post_process import PostProcess
from kqcircuits.simulations.export.ansys.ansys_export import export_ansys
from kqcircuits.simulations.export.simulation_export import export_simulation_oas
from projects.coursework_sqnl.junctions import SQNL_DIRECT_LEAD_SIM
from projects.coursework_sqnl.junctions.direct_lead_sim import (
    DIRECT_LEAD_ATTACH_SPAN_UM,
    JUNCTION_TERMINAL_MODEL,
    SURROGATE_PADS_ENABLED,
)
from projects.coursework_sqnl.simulations.export_paths import (
    create_or_empty_project_tmp_directory,
    make_simulation_bat_location_independent,
)
from projects.coursework_sqnl.simulations.transmon_targets import (
    ANHARMONICITY_TARGET_GHZ,
    C_SIGMA_TARGET_FF,
    EC_TARGET_GHZ,
    EJ_EC_TARGET_RATIO,
    EJ_TARGET_GHZ,
    F_EF_TARGET_GHZ,
    F_GE_TARGET_GHZ,
    F_GF_OVER_2_TARGET_GHZ,
    IC_TARGET_NA,
    JUNCTION_INDUCTANCE_H,
    ROOM_TEMPERATURE_RESISTANCE_TARGET_OHM,
    TARGET_SOURCE,
    TARGET_URL,
)

MODES = ("fast", "pyepr")
SETTING_OVERRIDES = (
    "min_frequency",
    "n_modes",
    "max_delta_f",
    "maximum_passes",
    "minimum_passes",
    "minimum_converged_passes",
    "mesh_gap",
)
JUNCTION_REFPOINT_CANDIDATES = (
    ("qb_0_squid_port_squid_a", "qb_0_squid_port_squid_b"),
    ("qb_0_port_squid_a", "qb_0_port_squid_b"),
    ("squid_port_squid_a", "squid_port_squid_b"),
    ("port_squid_a", "port_squid_b"),
    ("qb_0_junction_attach_island_1", "qb_0_junction_attach_island_2"),
    ("junction_attach_island_1", "junction_attach_island_2"),
)


def pyepr_post_process():
    return PostProcess(
        "run_pyepr_t1_estimate.py",
        repeat_for_each=True,
        substrate_loss_tangent=5e-7,
        dielectric_surfaces={
            "layerMA": {
                "tan_delta_surf": 9.9e-3,
                "th": 4.8e-9,
                "eps_r": 8,
            },
            "layerMS": {
                "tan_delta_surf": 2.6e-3,
                "th": 0.3e-9,
                "eps_r": 11.4,
            },
            "layerSA": {
                "tan_delta_surf": 2.1e-3,
                "th": 2.4e-9,
                "eps_r": 4,
            },
        },
    )


def target_metadata(junction_capacitance_ff):
    return {
        "target_source": TARGET_SOURCE,
        "target_url": TARGET_URL,
        "target_Ec_GHz": EC_TARGET_GHZ,
        "target_EJ_GHz": EJ_TARGET_GHZ,
        "target_EJ_EC_ratio": EJ_EC_TARGET_RATIO,
        "target_C_sigma_fF": C_SIGMA_TARGET_FF,
        "target_fge_GHz": F_GE_TARGET_GHZ,
        "target_fef_GHz": F_EF_TARGET_GHZ,
        "target_fgf_over_2_GHz": F_GF_OVER_2_TARGET_GHZ,
        "target_anharmonicity_GHz": ANHARMONICITY_TARGET_GHZ,
        "target_Ic_nA": IC_TARGET_NA,
        "target_room_temperature_resistance_ohm": ROOM_TEMPERATURE_RESISTANCE_TARGET_OHM,
        "junction_inductance_nH": JUNCTION_INDUCTANCE_H / 1e-9,
        "junction_capacitance_fF": junction_capacitance_ff,
        "sim_junction_type": SQNL_DIRECT_LEAD_SIM,
        "direct_lead_attach_span_um": DIRECT_LEAD_ATTACH_SPAN_UM,
        "junction_terminal_model": JUNCTION_TERMINAL_MODEL,
        "surrogate_pads_enabled": SURROGATE_PADS_ENABLED,
        "surrogate_pad_width_um": 0.0,
        "surrogate_pad_length_um": 0.0,
    }


def selected_modes(args):
    return MODES if args.mode == "both" else (args.mode,)


def mode_settings(args, mode, defaults):
    settings = dict(defaults[mode])
    for key in SETTING_OVERRIDES:
        value = getattr(args, key)
        if value is not None:
            settings[key] = value
    return settings


def prepare_export_path(args, mode, script_path):
    if args.export_dir:
        path = args.export_dir / mode if args.mode == "both" else args.export_dir
        path.mkdir(parents=True, exist_ok=True)
        return path

    return create_or_empty_project_tmp_directory(f"{Path(script_path).stem}_{mode}_eigenmode")


def find_junction_refpoints(refpoints):
    for signal_key, ground_key in JUNCTION_REFPOINT_CANDIDATES:
        if signal_key in refpoints and ground_key in refpoints:
            return signal_key, ground_key
    available = ", ".join(sorted(key for key in refpoints if "squid" in key or "junction" in key))
    raise KeyError("Could not find SQNL junction refpoints. " f"Available junction-like refpoints: {available}")


def add_junction_internal_port(simulation, refpoints, args):
    signal_key, ground_key = find_junction_refpoints(refpoints)
    signal, ground = simulation.etched_line(refpoints[signal_key], refpoints[ground_key])
    simulation.ports.append(
        InternalPort(
            1,
            signal,
            ground,
            inductance=JUNCTION_INDUCTANCE_H,
            capacitance=args.junction_capacitance_ff * 1e-15,
            junction=True,
            floating=True,
        )
    )
    for key in (signal_key, ground_key):
        simulation.refpoints[key] = refpoints[key]
    simulation.extra_json_data["junction_refpoints"] = [signal_key, ground_key]


def export_mode(args, mode, settings, export_path, make_simulation, run_smoke_check):
    layout = pya.Layout()
    simulation = make_simulation(layout, args, mode)
    export_simulation_oas([simulation], export_path)
    export_ansys(
        [simulation],
        ansys_tool="eigenmode",
        path=export_path,
        exit_after_run=False,
        min_frequency=settings["min_frequency"],
        max_delta_f=settings["max_delta_f"],
        n_modes=settings["n_modes"],
        mesh_size={"1t1_gap": settings["mesh_gap"]},
        maximum_passes=settings["maximum_passes"],
        minimum_passes=settings["minimum_passes"],
        minimum_converged_passes=settings["minimum_converged_passes"],
        simulation_flags=settings["simulation_flags"],
        post_process=pyepr_post_process() if mode == "pyepr" else None,
    )
    make_simulation_bat_location_independent(export_path)

    if args.smoke_check:
        run_smoke_check(simulation, export_path, mode, settings, args)
