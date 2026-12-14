"""Exercise the CLI with a recording executable at the external Maestro boundary."""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from flow_output import Progress


class Terminal(io.StringIO):
    def isatty(self):
        return True


class FlowTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        executable = self.root / "maestro"
        executable.write_text("""#!/bin/sh
echo "$@" >> calls
echo private-diagnostic
case "$4" in *error.yaml) exit 7;; esac
""")
        executable.chmod(0o755)
        for name in ("ok", "error", "edge"):
            (self.root / f"{name}.yaml").touch()
        self.plan = {"Alta": [
            {"id": "happy", "name": "Alta válida", "file": "ok.yaml"},
            {"id": "duplicate", "name": "Duplicado", "file": "error.yaml"},
            {"id": "limit", "name": "Límite", "file": "edge.yaml", "needs": ["duplicate"]}],
            "Edición": [{"id": "edit", "name": "Editar", "file": "ok.yaml"}]}

    def invoke(self, *flags):
        (self.root / "plan.json").write_text(json.dumps(self.plan))
        return subprocess.run([sys.executable, str(SCRIPTS / "run_flows.py"), "plan.json",
                               "--json", *flags], cwd=self.root, capture_output=True, text=True,
                              env={**os.environ, "PATH": str(self.root) + os.pathsep + os.environ["PATH"],
                                   "TMPDIR": str(self.root)})

    def test_list_and_invalid_requests_never_touch_device(self):
        listed = self.invoke("--list")
        self.assertEqual(listed.returncode, 0)
        self.assertEqual(len(json.loads(listed.stdout)["cases"]), 4)
        self.assertIn("[limit]", listed.stderr)
        self.assertEqual(self.invoke("--case", "unknown", "--device", "test").returncode, 2)
        self.plan["Edición"][0]["id"] = "happy"
        self.assertEqual(self.invoke("--device", "test").returncode, 2)
        self.assertFalse((self.root / "calls").exists())

    def test_does_not_silently_drop_duplicate_groups(self):
        (self.root / "plan.json").write_text('{"Alta": [], "Alta": []}')
        result = subprocess.run([sys.executable, str(SCRIPTS / "run_flows.py"), "plan.json", "--list"],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("clave duplicada", result.stderr)

    def test_one_case_does_not_run_suite_dependencies(self):
        for identifier, filename in (("happy", "ok"), ("limit", "edge")):
            result = self.invoke("--case", identifier, "--device", "pixel")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["score"], "1/1 aprobados")
            self.assertEqual((self.root / "calls").read_text(), f"--device pixel test {filename}.yaml\n")
            (self.root / "calls").unlink()

    def test_selection_is_atomic_and_preserves_plan_order_without_repeating_cases(self):
        result = self.invoke("--device", "pixel", "--case", "happy", "--case", "unknown")
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.root / "calls").exists())
        result = self.invoke("--device", "pixel", "--case", "limit", "--case", "happy", "--case", "limit")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([case["id"] for case in json.loads(result.stdout)["cases"]], ["happy", "limit"])
        self.assertEqual((self.root / "calls").read_text().splitlines(),
                         ["--device pixel test ok.yaml", "--device pixel test edge.yaml"])

    def test_justified_blocker_only_applies_to_selected_prerequisites(self):
        self.plan["Alta"][2]["needs"] = {"duplicate": "entorno sin datos de prueba"}
        result = self.invoke("--device", "pixel", "--case", "limit", "--case", "duplicate")
        self.assertEqual(result.returncode, 1)
        blocked = json.loads(result.stdout)["cases"][1]
        self.assertEqual(blocked["state"], "blocked")
        self.assertIn("entorno sin datos de prueba", blocked["detail"])
        self.assertEqual(self.invoke("--device", "pixel", "--case", "limit").returncode, 0)

    def test_invalid_blockers_are_rejected_before_execution(self):
        for needs in ({"duplicate": " "}, {"edit": "posterior"}, {"limit": "ciclo"}):
            self.plan["Alta"][2]["needs"] = needs
            self.assertEqual(self.invoke("--device", "pixel").returncode, 2)
        self.assertFalse((self.root / "calls").exists())

    def test_partial_and_independent_groups(self):
        result = self.invoke("--device", "pixel")
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertEqual([case["state"] for case in report["cases"]],
                         ["passed", "failed", "blocked", "passed"])
        self.assertEqual([group["state"] for group in report["groups"]], ["partial", "passed"])
        self.assertNotIn("private-diagnostic", result.stdout + result.stderr)
        self.assertIn("código 7", result.stderr)
        self.assertIn("justificá cada bloqueo", result.stderr)
        self.assertNotIn("\033", result.stderr)
        self.assertLess(result.stderr.index("[edit]"), result.stderr.index("En curso"))

    def test_pending_never_counts_as_passed(self):
        self.plan = {"Red": [{"id": "off", "name": "Sin red", "pending": "Sin fixture"},
                             {"id": "retry", "name": "Reintento", "file": "missing.yaml"}]}
        result = self.invoke("--device", "test")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["state"], "pending")
        self.assertFalse((self.root / "calls").exists())

    def test_color_and_plain_terminal(self):
        for color in (True, False):
            terminal = Terminal()
            progress = Progress(terminal, {"TERM": "xterm", "WT_SESSION": "test",
                                           **({} if color else {"NO_COLOR": ""})})
            with progress.running("[1/1]", "Alta"):
                progress.status("passed", "Alta")
            self.assertEqual("\033" in terminal.getvalue(), color)
            self.assertIn("✅", terminal.getvalue())
