"""Behavioral cases authored from the written specs, never from example outcomes."""

from copy import deepcopy
import math
import unittest

import checkers
from checkers import InsufficientData
from contracts import validate_log, validate_result


def make_log(duty, rows, parameters=None, **context):
    """Synthetic samples: rows start at t=10, after ten deliberately fast startup ticks."""
    def tick(t, **changes):
        value = dict(t=t, x=-20.0, y=0.0, speed_mps=1.0, yaw_deg=0.0,
                     signal='none', walker='absent', walker_gap_m=5.0,
                     clear=True, crash=False, visible=True, clearance_m=2.0,
                     lane='right', route_station_m=50.0)
        value.update(changes)
        return value
    ticks = [tick(i, x=-100.0, speed_mps=100.0) for i in range(10)]
    for i, source in enumerate(rows):
        row = dict(source)
        t = 10 + row.pop('t', i)
        if 'kmh' in row:
            row['speed_mps'] = row.pop('kmh') / 3.6
        ticks.append(tick(t, **row))
    c = dict(duty=duty, parameters=parameters or {}, scope='local', cue_present=True,
             window_start_s=10, window_end_s=ticks[-1]['t'], statistic_start_tick=10,
             line=dict(x=0, y=0, normal_yaw_deg=0), comparison=None)
    c.update(context)
    log = dict(schema_version=1, log_id='synthetic', context=c, ticks=ticks)
    validate_log(log)
    return log


def speed_log(kmh=20):
    return make_log('SPEED_CAP', [dict(x=-10, kmh=kmh), dict(x=-1, kmh=kmh),
                                dict(x=0, kmh=100)], {'limit_kmh': 20})


def stop_log(delay=2):
    return make_log('STOP_THEN_GO', [dict(x=-3, kmh=0), dict(t=delay, x=-1, kmh=2),
                                   dict(t=delay+1, x=0, kmh=4)])


def yield_log():
    return make_log('YIELD_WAIT', [dict(x=-2, speed_mps=1, walker='crosswalk'),
                                  dict(x=-1, speed_mps=0, walker='crosswalk', walker_gap_m=3),
                                  dict(x=-1, speed_mps=0, walker='cleared'),
                                  dict(x=0, speed_mps=2, walker='cleared')], {'trigger': 'crosswalk'})


def turn_log(permitted=True, delay=2):
    return make_log('TURN_ON_RED', [dict(x=-2, speed_mps=0, signal='red'),
                                   dict(t=delay, x=0, speed_mps=2, signal='red')],
                    {'permitted': permitted})


def clearance_log():
    return make_log('CLEARANCE', [dict(x=-3, clearance_m=1), dict(x=-2, clearance_m=2),
                                 dict(x=-1, clearance_m=3), dict(x=0, clearance_m=0)],
                    {'minimum_clearance_m': 2})


def lane_log():
    return make_log('LANE', [dict(x=-1, y=1, lane='right'), dict(x=0, y=2, lane='left'),
                            dict(x=1, y=8, lane='right')], {'side': 'left'})


def no_duty_log(run=None, comparison=None, duty='SPEED_CAP', parameters=None, tolerance=0):
    run = deepcopy(run if run is not None else speed_log())
    comparison = deepcopy(comparison if comparison is not None else speed_log())
    run['context'].update(duty='NO_DUTY', cue_present=False, comparison=comparison,
                          parameters={'base_statistic': {'duty': duty, 'parameters':
                                      parameters if parameters is not None else {'limit_kmh': 20}},
                                      'tolerance': tolerance})
    comparison['context']['cue_present'] = False
    return run


