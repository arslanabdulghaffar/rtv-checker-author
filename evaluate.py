"""Evaluate one drive-log JSON file without converting missing data into a verdict."""

import argparse
import json
from pathlib import Path
import sys

import checkers
from contracts import validate_log, validate_result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path, help='Path to one drive-log JSON file')
    args = parser.parse_args(argv)
    try:
        log = json.loads(args.log.read_text(encoding='utf-8'))
        validate_log(log)
        result = getattr(checkers, log['context']['duty'].lower())(log)
        validate_result(result)
    except checkers.InsufficientData as error:
        print(f'InsufficientData: {error}', file=sys.stderr)
        return 2
    except (ValueError, TypeError, KeyError, OSError) as error:
        print(f'InvalidLog: {error}', file=sys.stderr)
        return 3
    print(json.dumps(result, allow_nan=False))
    return 0 if result['verdict'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
