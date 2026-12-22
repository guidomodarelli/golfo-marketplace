"""Con la CPU ocupada, el auditor espera el redibujo en vez de informar una falla que no existe."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

PLUGINS = Path(__file__).resolve().parents[6]
AUDIT = PLUGINS / "golfo-cli/tools/cli-audit/audit.py"
DEMO = PLUGINS / "golfo-engineering/skills/vivid-visual-output/scripts/launcher/demo.py"
BUSY_PROCESSES = 8
TIMEOUT_SECONDS = 100


@unittest.skipUnless(hasattr(os, "sched_setaffinity") and Path("/proc/self/schedstat").exists(), "solo Linux mide la espera de CPU")
class PatienceTest(unittest.TestCase):
    def test_a_busy_machine_does_not_invent_findings(self):
        """El auditor y su CLI comparten un solo núcleo con procesos que no lo sueltan."""
        core = {min(os.sched_getaffinity(0))}
        pin = lambda: os.sched_setaffinity(0, core)  # noqa: E731
        busy = [subprocess.Popen([sys.executable, "-c", "while True: pass"], preexec_fn=pin) for _ in range(BUSY_PROCESSES)]
        try:
            result = subprocess.run([sys.executable, AUDIT, "--json", "--profile", "launcher", "--columns", "220", "--timeout", "60", "--at", "¿En qué entorno", "--",
                                     sys.executable, DEMO, "--fast"], env={**os.environ, "RELEASE_STATUS_AGENT": "0"},
                                    capture_output=True, encoding="utf-8", timeout=TIMEOUT_SECONDS, preexec_fn=pin)
        finally:
            for process in busy:
                process.kill()
                process.wait()
        self.assertTrue(result.stdout, result.stderr)
        self.assertEqual(json.loads(result.stdout)["findings"], [])


if __name__ == "__main__":
    unittest.main()
