# This code is part of KQCircuits
# Copyright (C) 2021 IQM Finland Oy
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
# License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
# version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied
# warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along with this program. If not, see
# https://www.gnu.org/licenses/gpl-3.0.html.
#
# The software distribution should follow IQM trademark policy for open-source software
# (meetiqm.com/iqm-open-source-trademark-policy). IQM welcomes contributions to the code.
# Please see our contribution agreements for individuals (meetiqm.com/iqm-individual-contributor-license-agreement)
# and organizations (meetiqm.com/iqm-organization-contributor-license-agreement).


"""Shared SQNL chip construction; this support module is not a GUI PCell."""

from math import pi

from kqcircuits.chips.chip import Chip
from kqcircuits.elements.waveguide_coplanar import WaveguideCoplanar
from kqcircuits.pya_resolver import pya
from kqcircuits.util.parameters import Param, pdt


def _get_num_meanders(meander_length, turn_radius, meander_min_width):
    """Get the required number of meanders to create a meander element with the given parameters."""

    return int((meander_length - turn_radius * (pi - 2)) / (meander_min_width + turn_radius * (pi - 2)))


class SqnlChipBase(Chip):
    """Common parameters and assembly for the project's single-qubit chip variants."""

    readout_res_lengths = Param(pdt.TypeList, "Readout resonator lengths", [4900])

    readout_turn_radius = Param(pdt.TypeDouble, "Readout resonator turn radius", 50, unit="um")

    readout_meander_width = Param(pdt.TypeDouble, "Minimum readout resonator meander width", 350, unit="um")

    feedline_y = Param(pdt.TypeDouble, "Feedline horizontal centerline y-coordinate", 5000, unit="um")

    feedline_x_distance = Param(
        pdt.TypeDouble,
        "Horizontal launcher escape distance before routing to the feedline",
        1200,
        unit="um",
    )

    use_readout_resonators = Param(pdt.TypeBoolean, "Place readout resonators", True)

    use_qubits = Param(pdt.TypeBoolean, "Place qubits", True)

    use_feedline = Param(pdt.TypeBoolean, "Place feedline", True)

    def build(self):
        """Produces a single-qubit SQNL PCell."""
        if self.use_readout_resonators and not self.use_qubits:
            self.raise_error_on_cell(
                "use_readout_resonators=True requires use_qubits=True. "
                "Enable use_qubits or disable use_readout_resonators."
            )

        self.name_mask = "M001"
        self.name_chip = "BASIC"
        self.name_copy = "KAIST"
        self.name_brand = "SQNL"

        self.launchers = self._produce_launchers()
        self.qubits_refpoints = ()

        if self.use_qubits:
            self.qubits_refpoints = self._produce_qubits()

        if self.use_readout_resonators:
            self._produce_readout_resonators()

        if self.use_feedline:
            feedline_x_distance = float(self.feedline_x_distance)
            self._produce_feedline(feedline_x_distance)

    def _produce_launchers(self):
        return self.produce_n_launchers(
            n=(0, 1, 0, 1),
            launcher_type="RF",
            launcher_width=300,
            launcher_gap=260,
            launcher_indent=800,
            launcher_frame_gap=180,
            pad_pitch=5000,
            chip_box=pya.DBox(pya.DPoint(0, 0), pya.DPoint(10000, 10000)),
            launcher_assignments={
                1: "E",
                2: "W",
            },
        )

    def _produce_waveguide(self, path, term1=0, term2=0, turn_radius=None):
        """Produces a coplanar waveguide that follows the given path.

        Args:
            path: a DPath object determining the waveguide path
            term1: term1 of the waveguide
            term2: term2 of the waveguide
            turn_radius: turn_radius of the waveguide

        Returns:
            length of the produced waveguide

        """
        if turn_radius is None:
            turn_radius = self.r
        waveguide = self.add_element(
            WaveguideCoplanar,
            path=pya.DPath(path, 1),
            r=turn_radius,
            term1=term1,
            term2=term2,
        )
        self.insert_cell(waveguide)
        return waveguide

    def _produce_qubit(self, qubit_cell, center_x, center_y, rotation, name=None):
        """Produces a qubit in a single-qubit SQNL chip.

        Args:
            qubit_cell: PCell of the qubit.
            center_x: X-coordinate of the center of the qubit.
            center_y: Y-coordinate of the center of the qubit.
            rotation: An integer which defines the rotation of the qubit in units of 90 degrees.
            name: A string containing the name of this qubit. Used to set the "id" property of the qubit instance.

        Returns:
            refpoints of the qubit.

        """
        qubit_trans = pya.DTrans(rotation, False, center_x, center_y)
        _, refpoints_abs = self.insert_cell(qubit_cell, qubit_trans, name, rec_levels=None)
        return refpoints_abs

    def _produce_readout_resonators(self):
        """Produces readout resonators for all qubits in the chip."""
        readout_res_lengths = [float(length) for length in self.readout_res_lengths]  # from strings to floats
        coupling_lengths = [float(length) for length in self.readout_coupling_lengths]
        if len(readout_res_lengths) < len(self.qubits_refpoints):
            raise ValueError("Need at least one readout length per qubit.")
        if len(coupling_lengths) < len(self.qubits_refpoints):
            raise ValueError("Need at least one readout coupling length per qubit.")

        for index, qubit_refpoints in enumerate(self.qubits_refpoints):
            self._produce_readout_resonator(
                readout_res_lengths[index],
                coupling_lengths[index],
                qubit_refpoints["port_cplr"],
                True,
                index,
            )

    def _produce_feedline(self, x_distance):
        """Produces a feedline for a single-qubit SQNL chip.

        The feedline is a straight waveguide connecting launcher "W" to launcher "E".

        Args:
            x_distance: Kept for compatibility with the previous launcher dogleg feedline.

        """
        self._produce_waveguide(
            [
                self.launchers["W"][0],
                self.launchers["E"][0],
            ]
        )
