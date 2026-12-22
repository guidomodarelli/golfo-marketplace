"""Menú de acciones, búsqueda en todo y redimensionado del encabezado: los dos kits muestran lo mismo en una PTY."""
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

from test_pty import PROMPTS_DIRECTORY, PTY_UNAVAILABLE_REASON, PtyProcess, environment
from pty_harness import ScreenEmulator

COMMANDS = {"node": ["node", "tests/menu-demo.mjs"], "python": [sys.executable, "tests/menu_demo.py"]}
SEARCH_KEY = "\x12"
CLEAR_LINE = "\x15"
# El nombre cambia de color y de forma con la animación: se compara todo lo demás.
WORDMARK = re.compile("[\u2580-\u259f\U0001fb00-\U0001fb3b]")
SETTLE_SECONDS = 0.7


class NavigationCase(unittest.TestCase):
    def start(self, name, rows=40, columns=100, **variables):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        defaults = {"VIVID_LAUNCHER_CONFIG_DIR": directory.name, "VIVID_BACKGROUND": "dark"}
        env = environment(MENU_DEMO_AGENT="0", XDG_CONFIG_HOME=directory.name,
                          PYTHONPATH=str(Path(PROMPTS_DIRECTORY) / "python"), **{**defaults, **variables})
        process = PtyProcess(COMMANDS[name], env=env, cwd=PROMPTS_DIRECTORY, rows=rows, columns=columns)
        self.addCleanup(process.close)
        process.expect("¿Qué querés hacer?")
        return process

    def each(self, **options):
        for name in COMMANDS:
            with self.subTest(kit=name):
                yield self.start(name, **options)


@unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
class ActionMenuTest(NavigationCase):
    def test_the_search_lists_every_action_by_section_and_task(self):
        for process in self.each():
            process.expect("Buscar en todo")
            process.send(SEARCH_KEY)
            screen = process.screen()
            self.assertIn("── Recursos\n  ── Crear\n❯ ➕ Crear recurso", screen)
            self.assertIn("Buscar recursos › Por código", screen)
            self.assertIn("\n\n── Accesos\n  ── Crear\n", screen)
            self.assertNotIn("Ctrl+R", screen, "buscar dentro de la búsqueda no lleva a ningún lado")

    def test_the_filter_keeps_both_levels_and_finds_initials_and_typos(self):
        for process in self.each():
            process.send(SEARCH_KEY, "recurso")
            self.assertRegex(process.screen(), r"── Recursos\n  ── Crear\n❯ ➕ Crear recurso\n  ── Consultar")
            process.send(CLEAR_LINE, "vdr")
            self.assertRegex(process.screen(), r"── Accesos\n  ── Consultar\n❯ 🔹 Ver documentación del recurso")
            process.send(CLEAR_LINE, "crera")
            self.assertRegex(process.screen(), r"── ¿Quisiste decir\?\n❯ ➕ Crear recurso")

    def test_escape_returns_to_the_sections_and_a_submenu_answers_with_its_path(self):
        for process in self.each():
            process.send(SEARCH_KEY, "zz", "escape", "escape")
            self.assertIn("❯ 🔹 Recursos", process.screen())
            process.send("enter", "buscar", "enter", "enter")
            process.expect("✓ ¿Qué querés hacer? › Buscar recursos › Por código")
            self.assertIn("? Nombre", process.screen())

    def test_the_search_opens_from_a_question_only_before_typing(self):
        for process in self.each():
            process.send("enter", "enter")
            process.expect("Ctrl+R")
            process.send("a")
            self.assertNotIn("Ctrl+R", process.screen())
            process.send(SEARCH_KEY)
            self.assertIn("? Nombre: a▏\n\n Enter", process.screen())
            process.send(CLEAR_LINE, SEARCH_KEY, "mexico", "enter", "Ana", "enter")
            self.assertEqual(process.wait(), 0)
            self.assertIn('RESULTADO ["dar", "Ana"]', process.visible)

    def test_the_last_choice_goes_first_among_equals_and_is_not_readable_in_the_file(self):
        with tempfile.TemporaryDirectory() as directory:
            for name in COMMANDS:
                with self.subTest(kit=name):
                    variables = {"VIVID_LAUNCHER_CONFIG_DIR": directory, "GOLFO_LAUNCHER_READ_ONLY": "0"}
                    process = self.start(name, **variables)
                    process.send(SEARCH_KEY, "por nombre", "enter", "Ana", "enter")
                    self.assertEqual(process.wait(), 0)
                    process = self.start(name, **variables)
                    process.send(SEARCH_KEY, "por")
                    self.assertIn("❯ 🔹 Buscar recursos › Por nombre", process.screen())
                    saved = "".join(path.read_text(encoding="utf-8") for path in Path(directory).rglob("*.json"))
                    self.assertIn("recentChoices", saved)
                    self.assertNotIn("nombre", saved)

    def test_a_field_fits_in_a_short_terminal(self):
        for process in self.each(rows=8, columns=40):
            process.send("enter", "enter")
            self.assertIn("? Nombre: ▏", process.screen())

    def test_a_long_question_keeps_what_is_written_in_view(self):
        for process in self.each(rows=20, columns=30):
            process.send("enter", "enter", "abcdefghijklmnopqrstuvwxyz0123456789")
            process.expect("9▏")
            lines = process.screen().splitlines()
            start = next(index for index, line in enumerate(lines) if line.startswith("? Nombre:"))
            self.assertIn("abcdefghijklmnopqrstuvwxyz0123456789▏", "".join(lines[start:start + 2]))

    def test_the_numbered_menu_of_a_tiny_terminal_can_go_back(self):
        for process in self.each(rows=3, columns=80):
            process.expect("Número [1-2]")
            process.send("1", "enter")
            process.expect("5) 🔹 Volver atrás")
            process.send("5", "enter")
            position = process.expect("Volver atrás\r\n")
            process.expect("Número [1-2]", after=position)

    def test_the_numbered_menu_can_go_back(self):
        for process in self.each(NO_COLOR="1"):
            process.send("1", "enter")
            process.expect("5) Volver atrás")
            process.send("5", "enter", "2", "enter", "1", "enter")
            process.expect("Nombre")
            process.send("Ana", "enter")
            self.assertEqual(process.wait(), 0)
            self.assertIn('RESULTADO ["dar", "Ana"]', process.visible)
            self.assertNotIn("\x1b", process.raw)


