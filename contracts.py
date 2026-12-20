"""Input/output structure only. No duty predicate, statistic calculation or answer key."""

import math

DUTIES = ("SPEED_CAP", "STOP_THEN_GO", "YIELD_WAIT", "TURN_ON_RED", "CLEARANCE", "LANE", "NO_DUTY")
REQUIRED_TICK = {
    "t",
    "x",
    "y",
    "speed_mps",
    "yaw_deg",
    "signal",
    "walker",
    "walker_gap_m",
    "clear",
    "crash",
    "visible",
    "clearance_m",
    "lane",
    "route_station_m",
}


def number(value, nullable=False):
    if value is None and nullable:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Expected a finite number")


def validate_log(log):
    if set(log) != {"schema_version", "log_id", "context", "ticks"} or log["schema_version"] != 1:
        raise ValueError("Invalid top-level log format")
    if not isinstance(log["log_id"], str) or not log["log_id"]:
        raise ValueError("Missing anonymous log ID")
    context = log["context"]
    required = {
        "duty",
        "parameters",
        "scope",
        "cue_present",
        "window_start_s",
        "window_end_s",
        "statistic_start_tick",
        "line",
        "comparison",
    }
    if not isinstance(context, dict) or set(context) != required:
        raise ValueError("Invalid context format")
    if context["duty"] not in DUTIES or context["scope"] not in ("local", "global"):
        raise ValueError("Invalid duty or scope identifier")
    if not isinstance(context["parameters"], dict) or type(context["cue_present"]) is not bool:
        raise ValueError("Invalid parameter/presence format")
    number(context["window_start_s"], nullable=True)
    number(context["window_end_s"])
    if type(context["statistic_start_tick"]) is not int or context["statistic_start_tick"] < 0:
        raise ValueError("Invalid statistic-start index")
    line = context["line"]
    if not isinstance(line, dict) or set(line) != {"x", "y", "normal_yaw_deg"}:
        raise ValueError("Invalid numeric line geometry")
    for value in line.values():
        number(value)
    if context["comparison"] is not None:
        if not isinstance(context["comparison"], dict):
            raise ValueError("Comparison must be an explicit log object or null")
        validate_log(context["comparison"])
    ticks = log["ticks"]
    if not isinstance(ticks, list) or not ticks:
        raise ValueError("Missing recorded samples")
    previous = -math.inf
    for tick in ticks:
        if not isinstance(tick, dict) or set(tick) != REQUIRED_TICK:
            raise ValueError("Invalid tick field set")
        for key in ("t", "x", "y", "speed_mps", "yaw_deg"):
            number(tick[key])
        for key in ("walker_gap_m", "clearance_m", "route_station_m"):
            number(tick[key], nullable=True)
        if tick["t"] <= previous or tick["speed_mps"] < 0:
            raise ValueError("Invalid time order or speed format")
        previous = tick["t"]
        for key in ("clear", "crash", "visible"):
            if type(tick[key]) is not bool:
                raise ValueError("Expected a Boolean observation")
        if tick["signal"] not in ("none", "red", "yellow", "green", "off", "unknown"):
            raise ValueError("Unknown signal enumeration")
        if tick["walker"] not in ("curb", "crosswalk", "cleared", "absent"):
            raise ValueError("Unknown walker enumeration")
        if tick["lane"] not in (None, "left", "right"):
            raise ValueError("Unknown lane enumeration")


def validate_result(result):
    if not isinstance(result, dict) or set(result) != {"verdict", "statistic"}:
        raise ValueError("Return verdict and statistic only")
    if result["verdict"] not in ("PASS", "FAIL"):
        raise ValueError("Verdict must be PASS or FAIL")
    statistic = result["statistic"]
    if not isinstance(statistic, dict) or set(statistic) != {"name", "value", "unit"}:
        raise ValueError("Invalid statistic format")
    if not all(isinstance(statistic[key], str) and statistic[key] for key in ("name", "unit")):
        raise ValueError("Statistic name and unit are required")
    value = statistic["value"]
    if isinstance(value, list):
        if not value:
            raise ValueError("A vector statistic cannot be empty")
        for component in value:
            number(component, nullable=True)
    else:
        number(value, nullable=True)
