"""CLI integration with independently constructed logs and observable exit statuses."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_checkers import speed_log

ROOT = Path(__file__).resolve().parents[1]


class CommandTests(unittest.TestCase):
    def invoke(self, content):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'drive.json'
            path.write_text(content, encoding='utf-8')
            return subprocess.run([sys.executable, str(ROOT / 'evaluate.py'), str(path)],
                                  capture_output=True, text=True, check=False)

    def test_pass_and_fail_emit_only_contract_result(self):
        for speed, code, verdict in [(20, 0, 'PASS'), (30, 1, 'FAIL')]:
            result = self.invoke(json.dumps(speed_log(speed)))
            self.assertEqual(result.returncode, code)
            self.assertEqual(result.stderr, '')
            self.assertEqual(json.loads(result.stdout)['verdict'], verdict)

    def test_missing_data_emits_no_fabricated_verdict(self):
        log = speed_log()
        log['context']['window_start_s'] = None
        result = self.invoke(json.dumps(log))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, '')
        self.assertIn('InsufficientData:', result.stderr)

    def test_malformed_input_has_distinct_exit_status(self):
        for content in ('{', 'null', '{}'):
            result = self.invoke(content)
            self.assertEqual(result.returncode, 3)
            self.assertEqual(result.stdout, '')
            self.assertIn('InvalidLog:', result.stderr)


if __name__ == '__main__':
    unittest.main()
