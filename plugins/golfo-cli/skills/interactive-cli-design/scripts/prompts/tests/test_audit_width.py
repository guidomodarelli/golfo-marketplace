"""`VIS068`: el ancho calculado contra la posición del cursor que informa la terminal donde corre el auditor."""

import importlib.util
import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from test_lint import TOOLS, needs_pty

sys.path.insert(0, str(TOOLS))
from cells import glyphs, width
from pty_harness import ANSI_PATTERN, CURSOR_POSITION_REQUEST, PtyProcess

AUDIT = TOOLS / "audit.py"
KIT = Path(__file__).resolve().parents[6] / "golfo-engineering/skills/vivid-visual-output/scripts/terminal/kit.py"
TABLE = "🚀 Publicar   listo\n日本 Tokio    listo\n🇦🇷 Argentina  listo\n"
SAMPLES = ("Publicar", "🚀", "日本", "한", "🇦🇷🇧🇷", "👨‍👩‍👧", "👍🏽", "❤️", "⚠", "1️⃣", "é", "e\u0301", "\u1112\u1161\u11ab", "\ud558\u11ab", "\u1112\u1112\u1161", "\ud55c\u1161", "✓ ─ ❯", "कि")
# Un carácter de cada tipo: letra, marca, vocal que ocupa espacio, presentación, unión, tecla, tono, bandera, emoji y jamos L, V, T, LV y LVT.
PARTS = ("a", "\u0301", "\u093f", "\ufe0e", "\ufe0f", "\u200d", "\u20e3", "\U0001f3fd", "\U0001f1e6", "\U0001f680",
         "\u1112", "\u1161", "\u11ab", "\ud558", "\ud55c")
TMUX_TIMEOUT = 20
# La ConPTY no separa stdout: el informe va a un archivo desde adentro. El primer argumento es ese archivo.
TO_FILE = "import subprocess, sys; sys.exit(subprocess.run(sys.argv[2:], stdout=open(sys.argv[1], 'wb')).returncode)"
WITHOUT_TERMINAL = {"creationflags": subprocess.DETACHED_PROCESS} if sys.platform == "win32" else {"start_new_session": True}


class CalculatedWidthTest(unittest.TestCase):
    @unittest.skipUnless(KIT.is_file(), "el kit de terminal es de golfo-engineering")
    def test_the_audit_and_the_kit_measure_the_same(self):
        spec = importlib.util.spec_from_file_location("terminal_kit", KIT)
        kit = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = kit
        spec.loader.exec_module(kit)
        # Las combinaciones cubren cada regla de unión, también las que no deben unir.
        combined = map("".join, itertools.product(PARTS, repeat=3))
        for sample in (*SAMPLES, *combined):
            with self.subTest(sample=ascii(sample)):
                self.assertEqual(glyphs(sample), kit.graphemes(sample))
                self.assertEqual(width(sample), kit.visible_width(sample))