FRAME_START, FRAME_END = "\x1b[?2026h", "\x1b[?2026l"


@unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
class ResponsiveTest(NavigationCase):
    SIZES = [(50, 200), (14, 40), (8, 30), (30, 54), (6, 20), (40, 100), (16, 120), (24, 33), (24, 80)]
    WITH_HEADER = {(50, 200), (30, 54), (40, 100), (24, 80)}

    def view_after(self, process, rows, columns):
        """Lo que se ve si la terminal conserva solo lo escrito desde el cambio: el redibujo tiene que estar completo."""
        mark = len(process.raw)
        process.resize(rows=rows, columns=columns)
        time.sleep(SETTLE_SECONDS)
        # La animación escribe en cualquier momento: se descarta el cuadro que quedó cortado en cada punta.
        raw = process.raw
        if raw.rfind(FRAME_START, 0, mark) > raw.rfind(FRAME_END, 0, mark):
            mark = raw.index(FRAME_END, mark - len(FRAME_END)) + len(FRAME_END)
        end = raw.rfind(FRAME_START) if raw.rfind(FRAME_START) > raw.rfind(FRAME_END) else len(raw)
        view = ScreenEmulator(rows, columns).feed(raw[mark:end]).viewport()
        return "\n".join(WORDMARK.sub("#", line).rstrip() for line in view.splitlines())

    def test_the_header_and_the_menu_follow_the_window(self):
        views = {}
        for name in COMMANDS:
            process = self.start(name, rows=24, columns=80)
            process.send(SEARCH_KEY)
            views[name] = [self.view_after(process, *size) for size in self.SIZES]
        self.assertEqual(*views.values())
        for (rows, columns), view in zip(self.SIZES, views["node"]):
            with self.subTest(rows=rows, columns=columns):
                lines = view.splitlines()
                self.assertLessEqual(len(lines), rows)
                self.assertTrue(all(len(line) <= columns for line in lines))
                self.assertEqual(view.count("❯"), 1)
                self.assertEqual(view.count("Buscar en todo"), 1)
                self.assertEqual("Ctrl+P" in view, (rows, columns) in self.WITH_HEADER)

    def test_a_picker_closes_without_room_and_the_question_stays(self):
        for process in self.each(rows=30, columns=90):
            process.send("\x10")
            self.assertIn("╭─", process.screen())
            self.assertNotIn("╭─", self.view_after(process, 10, 40))
            view = self.view_after(process, 30, 90)
            self.assertIn("Ctrl+P", view)
            self.assertNotIn("╭─", view)
            self.assertEqual(view.count("❯"), 1)

    def test_a_drag_ends_in_the_final_size(self):
        for process in self.each(rows=40, columns=120):
            for columns in range(118, 60, -4):
                process.resize(rows=40, columns=columns)
                time.sleep(0.02)
            view = self.view_after(process, 40, 60)
            self.assertTrue(all(len(line) <= 60 for line in view.splitlines()))
            self.assertIn("Ctrl+P", view)


@unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
class BackgroundTest(NavigationCase):
    def test_the_header_asks_for_the_background_and_adapts(self):
        for process in self.each(VIVID_BACKGROUND=""):
            process.expect("Recursos")
            self.assertIn("\x1b]11;?\x07", process.raw)
            mark = len(process.raw)
            process.send("\x1b]11;rgb:ffff/ffff/ffff\x1b\\", pause=0.4)
            self.assertIn("\x1b[38;2;", process.raw[mark:])
            colors = [tuple(map(int, color)) for color in re.findall(r"38;2;(\d+);(\d+);(\d+)m\x1b\[48;2;[\d;]+m▀", process.raw[mark:])][-20:]
            self.assertTrue(colors and all(min(color) < 160 for color in colors), "el nombre sigue claro sobre blanco")
            # La respuesta no se escribe en la pregunta ni filtra la lista.
            self.assertNotIn("rgb", process.screen())
            self.assertNotIn(" › ", process.screen())


if __name__ == "__main__":
    unittest.main()
