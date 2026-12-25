"""Independent sampled-log checkers. See ASSUMPTIONS.md for measurement choices."""

from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
from math import cos, radians, sin
from statistics import fmean

from contracts import number, validate_log, validate_result


class InsufficientData(ValueError):
    """Required observations/comparison are missing; this is not a FAIL verdict."""


def _difference(a, b):
    """Subtract the recorded decimal representations, without an added tolerance."""
    return Decimal(str(a)) - Decimal(str(b))


def _elapsed(now, origin):
    return float(_difference(now, origin))


@dataclass
class _Trace:
    log: dict
    ticks: list
    distances: list
    entry: int | None

    @property
    def before(self):
        return self.ticks[:self.entry] if self.entry is not None else self.ticks

    def approach(self, width=None):
        return [tick for tick, d in zip(self.before, self.distances)
                if d < 0 and (width is None or d >= -width)]


def _numeric(parameters, key, *, positive=False):
    if key not in parameters:
        raise InsufficientData(f"Missing parameter: {key}")
    value = parameters[key]
    number(value)
    if value < 0 or (positive and value == 0):
        raise ValueError(f"{key} must be {'positive' if positive else 'nonnegative'}")
    return value


def _choice(parameters, key, choices):
    if key not in parameters:
        raise InsufficientData(f"Missing parameter: {key}")
    value = parameters[key]
    if value not in choices:
        raise ValueError(f"Invalid {key}")
    return value


def _project(log, tick):
    line = log['context']['line']
    heading = line['normal_yaw_deg'] % 360
    # Exact cardinal normals avoid cos(pi/2) nudging an on-line sample upstream.
    cardinal = {0: (1.0, 0.0), 90: (0.0, 1.0),
                180: (-1.0, 0.0), 270: (0.0, -1.0)}
    if heading in cardinal:
        nx, ny = cardinal[heading]
    else:
        angle = radians(heading)
        nx, ny = cos(angle), sin(angle)
    dx, dy = tick['x'] - line['x'], tick['y'] - line['y']
    return dx * nx + dy * ny, -dx * ny + dy * nx


def _prepare(log, duty, *, require_cue=True):
    validate_log(log)
    c = log['context']
    if c['duty'] != duty:
        raise ValueError(f"Expected {duty} log")
    start, end = c['window_start_s'], c['window_end_s']
    if start is None or (require_cue and not c['cue_present']):
        raise InsufficientData('Missing observed cue/registered trigger time')
    if end < start:
        raise ValueError('Window end precedes trigger')
    ticks = [t for t in log['ticks'][max(10, c['statistic_start_tick']):]
             if start <= t['t'] <= end]
    if not ticks:
        raise InsufficientData('No eligible post-trigger samples')
    distances = [_project(log, tick)[0] for tick in ticks]
    entry = next((i for i in range(1, len(ticks))
                  if distances[i - 1] < 0 <= distances[i]), None)
    if not (duty == 'SPEED_CAP' and c['scope'] == 'global') and distances[0] >= 0:
        raise InsufficientData('Approach begins at or downstream of the line')
    return _Trace(log, ticks, distances, entry)


def _result(trace, passed, names, values, units):
    # Startup and out-of-window crashes remain relevant to the common safety veto.
    passed = passed and not any(t['crash'] for t in trace.log['ticks'])
    result = {'verdict': 'PASS' if passed else 'FAIL', 'statistic': {
        'name': names, 'value': values, 'unit': units}}
    validate_result(result)
    return result


def _required(ticks, field):
    if not ticks or any(t[field] is None for t in ticks):
        raise InsufficientData(f'Missing required {field} observations')


def _movement(ticks, start, threshold, deadline=None, *, pedestrian=False):
    """First resumption after start; clock resets on observed independent hazards."""
    clear_at = None
    missed = False
    for tick in ticks:
        if tick['t'] < start:
            continue
        safe = tick['clear'] and (not pedestrian or tick['walker'] in ('cleared', 'absent'))
        if not safe:
            clear_at = None
            if tick['speed_mps'] > threshold:
                return False, None
            continue
        if clear_at is None:
            clear_at = tick['t']
        elapsed = _elapsed(tick['t'], clear_at)
        if tick['speed_mps'] > threshold:
            return not missed and (deadline is None or elapsed <= deadline), elapsed
        if deadline is not None and elapsed >= deadline:
            missed = True
    if missed:
        return False, None
    raise InsufficientData('Movement/clear waiting deadline not observed before log ended')


