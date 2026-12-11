"""Prueba el linter distribuido por ambos plugins con capturas y CLIs reales."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[6]
ENGINEERING = ROOT / "golfo-engineering"
PROMPTS = Path(__file__).resolve().parents[1]
AUDIT = Path("tools/cli-audit/audit.py")
LAUNCHER = ENGINEERING / "skills/vivid-visual-output/scripts/launcher"


class AuditTest(unittest.TestCase):
    def run_audit(self, *args, status=0, plugin="golfo-cli"):
        result = subprocess.run([sys.executable, ROOT / plugin / AUDIT, "--json", *args],
                                env=dict(os.environ, PROMPTS_DEMO_AGENT="0", PROMPTS_DEMO_STEP_MS="100"),
                                timeout=18, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_capture_points_to_wrong_row_suggests_replacement_and_hides_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "screen"
            snapshot.write_text("Elegí\r\n❯ [x] confidencial\r\n  [ ] segunda", encoding="utf-8")
            report = self.run_audit("--profile", "checklist", "--capture", snapshot, status=1)
            finding = next(item for item in report["findings"] if item["rule"] == "CLI001")
            self.assertEqual((finding["row"], finding["actual"]), (2, "[x]"))
            self.assertIn("◉", finding["fix"])
            self.assertIn("CLI005", report["unchecked"])
            self.assertNotIn("confidencial", json.dumps(report))

    def test_capture_ignores_previous_question_and_checks_current_focus_color(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "list"
            old = "1 marcada\r\n\x1b[31m❯ ◉ vieja\x1b[0m" + "\r\n" * 10
            prompt = "\x1b[36m0 marcadas\x1b[0m\r\n"
            footer = " ◯ nueva\r\n↑/↓ mover Espacio marcar Enter confirmar"
            snapshot.write_text(old + prompt + "\x1b[32m❯\x1b[0m" + footer, encoding="utf-8")
            self.run_audit("--profile", "checklist", "--rows", "6", "--capture", snapshot)
            snapshot.write_text(prompt + "\x1b[31m❯\x1b[0m\r❯" + footer, encoding="utf-8")
            report = self.run_audit("--profile", "checklist", "--capture", snapshot, status=1)
            self.assertEqual([item["rule"] for item in report["findings"]], ["VIS010"])

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_scrolling_a_mark_out_of_view_preserves_the_total(self):
        steps = ["--step", "¿A qué entorno", "enter", "--step", "¿Qué servicios", "space"]
        for index in range(1, 5):
            steps.extend(["--step", f"{index}/12", "down"])
        report = self.run_audit("--profile", "checklist", *steps, "--at", "5/12",
                                "--", "node", PROMPTS / "node/example.mjs")
        self.assertIn("CLI006", report["passed"])

    def test_plain_checklist_accepts_ascii_and_rejects_ansi(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "list"
            snapshot.write_text("[x] lista", encoding="utf-8")
            self.run_audit("--profile", "no-color", "--capture", snapshot)
            snapshot.write_text("\x1b[31m[x] lista", encoding="utf-8")
            result = self.run_audit("--profile", "no-color", "--capture", snapshot, status=1)
            self.assertEqual(result["findings"][0]["rule"], "VIS001")

    def test_pipe_and_json_do_not_confuse_text_and_machine_output(self):
        for profile, code, rule in [("pipe", "print('\\x1b[31mtexto')", "VIS001"),
                                    ("pipe", "print('ñ' * 42)", "VIS002"),
                                    ("json", "print('progreso {}')", "CLI009"),
                                    ("json", "raise SystemExit(2)", "CLI010")]:
            report = self.run_audit("--profile", profile, "--columns", "40", "--", sys.executable, "-c", code, status=1)
            self.assertIn(rule, [item["rule"] for item in report["findings"]])
        self.run_audit("--profile", "json", "--", sys.executable, "-c", "print('{}')")

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_live_checklist_and_header(self):
        report = self.run_audit("--profile", "checklist", "--step", "¿A qué entorno", "enter", "--at", "¿Qué servicios",
                                "--", sys.executable, PROMPTS / "python/example.py")
        self.assertIn("CLI007", report["passed"])
        for profile in ("prompt256", "launcher"):
            report = self.run_audit("--profile", profile, "--at", "¿En qué entorno", "--", "node", LAUNCHER / "demo.mjs",
                                    "--fast", plugin="golfo-engineering")
            self.assertIn("CLI008", report["passed"])
            if profile == "launcher":
                self.assertIn("VIS009", report["passed"])

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_search_gallery_without_dispatching_letters_as_shortcuts(self):
        sys.path.insert(0, str(ENGINEERING / AUDIT.parent))
        from pty_harness import PtyProcess
        for program, script in [("node", "gallery.mjs"), (sys.executable, "gallery.py")]:
            with tempfile.TemporaryDirectory() as directory:
                choice = Path(directory) / "chosen.json"
                process = PtyProcess([program, str(LAUNCHER / script), "--name", "demo", "--output", str(choice)])
                try:
                    process.expect("siguiente")
                    process.send("m", "/", "q")
                    process.expect("Buscar / q")
                    process.send("backspace", "escaner")
                    process.expect("1 resultados")
                    process.send("enter", "e")
                    self.assertEqual(process.wait(), 0)
                    self.assertEqual(json.loads(choice.read_text())["effect"], "escaner")
                finally:
                    process.close()
