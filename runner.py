"""Validate interfaces only; never compare an output with an expected behavioral answer."""

import argparse
import json
from pathlib import Path

import checkers
from contracts import DUTIES, validate_log, validate_result

ROOT = Path(__file__).resolve().parent


def main(run_checkers=False):
    paths = sorted((ROOT / "examples").glob("*.json"))
    if len(paths) != 20:
        raise ValueError("The handoff must contain exactly twenty example logs")
    for duty in DUTIES:
        if not callable(getattr(checkers, duty.lower(), None)):
            raise ValueError("Missing independent checker function: " + duty)
    result_count = 0
    for path in paths:
        log = json.loads(path.read_text())
        validate_log(log)
        if run_checkers:
            function = getattr(checkers, log["context"]["duty"].lower())
            try:
                result = function(log)
            except (NotImplementedError, checkers.InsufficientData) as error:
                raise RuntimeError("No behavioral verdict was checked: " + str(error)) from error
            validate_result(result)
            result_count += 1
    print(
        json.dumps(
            dict(
                input_logs_valid=len(paths),
                output_formats_valid=result_count,
                expected_labels_used=0,
                scientific_correctness_checked=False,
            )
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-checkers", action="store_true")
    main(parser.parse_args().run_checkers)
