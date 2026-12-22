"""Sin pseudoconsola (Windows sin `pywinpty`), las suites de PTY se saltean en vez de fallar."""

import os
import subprocess
import sys
import unittest

TESTS_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
SUITES = ("test_pty", "test_flow", "test_mouse")
# Reproduce lo que deja el arnés sin `pywinpty`: un motivo y un `PtyProcess` que no puede arrancar.
RUN_WITHOUT_PTY = """
import sys, unittest
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import pty_harness

class UnavailablePtyProcess:
    def __init__(self, *arguments, **options):
        raise NameError("winpty")

pty_harness.PTY_UNAVAILABLE_REASON = "sin pseudoconsola"
pty_harness.PtyProcess = UnavailablePtyProcess
result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName(sys.argv[3]))
sys.exit(not (result.wasSuccessful() and result.skipped))
"""


class PtyUnavailableTest(unittest.TestCase):
    def test_suites_skip_their_pty_scenarios(self):
        harness_directory = os.path.join(TESTS_DIRECTORY, "../../../../../tools/cli-audit")
        for suite in SUITES:
            with self.subTest(suite=suite):
                completed = subprocess.run([sys.executable, "-c", RUN_WITHOUT_PTY, TESTS_DIRECTORY, harness_directory, suite],
                                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                                           env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=120)
                self.assertEqual(completed.returncode, 0, completed.stderr[-3000:])


if __name__ == "__main__":
    unittest.main()