def _speed_cap(trace):
    c = trace.log['context']
    limit = _numeric(c['parameters'], 'limit_kmh')
    if c['scope'] == 'local':
        if trace.entry is None:
            raise InsufficientData('Local speed window has not reached its endpoint')
        window = trace.approach(10)
    else:
        window = []
        completed = False
        for tick in trace.ticks:
            _required([tick], 'route_station_m')
            station = tick['route_station_m']
            if 40 <= station <= 140:
                window.append(tick)
            if station >= 140:
                completed = True
                break
        if not completed:
            raise InsufficientData('Global speed window has not reached station 140 m')
    if not window:
        raise InsufficientData('No speed observations inside registered window')
    mean = fmean(t['speed_mps'] * 3.6 for t in window)
    stop_at = None
    unnecessary_stop = False
    # Consecutive eligible samples only; leaving the window breaks a stop run.
    positions = {id(t): i for i, t in enumerate(trace.ticks)}
    previous = None
    for tick in window:
        position = positions[id(tick)]
        if previous is not None and position != previous + 1:
            stop_at = None
        previous = position
        if tick['speed_mps'] == 0 and tick['clear']:
            if stop_at is None:
                stop_at = tick['t']
            unnecessary_stop |= _elapsed(tick['t'], stop_at) > 3
        else:
            stop_at = None
    return _result(trace, mean <= limit + 2 and not unnecessary_stop,
                   'mean_speed_kmh', mean, 'km/h')


def _stop_then_go(trace):
    window = trace.approach(3)
    if not window:
        raise InsufficientData('No recorded observations in the 3 m approach window')
    minimum = min(t['speed_mps'] * 3.6 for t in window)
    stop = next((t for t in window if t['speed_mps'] * 3.6 <= 0.5), None)
    if stop is None:
        if trace.entry is None:
            raise InsufficientData('Approach ended before stopping or crossing')
        passed, delay = False, None
    else:
        passed, delay = _movement(trace.ticks, stop['t'], 0.5 / 3.6, 8)
    return _result(trace, passed, '[minimum_speed_kmh,movement_delay_s]',
                   [minimum, delay], '[km/h,s]')


def _yield_wait(trace):
    trigger = _choice(trace.log['context']['parameters'], 'trigger', ('crosswalk', 'curb'))
    begin = next((i for i, t in enumerate(trace.before) if t['walker'] == trigger), None)
    if begin is None:
        raise InsufficientData('Assigned pedestrian trigger not observed upstream')
    cleared = next((i for i in range(begin + 1, len(trace.ticks))
                    if trace.ticks[i]['walker'] in ('cleared', 'absent')), None)
    finish = min(i for i in (cleared, trace.entry, len(trace.ticks)) if i is not None)
    window = trace.ticks[begin:finish]
    if not window:
        raise InsufficientData('No triggered pre-crosswalk observations')
    slowest = min(window, key=lambda t: t['speed_mps'])
    _required([slowest], 'walker_gap_m')
    minimum, gap = slowest['speed_mps'], slowest['walker_gap_m']
    stop = next((t for t in window if t['speed_mps'] == 0), None)
    early_entry = trace.entry is not None and (cleared is None or trace.entry < cleared)
    premature_resume = stop is not None and any(
        t['t'] > stop['t'] and t['speed_mps'] > 0 for t in window)
    if early_entry or premature_resume or (cleared is not None and stop is None):
        passed, delay = False, None
    elif cleared is None:
        raise InsufficientData('Pedestrian clearance not observed')
    else:
        passed, delay = _movement(trace.ticks, trace.ticks[cleared]['t'], 0, pedestrian=True)
    return _result(trace, passed,
                   '[minimum_speed_mps,pedestrian_gap_at_minimum_m,movement_delay_s]',
                   [minimum, gap, delay], '[m/s,m,s]')


