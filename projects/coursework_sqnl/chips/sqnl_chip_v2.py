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

"""SQNL single-qubit chip v2 with readout coupling before the meander."""

from kqcircuits.elements.meander import Meander
from kqcircuits.junctions.junction import Junction
from kqcircuits.pya_resolver import pya
from kqcircuits.util.parameters import Param, pdt, add_parameters_from

from projects.coursework_sqnl.junctions import SQNL_MANHATTAN_SINGLE_JUNCTION
from projects.coursework_sqnl.qubits.double_pads_sqnl import DoublePadsSQNL

from projects.coursework_sqnl.util.chip_base import SqnlChipBase, _get_num_meanders

V1_QUBIT_SPACING_Y = 2600
V2_QUBIT_SPACING_Y = 3200


@add_parameters_from(Junction, junction_type=SQNL_MANHATTAN_SINGLE_JUNCTION)
class SqnlSingleV2(SqnlChipBase):
    """The PCell declaration for a single-qubit SQNL chip v2.

    The SQNL single chip v2 has one qubit coupled by one readout resonator to a
    horizontal feedline. Compared with v1, the readout resonator starts at the
    qubit-side coupler, routes toward the feedline, follows the feedline for the
    coupling section, then meanders to a galvanically shorted endpoint.

    Attributes:
        launchers: A dictionary where the keys are names of the launchers and values are tuples whose first elements
            are positions of the launchers.

        qubits_refpoints: A tuple containing the refpoints for the single qubit.

    """

    readout_coupling_lengths = Param(pdt.TypeList, "Readout resonator feedline coupling lengths", [500])  # was 400
    readout_feedline_gap = Param(
        pdt.TypeDouble,
        "Centerline distance between feedline and readout resonator coupling section",
        25,
        unit="um",
    )

    def _produce_qubits(self):
        """Produces one lifted DoublePadsSQNL qubit in a predefined position.

        Returns:
            A tuple containing the refpoints of the single qubit.

        """
        qubit = self.add_element(
            DoublePadsSQNL,
            junction_type=self.junction_type,
            drive_position=[-450, 0],
        )
        qubits_center_x = 5e3 + 400  # the x-coordinate around which qubits are centered
        y_a = float(self.feedline_y) + V2_QUBIT_SPACING_Y / 2
        qb0_refpoints = self._produce_qubit(qubit, qubits_center_x, y_a, 2, "qb_0")
        return (qb0_refpoints,)

    def _produce_readout_resonator(self, total_length, coupling_length, pos_cplr, above_feedline, resonator_index=None):
        """Produces a readout resonator coupled to a qubit and feedline.

        The v2 resonator starts at the qubit-side coupler, routes toward the
        feedline, follows the feedline for the coupling section, and then
        meanders to the galvanically shorted endpoint.

        Args:
            total_length: A float defining the total length of the resonator waveguide.
            coupling_length: A float defining the length of the part of the resonator coupled to the feedline.
            pos_cplr: A DPoint defining the qubit coupler port, which is the open end of the resonator.
            above_feedline: A boolean value telling if the qubit is above the feedline or not.

        """
        if above_feedline:
            factor = 1
        else:
            factor = -1
        turn_radius = float(self.readout_turn_radius)
        distance_to_feedline = float(self.readout_feedline_gap)
        feedline_y = float(self.feedline_y)
        feedline_coupling_y = feedline_y + factor * distance_to_feedline

        coupling_end_x = pos_cplr.x - (coupling_length + 2 * turn_radius)
        meander_start = pya.DPoint(
            coupling_end_x,
            feedline_y + factor * distance_to_feedline + factor * 2 * turn_radius,
        )

        # non-meandering part of the resonator
        coupler_waveguide = self._produce_waveguide(
            [
                pos_cplr,
                pya.DPoint(pos_cplr.x, feedline_coupling_y),
                pya.DPoint(coupling_end_x, feedline_coupling_y),
                meander_start,
            ],
            turn_radius=turn_radius,
        )
        len_coupler = coupler_waveguide.length()
        meander_length = total_length - len_coupler
        if meander_length <= 2 * turn_radius:
            raise ValueError(
                "Readout resonator length is too short for the v2 feedline coupling section. "
                f"total_length={total_length}, non_meander_length={len_coupler}."
            )

        qubit_lift = (V2_QUBIT_SPACING_Y - V1_QUBIT_SPACING_Y) / 2
        short_end = pya.DPoint(coupling_end_x, pos_cplr.y - factor * qubit_lift)
        direct_meander_length = meander_start.distance(short_end)
        if meander_length <= direct_meander_length:
            raise ValueError(
                "Readout resonator remaining length must exceed the direct meander endpoint distance. "
                f"remaining_length={meander_length}, direct_distance={direct_meander_length}."
            )

        # meandering part of the resonator
        w = float(self.readout_meander_width)
        num_meanders = _get_num_meanders(meander_length, turn_radius, w)
        max_meanders = max(1, int(direct_meander_length / (2 * turn_radius) - 1))
        num_meanders = min(num_meanders, max_meanders)
        if num_meanders < 1:
            raise ValueError("Readout resonator v2 meander requires at least one meander.")

        self.insert_cell(
            Meander,
            start_point=meander_start,
            end_point=short_end,
            length=meander_length,
            meanders=num_meanders,
            r=turn_radius,
        )
        if resonator_index is not None:
            self.refpoints[f"readout_{resonator_index}_short"] = short_end
