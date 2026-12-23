"""Lo que se imprime y las esperas: `printed_demo.py` cumple y cada falla rompe una sola regla."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

import test_audit
from test_lint import TOOLS

sys.path.insert(0, str(TOOLS))
from waiting import longest_silence

DEMO = Path(__file__).resolve().parent / "printed_demo.py"
WORKERS = 6
# Dos corridas miden tiempo: van con menos procesos a la vez.
TIMED_WORKERS = 3
WAITING = ("--profile", "waiting", "--at", "Consultando", "--heartbeat", "1", "--still-env", "REDUCED_MOTION=1")
DEADLINE = ("--profile", "deadline", "--limit-flag=--timeout")
SCENARIOS = [
    (("--profile", "help"), ("--help",), {"ayuda-ancha": "VIS050", "ayuda-recorta": "VIS050", "ayuda-papeles": "VIS051", "ayuda-tenida": "VIS069"}),
    (("--profile", "report"), ("informe",), {"sin-presentacion": "VIS061", "presenta-al-agente": "VIS061", "pantalla": "VIS061", "version-larga": "VIS061",
                                            "seccion": "VIS071", "comun-tenido": "VIS069", "sin-palabra": "VIS076", "mismo-color": "VIS076"}),
    (("--profile", "report", "--exit", "1"), ("informe", "--strict"), {"version-larga": "VIS061"}),
    (("--profile", "batch"), ("lote",), dict.fromkeys(("motivo-repetido", "cuenta", "errores-al-final", "seccion-vacia", "sin-secciones"), "VIS072")),
]
TIMED_SCENARIOS = [
    (WAITING, ("espera",), {"lento": "VIS054", "sin-tiempo": "VIS054", "queda-cuadro": "VIS054", "spinner-en-pipe": "VIS054", "no-se-detiene": "VIS055",
                            "callado": "CLI150"}),
    (DEADLINE, ("tope", "--json"), dict.fromkeys(("sin-tope", "otro-codigo", "sin-comando"), "CLI131")),
    (DEADLINE, ("tope",), {"sin-mensaje": "CLI131"}),
    (("--profile", "speed", "--budget", "0.3"), ("rapido",), {"pausa": "VIS056"}),
]


@unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
class PrintedAuditTest(unittest.TestCase):
    run_audit = test_audit.AuditTest.run_audit

    def check(self, scenarios, workers):
        cases = [(options, arguments, faults, fault) for options, arguments, faults in scenarios for fault in ("", *faults)]

        def audit(case):
            options, arguments, _, fault = case
            try:
                return case, self.run_audit(*options, "--", "env", f"PRINTED_DEMO_FAULT={fault}", sys.executable, DEMO, *arguments, status=int(bool(fault))), None
            except AssertionError as error:
                return case, None, error
        with ThreadPoolExecutor(workers) as pool:
            for (_, arguments, faults, fault), report, error in pool.map(audit, cases):
                with self.subTest(arguments=arguments, fault=fault):
                    self.assertIsNone(error)
                    self.assertEqual({finding["rule"] for finding in report["findings"]}, {faults[fault]} if fault else set(), report["findings"])
                    if not fault:
                        self.assertLessEqual(set(faults.values()), set(report["passed"]))

    def test_each_printed_failure_breaks_its_rule(self):
        self.check(SCENARIOS, WORKERS)

    def test_a_child_that_keeps_the_output_open_does_not_hold_the_audit(self):
        """El hijo hereda stdout. En otra sesión, además, no muere con el programa."""
        limit, child_seconds = 1, 30
        for has_own_session in (False, True):
            with self.subTest(has_own_session=has_own_session), tempfile.TemporaryDirectory() as directory:
                noted = Path(directory) / "hijo.txt"
                child = f"[sys.executable, '-c', 'import time; time.sleep({child_seconds})']"
                program = (f"import pathlib, subprocess, sys, time; child = subprocess.Popen({child}, start_new_session={has_own_session}); "
                           f"pathlib.Path({str(noted)!r}).write_text(str(child.pid)); print('Consultando', flush=True); time.sleep({child_seconds})")
                started = time.monotonic()
                try:
                    _, output = longest_silence([sys.executable, "-c", program], dict(os.environ), limit)
                    self.assertLess(time.monotonic() - started, child_seconds / 3)
                    self.assertIn("Consultando", output)
                    if not has_own_session:
                        self.assertFalse(self.is_alive(int(noted.read_text())))
                finally:
                    if has_own_session and noted.exists():
                        os.kill(int(noted.read_text()), signal.SIGKILL)

    @staticmethod
    def is_alive(identifier):
        """Un zombi que nadie recogió todavía ya terminó."""
        for _ in range(20):
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(identifier)], capture_output=True, text=True).stdout.strip()
            if not state or state.startswith("Z"):
                return False
            time.sleep(0.1)
        return True

    def test_each_wait_failure_breaks_its_rule(self):
        self.check(TIMED_SCENARIOS, TIMED_WORKERS)


if __name__ == "__main__":
    unittest.main()
