"""Lógica pura de `cli_prompts`: filtro, ventana, teclas, leyenda, ancho y capacidades (mismos casos que Node)."""

import io
import math
import os
import signal
import subprocess
import sys
import time
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "python"))

from cli_prompts import (  # noqa: E402
    Choice,
    MenuAction,
    MenuSection,
    Painter,
    PromptSession,
    PromptUnavailableError,
    agent_override_variable,
    choices_show_icons,
    describe_key,
    detect_color_depth,
    display_label,
    is_agent_session,
    layout_legend,
    legend_pairs,
    prompt_availability,
    rank_choices,
    split_keys,
    strip_ansi,
    truncate_to_width,
    visible_width,
    visible_window,
    window_size,
    windows_key,
)
from cli_prompts.action_menu import validate_sections  # noqa: E402

from cli_prompts.flow import Navigate, capture  # noqa: E402
from cli_prompts.prompts import ignore_interrupt  # noqa: E402


FLOOD = "import os, sys\ntry:\n  while True: os.kill(int(sys.argv[1]), 2)\nexcept OSError: pass"


@unittest.skipIf(sys.platform == "win32", "os.kill no manda SIGINT a un proceso de Windows")
class IgnoreInterruptTest(unittest.TestCase):
    def test_a_signal_that_arrives_during_the_change_prints_nothing(self):
        warnings, hook, handler = [], sys.unraisablehook, signal.signal(signal.SIGINT, lambda *_: None)
        sys.unraisablehook = lambda warning: warnings.append(str(warning.exc_value))
        flood = subprocess.Popen([sys.executable, "-c", FLOOD, str(os.getpid())])
        try:
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                signal.signal(signal.SIGINT, lambda *_: None)
                ignore_interrupt()
                self.assertIs(signal.getsignal(signal.SIGINT), signal.SIG_IGN)
        finally:
            flood.kill()
            flood.wait()
            sys.unraisablehook = hook
            signal.signal(signal.SIGINT, handler)
        self.assertEqual(warnings, [])


class CaptureTest(unittest.TestCase):
    def test_final_answers_are_written_once_to_the_supplied_stream(self):
        state = SimpleNamespace()
        output = []
        steps = iter(["AVD", "Borrar", Navigate(":atras"), "Arrancar", "revisión"])

        def next_step(answers):
            answer = next(steps, None)
            if isinstance(answer, Navigate):
                raise answer
            if answer and answer != "revisión":
                state.pending_summary = answer
            return answer

        self.assertEqual(capture(state, next_step, write=output.append), ["AVD", "Arrancar", "revisión"])
        self.assertEqual(output, ["AVD\nArrancar\n"])
        self.assertIsNone(state.history)
        self.assertFalse(state.navigable)


class FakeStream:
    def __init__(self, tty: bool):
        self.tty = tty

    def isatty(self) -> bool:
        return self.tty

    def write(self, text: str) -> None:
        pass

    def flush(self) -> None:
        pass


TERMINAL, PIPE = FakeStream(True), FakeStream(False)


class RankChoicesTest(unittest.TestCase):
    choices = [
        Choice("up", None, "levanta todo hasta el final"),
        Choice("status", None, "muestra el estado"),
        Choice("mexico", "🚨 México"),
        Choice("billing-test", None, "cobros en sandbox"),
        Choice("billing", None, "cobros y facturas"),
    ]

    def test_prefix_first_then_name_then_description(self):
        self.assertEqual(rank_choices(self.choices, "s"), [1, 3, 0, 4])

    def test_ignores_case_accents_and_color_escapes(self):
        painted = [Choice("prod", "\x1b[31m🚨 prod\x1b[0m"), Choice("mx", "México")]
        self.assertEqual(rank_choices(painted, "MEXICO"), [1])
        self.assertEqual(rank_choices(painted, "3"), [])

    def test_the_whole_word_goes_first_and_returns_all_without_query(self):
        self.assertEqual(rank_choices(self.choices, "bil"), [4, 3])
        self.assertEqual(rank_choices(self.choices, ""), [0, 1, 2, 3, 4])


class IconTest(unittest.TestCase):
    environments = [Choice("staging", icon="🧪"), Choice("produccion", "producción", icon="🚨")]

    def test_every_choice_has_an_icon_only_with_color(self):
        self.assertTrue(choices_show_icons(self.environments, True))
        self.assertFalse(choices_show_icons(self.environments, False))
        self.assertTrue(choices_show_icons(self.environments + [Choice("local")], True))
        self.assertEqual(display_label(Choice("local"), True), "🔹 local")
        self.assertFalse(choices_show_icons([], True))

    def test_icon_goes_next_to_the_word_without_variation_selector(self):
        self.assertEqual(display_label(self.environments[1], True), "🚨 producción")
        self.assertEqual(display_label(self.environments[1], False), "producción")
        self.assertEqual(display_label(Choice("alerta", icon="⚠️"), True), "⚠️ alerta")

    def test_filter_ignores_the_icon_and_width_counts_two_cells(self):
        self.assertEqual(rank_choices(self.environments, "prod"), [1])
        self.assertEqual(visible_width(display_label(Choice("mx", "México", icon="🇲🇽"), True)), 9)


