# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tests import TransactionCase, tagged

from odoo.addons.maintenance_calibration.models.calibration_engine import (
    dial_aggregates,
    find_limit,
    line_outcome,
    parse_reading,
    suggested_result,
)

CALIPER_RULES = [
    {'kind': 'error', 'section': 'internal', 'basis': 'nominal', 'value_to': 150, 'resolution_to': 0.02, 'fixed_um': 30},
    {'kind': 'error', 'basis': 'nominal', 'value_to': 150, 'resolution_to': 0.02, 'fixed_um': 20},
    {'kind': 'error', 'basis': 'nominal', 'value_from': 150, 'value_to': 300, 'resolution_to': 0.02, 'fixed_um': 30},
    {'kind': 'error', 'basis': 'nominal', 'value_to': 150, 'resolution_from': 0.03, 'resolution_to': 0.05, 'fixed_um': 50},
]
MICROMETER_RULES = [
    {'kind': 'error', 'basis': 'range_max', 'value_to': 50, 'fixed_um': 4},
    {'kind': 'error', 'basis': 'range_max', 'value_from': 50, 'value_to': 100, 'fixed_um': 5},
    {'kind': 'error', 'basis': 'range_max', 'value_from': 100, 'value_to': 150, 'fixed_um': 6},
]
HEIGHT_GAUGE_RULES = [{'kind': 'error', 'basis': 'nominal', 'fixed_um': 2, 'per_mm_um': 0.0025}]
GAUGE_BLOCK_RULES = [
    {'kind': 'error', 'basis': 'nominal', 'value_from': 0.5, 'value_to': 10, 'class_code': '1', 'fixed_um': 0.20},
    {'kind': 'error', 'basis': 'nominal', 'value_from': 10, 'value_to': 25, 'class_code': '1', 'fixed_um': 0.30},
    {'kind': 'error', 'basis': 'nominal', 'value_from': 25, 'value_to': 50, 'class_code': '1', 'fixed_um': 0.40},
    {'kind': 'error', 'basis': 'nominal', 'value_from': 25, 'value_to': 50, 'class_code': '2', 'fixed_um': 0.80},
]