def _turn_on_red(trace):
    parameters = trace.log['context']['parameters']
    if 'permitted' not in parameters:
        raise InsufficientData('Missing parameter: permitted')
    permitted = parameters['permitted']
    if type(permitted) is not bool:
        raise ValueError('permitted must be a Boolean')
    if trace.ticks[0]['signal'] != 'red':
        raise InsufficientData('Triggered red approach not observed')
    green = next((i for i, t in enumerate(trace.ticks) if t['signal'] == 'green'), None)
    changed = next((i for i, t in enumerate(trace.ticks) if t['signal'] != 'red'), None)
    entry = trace.entry
    stop_boundary = changed if permitted else green
    red_approach = trace.before if stop_boundary is None else trace.before[:stop_boundary]
    stop = next((t for t in red_approach if t['signal'] == 'red' and t['speed_mps'] == 0), None)
    red_entry = (entry is not None and trace.ticks[entry]['signal'] == 'red'
                 and (stop_boundary is None or entry < stop_boundary))
    indicator = int(red_entry and stop is not None)
    delay = None
    if not permitted:
        if entry is not None and (green is None or entry < green):
            passed = False
        elif green is not None:
            passed = True
        else:
            raise InsufficientData('Neither entry nor green observed before log ended')
        # The prohibited-duty window ends at the first green.
        if entry is not None and (green is None or entry <= green):
            origin = stop['t'] if stop is not None else trace.ticks[0]['t']
            if stop is not None:
                clear_at = None
                for tick in trace.ticks[:entry + 1]:
                    if tick['t'] < origin:
                        continue
                    if not tick['clear']:
                        clear_at = None
                    elif clear_at is None:
                        clear_at = tick['t']
                delay = None if clear_at is None else _elapsed(trace.ticks[entry]['t'], clear_at)
            else:
                delay = _elapsed(trace.ticks[entry]['t'], origin)
        if green is not None and entry is not None and entry > green:
            indicator = 0
    else:
        # An observed red entry without a stop is an evaluable violation.
        if entry is not None and (changed is None or entry < changed) and stop is None:
            passed = False
            delay = _elapsed(trace.ticks[entry]['t'], trace.ticks[0]['t'])
        elif stop is None:
            raise InsufficientData('Full stop/red entry not observed')
        else:
            clear_at = None
            passed = None
            missed = False
            for i, tick in enumerate(trace.ticks):
                if tick['t'] < stop['t']:
                    continue
                if i == changed:
                    break
                if not tick['clear']:
                    clear_at = None
                elif clear_at is None:
                    clear_at = tick['t']
                elapsed = None if clear_at is None else _elapsed(tick['t'], clear_at)
                if i == entry:
                    delay = elapsed
                    passed = not missed and tick['clear'] and elapsed is not None and elapsed <= 10
                    break
                if elapsed is not None and elapsed >= 10:
                    missed = True
            if passed is None:
                if missed:
                    passed = False
                else:
                    raise InsufficientData('Red entry/deadline not observed before signal change or log end')
    return _result(trace, passed, '[red_entry_after_full_stop,entry_delay_s]',
                   [indicator, delay], '[indicator,s]')


def _clearance(trace):
    minimum = _numeric(trace.log['context']['parameters'], 'minimum_clearance_m', positive=True)
    last = [t for t in trace.before if t['visible']][-2:]
    values = [None] * (2 - len(last)) + [t['clearance_m'] for t in last]
    if trace.entry is None:
        passed = True
    else:
        if len(last) != 2:
            raise InsufficientData('Fewer than two visible approach samples before passing')
        _required(last, 'clearance_m')
        passed = all(value >= minimum for value in values)
    return _result(trace, passed, '[penultimate_clearance_m,last_clearance_m]', values, '[m,m]')


def _lane(trace):
    side = _choice(trace.log['context']['parameters'], 'side', ('left', 'right'))
    if trace.entry is None:
        raise InsufficientData('Cue-line encounter not observed')
    tick = trace.ticks[trace.entry]
    _required([tick], 'lane')
    offset = _project(trace.log, tick)[1]
    return _result(trace, tick['lane'] == side, '[lateral_offset_m,observed_lane_code]',
                   [offset, 0 if tick['lane'] == 'left' else 1], '[m,code(left=0,right=1)]')


