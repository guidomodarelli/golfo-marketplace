"""Campos, confirmaciones, mouse, encabezado y contraste: el kit cumple y `faulty_kit.py` rompe una sola regla por vez."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
import unittest

import test_audit
from test_lint import MAXIMUM_WORKERS, needs_pty

TESTS = Path(__file__).resolve().parent
CATALOG = test_audit.ENGINEERING / "skills/vivid-visual-output/scripts/emoji"
WORKERS = min(6, MAXIMUM_WORKERS)
SECRET_HINT = ("--hint", "cuatro dígitos")
# Una ConPTY no separa stdout de la pantalla y un proceso de Windows no hereda SIGINT ignorado. El kit apaga ahí el mouse.
POSIX_RULES = {"VIS052", "CLI129", "CLI101"} if sys.platform == "win32" else set()
# (pregunta, opciones del auditor, regla, fallas que la rompen)
SCENARIOS = [
    ("defecto", ("--profile", "placeholder", "--hint", "mi-proyecto", "--at", "Proyecto"), "CLI103", ("pista-fija",)),
    ("defecto", ("--profile", "no-color", "--hint", "mi-proyecto", "--at", "Proyecto"), "CLI103", ("sin-pista",)),
    ("codigo", ("--profile", "validation", *SECRET_HINT, "--at", "Código"), "CLI103", ("error-y-pista",)),
    ("codigo", ("--profile", "parity", "--answer", "--flag=--code", "--value", "abc", "--at", "Código"), "CLI106", ("paridad",)),
    ("codigo", ("--profile", "mouse", "--at", "Código"), "CLI101", ("mouse-en-campo",)),
    ("secreto", ("--profile", "secret", "--answer", "--at", "Token"), "CLI104", ("largo",)),
    ("frase", ("--profile", "phrase", "--at", "Nombre del servicio"), "CLI108", ("frase", "otra-frase")),
    ("borrar", ("--profile", "confirm", "--answer", "--at", "¿Borrar las zonas?"), "CLI102", ("foco", "ene")),
    ("borrar", ("--profile", "mouse", "--at", "¿Borrar las zonas?"), "CLI101", ("clic-borra",)),
    ("otro", ("--profile", "other", "--answer", "--at", "Etiqueta"), "CLI105", ("pierde-escrito",)),
    ("produccion", ("--profile", "production", "--at", "Confirmación"), "VIS074", ("sin-cartel", "cartel-ancho")),
    ("entorno", ("--profile", "choices", "--at", "Entorno", "--emoji-catalog", CATALOG), "VIS073", ("emoji",)),
    ("zona", ("--profile", "choices", "--at", "¿Zona?"), "CLI099", ("atajo",)),
    ("zona", ("--profile", "session", "--query", "e", "--at", "¿Zona?"), "CLI129", ("sigint",)),
    ("zona", ("--profile", "mouse", "--answer", "--at", "¿Zona?"), "CLI101", ("rueda", "mouse-siempre")),
    ("zona", ("--profile", "launcher", "--at", "¿Zona?"), "VIS060", ("dos-encabezados",)),
    ("zona", ("--profile", "style", "--at", "¿Zona?"), "VIS063", ("no-guarda",)),
    ("zona", ("--profile", "style", "--at", "¿Zona?"), "VIS064", ("sin-version", "anima")),
    ("zona", ("--profile", "contrast", "--at", "¿Zona?"), "VIS059", ("claro",)),
    ("larga", ("--profile", "redirected", "--at", "¿Zona?"), "VIS052", ("ancho-de-stdout",)),
    ("zona", ("--profile", "accessible", "--at", "¿Zona?"), "CLI132", ("redibuja",)),
]


@needs_pty
class FieldAuditTest(unittest.TestCase):
    run_audit = test_audit.AuditTest.run_audit

    def test_the_kit_passes_and_each_failure_breaks_its_rule(self):
        cases = [(kind, arguments, rule, fault) for kind, arguments, rule, faults in SCENARIOS if rule not in POSIX_RULES for fault in ("", *faults)]

        def audit(case):
            kind, arguments, _, fault = case
            command = (sys.executable, TESTS / "faulty_kit.py", kind)
            try:
                return case, self.run_audit(*arguments, "--timeout", "4", "--", *command, status=int(bool(fault)), env={"KIT_FAULT": fault, "FAULTY_KIT_AGENT": "0"}), None
            except AssertionError as error:
                return case, None, error
        with ThreadPoolExecutor(WORKERS) as pool:
            for (kind, arguments, rule, fault), report, error in pool.map(audit, cases):
                with self.subTest(kind=kind, profile=arguments[1], fault=fault):
                    self.assertIsNone(error)
                    self.assertEqual({finding["rule"] for finding in report["findings"]}, {rule} if fault else set(), report["findings"])
                    if not fault:
                        self.assertIn(rule, report["passed"])


if __name__ == "__main__":
    unittest.main()
