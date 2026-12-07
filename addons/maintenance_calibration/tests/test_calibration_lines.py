# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import CalibrationCase


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestCalibrationLines(CalibrationCase):

    def _instrument(self, category_xmlid, **values):
        category = self.env.ref('maintenance_calibration.' + category_xmlid)
        equipment = self.env['maintenance.equipment'].create(dict({'name': category.name, 'category_id': category.id}, **values))
        return self._register(equipment)

    def _protocol(self, equipment, **values):
        return self.env['maintenance.calibration'].create(dict({'equipment_id': equipment.id}, **values))

    @staticmethod
    def _measure(protocol, section='external'):
        return protocol.line_ids.filtered(lambda line: line.line_type == 'measure' and line.section == section)

    def test_new_protocol_takes_points_from_instruction_within_range(self):
        caliper = self._instrument('equipment_category_calipers', range_min=0, range_max=150, resolution=0.01,
                                   employee_id=self.holder.id)
        protocol = self._protocol(caliper, date=date(2026, 12, 4))
        self.assertEqual(protocol.calibration_type, 'internal')
        self.assertEqual(protocol.instruction_id.code, 'IS-MW-01')
        self.assertEqual(protocol.state, 'draft')
        self.assertEqual(protocol.next_date, date(2027, 12, 4))
        self.assertEqual(protocol.holder_snapshot, 'Michał Holder')
        self.assertEqual(protocol.place, 'Izba Pomiarowa')
        external = self._measure(protocol)
        self.assertEqual(external.mapped('nominal'), [0, 10, 30, 70, 100, 150])  # 200 mm is out of range
        self.assertEqual(external.mapped('limit_um'), [20] * 6)
        self.assertEqual(self._measure(protocol, 'internal').limit_um, 30)
        self.assertEqual(len(protocol.line_ids.filtered(lambda line: line.line_type == 'visual')), 2)
        self.assertEqual(protocol.max_readings, 1)

    def test_readings_give_errors_and_suggested_verdict(self):
        caliper = self._instrument('equipment_category_calipers', range_min=0, range_max=150, resolution=0.01)
        protocol = self._protocol(caliper)
        self.assertEqual(protocol.suggested_result, 'incomplete')
        protocol.line_ids.filtered(lambda line: line.line_type == 'visual').visual_ok = 'ok'
        for line in protocol.line_ids.filtered(lambda line: line.line_type == 'measure'):
            line.r1 = ('%.2f' % (line.reference_value + 0.01)).replace('.', ',')
        self.assertEqual(set(protocol.line_ids.filtered(lambda line: line.line_type == 'measure').mapped('result')), {'pass'})
        self.assertAlmostEqual(self._measure(protocol)[-1].error_um, 10.0)
        optional = protocol.line_ids.filtered(lambda line: line.line_type == 'manual')
        self.assertEqual(optional.result, 'na', "the optional parallelism check may stay empty")
        self.assertEqual(protocol.suggested_result, 'fit')
        self._measure(protocol)[2].r1 = '30,03'
        self.assertEqual(self._measure(protocol)[2].result, 'fail')
        self.assertEqual(protocol.suggested_result, 'unfit')

    def test_invalid_reading_is_refused(self):
        caliper = self._instrument('equipment_category_calipers', range_min=0, range_max=150, resolution=0.01)
        protocol = self._protocol(caliper)
        with self.assertRaises(ValidationError):
            self._measure(protocol)[0].r1 = '10,0,1'

    def test_points_relative_to_range_start(self):
        micrometer = self._instrument('equipment_category_micrometers_external', range_min=25, range_max=50, resolution=0.01)
        protocol = self._protocol(micrometer)
        self.assertEqual(self._measure(protocol).mapped('nominal'), [25, 27.5, 30.1, 35.3, 42.6, 50])
        self.assertEqual(set(self._measure(protocol).mapped('limit_um')), {4})

    def test_points_as_fraction_of_range(self):
        bore_gauge = self._instrument('equipment_category_bore_gauges_3p', range_min=20, range_max=25, resolution=0.001)
        protocol = self._protocol(bore_gauge)
        self.assertEqual(self._measure(protocol, 'internal').mapped('nominal'), [20, 22.5, 25])
        self.assertEqual(protocol.max_readings, 3)

    def test_ring_standard_is_matched_by_nominal_size(self):
        ring = self._instrument('equipment_category_master_rings', nominal_size=20, certified_value=19.993)
        instruction = self.env.ref('maintenance_calibration.instruction_is_mw_03')
        instruction.standard_ids = ring
        micrometer = self._instrument('equipment_category_micrometers_internal', range_min=5, range_max=30, resolution=0.01)
        protocol = self._protocol(micrometer)
        lines = self._measure(protocol, 'internal')
        self.assertEqual(lines.mapped('nominal'), [10, 20])
        ring_line = lines.filtered(lambda line: line.nominal == 20)
        self.assertEqual(ring_line.standard_id, ring)
        self.assertAlmostEqual(ring_line.reference_value, 19.993)
        self.assertEqual(protocol.standard_ids, ring)
        ring_line.write({'r1': '19,995', 'r2': '19,994', 'r3': '19,996'})
        self.assertAlmostEqual(ring_line.error_um, 2.0)

    def test_previous_protocol_lines_are_reused(self):
        caliper = self._instrument('equipment_category_calipers', range_min=0, range_max=150, resolution=0.01)
        first = self._protocol(caliper, date=date(2025, 12, 4))
        self._measure(first)[:2].unlink()
        first.state = 'approved'
        second = self._protocol(caliper)
        self.assertEqual(self._measure(second).mapped('nominal'), [30, 70, 100, 150])
        self.assertFalse(any(second.line_ids.mapped('r1')), "readings are not copied")

    def test_dial_indicator_aggregates(self):
        indicator = self._instrument('equipment_category_dial_indicators', range_min=0, range_max=10, resolution=0.01)
        protocol = self._protocol(indicator)
        self.assertEqual(protocol.max_readings, 5)
        readings = {0.1: ('0,103', '0,104'), 0.5: ('0,504', '0,506'), 1.0: ('0,998', '0,999'),
                    3.0: ('3,006', '3,006'), 6.0: ('6,002', '6,004'), 10.0: ('10,001', '10,003')}
        for line in self._measure(protocol):
            line.r1, line.r2 = readings[line.nominal]
        self.assertAlmostEqual(protocol.span_um, 8.0)        # +6 at 3 mm, -2 at 1 mm
        self.assertAlmostEqual(protocol.hysteresis_um, 2.0)
        self.assertAlmostEqual(protocol.local_um, 3.0)       # zero setting -> 0.1 mm
        self.assertEqual(protocol.span_result, 'pass')
        repeatability = protocol.line_ids.filtered(lambda line: line.line_type == 'repeatability')
        repeatability.write({'r1': '5,000', 'r2': '5,001', 'r3': '5,002', 'r4': '5,001', 'r5': '5,000'})
        self.assertEqual(repeatability.result, 'pass')
        protocol.line_ids.filtered(lambda line: line.line_type == 'visual').visual_ok = 'ok'
        self.assertEqual(protocol.suggested_result, 'fit')
        self._measure(protocol).filtered(lambda line: abs(line.nominal - 6.0) < 1e-6).r2 = '6,006'  # hysteresis 4 um
        self.assertEqual(protocol.hysteresis_result, 'fail')
        self.assertEqual(protocol.suggested_result, 'unfit')

    def test_indicator_tool_gets_a_periodic_check(self):
        tape = self._instrument('equipment_category_workshop')
        protocol = self._protocol(tape)
        self.assertEqual(protocol.calibration_type, 'check')
        self.assertEqual(protocol.instruction_id.code, 'IS-WS-01')
        self.assertEqual(protocol.line_ids.mapped('line_type'), ['visual'] * 3)

    def test_external_protocol_has_no_lines(self):
        ring = self._instrument('equipment_category_master_rings', nominal_size=20)
        protocol = self._protocol(ring)
        self.assertEqual(protocol.calibration_type, 'external')
        self.assertFalse(protocol.line_ids)
