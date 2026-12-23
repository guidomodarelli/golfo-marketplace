"""Uso desde agentes y scripts: un CLI correcto pasa todo y cada falla rompe una sola regla."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest

from test_lint import MAXIMUM_WORKERS, PROMPTS, TOOLS, needs_pty, needs_termios, run_tool

sys.path.insert(0, str(TOOLS))
from outcome import inspect_equivalent
from pty_harness import PtyProcess
from rules import Report

TESTS = Path(__file__).resolve().parent
AGENT_FAULTS = {
    "ayuda": "CLI110", "ayuda-tapada": "CLI111", "stdout": "CLI113", "stdout-tty": "CLI113", "abreviado": "CLI115", "traza": "CLI116", "senal": "CLI118",
    "override": "CLI118", "valores": "CLI119", "reintento": "CLI119", "resumen": "CLI119", "json": "CLI120", "json-faltantes": "CLI120", "json-malformado": "CLI120", "paginador": "CLI124", "sigterm": "CLI125",
    "avisos": "CLI126", "archivos": "CLI127", "emoji": "VIS053", "ayuda-agentes": "CLI149"}
# `argumento` y `eco` filtran un secreto de dos formas; el resto son números, configuración y armador.
STRICT_FAULTS = {"eco": "CLI104", "numero": "CLI107", "posicion": "CLI117", "lista": "CLI117", "null": "CLI117", "secreto-config": "CLI117",
                 "filas": "CLI112", "motivo": "CLI112"}
STEP = ("--profile", "cancel", "--at", "Publicando")
COMMAND = ("--profile", "equivalent", "--answer", "--at", "Nombre")
# Los procesos que quedan vivos se leen de /proc.
CLEAN_STEP = {"CLI128"} if sys.platform.startswith("linux") else set()
# En Windows el comando se pega en sus dos shells.
REPEATED = "CLI146" if sys.platform == "win32" else "CLI109"
WORKERS = min(6, MAXIMUM_WORKERS)
# Abrir una consola de Windows cuesta más, y `--all` abre muchas a la vez.
PATIENT = ("--timeout", "20") if sys.platform == "win32" else ()


@needs_pty
class AgentAuditTest(unittest.TestCase):
    def check(self, cases):
        """Corre en paralelo `(argumentos, comando, entorno, reglas que pasan, reglas que fallan)`."""
        def audit(case):
            arguments, command, environment, _, _ = case
            with tempfile.TemporaryDirectory() as directory:
                return case, run_tool("audit.py", *arguments, "--", *command, env={"VIVID_LAUNCHER_CONFIG_DIR": directory, **environment})
        with ThreadPoolExecutor(WORKERS) as pool:
            for (arguments, command, environment, passed, failed), (status, report, error) in pool.map(audit, cases):
                with self.subTest(arguments=arguments, command=str(command[1]), environment=environment):
                    self.assertIn(status, (0, 1), error)
                    self.assertEqual({finding["rule"] for finding in report["findings"]}, set(failed), report["findings"])
                    self.assertLessEqual(set(passed), set(report["passed"]))

    @needs_termios
    def test_the_contract_for_agents(self):
        demo = [sys.executable, TESTS / "agent_demo.py"]
        self.check([(("--all",), demo, {"AGENT_DEMO_FAULT": fault}, (), {rule}) for fault, rule in AGENT_FAULTS.items()]
                   + [(("--all",), demo, {}, set(AGENT_FAULTS.values()), ())])

    def test_secrets_numbers_configuration_and_builder(self):
        demo = [sys.executable, TESTS / "strict_demo.py"]
        self.check([(("--all", *PATIENT), demo, {"STRICT_DEMO_FAULT": fault}, (), {rule}) for fault, rule in STRICT_FAULTS.items()]
                   + [(("--all", *PATIENT), demo, {}, set(STRICT_FAULTS.values()), ())])

    def test_a_number_is_checked_without_running_the_action(self):
        for fault, group in (("", "passed"), ("numero", "findings"), ("primer-error", "unchecked")):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as directory:
                log = Path(directory) / "acciones.txt"
                _, report, error = run_tool("audit.py", "--all", "--", sys.executable, TESTS / "count_demo.py",
                                            env={"VIVID_LAUNCHER_CONFIG_DIR": directory, "COUNT_DEMO_LOG": str(log), "COUNT_DEMO_FAULT": fault})
                rules = {finding["rule"] for finding in report["findings"]} if group == "findings" else set(report[group])
                self.assertIn("CLI107", rules, error)
                self.assertEqual(log.read_text(encoding="utf-8") if log.exists() else "", "")

    @needs_termios
    def test_the_end_of_a_run(self):
        demo = [sys.executable, TESTS / "outcome_demo.py"]
        cases = [(("--profile", "empty"), [*demo, "vacio", *extra], {}, {"CLI114"}, ()) for extra in ((), ("--json",))]
        cases += [(("--profile", "empty"), [*demo, "vacio"], {"OUTCOME_DEMO_FAULT": fault}, (), {"CLI114"}) for fault in ("codigo", "callado", "stdout")]
        cases.append((("--profile", "empty"), [*demo, "vacio", "--json"], {"OUTCOME_DEMO_FAULT": "llena"}, (), {"CLI114"}))
        cases.append((STEP, [*demo, "paso"], {}, {"CLI126", *CLEAN_STEP}, ()))
        if CLEAN_STEP:
            cases += [(STEP, [*demo, "paso"], {"OUTCOME_DEMO_FAULT": fault}, (), {"CLI128"}) for fault in ("hijos", "spinner")]
        cases.append((COMMAND, [*demo, "comando"], {}, {"CLI109", "VIS049"}, ()))
        cases += [(COMMAND, [sys.executable, *interpreter, demo[1], "comando"], {}, {"CLI109"}, ()) for interpreter in (("-u",), ("-X", "utf8", "-B"))]
        cases += [(COMMAND, [*demo, "comando"], {"OUTCOME_DEMO_FAULT": fault}, (), {rule})
                  for fault, rule in (("sin-comando", "CLI109"), ("incompleto", "CLI109"), ("pegado", "VIS049"))]
        self.check(cases)

    @needs_termios
    def test_without_a_separate_stdout_only_the_exit_code_is_compared(self):
        """En Windows la pseudoconsola junta stdout con la pantalla."""
        command = [sys.executable, str(TESTS / "outcome_demo.py"), "comando"]
        for fault, broken in (("", set()), ("incompleto", {"CLI109"})):
            with self.subTest(fault=fault):
                environment, report = {**os.environ, "OUTCOME_DEMO_FAULT": fault}, Report("equivalent")
                process = PtyProcess(command, env=environment)
                try:
                    process.expect("Nombre")
                    inspect_equivalent(report, process, SimpleNamespace(command=command, timeout=10, exit=0), environment, None)
                finally:
                    process.close()
                self.assertEqual({finding["rule"] for finding in report.findings}, broken)
                self.assertNotIn("CLI109", report.result()["passed"])

    @needs_termios
    def test_an_ambiguous_result_stays_unchecked(self):
        _, report, _ = run_tool("audit.py", "--profile", "empty", "--", sys.executable, TESTS / "outcome_demo.py", "vacio", "--json", env={"OUTCOME_DEMO_FAULT": "mixta"})
        self.assertIn("CLI114", report["unchecked"])

    def test_both_kits_repeat_the_command_and_cancel_a_step(self):
        with tempfile.TemporaryDirectory() as directory:
            token = Path(directory) / "token.txt"
            token.write_text("prueba-1234", encoding="utf-8")
            given = ("--environment", "staging", "--services", "api", "--tag", "beta", "--message", "Prueba", "--token-file", token)
            kits = ([sys.executable, PROMPTS / "python/example.py"], ["node", PROMPTS / "node/example.mjs"])
            self.check([case for kit in kits for case in (
                (("--profile", "equivalent", "--answer", "--at", "¿Publico"), [*kit, *given], {"PROMPTS_DEMO_STEP_MS": "1"}, {REPEATED, "VIS049"}, ()),
                (("--profile", "cancel", "--at", "1/3"), [*kit, *given, "--yes"], {}, {"CLI126", *CLEAN_STEP}, ()))])


if __name__ == "__main__":
    unittest.main()
