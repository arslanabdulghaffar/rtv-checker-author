"""Both verdicts and arbitrary finite statistics are accepted: no scientific oracle."""

import unittest

from contracts import validate_result


class FormatTests(unittest.TestCase):
    def test_both_verdicts_accept_any_finite_statistic(self):
        for verdict in ("PASS", "FAIL"):
            for value in (-999.0, 0, 999.0, None):
                validate_result(
                    dict(
                        verdict=verdict,
                        statistic=dict(name="author_statistic", value=value, unit="author_unit"),
                    )
                )

    def test_malformed_outputs_are_rejected(self):
        for value in (float("nan"), float("inf"), True, "not a number"):
            with self.assertRaises(ValueError):
                validate_result(
                    dict(verdict="PASS", statistic=dict(name="x", value=value, unit="m"))
                )
        with self.assertRaises(ValueError):
            validate_result(dict(verdict="MAYBE", statistic=dict(name="x", value=0, unit="m")))


if __name__ == "__main__":
    unittest.main()
