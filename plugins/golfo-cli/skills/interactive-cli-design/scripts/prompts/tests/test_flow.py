"""Misma secuencia de captura y solicitudes observadas en los dos runtimes."""
import json
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from test_pty import PROMPTS_DIRECTORY, PTY_UNAVAILABLE_REASON, PtyProcess, environment
from pty_harness import ScreenEmulator


@unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
class FlowTest(unittest.TestCase):
    def setUp(self):
        requests = self.requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                requests.append((self.command, self.path, self.headers.get("Authorization"),
                                 json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(403 if self.command == "DELETE" else 204)
                self.send_header("X-Request-ID", "demo-403")
                self.end_headers()

            do_DELETE = do_POST

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/demo"
        self.commands = [["node", "tests/flow.mjs", url], [sys.executable, "tests/flow.py", url]]

    def test_oversized(self):
        for command in self.commands:
            env = environment(DEMO_AGENT="0", PYTHONPATH=str(Path(PROMPTS_DIRECTORY) / "python"), LONG_OPTION="1")
            process = PtyProcess(command, env=env, cwd=PROMPTS_DIRECTORY, rows=15, columns=40)
            self.addCleanup(process.close)
            process.expect("Borrar")
            self.assertIn("2)", process.screen())

    def test_navigation_icons_and_keys(self):
        for command in self.commands:
            for nerd_font, back, menu in (("1", "\uf060", "\uf015"), ("0", "←", "⌂")):
                with self.subTest(command=command[0], nerd_font=nerd_font):
                    env = environment(DEMO_AGENT="0", NERD_FONT=nerd_font, PYTHONPATH=str(Path(PROMPTS_DIRECTORY) / "python"))
                    process = PtyProcess(command, env=env, cwd=PROMPTS_DIRECTORY, rows=40, columns=100)
                    self.addCleanup(process.close)
                    process.expect("Borrar")
                    process.send("enter", "123", "enter")
                    screen = process.screen()
                    self.assertRegex(screen, f"{back} +Volver atrás")
                    self.assertRegex(screen, f"{menu} +Volver al menú principal")
                    self.assertRegex(screen, r"Ctrl\+A +Volver atrás +Ctrl\+S +Volver al menú principal")

    def test_review(self):
        for command in self.commands:
            self.requests.clear()
            env = environment(DEMO_AGENT="0", PYTHONPATH=str(Path(PROMPTS_DIRECTORY) / "python"))
            process = PtyProcess(command, env=env, cwd=PROMPTS_DIRECTORY, rows=17, columns=46)
            self.addCleanup(process.close)
            process.expect("🗑️ Borrar")
            process.send("enter", "12")
            self.assertIn("Faltan tres dígitos", process.screen())
            process.send("3", "enter")
            self.assertIn("Volver atrás", process.screen())
            process.send("enter")
            self.assertIn("╭─", process.screen())
            border = next(line for line in process.screen().splitlines() if "╭─" in line)
            self.assertGreater(border.index("╭"), 3)
            self.assertLess(border.index("╮"), 42)
            self.assertIn("Sección", process.screen())
            snapshot = ScreenEmulator(17, 46).feed(process.raw)
            row, legend = next((index, line) for index, line in enumerate(snapshot.viewport().splitlines())
                               if "cerrar" in line and "│" in line)
            self.assertRegex(legend, r"Enter +/ +Esc +cerrar")
            self.assertRegex(snapshot.viewport().splitlines()[row - 1], r"│ +│")
            slash = legend.index("/", legend.index("Enter"))
            self.assertNotEqual(snapshot.screen[row][slash].style, snapshot.screen[row][legend.index("Enter")].style)
            for key in ("Enter", "Esc"):
                column = legend.index(key)
                style = snapshot.screen[row][column].style
                self.assertTrue(style[1] and style[2])
                self.assertEqual(snapshot.screen[row][column - 1].style, style)
                self.assertEqual(snapshot.screen[row][column + len(key)].style, style)
            process.send(*(["\x1b[6~"] * 8), pause=0.05)
            self.assertIn("Último dato", process.screen())
            process.send("escape")
            self.assertNotIn("╭─", process.screen())
            process.send("zzz", "down", "enter")
            self.assertNotIn("Código", process.screen())
            process.send("enter", "123", "enter", "\x01")
            self.assertEqual(process.screen().count("Código"), 1)
            self.assertNotIn("123", process.screen())
            self.assertEqual(process.screen().count("Sección"), 1)
            process.send("456", "enter", "\x13")
            self.assertEqual(process.screen().count("Sección"), 1)
            self.assertNotIn("Código", process.screen())
            process.send("down", "enter", "789", "enter", "down", "enter")
            self.assertIn("❯ ❌", process.screen())
            process.send("\x1b[D")
            self.assertIn("❯ ✅", process.screen())
            process.send("\x1b[C")
            self.assertIn("❯ ❌", process.screen())
            self.assertFalse(self.requests)
            process.send("enter")
            self.assertEqual(process.wait(), 0)
            self.assertFalse(self.requests)
            self.assertIn("789", process.screen())
            self.assertNotIn("Revisar", process.screen())
            plain = PtyProcess(command, env=dict(env, NO_COLOR="1"), cwd=PROMPTS_DIRECTORY)
            self.addCleanup(plain.close)
            plain.expect("Sección")
            plain.send("1", "enter", ":menu", "enter", "1", "enter", "123", "enter", "2", "enter")
            plain.expect("[S/n]")
            plain.send("enter")
            self.assertEqual(plain.wait(), 0)
            self.assertNotIn("\x1b", plain.raw)
            self.assertEqual(self.requests, [("POST", "/demo", "Bearer ficticio", {"code": "123"})])
            for action, flags, status in (("alta", [], 2), ("alta", ["--yes"], 0), ("baja", ["--yes"], 1)):
                result = subprocess.run([*command, action, "123", *flags], env=dict(env, DEMO_AGENT="1"),
                                        cwd=PROMPTS_DIRECTORY, capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertNotIn("ficticio", result.stderr)
                if status == 1:
                    self.assertIn("DELETE /demo 403 demo-403", result.stderr)
            self.assertEqual(self.requests[0], self.requests[1])
            self.assertEqual([request[0] for request in self.requests], ["POST", "POST", "DELETE"])
