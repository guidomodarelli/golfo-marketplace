"""`CLI146`: Ctrl+Break y el comando equivalente en una consola de Windows. Los perfiles de teclas usan los mismos casos que Linux."""

from pathlib import Path
import sys
import unittest

from test_lint import PROMPTS, TOOLS, needs_pty, run_tool

sys.path.insert(0, str(TOOLS))
from outcome import pasted_arguments, shown_text, shows

DEMO = Path(__file__).resolve().parent / "windows_demo.py"
SESSION = ("--profile", "session", "--at", "¿Publico?")
EQUIVALENT = ("--profile", "equivalent", "--answer", "--at", "¿Publico?")
KITS = ([sys.executable, PROMPTS / "python/example.py"], ["node", PROMPTS / "node/example.mjs"])
HARD_VALUES = ("Ana's María & Cía", 'dijo "hola mundo" ya', "US$HOME y `a", "@equipo", "C:\\con espacio\\")


class PastedArgumentsTest(unittest.TestCase):
    def test_each_shell_takes_its_own_command(self):
        both = '  tool --a "x y"\r\n'
        apart = '$ en PowerShell:\r\n  tool --% --a "\\"x\\""\r\n\r\n$ en cmd:\r\n  tool --a "\\"x\\""\r\n'
        for text, shell, expected in ((both, "cmd", '--a "x y"'), (both, "powershell", '--a "x y"'), (apart, "cmd", '--a "\\"x\\""'),
                                      (apart, "powershell", '--% --a "\\"x\\""'), ("nada", "cmd", ""),
                                      ("  tool --a literal\\\r\n", "cmd", "--a literal\\"), ("  tool --a literal\\\r\n", "powershell", "--a literal\\"),
                                      ("  tool --a x \\\r\n    --b y\\\r\n", "cmd", "--a x --b y\\")):
            with self.subTest(text=text, shell=shell):
                self.assertEqual(pasted_arguments(text, shell), expected)


class PastedOutputTest(unittest.TestCase):
    """La salida repetida tiene que traer los mismos caracteres. Solo el corte de los renglones puede cambiar."""

    def test_only_the_line_breaks_may_differ(self):
        for seen, output, is_equal in (
                ('{"message":"Ana Maria"}\r\n', '{"message":"Ana Maria"}\n', True), ('{"message":"Ana Maria"}', '{"message":"AnaMaria"}', False),
                ("Ana  Maria", "Ana Maria", False), ("AnaMaria", "Ana Maria", False), ("日本", "韓国", False), ("María", "Mara", False),
                ("Ana\x1b[2X\x1b[2CMaria", "Ana  Maria", True), ("Ana Ma\r\nria", "Ana Maria", True), ("Ana\r\nMaria", "Ana Maria", True),
                ("\x1b[32m✓\x1b[m Uno\r\n\x1b[32m✓\x1b[m Dos", "Uno\nDos\n", True), ("Uno\r\nDos", "Uno\nTres\n", False),
                ("name\tvalue\r\n", "name\tvalue\n", True), ("name\x1b[4Cvalue", "name\tvalue\n", True), ("namevalue", "name\tvalue\n", False),
                ("Uno\r\nDos", "Dos\nUno\n", False), ("Uno\r\n", "Uno\nUno\n", False), ("Uno\r\nUno\r\n", "Uno\nUno\n", True),
                ("✓ listo", "\x1b[32m✓\x1b[m listo\n", True)):
            with self.subTest(seen=seen, output=output):
                self.assertEqual(shows(shown_text(seen), output), is_equal)


@unittest.skipUnless(sys.platform == "win32", "Ctrl+Break, PowerShell y cmd son de Windows")
@needs_pty
class WindowsAuditTest(unittest.TestCase):
    def check(self, arguments, command, broken, **environment):
        status, report, error = run_tool("audit.py", *arguments, "--timeout", "20", "--", *command, env=environment)
        self.assertIn(status, (0, 1), error)
        self.assertEqual({finding["rule"] for finding in report["findings"]}, set(broken), report["findings"])
        if not broken:
            self.assertIn("CLI146", report["passed"])

    def test_break_cancels_and_restores_the_terminal(self):
        for fault, broken in (("", ()), ("break", {"CLI146", "VIS003"})):
            with self.subTest(fault=fault):
                self.check(SESSION, [sys.executable, DEMO], broken, WINDOWS_DEMO_FAULT=fault)

    def test_the_printed_command_runs_in_both_shells(self):
        for fault, message, broken in (("", "Ana's María & Cía", ()), ("simples", "Ana María", {"CLI146"}), ("incompleto", "Ana María", {"CLI109"}),
                                       ("espacios", "Ana  María", {"CLI146"}), ("alfabeto", "日本", {"CLI146"})):
            with self.subTest(fault=fault):
                self.check(EQUIVALENT, [sys.executable, DEMO], broken, WINDOWS_DEMO_FAULT=fault, WINDOWS_DEMO_MESSAGE=message)

    def test_both_kits_cancel_with_break(self):
        for kit in KITS:
            with self.subTest(kit=kit[0]):
                self.check(("--profile", "session", "--query", "o", "--at", "¿A qué entorno"), kit, (), PROMPTS_DEMO_AGENT="0")

    def test_both_kits_print_a_command_for_each_shell(self):
        token = PROMPTS / "tests/definition-cases.json"  # cualquier archivo sirve: la demo no usa el secreto
        for kit in KITS:
            for value in HARD_VALUES:
                with self.subTest(kit=kit[0], value=value):
                    given = ("--environment", "staging", "--services", "api", "--tag", "beta", "--message", value, "--token-file", token)
                    self.check(("--profile", "equivalent", "--answer", "--at", "¿Publico"), [*kit, *given], (), PROMPTS_DEMO_AGENT="0", PROMPTS_DEMO_STEP_MS="1")


if __name__ == "__main__":
    unittest.main()
