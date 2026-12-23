"""Los perfiles que miran qué hace un CLI cuando la red responde otra cosa: `network_demo.py` cumple y cada falla rompe una regla."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import unittest

from test_lint import run_tool

DEMO = Path(__file__).resolve().parent / "network_demo.py"
WORKERS = 6
RESPONSES = {"GET /statuses": ["active", "inactive"], "GET /orders": [{"id": 1}]}
SERVER = ("--server-env", "DEMO_API")
# perfil → (opciones, argumentos del CLI, regla, fallas que la rompen)
SCENARIOS = [
    ("remote", ("--answer", "--confirm-flag=--confirm-prod"), ("gate", "--confirm-prod"), "CLI122", ("consulta-antes", "sin-ensayo", "sin-freno")),
    ("retry", ("--answer",), ("retry",), "CLI130", ("maximo", "sin-nota")),
    ("access", (), ("access",), "CLI136", ("permiso-ok", "permiso-escribe")),
    ("live", ("--responses", "RESPONSES", "--match", "active"), ("live", "--status", "actve"), "CLI135", ("vivo-tarde", "sin-parecido", "sin-lista")),
    ("existing", ("--responses", "RESPONSES"), ("existing",), "CLI137", ("existe-callado", "existe-duplica")),
    ("optional", ("--answer", "--optional", "/labels"), ("optional",), "CLI148", ("opcional-corta", "opcional-callado")),
    ("optional", ("--answer", "--optional", "/labels"), ("optional", "--json"), "CLI148", ("opcional-callado",)),
    ("record", ("--answer", "--record-flag=--output-dir"), ("record",), "CLI140", ("pisa", "orden", "permisos")),
]


def is_running(identifier):
    try:
        os.kill(identifier, 0)
    except ProcessLookupError:
        return False
    return True


@unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
class NetworkAuditTest(unittest.TestCase):
    def run_cases(self, cases):
        with tempfile.TemporaryDirectory() as directory, ThreadPoolExecutor(WORKERS) as pool:
            responses = Path(directory) / "respuestas.json"
            responses.write_text(json.dumps(RESPONSES), encoding="utf-8")

            def audit(case):
                profile, options, arguments, _, fault = case
                options = [str(responses) if option == "RESPONSES" else option for option in options]
                return case, run_tool("audit.py", "--profile", profile, *SERVER, *options, "--", sys.executable, DEMO, *arguments,
                                      env={"NETWORK_DEMO_FAULT": fault})
            return list(pool.map(audit, cases))

    def test_a_careful_cli_passes_and_each_failure_breaks_its_rule(self):
        cases = [(profile, options, arguments, rule, fault) for profile, options, arguments, rule, faults in SCENARIOS for fault in ("", *faults)]
        for (profile, _, arguments, rule, fault), (status, report, error) in self.run_cases(cases):
            with self.subTest(profile=profile, arguments=arguments, fault=fault):
                self.assertIn(status, (0, 1), error)
                self.assertEqual({finding["rule"] for finding in report["findings"]}, {rule} if fault else set(), report["findings"])
                if not fault:
                    self.assertIn(rule, report["passed"])

    def test_a_no_in_the_confirmation_is_not_a_failure(self):
        options = ("--at", "¿Crear el pedido?")
        cases = [("decline", options, ("confirm",), "CLI137", fault) for fault in ("", "no-crea", "no-falla")]
        for (*_, rule, fault), (status, report, error) in self.run_cases(cases):
            with self.subTest(fault=fault):
                self.assertIn(status, (0, 1), error)
                broken = {finding["rule"] for finding in report["findings"]}
                self.assertEqual(rule in broken, bool(fault), report["findings"])

    def test_a_run_that_does_not_reach_the_check_proves_nothing(self):
        scenarios = {profile: (profile, options, arguments, rule) for profile, options, arguments, rule, _ in SCENARIOS}
        for profile, fault, reason in (("existing", "existe-antes", "no consultó"), ("existing", "existe-corta", "salió con 1"), ("live", "vivo-copiado", "no consultó")):
            with self.subTest(fault=fault):
                (_, (status, _, error)), = self.run_cases([(*scenarios[profile], fault)])
                self.assertEqual(status, 2)
                self.assertIn(reason, json.loads(error)["error"])

    def test_a_timeout_does_not_leave_the_parallel_runs_alive(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "procesos.txt"
            run_tool("audit.py", "--profile", "record", *SERVER, "--answer", "--record-flag=--output-dir", "--timeout", "2", "--", sys.executable, DEMO, "record",
                     env={"NETWORK_DEMO_FAULT": "no-termina", "NETWORK_DEMO_LOG": str(log)})
            started = [int(line) for line in log.read_text(encoding="utf-8").split()]
            self.assertEqual(len(started), 2)
            alive = [identifier for identifier in started if is_running(identifier)]
            for identifier in alive:
                os.kill(identifier, signal.SIGKILL)
            self.assertEqual(alive, [])

    def test_explains_what_it_needs(self):
        for profile, options, arguments, reason in (("retry", (), ("retry",), "--answer"), ("retry", ("--answer",), ("existing",), "no reintentó"),
                                                    ("optional", ("--answer", "--optional", "/otra"), ("optional",), "/otra"),
                                                    ("remote", ("--answer", "--confirm-flag=--si"), ("gate", "--confirm-prod"), "--si")):
            with self.subTest(profile=profile, reason=reason):
                (_, (status, _, error)), = self.run_cases([(profile, options, arguments, "", "")])
                self.assertEqual(status, 2)
                self.assertIn(reason, json.loads(error)["error"] if error.startswith("{") else error)


if __name__ == "__main__":
    unittest.main()