class WindowTest(unittest.TestCase):
    def test_follows_the_cursor_and_sticks_to_the_edges(self):
        self.assertEqual(tuple(visible_window(0, 15, 8)), (0, 8, 0, 7))
        self.assertEqual(tuple(visible_window(6, 15, 8)), (2, 10, 2, 5))
        self.assertEqual(tuple(visible_window(14, 15, 8)), (7, 15, 7, 0))
        self.assertEqual(tuple(visible_window(2, 3, 8)), (0, 3, 0, 0))

    def test_size_comes_from_the_terminal_height(self):
        self.assertEqual(window_size([1] * 50, 34), 32, "dos filas son para los indicadores")
        self.assertEqual(window_size([1] * 10, 10), 10, "una lista que entra entera no los lleva")
        self.assertLess(window_size([1] * 50, 34, [0, 20]), 32, "los títulos ocupan filas")

    def test_zero_when_the_minimum_or_the_whole_list_do_not_fit(self):
        self.assertEqual(window_size([1] * 9, 4), 0)
        self.assertEqual(window_size([3] * 9, 5), 0, "cada opción ocupa tres filas")
        self.assertEqual(window_size([1, 1], 2), 2)
        self.assertEqual(window_size([1, 1], 1), 0)


class SearchKeyTest(unittest.TestCase):
    def test_the_search_key_can_change_but_never_take_a_used_one(self):
        from cli_prompts.flow import navigation_by_key, search_key
        navigation = navigation_by_key({"search": "ctrl+t"})
        self.assertEqual(search_key({"search": "ctrl+t"}, (), navigation), ("\x14", "Ctrl+T"))
        self.assertEqual(search_key(None, (), navigation), ("\x12", "Ctrl+R"))
        with self.assertRaisesRegex(TypeError, "ctrl\\+a ya tiene otra acción"):
            search_key({"search": "ctrl+a"}, (), navigation)


