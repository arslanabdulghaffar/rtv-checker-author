# Running the independent duty checkers

Requires Python 3.10+ and the standard library only. The seven functions in `checkers.py` accept the version-1 dictionary described in `DRIVE_LOG_FORMAT.md`. Each returns the required `verdict` and named, unit-bearing `statistic`; ordered multi-component measurements remain vectors. Required missing observations raise `checkers.InsufficientData` rather than producing a guessed PASS/FAIL. Inputs are not modified.

Read [ASSUMPTIONS.md](ASSUMPTIONS.md) for the exact algorithms, time/spatial windows, component ordering, numeric lane encoding, comparison registration, and unresolved interpretation questions. These choices require review before scientific use.

## One log

```sh
python evaluate.py path/to/drive-log.json
```

A completed evaluation writes exactly one result object to standard output. Exit status is 0 for PASS, 1 for FAIL, 2 for insufficient observations, and 3 for invalid/unreadable input. Errors go to standard error with no invented result object.

For use from Python:

```python
import json
import checkers

with open("path/to/drive-log.json", encoding="utf-8") as stream:
    log = json.load(stream)
checker = getattr(checkers, log["context"]["duty"].lower())
try:
    result = checker(log)
except checkers.InsufficientData as error:
    # Preserve the missing-data condition for review.
    print(error)
else:
    print(json.dumps(result, allow_nan=False))
```

## Validation

```sh
python -m unittest discover -s tests -v
python runner.py
python runner.py --run-checkers
```

The suite contains 56 tests (including the two supplied contract tests), with additional parameterized cases. Synthetic behavioral tests exercise all seven duties, exact window and threshold boundaries, startup exclusion, whole-log collisions, trigger filtering, missing/null measurements, incomplete windows, hazard interruptions, pedestrian re-entry, late movement/entry, prohibited turns, geometric rotation/translation, componentwise comparison tolerances, nonmutation, CLI error/exit behavior, decimal timing/comparison boundaries, and exact cardinal line encounters.

All twenty supplied logs pass the input/output-format runner. Their outputs are not treated as correctness labels, saved as an answer key, or used to tune thresholds. Passing the runner establishes interface compatibility only. Behavioral tests establish consistency with the documented interpretations, not agreement with an unavailable reference implementation.

## Original handoff

The handoff was verified before editing at commit `cb070355bfb3b675ddecefd564550d8fcbb7d093`; its manifest digest was `637eb277e6fbf94cb9be20c63c31127c0cf08f394b18a84cc479f0c3b90eb243`.

The original specifications, examples, contracts, schedule, and hash files remain unchanged. `verify_package.py` verifies the *original handoff*, so it is expected to report changes after implementation files are modified/added. Do not regenerate its manifests to disguise those changes. A pristine checkout of the original commit reproduces the original verification.

The final requirement-by-requirement review is recorded in [FINAL_REVIEW.md](FINAL_REVIEW.md).