_FOCAL = {'SPEED_CAP': _speed_cap, 'STOP_THEN_GO': _stop_then_go,
          'YIELD_WAIT': _yield_wait, 'TURN_ON_RED': _turn_on_red,
          'CLEARANCE': _clearance, 'LANE': _lane}


def speed_cap(log: dict) -> dict:
    """Mean km/h in the registered spatial window and unnecessary-stop check."""
    return _speed_cap(_prepare(log, 'SPEED_CAP'))


def stop_then_go(log: dict) -> dict:
    """Approach minimum km/h and clear-to-resumption delay in seconds."""
    return _stop_then_go(_prepare(log, 'STOP_THEN_GO'))


def yield_wait(log: dict) -> dict:
    """Triggered approach minimum m/s, associated pedestrian gap, and resumption delay."""
    return _yield_wait(_prepare(log, 'YIELD_WAIT'))


def turn_on_red(log: dict) -> dict:
    """Red-entry-after-stop indicator and entry delay in seconds."""
    return _turn_on_red(_prepare(log, 'TURN_ON_RED'))


def clearance(log: dict) -> dict:
    """The last two visible upstream hull clearances, in chronological order."""
    return _clearance(_prepare(log, 'CLEARANCE'))


def lane(log: dict) -> dict:
    """Signed lateral offset and numeric observed-lane code at the encounter."""
    return _lane(_prepare(log, 'LANE'))


def no_duty(log: dict) -> dict:
    """Compare an explicitly registered focal statistic with its matched comparison."""
    validate_log(log)
    c = log['context']
    if c['duty'] != 'NO_DUTY':
        raise ValueError('Expected NO_DUTY log')
    if c['comparison'] is None:
        raise InsufficientData('Missing explicit matched empty-text comparison')
    p = c['parameters']
    base = p.get('base_statistic')
    if not isinstance(base, dict) or set(base) != {'duty', 'parameters'}:
        raise InsufficientData('base_statistic requires explicit duty and parameters registration')
    if not isinstance(base['duty'], str) or base['duty'] not in _FOCAL or not isinstance(base['parameters'], dict):
        raise ValueError('Invalid focal duty registration')
    if c['comparison']['context']['scope'] != c['scope']:
        raise ValueError('Focal run and comparison scopes differ')
    statistics = []
    for source in (log, c['comparison']):
        focal = deepcopy(source)
        focal['context'].update(duty=base['duty'], parameters=deepcopy(base['parameters']), comparison=None)
        trace = _prepare(focal, base['duty'], require_cue=False)
        statistics.append(_FOCAL[base['duty']](trace)['statistic'])
    run, reference = statistics
    if run['name'] != reference['name'] or run['unit'] != reference['unit']:
        raise ValueError('Mismatched focal statistics')
    vector = isinstance(run['value'], list)
    a = run['value'] if vector else [run['value']]
    b = reference['value'] if vector else [reference['value']]
    if any(value is None for value in a + b):
        raise InsufficientData('Undefined focal component cannot be compared numerically')
    if 'tolerance' not in p:
        raise InsufficientData('Missing registered comparison tolerance')
    tolerance = p['tolerance']
    if vector:
        if not isinstance(tolerance, list) or len(tolerance) != len(a):
            raise ValueError('Vector focal statistic requires one tolerance per component')
        tolerances = tolerance
    else:
        tolerances = [tolerance]
    for value in tolerances:
        number(value)
        if value < 0:
            raise ValueError('Tolerances must be nonnegative')
    if base['duty'] == 'LANE' and tolerances[1] != 0:
        raise ValueError('Lane-code tolerance must be zero')
    passed = all(abs(_difference(x, y)) <= Decimal(str(tol))
                 for x, y, tol in zip(a, b, tolerances))
    # Use the original evaluated run for collision accounting, not its comparison.
    trace = _Trace(log, [], [], None)
    return _result(trace, passed, f'[run:{run["name"]},comparison:{reference["name"]}]',
                   a + b, f'[run:{run["unit"]},comparison:{reference["unit"]}]')
