# Part of Odoo. See LICENSE file for full copyright and licensing details.
"""Calibration arithmetic, free of ORM code so that it can be tested on its own.

Lengths are in millimetres and errors and limits in micrometres, as in the work
instructions. A reading is ``None`` until it has been entered: a 0.000 reading is
a real (perfect) value for comparators and dial gauges and must not be mistaken
for a missing one.

Line types:

* ``measure``: a measuring point, evaluated according to the instruction scheme:

  - ``deviation``: readings are lengths; error = mean - reference value;
  - ``comparison``: readings are the differences shown by the comparator or the
    dial (in ``unit``); error = mean;
  - ``dial``: reading 1 is taken with the spindle moving in, reading 2 moving
    out; error = reading 1 - reference value, hysteresis = |reading 1 - reading 2|;
  - ``limits``: every reading must lie within [low, high] (plug gauges);

* ``repeatability``: the range (max - min) of a series of readings;
* ``manual``: one value in micrometres compared with the limit (parallelism...);
* ``visual``: a check marked ok / not ok / not applicable.
"""
import math
from itertools import pairwise

UM_PER_MM = 1000.0
EPSILON = 1e-6


def parse_reading(text):
    """ Turn a reading typed by the user ("10,02", " -0.003 ") into a float.
    Blank values give ``None``; anything that is not a number raises ValueError. """
    if text is None or text is False:
        return None
    cleaned = str(text).strip().replace(' ', '').replace(',', '.')
    if not cleaned:
        return None
    value = float(cleaned)
    if not math.isfinite(value):
        raise ValueError(text)
    return value


def _judge(outcome, magnitude, limit_um):
    if not limit_um or limit_um <= 0:
        outcome['result'] = 'incomplete'
    else:
        outcome['result'] = 'pass' if magnitude <= limit_um + EPSILON else 'fail'
    return outcome


def line_outcome(line_type, scheme, readings, reference=0.0, unit='mm', limit_um=0.0,
                 low=None, high=None, uncertainty_um=0.0, visual_ok=False):
    """ Evaluate one protocol line.

    :param readings: parsed readings (``None`` when not entered yet)
    :param reference: reference value in mm (nominal or certified value)
    :param unit: unit of the readings of the ``comparison`` scheme
    :param limit_um: maximum permissible error / range / value in um
    :param low, high: acceptance bounds in mm of the ``limits`` scheme
    :param uncertainty_um: expanded uncertainty added to the error (|E| + U <= MPE)
    :return: dict with ``mean``, ``error_um``, ``hysteresis_um`` and ``result``
        (pass, fail, incomplete or na)
    """
    outcome = {'mean': None, 'error_um': None, 'hysteresis_um': None, 'result': 'incomplete'}
    if line_type == 'visual':
        outcome['result'] = {'ok': 'pass', 'nok': 'fail', 'na': 'na'}.get(visual_ok or '', 'incomplete')
        return outcome
    if not readings or any(value is None for value in readings):
        return outcome
    reference = reference or 0.0
    factor = UM_PER_MM if (unit or 'mm') == 'mm' else 1.0
    mean = sum(readings) / len(readings)
    outcome['mean'] = mean

    if line_type == 'manual':
        outcome['error_um'] = readings[0]
        return _judge(outcome, abs(readings[0]), limit_um)
    if line_type == 'repeatability':
        spread = (max(readings) - min(readings)) * (factor if scheme == 'comparison' else UM_PER_MM)
        outcome['error_um'] = spread
        return _judge(outcome, spread, limit_um)

    if scheme == 'limits':
        outcome['error_um'] = (mean - reference) * UM_PER_MM
        if low is None and high is None:
            return outcome
        inside = all(
            (low is None or value >= low - EPSILON) and (high is None or value <= high + EPSILON)
            for value in readings
        )
        outcome['result'] = 'pass' if inside else 'fail'
        return outcome
    if scheme == 'comparison':
        error = mean * factor
    elif scheme == 'dial':
        error = (readings[0] - reference) * UM_PER_MM
        if len(readings) > 1:
            outcome['hysteresis_um'] = abs(readings[0] - readings[1]) * UM_PER_MM
    else:
        error = (mean - reference) * UM_PER_MM
    outcome['error_um'] = error
    return _judge(outcome, abs(error) + (uncertainty_um or 0.0), limit_um)


def dial_aggregates(points):
    """ Span, hysteresis and local error (um) of a dial indicator.

    :param points: ``(nominal mm, ascending error um, hysteresis um)`` per point
    :return: dict with ``span_um``, ``hysteresis_um`` and ``local_um`` (``None``
        when no two points are 0.1 mm or less apart), or ``None`` without points

    The zero setting counts as a point without error unless 0 mm was measured.
    """
    if not points:
        return None
    ascending = sorted((nominal, error) for nominal, error, _hysteresis in points)
    if not any(abs(nominal) < EPSILON for nominal, _error in ascending):
        ascending.insert(0, (0.0, 0.0))
    errors = [error for _nominal, error in ascending]
    local = max(
        (abs(error_b - error_a) for (nominal_a, error_a), (nominal_b, error_b) in pairwise(ascending)
         if nominal_b - nominal_a <= 0.1 + EPSILON),
        default=None,
    )
    return {
        'span_um': max(errors) - min(errors),
        'hysteresis_um': max((hysteresis for *_point, hysteresis in points if hysteresis is not None), default=0.0),
        'local_um': local,
    }


def find_limit(rules, kind, section=None, nominal=0.0, range_max=0.0, resolution=0.0, class_code=None):
    """ Return the limit in um given by the first matching rule, or ``None``.

    Each rule is a mapping with ``kind`` and optionally ``section``, ``class_code``,
    ``resolution_from``/``resolution_to`` (mm), ``basis`` ('nominal' or 'range_max')
    with ``value_from``/``value_to`` (mm), and the limit ``fixed_um`` +
    ``per_mm_um`` x nominal. Empty conditions match everything; bounds are inclusive.
    """
    wanted_class = (class_code or '').strip().upper()
    for rule in rules:
        if rule['kind'] != kind:
            continue
        if rule.get('section') and rule['section'] != section:
            continue
        if rule.get('class_code') and rule['class_code'].strip().upper() != wanted_class:
            continue
        if rule.get('resolution_from') and not (resolution and resolution >= rule['resolution_from'] - EPSILON):
            continue
        if rule.get('resolution_to') and not (resolution and resolution <= rule['resolution_to'] + EPSILON):
            continue
        basis = range_max if rule.get('basis') == 'range_max' else nominal
        basis = basis or 0.0
        if rule.get('value_from') and basis < rule['value_from'] - EPSILON:
            continue
        if rule.get('value_to') and basis > rule['value_to'] + EPSILON:
            continue
        return (rule.get('fixed_um') or 0.0) + (rule.get('per_mm_um') or 0.0) * abs(nominal or 0.0)
    return None


def suggested_result(results):
    """ Verdict suggested by the line results: 'incomplete' while something is
    missing, 'unfit' if any line failed, otherwise 'fit'. """
    results = list(results)
    if not results or 'incomplete' in results:
        return 'incomplete'
    if 'fail' in results:
        return 'unfit'
    return 'fit'