class KeysTest(unittest.TestCase):
    @unittest.skipIf(sys.platform == "win32", "Señales POSIX")
    def test_a_second_interrupt_does_not_break_the_cancellation(self):
        import signal

        class InterruptedWhileClosing(PromptSession):
            def __exit__(self, *failure):
                os.kill(os.getpid(), signal.SIGINT)
                return super().__exit__(*failure)

        previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, previous)
        output = io.StringIO()
        with self.assertRaises(SystemExit) as caught, InterruptedWhileClosing("demo", no_input=True, output_stream=output, environment={}):
            os.kill(os.getpid(), signal.SIGINT)
            signal.pause()
        self.assertEqual(caught.exception.code, 130)
        self.assertEqual(output.getvalue().count("Cancelado"), 1)

    @unittest.skipIf(sys.platform == "win32", "Configuración de TTY POSIX")
    def test_keyboard_reads_interrupt_as_a_key_when_the_signal_is_ignored(self):
        import queue
        import signal
        import termios
        from cli_prompts.keyboard import Keyboard
        master, slave = os.openpty()
        self.addCleanup(os.close, master)
        previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
        self.addCleanup(signal.signal, signal.SIGINT, previous)
        received = queue.Queue()
        with os.fdopen(slave, "r") as stream:
            keyboard = Keyboard(received.put, input_stream=stream)
            keyboard.start()
            try:
                self.assertFalse(termios.tcgetattr(slave)[3] & termios.ISIG)
                os.write(master, b"\x03")
                self.assertEqual(received.get(timeout=2).name, "interrupt")
            finally:
                keyboard.stop()

    @unittest.skipIf(sys.platform == "win32", "Configuración de TTY POSIX")
    def test_keyboard_keeps_pending_frames_on_interrupt_and_restores_terminal(self):
        import termios
        from cli_prompts.keyboard import Keyboard
        if not hasattr(termios, "NOFLSH"):
            self.skipTest("La terminal no ofrece NOFLSH")
        import signal
        # Un proceso en segundo plano hereda SIGINT ignorada, y ahí el kit lee Ctrl+C como tecla, sin NOFLSH.
        previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, previous)
        master, slave = os.openpty()
        self.addCleanup(os.close, master)
        with os.fdopen(slave, "r") as stream:
            before = termios.tcgetattr(slave)
            keyboard = Keyboard(lambda key: None, input_stream=stream)
            try:
                keyboard.start()
                self.assertTrue(termios.tcgetattr(slave)[3] & termios.NOFLSH)
            finally:
                keyboard.stop()
            self.assertEqual(termios.tcgetattr(slave), before)

    def test_splits_several_keys_and_names_them(self):
        keys, rest = split_keys("\x1b[Bab\r")
        self.assertEqual([key.name for key in keys], ["down", "character", "character", "enter"])
        self.assertEqual(rest, "")

    def test_f2_variants(self):
        for sequence in ("\x1bOQ", "\x1b[12~", "\x1b[[B"):
            self.assertEqual(split_keys(sequence)[0][0].name, "f2")
        self.assertEqual(describe_key("\x1b[1;2Q").name, "shift+f2")

    def test_split_shortcuts_preserve_filter(self):
        for pair in ("\x1bOR\x1bOS", "\x1b[13~\x1b[14~", "\x1b[[C\x1b[[D"):
            keys, rest = split_keys("a" + pair[:-1])
            tail, _ = split_keys(rest + pair[-1] + "b")
            self.assertEqual([key.text or key.name for key in keys + tail], ["a", "f3", "f4", "b"])

    def test_picker_keys_across_windows_and_split_vt_sequences(self):
        for code, sequence, name in [("W", "\x1b[1;2S", "shift+f4"), ("_", "\x1b[1;5Q", "ctrl+f2"), ("a", "\x1b[1;5S", "ctrl+f4")]:
            _, rest = split_keys(sequence[:-1])
            self.assertEqual(split_keys(rest + sequence[-1])[0][0].name, name)
            self.assertEqual(windows_key("\x00", code).name, name)

    def test_incomplete_sequence_waits_for_the_next_read(self):
        keys, rest = split_keys("a\x1b[")
        self.assertEqual([key.text for key in keys], ["a"])
        self.assertEqual(rest, "\x1b[")
        self.assertEqual(split_keys(rest + "A")[0][0].name, "up")

    def test_lone_escape_is_delivered_on_flush(self):
        self.assertEqual(split_keys("\x1b")[0], [])
        self.assertEqual(split_keys("\x1b", flush=True)[0][0].name, "escape")

    def test_controls_and_printable_text(self):
        self.assertEqual(describe_key("\x03").name, "interrupt")
        self.assertEqual(describe_key("\x7f").name, "backspace")
        self.assertEqual(describe_key("\b").name, "deleteWord")
        self.assertEqual(describe_key(" ").text, " ")
        self.assertEqual(describe_key("ñ").text, "ñ")
        self.assertEqual(describe_key("\x1b[3~").text, "")
        self.assertEqual(describe_key("\x02").name, "unknown")

    def test_windows_extended_keys(self):
        self.assertEqual(windows_key("\xe0", "H").name, "up")
        self.assertEqual(windows_key("\xe0", "P").name, "down")
        self.assertEqual(windows_key("\x00", "<").name, "f2")
        self.assertEqual(windows_key("\x00", "=").name, describe_key("\x1bOR").name)
        self.assertEqual(windows_key("\x00", ">").name, describe_key("\x1bOS").name)
        self.assertEqual(windows_key("\x00", "U").name, "shift+f2")
        self.assertEqual(windows_key("\x00", "D").name, "unknown")


class LegendTest(unittest.TestCase):
    def test_only_the_keys_of_the_widget_and_state(self):
        self.assertEqual(legend_pairs("select"), [("↑/↓", "mover"), ("Enter", "elegir")])
        self.assertEqual(legend_pairs("multiselect", query="bi", shortcuts=[("F2", "acento")]), [
            ("↑/↓", "mover"), ("Espacio", "marcar"), ("Enter", "confirmar"), ("Backspace", "borrar"),
            ("Esc", "limpiar"), ("F2", "acento"),
        ])
        self.assertEqual(legend_pairs("text"), [("Enter", "confirmar")])
        self.assertEqual(legend_pairs("other"), [("Enter", "confirmar"), ("Esc", "volver a la lista")])
        self.assertEqual(legend_pairs("confirm", default_yes=True), [("s", "sí"), ("n", "no"), ("Enter", "sí")])

    def test_plain_form(self):
        self.assertEqual(layout_legend([("Espacio", "marcar"), ("Enter", "confirmar")], 80),
                         ["[Espacio] marcar   [Enter] confirmar"])

    def test_narrow_terminal_breaks_between_pairs(self):
        lines = layout_legend(legend_pairs("multiselect", query="x"), 36)
        self.assertEqual(len(lines), 5)
        for key, label in legend_pairs("multiselect", query="x"):
            self.assertTrue(any(f"[{key}] {label}" in line for line in lines))

    def test_measures_chips_without_escapes(self):
        painter = Painter(24)
        line = layout_legend([("Enter", "confirmar")], 80, painter.key, painter.muted)[0]
        self.assertEqual(strip_ansi(line), " Enter  confirmar")


