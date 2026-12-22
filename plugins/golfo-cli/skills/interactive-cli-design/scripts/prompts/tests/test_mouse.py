"""Mouse, títulos de grupo y teclas de navegación, con las mismas acciones contra los dos kits."""
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

from test_pty import PROMPTS_DIRECTORY, PTY_UNAVAILABLE_REASON, PtyProcess, environment

sys.path.insert(0, str(Path(PROMPTS_DIRECTORY) / "python"))
COMMANDS = {"node": ["node", "tests/mouse-demo.mjs"], "python": [sys.executable, "tests/mouse_demo.py"]}
MOUSE_ON, MOUSE_OFF = "\x1b[?1006h\x1b[?1000h", "\x1b[?1000l\x1b[?1006l"
WHEEL_DOWN = "\x1b[<65;1;1M"


@unittest.skipIf(PTY_UNAVAILABLE_REASON or sys.platform == "win32", PTY_UNAVAILABLE_REASON or "el kit no toma el mouse en Windows")
class MouseTest(unittest.TestCase):
    def start(self, command, rows=40, **variables):
        env = environment(MOUSE_DEMO_AGENT="0", PYTHONPATH=str(Path(PROMPTS_DIRECTORY) / "python"), **variables)
        process = PtyProcess(command, env=env, cwd=PROMPTS_DIRECTORY, rows=rows, columns=100)
        self.addCleanup(process.close)
        process.expect("elegir")
        return process

    def each(self, **variables):
        return (self.start(command, **variables) for command in COMMANDS.values())

    def test_click_chooses_marks_and_confirms(self):
        for header in ("0", "1"):
            for process in self.each(FIXED_HEADER=header):
                process.click("── Cambiar")  # un título no es una opción
                self.assertIn("❯ 🔹 crear", process.screen())
                process.click("renombrar")
                process.expect("Zonas")
                process.click("sur")
                process.expect("1 marcada")
                process.click("este")
                process.expect("2 marcadas")
                process.click("sur")
                process.expect("1 marcada")
                process.send("enter")
                process.expect("¿Borrar todo?")
                process.click("✅ sí")
                self.assertIn("❯ ✅ sí", process.screen(), "el primer clic en algo destructivo solo mueve el foco")
                process.click("✅ sí")
                process.expect("¿Crear otra?")
                process.click("❌ no")
                self.assertEqual(process.wait(), 0)
                self.assertIn(json.dumps(["renombrar", ["este"], True, False], separators=(",", ":")), process.visible)
                self.assertEqual(process.raw.count(MOUSE_ON), process.raw.count(MOUSE_OFF))

    def test_click_reaches_the_navigation_options_of_a_capture(self):
        for command in (["node", "tests/flow.mjs", "http://127.0.0.1:9"], [sys.executable, "tests/flow.py", "http://127.0.0.1:9"]):
            env = environment(DEMO_AGENT="0", PYTHONPATH=str(Path(PROMPTS_DIRECTORY) / "python"))
            process = PtyProcess(command, env=env, cwd=PROMPTS_DIRECTORY, rows=40, columns=100)
            self.addCleanup(process.close)
            process.expect("Sección")
            process.click("Borrar")
            process.expect("Código")
            process.type_text("123")
            process.send("enter")
            process.expect("Revisar")
            process.type_text("zzz")  # sin resultados, las opciones fijas siguen a la vista y se pueden elegir
            process.click("\uf060  Volver atrás")  # la leyenda también lo nombra
            self.assertIn("Código", process.screen())
            self.assertNotIn("Revisar", process.screen())

    def test_wheel_moves_the_focus_and_ctrl_c_releases_the_mouse(self):
        for process in self.each():
            process.send(WHEEL_DOWN, WHEEL_DOWN)
            self.assertIn("❯ 🔹 importar", process.screen())
            process.send("ctrl_c")
            self.assertEqual(process.wait(), 130)
            self.assertGreater(process.raw.rindex(MOUSE_OFF), process.raw.rindex(MOUSE_ON))

    def test_mouse_can_be_turned_off(self):
        for process in self.each(PROMPT_MOUSE="0"):
            self.assertNotIn(MOUSE_ON, process.raw)
            process.send("down", "enter")
            process.expect("Zonas")

    def test_group_titles_are_not_choices_and_follow_the_filter_and_the_window(self):
        for process in self.each():
            lines = process.screen().splitlines()
            title = lines.index("── Cambiar")
            self.assertEqual(lines[title - 1], "")
            self.assertIn("renombrar", lines[title + 1])
            process.send("down", "down", "down")
            self.assertIn("❯ 🔹 renombrar", process.screen())
            process.type_text("cop")
            self.assertEqual(process.screen().count("──"), 1)
            self.assertRegex(process.screen(), r"── Crear\n❯ 🔹 copiar")
        for process in self.each(rows=10):
            self.assertRegex(process.screen(), r"1/6.*\n── Crear")
            process.send("end")
            self.assertRegex(process.screen(), r"↑ \d más\n── Cambiar")
            self.assertIn("❯ 🔹 borrar", process.screen())

    def test_group_titles_keep_the_numbering_without_color(self):
        outputs = []
        for command in COMMANDS.values():
            env = environment(MOUSE_DEMO_AGENT="0", NO_COLOR="1", PYTHONPATH=str(Path(PROMPTS_DIRECTORY) / "python"))
            process = PtyProcess(command, env=env, cwd=PROMPTS_DIRECTORY)
            self.addCleanup(process.close)
            process.expect("[1-6]")
            self.assertIn("── Cambiar\n  4) renombrar", process.screen())
            self.assertNotIn("\x1b", process.raw)
            outputs.append(process.screen())
        self.assertEqual(*outputs)


