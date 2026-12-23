"""Perfil `remote`: el servidor de prueba distingue cada falla de red de `remote_demo.py`."""
from pathlib import Path
import sys
import unittest

import test_audit

DEMO = Path(__file__).resolve().parent / "remote_demo.py"
FAULTS = {"ensayo": "CLI141", "insiste": "CLI138", "a-ciegas": "CLI138", "traza": "CLI139", "exito": "CLI139", "secreto": "CLI133", "direccion": "CLI133", "sin-secreto": "CLI123"}


class RemoteAuditTest(unittest.TestCase):
    run_audit = test_audit.AuditTest.run_audit

    def audit(self, fault, *extra, status=0):
        return self.run_audit("--profile", "remote", "--server-env", "DEMO_API", "--secret-env", "DEMO_TOKEN", *extra, "--",
                              "env", f"REMOTE_DEMO_FAULT={fault}", sys.executable, DEMO, status=status)

    def test_a_safe_action_passes_every_rule(self):
        self.assertLessEqual(set(FAULTS.values()), set(self.audit("", "--answer")["passed"]))

    def test_each_failure_breaks_its_rule(self):
        for fault, rule in FAULTS.items():
            with self.subTest(fault=fault):
                self.assertEqual({finding["rule"] for finding in self.audit(fault, "--answer", status=1)["findings"]}, {rule})

    def test_different_writes_to_the_same_address_are_not_retries(self):
        for fault in ("lote", "lote-en-partes"):
            with self.subTest(fault=fault):
                self.assertIn("CLI138", self.audit(fault, "--answer")["passed"])

    def test_an_unrelated_read_does_not_prove_that_the_retry_is_safe(self):
        report = self.audit("lee-otra-cosa", "--answer")
        self.assertEqual((report["findings"], "CLI138" in report["passed"], "CLI138" in report["unchecked"]), ([], False, True))

    def test_needs_consent_and_a_cli_that_reads_the_address(self):
        for fault, extra, reason in (("", (), "--answer"), ("otra-variable", ("--answer",), "DEMO_API")):
            with self.subTest(fault=fault), self.assertRaisesRegex(AssertionError, reason):
                self.audit(fault, *extra)


if __name__ == "__main__":
    unittest.main()
