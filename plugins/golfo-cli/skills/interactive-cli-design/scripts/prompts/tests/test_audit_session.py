"""Perfiles `session` y `appearance`: los dos kits los cumplen y cada falla de `session_demo.py` cambia una sola regla."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import test_audit
from test_lint import MAXIMUM_WORKERS, TOOLS, needs_pty, needs_termios, run_tool

sys.path.insert(0, str(TOOLS))
from pty_harness import PtyProcess
from rules import Report, terminal
from session import SPLIT_PAUSE, SessionAudit

TESTS = Path(__file__).resolve().parent
PROMPTS = TESTS.parent
KITS = ([sys.executable, PROMPTS / "python/example.py"], ["node", PROMPTS / "node/example.mjs"])
QUESTION_FAULTS = {"leyenda": "VIS047", "pegada": "VIS047", "efectos": "CLI096", "ixon": "CLI097", "partida": "CLI098", "juntas": "CLI098",
                   "cierre": "CLI100", "colgado": "CLI100", "mouse": "VIS048", "modo": "VIS048", "retorno": "VIS048", "tamano": "VIS062"}
# El modo de entrada y el cierre de la terminal no existen en una ConPTY.
POSIX_FAULTS = {"ixon", "cierre", "colgado", "modo", "retorno"} if sys.platform == "win32" else set()
REPORT_FAULTS = {"no-color": "VIS057", "ci": "VIS057", "profundidad": "VIS058", "ancha": "VIS065", "recorte": "VIS066", "numeros": "VIS066", "abierto": "VIS067", "aire": "VIS070"}
WORKERS = min(8, MAXIMUM_WORKERS)
TIMEOUT = "15" if sys.platform == "win32" else "3"  # abrir una consola de Windows cuesta más


@needs_pty
class SessionAuditTest(unittest.TestCase):
    run_audit = test_audit.AuditTest.run_audit

    def check(self, profile, faults, *command):
        """La demo sin fallas pasa todas las reglas y cada falla rompe solo la suya."""
        def audit(fault):
            demo = (sys.executable, TESTS / "session_demo.py", *command)
            return fault, run_tool("audit.py", "--profile", *profile, "--timeout", TIMEOUT, "--", *demo, env={"SESSION_DEMO_FAULT": fault})
        with ThreadPoolExecutor(WORKERS) as pool:
            for fault, (status, report, error) in pool.map(audit, ("", *faults)):
                with self.subTest(fault=fault):
                    self.assertIn(status, (0, 1), error)
                    self.assertEqual({finding["rule"] for finding in report["findings"]}, {faults[fault]} if fault else set())
                    if not fault:
                        self.assertLessEqual(set(faults.values()), set(report["passed"]))

    def test_each_question_failure_breaks_its_rule(self):
        faults = {fault: rule for fault, rule in QUESTION_FAULTS.items() if fault not in POSIX_FAULTS}
        self.check(("session", "--query", "te", "--at", "¿Zona?"), faults, "pregunta")

    def test_a_split_arrow_is_tested_in_a_list_of_three(self):
        self.check(("session", "--at", "¿Zona?"), {"partida": "CLI098"}, "pregunta", "tres")

    def test_a_late_second_half_is_not_blamed_on_the_program(self):
        """Si el auditor se demora entre las dos partes, el intento no cuenta y el filtro vuelve a quedar vacío."""
        class SlowTerminal(PtyProcess):
            def send_text(self, text, pause=0.12):
                super().send_text(text, 0.2 if text == "\x1b" and pause == SPLIT_PAUSE else pause)

        process, report = SlowTerminal([sys.executable, str(TESTS / "session_demo.py"), "pregunta"]), Report("session")
        try:
            process.expect("Enter")
            audit = SessionAudit(report, process, SimpleNamespace(at="¿Zona?", query=""), 0.2)
            audit.sequences(audit.view())
            self.assertEqual(report.findings, [])
            self.assertEqual(audit.view().typed, "")
        finally:
            process.close()

    def test_a_scroll_region_with_the_whole_screen_is_restored(self):
        for ending, is_restored in (("\x1b[r", True), ("\x1b[1;40r", True), ("\x1b[;r", True), ("\x1b[1;30r", False), ("\x1b[2;40r", False), ("", False)):
            with self.subTest(ending=ending):
                report = Report("session")
                terminal(report, "\x1b[2;10r" + ending, 40)
                self.assertEqual("VIS048" in report.result()["passed"], is_restored)

    @unittest.skipUnless(Path("/proc/self/task").exists(), "sin /proc no se sabe si el programa está ocupado")
    def test_a_key_is_read_after_the_program_handles_it(self):
        """Un programa que todavía procesa la tecla no se evalúa con la pantalla vieja; una pausa corta no se alarga."""
        program = "import sys, time\nprint('listo', flush=True)\nsys.stdin.readline()\nend = time.process_time() + 0.4\n" \
                  "while time.process_time() < end: pass\nprint('procesada', flush=True)\nsys.stdin.readline()"
        for pause, is_handled in ((0.12, True), (0.02, False)):
            with self.subTest(pause=pause):
                process = PtyProcess([sys.executable, "-c", program])
                try:
                    process.expect("listo")
                    process.send("enter", pause=pause)
                    self.assertEqual("procesada" in process.visible, is_handled)
                finally:
                    process.close()

    @needs_termios
    def test_the_whole_input_mode_is_compared(self):
        """Un Enter ignorado, otra tecla para interrumpir o una salida sin procesar también son una terminal mal devuelta."""
        for command, is_restored in (("stty -echo; stty sane", True), ("mode=$(stty -g); stty raw -echo; stty $mode", True), ("stty igncr", False), ("stty intr ^X", False), ("stty -opost", False)):
            with self.subTest(command=command):
                process = PtyProcess(["sh", "-c", command])
                try:
                    self.assertEqual(process.wait(), 0)
                    self.assertEqual(process.input_mode() == process.initial_mode, is_restored)
                finally:
                    process.close()

    @needs_termios
    def test_each_report_failure_breaks_its_rule(self):
        self.check(("appearance",), REPORT_FAULTS, "informe")

    def test_both_kits_keep_the_session(self):
        # Sin encabezado no hay región de scroll. En ConPTY tampoco hay mouse ni termios.
        posix = {"CLI097", "CLI100", "VIS048"}
        rules = {"CLI098", "VIS047", "VIS062"} | ({"CLI146"} if sys.platform == "win32" else posix)
        with ThreadPoolExecutor(WORKERS) as pool:
            reports = pool.map(lambda kit: self.run_audit("--profile", "session", "--query", "o", "--at", "¿A qué entorno", "--timeout", "15", "--", *kit), KITS)
            for kit, report in zip(KITS, reports):
                with self.subTest(kit=kit[0]):
                    self.assertLessEqual(rules, set(report["passed"]))
                    self.assertIn("CLI096", report["unchecked"])
                    if sys.platform == "win32":
                        self.assertIn("VIS048", report["unchecked"])

    def test_effect_picker_restores_the_filter_with_an_explicit_header(self):
        for program, script in ((sys.executable, "mouse_demo.py"), ("node", "mouse-demo.mjs")):
            with self.subTest(kit=program):
                report = self.run_audit("--profile", "session", "--query", "o", "--at", "Acción", "--timeout", "15",
                                        "--", program, TESTS / script, env={"FIXED_HEADER": "1"})
                self.assertLessEqual({"CLI096", "VIS048"}, set(report["passed"]))


if __name__ == "__main__":
    unittest.main()