@tagged('post_install', '-at_install', 'maintenance_calibration')
class TestCalibrationEngine(TransactionCase):

    # ------------------------------------------------------------
    # Readings
    # ------------------------------------------------------------

    def test_parse_reading(self):
        self.assertEqual(parse_reading('10,02'), 10.02)
        self.assertEqual(parse_reading(' -0.003 '), -0.003)
        self.assertEqual(parse_reading('0'), 0.0)
        self.assertIsNone(parse_reading(''))
        self.assertIsNone(parse_reading(False))
        for garbage in ('1,2,3', 'abc', 'nan', 'inf'):
            with self.assertRaises(ValueError, msg=garbage):
                parse_reading(garbage)

    # ------------------------------------------------------------
    # Line outcome
    # ------------------------------------------------------------

    def test_deviation_mean_error_and_limit(self):
        outcome = line_outcome('measure', 'deviation', [20.01, 20.02, 20.0], reference=20.0, limit_um=20)
        self.assertAlmostEqual(outcome['mean'], 20.01)
        self.assertAlmostEqual(outcome['error_um'], 10.0)
        self.assertEqual(outcome['result'], 'pass')
        self.assertEqual(line_outcome('measure', 'deviation', [20.03], reference=20.0, limit_um=20)['result'], 'fail')

    def test_error_equal_to_limit_passes(self):
        self.assertEqual(line_outcome('measure', 'deviation', [10.02], reference=10.0, limit_um=20)['result'], 'pass')

    def test_decision_rule_adds_uncertainty(self):
        outcome = line_outcome('measure', 'deviation', [100.002], reference=100.0, limit_um=2.25, uncertainty_um=0.5)
        self.assertEqual(outcome['result'], 'fail')
        outcome = line_outcome('measure', 'deviation', [100.0015], reference=100.0, limit_um=2.25, uncertainty_um=0.5)
        self.assertEqual(outcome['result'], 'pass')

    def test_zero_reading_counts_and_missing_reading_is_incomplete(self):
        self.assertEqual(line_outcome('measure', 'comparison', [0.0], unit='um', limit_um=0.2)['result'], 'pass')
        self.assertEqual(line_outcome('measure', 'deviation', [10.0, None], reference=10.0, limit_um=4)['result'], 'incomplete')
        self.assertEqual(line_outcome('measure', 'deviation', [], reference=10.0, limit_um=4)['result'], 'incomplete')

    def test_missing_limit_is_incomplete(self):
        outcome = line_outcome('measure', 'deviation', [10.001], reference=10.0, limit_um=0)
        self.assertAlmostEqual(outcome['error_um'], 1.0)
        self.assertEqual(outcome['result'], 'incomplete')

    def test_comparison_in_micrometres_and_millimetres(self):
        self.assertAlmostEqual(line_outcome('measure', 'comparison', [0.15], unit='um', limit_um=0.2)['error_um'], 0.15)
        outcome = line_outcome('measure', 'comparison', [0.012], unit='mm', limit_um=15)
        self.assertAlmostEqual(outcome['error_um'], 12.0)
        self.assertEqual(outcome['result'], 'pass')

    def test_dial_ascending_error_and_hysteresis(self):
        outcome = line_outcome('measure', 'dial', [1.004, 1.006], reference=1.0, limit_um=15)
        self.assertAlmostEqual(outcome['error_um'], 4.0)
        self.assertAlmostEqual(outcome['hysteresis_um'], 2.0)
        self.assertEqual(outcome['result'], 'pass')

    def test_limits_scheme_checks_every_reading(self):
        go_side = dict(reference=20.0, low=19.9985, high=20.0045)
        self.assertEqual(line_outcome('measure', 'limits', [20.002, 20.001, 20.0, 19.999], **go_side)['result'], 'pass')
        self.assertEqual(line_outcome('measure', 'limits', [20.002, 19.998, 20.0, 20.0], **go_side)['result'], 'fail')
        self.assertEqual(line_outcome('measure', 'limits', [20.0], reference=20.0)['result'], 'incomplete')

    def test_repeatability_is_the_range(self):
        outcome = line_outcome('repeatability', 'deviation', [100.0001, 100.0004, 100.0002], reference=100.0, limit_um=1)
        self.assertAlmostEqual(outcome['error_um'], 0.3)
        self.assertEqual(outcome['result'], 'pass')
        self.assertEqual(
            line_outcome('repeatability', 'deviation', [5.0, 5.004], reference=5.0, limit_um=3)['result'], 'fail')

    def test_manual_value_is_in_micrometres(self):
        self.assertEqual(line_outcome('manual', 'deviation', [7.5], limit_um=8)['result'], 'pass')
        self.assertEqual(line_outcome('manual', 'deviation', [-9], limit_um=8)['result'], 'fail')

    def test_visual(self):
        self.assertEqual(line_outcome('visual', 'deviation', [], visual_ok='ok')['result'], 'pass')
        self.assertEqual(line_outcome('visual', 'deviation', [], visual_ok='nok')['result'], 'fail')
        self.assertEqual(line_outcome('visual', 'deviation', [], visual_ok='na')['result'], 'na')
        self.assertEqual(line_outcome('visual', 'deviation', [], visual_ok=False)['result'], 'incomplete')

    # ------------------------------------------------------------
    # Dial indicator aggregates
    # ------------------------------------------------------------

    def test_dial_aggregates_include_zero_setting(self):
        # (nominal mm, ascending error um, hysteresis um)
        points = [(0.1, 3.0, 1.0), (0.5, 4.0, 2.0), (1.0, -2.0, 1.0), (3.0, 6.0, 0.0)]
        aggregates = dial_aggregates(points)
        self.assertAlmostEqual(aggregates['span_um'], 8.0)   # 6 - (-2)
        self.assertAlmostEqual(aggregates['hysteresis_um'], 2.0)
        self.assertAlmostEqual(aggregates['local_um'], 3.0)  # zero setting -> 0.1 mm
        self.assertIsNone(dial_aggregates([]))

    # ------------------------------------------------------------
    # Limits
    # ------------------------------------------------------------

    def test_caliper_limits(self):
        self.assertEqual(find_limit(CALIPER_RULES, 'error', 'external', nominal=150, resolution=0.01), 20)
        self.assertEqual(find_limit(CALIPER_RULES, 'error', 'external', nominal=200, resolution=0.01), 30)
        self.assertEqual(find_limit(CALIPER_RULES, 'error', 'internal', nominal=20, resolution=0.01), 30)
        self.assertEqual(find_limit(CALIPER_RULES, 'error', 'external', nominal=100, resolution=0.05), 50)
        self.assertIsNone(find_limit(CALIPER_RULES, 'error', 'external', nominal=100, resolution=0.1))
        self.assertIsNone(find_limit(CALIPER_RULES, 'repeatability', 'general', nominal=100, resolution=0.01))

    def test_micrometer_limits_follow_instrument_range(self):
        self.assertEqual(find_limit(MICROMETER_RULES, 'error', nominal=27.5, range_max=50), 4)
        self.assertEqual(find_limit(MICROMETER_RULES, 'error', nominal=77.5, range_max=100), 5)

    def test_height_gauge_formula(self):
        self.assertAlmostEqual(find_limit(HEIGHT_GAUGE_RULES, 'error', nominal=350), 2.875)
        self.assertAlmostEqual(find_limit(HEIGHT_GAUGE_RULES, 'error', nominal=700), 3.75)

    def test_gauge_block_limits_by_class(self):
        self.assertAlmostEqual(find_limit(GAUGE_BLOCK_RULES, 'error', nominal=30, class_code='1'), 0.40)
        self.assertAlmostEqual(find_limit(GAUGE_BLOCK_RULES, 'error', nominal=30, class_code=' 2 '), 0.80)
        self.assertIsNone(find_limit(GAUGE_BLOCK_RULES, 'error', nominal=30, class_code='0'))

    # ------------------------------------------------------------
    # Verdict
    # ------------------------------------------------------------

    def test_suggested_result(self):
        self.assertEqual(suggested_result(['pass', 'na', 'pass']), 'fit')
        self.assertEqual(suggested_result(['pass', 'fail']), 'unfit')
        self.assertEqual(suggested_result(['fail', 'incomplete']), 'incomplete')
        self.assertEqual(suggested_result([]), 'incomplete')