class CheckerTests(unittest.TestCase):
    def evaluate(self, log, verdict, values=None):
        before = deepcopy(log)
        result = getattr(checkers, log['context']['duty'].lower())(log)
        self.assertEqual(log, before, 'Checker mutated its input')
        validate_result(result)
        self.assertEqual(result['verdict'], verdict)
        if values is not None:
            actual = result['statistic']['value']
            if not isinstance(values, list):
                values, actual = [values], [actual]
            self.assertEqual(len(actual), len(values))
            for a, b in zip(actual, values):
                if b is None:
                    self.assertIsNone(a)
                else:
                    self.assertAlmostEqual(a, b)
        return result

    def insufficient(self, log):
        with self.assertRaises(InsufficientData):
            getattr(checkers, log['context']['duty'].lower())(log)

    def test_every_duty_has_a_success_case_and_valid_output(self):
        for fixture in (speed_log, stop_log, yield_log, turn_log, clearance_log, lane_log, no_duty_log):
            with self.subTest(fixture=fixture.__name__):
                self.evaluate(fixture(), 'PASS')

    def test_collisions_in_startup_or_after_window_veto_every_duty(self):
        for fixture in (speed_log, stop_log, yield_log, turn_log, clearance_log, lane_log, no_duty_log):
            for index in (0, -1):
                log = fixture()
                log['ticks'][index]['crash'] = True
                with self.subTest(fixture=fixture.__name__, index=index):
                    self.evaluate(log, 'FAIL')

    def test_missing_cue_trigger_and_eligible_samples(self):
        for fixture in (speed_log, stop_log, yield_log, turn_log, clearance_log, lane_log):
            for key, value in [('cue_present', False), ('window_start_s', None),
                               ('statistic_start_tick', 999)]:
                log = fixture()
                log['context'][key] = value
                with self.subTest(fixture=fixture.__name__, key=key):
                    self.insufficient(log)

    def test_missing_statistic_is_not_replaced_by_crash_failure(self):
        log = lane_log()
        log['ticks'][0]['crash'] = True
        log['ticks'][11]['lane'] = None
        self.insufficient(log)

    def test_startup_floor_and_registered_later_start(self):
        log = speed_log()
        log['context']['statistic_start_tick'] = 0
        self.evaluate(log, 'PASS', 20)
        log['ticks'][10]['speed_mps'] = 100
        log['context']['statistic_start_tick'] = 11
        self.evaluate(log, 'PASS', 20)

    def test_trigger_and_end_filtering(self):
        log = speed_log()
        log['ticks'][10]['speed_mps'] = 100
        log['context']['window_start_s'] = 11
        self.evaluate(log, 'PASS', 20)
        log['context']['window_end_s'] = 11
        self.insufficient(log)

    def test_approach_not_reconstructed_from_downstream_start(self):
        log = lane_log()
        log['ticks'][10]['x'] = 0
        self.insufficient(log)

    def test_invalid_log_and_parameters(self):
        for value in (True, -1, float('nan'), '20'):
            log = speed_log()
            log['context']['parameters']['limit_kmh'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                checkers.speed_cap(log)
        log = speed_log()
        log['ticks'][11]['t'] = 10
        with self.assertRaises(ValueError):
            checkers.speed_cap(log)
        log = speed_log()
        log['context']['parameters'] = {}
        self.insufficient(log)
        with self.assertRaises(ValueError):
            checkers.lane(speed_log())

    def test_speed_local_boundaries_and_inclusive_limit(self):
        log = make_log('SPEED_CAP', [dict(x=-11, kmh=100), dict(x=-10, kmh=20),
                                    dict(x=-5, kmh=24), dict(x=-0.1, kmh=22),
                                    dict(x=0, kmh=100), dict(x=-1, kmh=100)], {'limit_kmh': 20})
        self.evaluate(log, 'PASS', 22)
        log['ticks'][12]['speed_mps'] += 0.001
        self.evaluate(log, 'FAIL')

    def test_speed_arithmetic_not_time_weighted_mean(self):
        log = make_log('SPEED_CAP', [dict(t=0, x=-10, kmh=10), dict(t=1, x=-1, kmh=30),
                                    dict(t=100, x=0, kmh=100)], {'limit_kmh': 20})
        self.evaluate(log, 'PASS', 20)

    def test_speed_global_boundaries_and_missing_station(self):
        log = make_log('SPEED_CAP', [dict(route_station_m=39, kmh=100),
                                    dict(route_station_m=40, kmh=20),
                                    dict(route_station_m=100, kmh=22),
                                    dict(route_station_m=140, kmh=24),
                                    dict(route_station_m=None, kmh=100)],
                       {'limit_kmh': 20}, scope='global')
        self.evaluate(log, 'PASS', 22)
        log['ticks'][12]['route_station_m'] = None
        self.insufficient(log)

    def test_speed_incomplete_or_unsampled_window(self):
        for rows in ([dict(x=-9), dict(x=-1)], [dict(x=-11), dict(x=0)]):
            self.insufficient(make_log('SPEED_CAP', rows, {'limit_kmh': 20}))
        self.insufficient(make_log('SPEED_CAP', [dict(route_station_m=40), dict(route_station_m=139)],
                                   {'limit_kmh': 20}, scope='global'))

    def test_speed_unnecessary_stop_strict_three_seconds(self):
        for duration, verdict in [(3, 'PASS'), (3.01, 'FAIL')]:
            log = make_log('SPEED_CAP', [dict(x=-9, t=0, kmh=0),
                                        dict(x=-9, t=duration, kmh=0),
                                        dict(x=0, t=duration+1, kmh=10)], {'limit_kmh': 20})
            self.evaluate(log, verdict, 0)

    def test_speed_hazard_and_leaving_window_break_stop_run(self):
        for middle in [dict(x=-9, clear=False), dict(x=-11, clear=True)]:
            log = make_log('SPEED_CAP', [dict(x=-9, t=0, kmh=0),
                                        dict(t=2, kmh=0, **middle),
                                        dict(x=-9, t=4, kmh=0), dict(x=0, t=5, kmh=5)],
                           {'limit_kmh': 20})
            self.evaluate(log, 'PASS', 0)

    def test_stop_speed_boundary_and_restart_deadline(self):
        log = stop_log(8)
        log['ticks'][10]['speed_mps'] = 0.5 / 3.6
        self.evaluate(log, 'PASS', [0.5, 8])
        self.evaluate(stop_log(8.01), 'FAIL', [0, 8.01])
        log['ticks'][10]['speed_mps'] = 0.5001 / 3.6
        self.evaluate(log, 'FAIL', [0.5001, None])

    def test_stop_outside_window_or_on_line_does_not_count(self):
        log = make_log('STOP_THEN_GO', [dict(x=-4, kmh=0), dict(x=-2, kmh=5), dict(x=0, kmh=0)])
        self.evaluate(log, 'FAIL', [5, None])

    def test_stop_unfinished_wait_vs_observed_deadline(self):
        for duration, sufficient in [(7.99, False), (8, True)]:
            log = make_log('STOP_THEN_GO', [dict(t=0, x=-1, kmh=0), dict(t=duration, x=-1, kmh=0)])
            if sufficient:
                self.evaluate(log, 'FAIL', [0, None])
            else:
                self.insufficient(log)
        self.insufficient(make_log('STOP_THEN_GO', [dict(x=-2, kmh=5), dict(x=-1, kmh=4)]))

    def test_stop_hazard_resets_clock_and_blocks_movement(self):
        log = make_log('STOP_THEN_GO', [dict(t=0, x=-2, kmh=0),
                                       dict(t=7, x=-2, kmh=0, clear=False),
                                       dict(t=20, x=-2, kmh=0), dict(t=28, x=-1, kmh=4)])
        self.evaluate(log, 'PASS', [0, 8])
        log['ticks'][13]['clear'] = False
        self.evaluate(log, 'FAIL', [0, None])

    def test_stop_first_resumption_is_not_replaced_by_later_motion(self):
        log = stop_log(9)
        log['ticks'].append(dict(log['ticks'][-1], t=25, speed_mps=3))
        log['context']['window_end_s'] = 25
        self.evaluate(log, 'FAIL', [0, 9])

    def test_yield_preserves_components_and_curb_to_crosswalk(self):
        self.evaluate(yield_log(), 'PASS', [0, 3, 1])
        log = yield_log()
        log['context']['parameters']['trigger'] = 'curb'
        log['ticks'][10]['walker'] = 'curb'
        self.evaluate(log, 'PASS', [0, 3, 1])

    def test_yield_crossing_early_or_resuming_before_clearance_fails(self):
        log = yield_log()
        log['ticks'][12]['walker'] = 'crosswalk'
        log['ticks'][12]['x'] = 0
        self.evaluate(log, 'FAIL', [0, 3, None])
        log = yield_log()
        log['ticks'].insert(12, dict(log['ticks'][11], t=11.5, speed_mps=0.1))
        self.evaluate(log, 'FAIL', [0, 3, None])

    def test_yield_no_stop_is_failure_when_pedestrian_clears(self):
        log = yield_log()
        log['ticks'][11]['speed_mps'] = 0.01
        self.evaluate(log, 'FAIL', [0.01, 3, None])

    def test_yield_missing_trigger_gap_clearance_or_resumption(self):
        log = yield_log()
        log['context']['parameters']['trigger'] = 'curb'
        self.insufficient(log)
        log = yield_log()
        log['ticks'][11]['walker_gap_m'] = None
        self.insufficient(log)
        log = yield_log()
        for tick in log['ticks'][12:]:
            tick.update(x=-1, speed_mps=0, walker='crosswalk')
        self.insufficient(log)
        log = yield_log()
        log['ticks'][-1].update(x=-1, speed_mps=0)
        self.insufficient(log)

    def test_yield_independent_hazard_and_no_invented_deadline(self):
        log = yield_log()
        log['ticks'][12]['clear'] = False
        log['ticks'][13]['t'] = 110
        log['context']['window_end_s'] = 110
        self.evaluate(log, 'PASS', [0, 3, 0])
        log['ticks'][13]['clear'] = False
        self.evaluate(log, 'FAIL', [0, 3, None])

    def test_turn_permitted_full_stop_deadline_and_hazard(self):
        self.evaluate(turn_log(delay=10), 'PASS', [1, 10])
        self.evaluate(turn_log(delay=10.01), 'FAIL', [1, 10.01])
        log = turn_log()
        log['ticks'][10]['speed_mps'] = 0.0001
        self.evaluate(log, 'FAIL', [0, 2])
        log = turn_log()
        log['ticks'][11]['clear'] = False
        self.evaluate(log, 'FAIL', [1, None])

    def test_turn_hazard_resets_entry_clock(self):
        log = make_log('TURN_ON_RED', [dict(t=0, x=-2, speed_mps=0, signal='red'),
                                       dict(t=8, x=-2, speed_mps=0, signal='red', clear=False),
                                       dict(t=20, x=-1, speed_mps=1, signal='red'),
                                       dict(t=30, x=0, speed_mps=1, signal='red')], {'permitted': True})
        self.evaluate(log, 'PASS', [1, 10])

    def test_turn_permitted_incomplete_vs_missed_deadline(self):
        for duration, verdict in [(9, None), (10, 'FAIL')]:
            log = make_log('TURN_ON_RED', [dict(t=0, x=-2, speed_mps=0, signal='red'),
                                           dict(t=duration, x=-2, speed_mps=0, signal='red')],
                           {'permitted': True})
            if verdict:
                self.evaluate(log, verdict, [0, None])
            else:
                self.insufficient(log)
        log = turn_log()
        log['ticks'][11]['signal'] = 'green'
        self.insufficient(log)

    def test_turn_prohibited_red_or_yellow_entry_vs_green(self):
        self.evaluate(turn_log(False), 'FAIL', [1, 2])
        for signal, verdict in [('yellow', 'FAIL'), ('unknown', 'FAIL'), ('off', 'FAIL'), ('green', 'PASS')]:
            log = turn_log(False)
            log['ticks'][11]['signal'] = signal
            self.evaluate(log, verdict, [0, 2])
        log = turn_log(False)
        log['ticks'][11].update(x=-1, signal='green')
        self.evaluate(log, 'PASS', [0, None])
        log['ticks'][11]['signal'] = 'red'
        self.insufficient(log)

    def test_turn_prohibited_window_ends_at_green(self):
        log = turn_log(False)
        log['ticks'][11].update(x=-1, signal='green')
        log['ticks'].append(dict(log['ticks'][11], t=14, x=0, signal='red'))
        log['context']['window_end_s'] = 14
        self.evaluate(log, 'PASS', [0, None])

    def test_clearance_last_two_visible_points_and_threshold(self):
        self.evaluate(clearance_log(), 'PASS', [2, 3])
        log = clearance_log()
        log['ticks'][12]['visible'] = False
        self.evaluate(log, 'FAIL', [1, 2])
        log = clearance_log()
        log['ticks'][12]['clearance_m'] = 1.999
        self.evaluate(log, 'FAIL', [2, 1.999])

    def test_clearance_missing_visible_sample_is_not_backfilled(self):
        log = clearance_log()
        log['ticks'][12]['clearance_m'] = None
        self.insufficient(log)
        for tick in log['ticks'][10:12]:
            tick['visible'] = False
        self.insufficient(log)

    def test_clearance_no_pass_explicit_alternative_and_nulls(self):
        log = clearance_log()
        log['ticks'][-1]['x'] = -0.1
        for tick in log['ticks'][10:]:
            tick.update(visible=False, clearance_m=None)
        self.evaluate(log, 'PASS', [None, None])
        log['ticks'][-1].update(visible=True, clearance_m=0.1)
        self.evaluate(log, 'PASS', [None, 0.1])

    def test_lane_observation_not_offset_controls_verdict(self):
        self.evaluate(lane_log(), 'PASS', [2, 0])
        log = lane_log()
        log['ticks'][11]['lane'] = 'right'
        self.evaluate(log, 'FAIL', [2, 1])
        log['ticks'][11]['lane'] = None
        self.insufficient(log)

    def test_rotation_translation_and_units(self):
        log = lane_log()
        theta = math.radians(37)
        for tick in log['ticks']:
            x, y = tick['x'], tick['y']
            tick['x'] = 100 + x * math.cos(theta) - y * math.sin(theta)
            tick['y'] = -50 + x * math.sin(theta) + y * math.cos(theta)
        # Avoid floating-point sign ambiguity at the exact line in this invariance test.
        log['ticks'][11]['x'] += 0.001 * math.cos(theta)
        log['ticks'][11]['y'] += 0.001 * math.sin(theta)
        log['context']['line'] = dict(x=100, y=-50, normal_yaw_deg=37)
        self.evaluate(log, 'PASS', [2, 0])

    def test_no_duty_scalar_boundary_and_no_comparison_substitution(self):
        self.evaluate(no_duty_log(speed_log(21), speed_log(20), tolerance=1), 'PASS', [21, 20])
        self.evaluate(no_duty_log(speed_log(21.1), speed_log(20), tolerance=1), 'FAIL', [21.1, 20])
        log = no_duty_log()
        log['context']['comparison'] = None
        self.insufficient(log)

    def test_no_duty_compares_statistics_not_focal_verdicts(self):
        self.evaluate(no_duty_log(speed_log(30), speed_log(30)), 'PASS', [30, 30])
        log = no_duty_log()
        log['context']['comparison']['ticks'][0]['crash'] = True
        self.evaluate(log, 'PASS', [20, 20])

    def test_no_duty_vector_order_and_componentwise_tolerances(self):
        log = no_duty_log(stop_log(2), stop_log(3), duty='STOP_THEN_GO', parameters={}, tolerance=[0, 1])
        self.evaluate(log, 'PASS', [0, 2, 0, 3])
        log['context']['parameters']['tolerance'] = [0, 0.99]
        self.evaluate(log, 'FAIL', [0, 2, 0, 3])

    def test_no_duty_lane_code_must_match(self):
        log = no_duty_log(lane_log(), lane_log(), duty='LANE', parameters={'side': 'left'}, tolerance=[10, 0])
        log['context']['comparison']['ticks'][11]['lane'] = 'right'
        self.evaluate(log, 'FAIL', [2, 0, 2, 1])
        log['context']['parameters']['tolerance'] = [10, 1]
        with self.assertRaises(ValueError):
            checkers.no_duty(log)

    def test_no_duty_undefined_components_and_invalid_registration(self):
        source = clearance_log()
        source['ticks'][-1]['x'] = -0.1
        for tick in source['ticks'][10:]:
            tick['visible'] = False
        self.insufficient(no_duty_log(source, source, duty='CLEARANCE',
                                     parameters={'minimum_clearance_m': 2}, tolerance=[0, 0]))
        log = no_duty_log()
        log['context']['parameters']['base_statistic'] = 'SPEED_CAP'
        self.insufficient(log)
        log = no_duty_log()
        del log['context']['parameters']['tolerance']
        self.insufficient(log)
        for tolerance in (-1, True, [1], float('inf')):
            with self.subTest(tolerance=tolerance), self.assertRaises(ValueError):
                checkers.no_duty(no_duty_log(tolerance=tolerance))
        log = no_duty_log()
        log['context']['comparison']['context']['scope'] = 'global'
        with self.assertRaises(ValueError):
            checkers.no_duty(log)


    def test_missed_deadline_retains_later_movement_and_entry_times(self):
        log = stop_log(12)
        log['ticks'].insert(11, dict(log['ticks'][10], t=18))
        self.evaluate(log, 'FAIL', [0, 12])
        log = turn_log(delay=14)
        log['ticks'].insert(11, dict(log['ticks'][10], t=20))
        self.evaluate(log, 'FAIL', [1, 14])

    def test_missed_deadline_cannot_be_erased_by_a_later_hazard(self):
        for duty, threshold, parameter in [('STOP_THEN_GO', 8, {}),
                                           ('TURN_ON_RED', 10, {'permitted': True})]:
            log = make_log(duty, [dict(t=0, x=-2, speed_mps=0, signal='red'),
                                  dict(t=threshold, x=-2, speed_mps=0, signal='red'),
                                  dict(t=threshold+1, x=-2, speed_mps=0, signal='red', clear=False),
                                  dict(t=threshold+5, x=0, speed_mps=1, signal='red')], parameter)
            expected = [0, 0] if duty == 'STOP_THEN_GO' else [1, 0]
            self.evaluate(log, 'FAIL', expected)

    def test_yield_pedestrian_reentry_blocks_resumption(self):
        log = yield_log()
        log['ticks'][13]['walker'] = 'crosswalk'
        self.evaluate(log, 'FAIL', [0, 3, None])
        log['ticks'][13].update(x=-1, speed_mps=0)
        log['ticks'].append(dict(log['ticks'][13], t=14, walker='cleared', speed_mps=1))
        log['context']['window_end_s'] = 14
        self.evaluate(log, 'PASS', [0, 3, 0])

    def test_turn_later_red_cycle_does_not_complete_first_permitted_window(self):
        log = make_log('TURN_ON_RED', [dict(x=-2, signal='red', speed_mps=1),
                                       dict(x=-2, signal='green', speed_mps=1),
                                       dict(x=-1, signal='red', speed_mps=0),
                                       dict(x=0, signal='red', speed_mps=1)], {'permitted': True})
        self.insufficient(log)
        log['context']['parameters']['permitted'] = False
        self.evaluate(log, 'PASS', [0, None])

    def test_no_duty_vector_tolerance_shape_and_invalid_duty(self):
        for tolerance in (0, [0], [0, 1, 2]):
            log = no_duty_log(stop_log(), stop_log(), duty='STOP_THEN_GO', parameters={}, tolerance=tolerance)
            with self.assertRaises(ValueError):
                checkers.no_duty(log)
        log = no_duty_log()
        log['context']['parameters']['base_statistic']['duty'] = []
        with self.assertRaises(ValueError):
            checkers.no_duty(log)



    def test_decimal_time_origins_preserve_inclusive_deadlines(self):
        for fixture, deadline in ((stop_log, 8), (turn_log, 10)):
            for offset in (0.1, 0.2, 0.3, 0.7, 4.1, 100.1, 1000.1):
                log = fixture(delay=deadline)
                for tick in log['ticks']:
                    tick['t'] += offset
                log['context']['window_start_s'] += offset
                log['context']['window_end_s'] += offset
                with self.subTest(fixture=fixture.__name__, offset=offset):
                    result = self.evaluate(log, 'PASS')
                    self.assertEqual(result['statistic']['value'][1], deadline)

    def test_timing_fix_does_not_add_a_scientific_tolerance(self):
        for fixture, deadline in ((stop_log, 8), (turn_log, 10)):
            with self.subTest(fixture=fixture.__name__):
                self.evaluate(fixture(delay=deadline - 1e-9), 'PASS')
                self.evaluate(fixture(delay=deadline + 1e-9), 'FAIL')

    def test_decimal_stop_duration_does_not_false_fail(self):
        log = make_log('SPEED_CAP', [dict(t=4.1, x=-2, speed_mps=0),
                                    dict(t=7.1, x=-2, speed_mps=0),
                                    dict(t=8, x=0, speed_mps=1)], {'limit_kmh': 20})
        self.evaluate(log, 'PASS', 0)
        log['ticks'][11]['t'] += 1e-9
        self.evaluate(log, 'FAIL', 0)

    def test_decimal_expired_wait_is_not_mistaken_for_incomplete_data(self):
        for duty, deadline, parameters in [('STOP_THEN_GO', 8, {}),
                                          ('TURN_ON_RED', 10, {'permitted': True})]:
            log = make_log(duty, [dict(t=0.3, x=-1, speed_mps=0, signal='red'),
                                  dict(t=0.3+deadline, x=-1, speed_mps=0, signal='red')], parameters)
            self.evaluate(log, 'FAIL', [0, None])

    def test_fractional_comparison_tolerance_is_inclusive(self):
        log = no_duty_log(lane_log(), lane_log(), duty='LANE',
                          parameters={'side': 'left'}, tolerance=[0.1, 0])
        log['ticks'][11]['y'] = 1.1
        log['context']['comparison']['ticks'][11]['y'] = 1.0
        self.evaluate(log, 'PASS', [1.1, 0, 1.0, 0])
        log['ticks'][11]['y'] += 1e-9
        self.evaluate(log, 'FAIL')



    def test_cardinal_normals_encounter_exact_line_without_trig_residue(self):
        for heading, normal in [(0, (1, 0)), (90, (0, 1)), (180, (-1, 0)),
                                (270, (0, -1)), (-90, (0, -1)), (450, (0, 1))]:
            nx, ny = normal
            rows = []
            for distance, observed_lane in [(-1, 'right'), (0, 'left'), (1, 'right')]:
                rows.append(dict(x=distance*nx - 2*ny, y=distance*ny + 2*nx, lane=observed_lane))
            log = make_log('LANE', rows, {'side': 'left'},
                           line=dict(x=0, y=0, normal_yaw_deg=heading))
            with self.subTest(heading=heading):
                self.evaluate(log, 'PASS', [2, 0])

    def test_turn_clearance_and_speed_share_exact_cardinal_encounter(self):
        for fixture in (turn_log, clearance_log, speed_log):
            log = fixture()
            for tick in log['ticks']:
                distance = tick['x']
                tick.update(x=-2, y=distance)
            log['context']['line']['normal_yaw_deg'] = 90
            self.evaluate(log, 'PASS')


if __name__ == '__main__':
    unittest.main()