class WidthTest(unittest.TestCase):
    def test_emoji_counts_two_cells_and_escapes_zero(self):
        self.assertEqual(visible_width("\x1b[31m🚨 prod\x1b[0m"), 7)
        self.assertEqual(visible_width("❯ ◉ México"), 10)

    def test_truncates_without_splitting_and_closes_color(self):
        cut = truncate_to_width("\x1b[32mabcdef\x1b[0m", 4)
        self.assertEqual(strip_ansi(cut), "abc…")
        self.assertIn("\x1b[0m", cut)
        self.assertEqual(truncate_to_width("corto", 10), "corto")
        self.assertEqual(strip_ansi(truncate_to_width("🚨🚨🚨", 4)), "🚨…")


class CapabilitiesTest(unittest.TestCase):
    def test_agent_detection_and_override(self):
        self.assertEqual(agent_override_variable("release-status"), "RELEASE_STATUS_AGENT")
        self.assertTrue(is_agent_session("demo", {"CLAUDECODE": "1"}))
        self.assertTrue(is_agent_session("demo", {"CODEX_THREAD_ID": "abc"}))
        self.assertFalse(is_agent_session("demo", {"CLAUDECODE": "1", "DEMO_AGENT": "0"}))
        self.assertTrue(is_agent_session("demo", {"DEMO_AGENT": "true"}))
        self.assertFalse(is_agent_session("demo", {}))

    def test_prompt_availability(self):
        def ask(no_input=False, input_stream=TERMINAL, output_stream=TERMINAL, environment=None):
            return prompt_availability("demo", no_input, input_stream, output_stream, environment or {})
        self.assertEqual(tuple(ask()), (True, None))
        self.assertEqual(ask(no_input=True).reason, "no-input")
        self.assertEqual(ask(input_stream=PIPE).reason, "not-a-terminal")
        self.assertEqual(ask(output_stream=PIPE).reason, "not-a-terminal")
        self.assertEqual(ask(environment={"CI": "true"}).reason, "ci")
        self.assertTrue(ask(environment={"CI": "false"}).allowed)
        self.assertEqual(ask(environment={"TERM": "dumb"}).reason, "dumb-terminal")
        self.assertEqual(ask(environment={"AI_AGENT": "claude-code"}).reason, "agent")

    def test_color_depth_order(self):
        truecolor = {"COLORTERM": "truecolor"}
        self.assertEqual(detect_color_depth(TERMINAL, "demo", truecolor), 24)
        self.assertEqual(detect_color_depth(TERMINAL, "demo", {"NO_COLOR": "1", "FORCE_COLOR": "3"}), 1)
        self.assertEqual(detect_color_depth(TERMINAL, "demo", {"NO_COLOR": "", **truecolor}), 24)
        self.assertEqual(detect_color_depth(TERMINAL, "demo", {"FORCE_COLOR": "0"}), 1)
        self.assertEqual(detect_color_depth(PIPE, "demo", {"FORCE_COLOR": "2"}), 8)
        self.assertEqual(detect_color_depth(TERMINAL, "demo", {"CI": "1"}), 1)
        self.assertEqual(detect_color_depth(TERMINAL, "demo", {"CLAUDECODE": "1", "FORCE_COLOR": "3"}), 1)

    def test_without_terminal_every_prompt_raises_with_the_flag(self):
        session = PromptSession("demo", no_input=True, input_stream=TERMINAL, output_stream=TERMINAL, environment={})
        self.assertEqual(session.mode, "none")
        self.assertEqual(session.blocker_description, "se pasó --no-input")
        with self.assertRaises(PromptUnavailableError) as raised:
            session.select("¿Entorno?", [Choice("a")], flag="--environment")
        self.assertEqual(raised.exception.flag, "--environment")
        self.assertIn("pasá --environment", str(raised.exception))
        session.close()


class ActionMenuTest(unittest.TestCase):
    def test_two_actions_of_a_section_cannot_share_a_value(self):
        actions = [MenuAction("buscar", "Buscar A", searches=[Choice("a")]), MenuAction("buscar", "Buscar B", searches=[Choice("b")])]
        with self.assertRaisesRegex(ValueError, "«buscar» se repite"):
            validate_sections([MenuSection("Recursos", actions)])
        validate_sections([MenuSection(f"Sección {index}", [action]) for index, action in enumerate(actions)])


if __name__ == "__main__":
    unittest.main()
