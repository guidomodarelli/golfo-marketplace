"""Lo que se imprime y las esperas: `printed_demo.py` cumple y cada falla rompe una sola regla."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
import unittest

import test_audit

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

    def test_each_wait_failure_breaks_its_rule(self):
        self.check(TIMED_SCENARIOS, TIMED_WORKERS)


if __name__ == "__main__":
    unittest.main()