@needs_pty
class AnsweredWidthTest(unittest.TestCase):
    """La prueba hace de terminal: contesta cada pedido con el ancho que se le indica."""

    def audit(self, text, measure, columns=100):
        """Como una terminal, en el margen derecho el cursor no avanza."""
        with tempfile.TemporaryDirectory() as directory:
            capture, result = Path(directory) / "salida.txt", Path(directory) / "informe.json"
            capture.write_text(text, encoding="utf-8")
            audit = [sys.executable, str(AUDIT), "--json", "--profile", "width", "--capture", str(capture)]
            process = PtyProcess([sys.executable, "-c", TO_FILE, str(result), *audit], columns=columns)
            try:
                answered, deadline = 0, time.monotonic() + 15
                while process.is_running and time.monotonic() < deadline:
                    requests = process.raw.split(CURSOR_POSITION_REQUEST)[:-1]
                    for request in requests[answered:] if measure else ():
                        written = ANSI_PATTERN.sub("", request).rpartition("\r")[2]
                        process.send_text(f"\x1b[1;{min(measure(written) + 1, columns)}R", 0)
                        answered += 1
                    time.sleep(0.005)
                process.wait(1)
                self.assertEqual(process.input_mode(), process.initial_mode)
            finally:
                process.close()
            return json.loads(result.read_text(encoding="utf-8"))

    def test_a_terminal_that_agrees_passes(self):
        report = self.audit(TABLE, width)
        self.assertEqual(report["findings"], [])
        self.assertIn("VIS068", report["passed"])

    def test_a_narrow_terminal_is_not_measured_at_its_edge(self):
        for columns, rules in ((20, "passed"), (8, "passed"), (3, "unchecked")):
            with self.subTest(columns=columns):
                report = self.audit("🚀abcdefghijklmnopqr\n日本日本日本日本日本日本\n", width, columns)
                self.assertEqual(report["findings"], [])
                self.assertIn("VIS068", report[rules])

    def test_each_kind_of_glyph_with_another_width_is_reported(self):
        for row, glyph, code in ((1, "🚀", "U+1F680"), (2, "日", "U+65E5"), (3, "🇦🇷", "U+1F1E6 U+1F1F7")):
            with self.subTest(glyph=glyph):
                report = self.audit(TABLE, lambda text: width(text) - text.count(glyph))
                self.assertEqual([(finding["rule"], finding["row"]) for finding in report["findings"]], [("VIS068", row)])
                self.assertEqual(report["findings"][0]["actual"], f"{code} ocupa 1 y se calcularon 2")

    def test_a_silent_terminal_or_a_text_without_wide_glyphs_stays_unchecked(self):
        for text, measure in ((TABLE, None), ("✓ Publicación  lista\n", width)):
            with self.subTest(text=text):
                self.assertIn("VIS068", self.audit(text, measure)["unchecked"])

    def test_without_a_terminal_it_stays_unchecked(self):
        result = subprocess.run([sys.executable, AUDIT, "--json", "--profile", "width", "--", sys.executable, "-c", f"print({TABLE!r})"],
                                stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", timeout=30, **WITHOUT_TERMINAL,
                                env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("VIS068", json.loads(result.stdout)["unchecked"])


@unittest.skipUnless(shutil.which("tmux"), "falta tmux")
class RealWidthTest(unittest.TestCase):
    """tmux es una terminal de verdad: mide con sus propias tablas y contesta la posición del cursor."""

    def audit(self, text, columns=80):
        with tempfile.TemporaryDirectory() as directory:
            result, demo = Path(directory) / "informe.json", Path(directory) / "demo.py"
            demo.write_text(f"print({text!r})", encoding="utf-8")
            tmux = ["tmux", "-S", str(Path(directory) / "tmux"), "-f", os.devnull]
            line = f"'{sys.executable}' '{AUDIT}' --json --profile width -- '{sys.executable}' '{demo}' > '{result}.tmp'; mv '{result}.tmp' '{result}'"
            environment = {**os.environ, "LC_ALL": "C.UTF-8", "PYTHONIOENCODING": "utf-8"}
            subprocess.run([*tmux, "new-session", "-d", "-x", str(columns), "-y", "24", line], env=environment, check=True, timeout=TMUX_TIMEOUT)
            try:
                deadline = time.monotonic() + TMUX_TIMEOUT
                while not result.exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                return json.loads(result.read_text(encoding="utf-8"))
            finally:
                subprocess.run([*tmux, "kill-server"], capture_output=True, timeout=TMUX_TIMEOUT)

    def test_the_table_is_measured_in_a_real_terminal(self):
        for columns in (80, 20):
            with self.subTest(columns=columns):
                report = self.audit("🚀 Publicar   listo\n日本 Tokio    listo\n🚀abcdefghijklmnopqr\n", columns)
                self.assertEqual(report["findings"], [])
                self.assertIn("VIS068", report["passed"])


if __name__ == "__main__":
    unittest.main()