class NavigationKeysTest(unittest.TestCase):
    """Los dos kits aceptan y rechazan las mismas teclas con el mismo motivo."""

    CASES = [{}, {"back": "ctrl+t"}, {"back": "ctrl+t", "menu": "ctrl+t"}, {"menu": "ctrl+m"}, {"menu": "ctrl+j"}, {"menu": "ctrl+i"},
             {"menu": "ctrl+h"}, {"menu": "ctrl+["}, {"menu": "ctrl+c"}, {"menu": "ctrl+z"}, {"menu": "ctrl+\\"}, {"menu": "ctrl+u"},
             {"menu": "ctrl+e"}, {"menu": "f9"}, {"salir": "ctrl+t"}]

    def test_both_kits_agree(self):
        from cli_prompts.flow import navigation_by_key
        from cli_prompts.prompts import Shortcut
        script = """import { navigationByKey } from './node/flow.mjs';
          const taken = [{ keys: ['ctrl+e'] }];
          console.log(JSON.stringify(JSON.parse(process.argv[1]).map(keys => {
            try { return [...navigationByKey(keys, taken)].map(([sequence, { key, value }]) => [sequence, key, value]); }
            catch (error) { return error.message; }
          })));"""
        node = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", script, json.dumps(self.CASES)],
                                                  cwd=PROMPTS_DIRECTORY, encoding="utf-8"))
        results = []
        for keys in self.CASES:
            try:
                results.append([[sequence, key, command.value] for sequence, (key, command) in
                                navigation_by_key(keys, [Shortcut(("ctrl+e",), print)]).items()])
            except TypeError as error:
                results.append(str(error).replace("navigation_keys", "navigationKeys").replace("control_sequence", "controlSequence"))
        self.assertEqual(results, node)
        self.assertEqual([type(result) for result in results[:2]], [list, list])
        self.assertTrue(all(isinstance(result, str) for result in results[2:]), results)


@unittest.skipIf(sys.platform == "win32", "la consola de Windows no usa IXON")
class FlowControlTest(unittest.TestCase):
    def test_ctrl_s_and_ctrl_q_reach_the_reader(self):
        import pty
        import termios
        from cli_prompts.terminal_keyboard import SequenceReader
        for key in ("\x13", "\x11"):
            master, slave = pty.openpty()
            arrived, keys = threading.Event(), []
            with os.fdopen(slave, "r") as terminal:
                reader = SequenceReader(lambda sequence: (keys.append(sequence), arrived.set()), input_stream=terminal)
                reader.start()
                deadline = time.monotonic() + 5
                # Escribir después del cambio de modo: antes, la terminal ya habría tomado el byte.
                while termios.tcgetattr(terminal)[0] & termios.IXON and time.monotonic() < deadline:
                    time.sleep(0.01)
                os.write(master, key.encode())
                arrived.wait(5)
                reader.stop()
            os.close(master)
            self.assertEqual(keys, [key], "la terminal tomó la tecla como control de flujo")


if __name__ == "__main__":
    unittest.main()
