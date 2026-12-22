"""El puente para un CLI con `argparse`: esquema, errores del parser y un solo documento por corrida."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PROMPTS = Path(__file__).resolve().parents[1]
AUDIT = Path(__file__).resolve().parents[5] / "tools/cli-audit/audit.py"
sys.path.insert(0, str(PROMPTS / "python"))

from cli_prompts import AgentArgumentParser, CommandResult, ParserExit, argparse_schema  # noqa: E402

CLI = '''
import argparse, sys
from cli_prompts import AgentArgumentParser, argparse_schema, run_argparse

parser = AgentArgumentParser(prog="cupones", description="Administra cupones.")
parser.add_argument("--version", action="version", version="2.0.0")
parser.add_argument("--json", action="store_true", help="un documento en stdout")
parser.add_argument("--no-input", action="store_true", help="no preguntar")
parser.add_argument("--site", choices=["BR", "AR"], required=True, help="país")
parser.add_argument("--range", nargs=2, metavar=("DESDE", "HASTA"), help="fechas")
parser.add_argument("--limit", type=int, default=10, help="cantidad (%(default)s)")
parser.add_argument("--mode", default="ok", help=argparse.SUPPRESS)

def run(arguments, result):
    if arguments.mode == "shown":
        result.show_error("El cupón 12 ya venció.", "expired", info_command="cupones --help")
        return 1
    if arguments.mode == "silent":
        return 3
    if arguments.mode == "crash":
        raise RuntimeError("sin conexión con token=abc123")
    result.data = {"site": arguments.site}

sys.exit(run_argparse(parser, run, schema=argparse_schema(parser, version="2.0.0")))
'''


def parser_with(*definitions, **options):
    parser = AgentArgumentParser(prog="tool", **options)
    for names, properties in definitions:
        parser.add_argument(*names, **properties)
    return parser


class SchemaTest(unittest.TestCase):
    def test_describes_each_flag_from_the_parser(self):
        parser = parser_with((("file",), {}), (("-s", "--site"), {"choices": ["BR", "AR"], "help": "país"}), (("--zone",), {"action": "append", "choices": ["n", "s"]}),
                             (("--limit",), {"type": int, "default": 5, "help": "hasta %(default)s"}), (("--force",), {"action": "store_true"}),
                             (("--city",), {}), (("--reason",), {}), (("--hidden",), {"help": argparse.SUPPRESS}), (("--json",), {"action": "store_true"}))
        document = argparse_schema(parser, version="1.0.0", required={"--site": True, "--reason": {"--site": "BR"}}, values={"--city": ["rio", "cba"]})
        flags = {flag["flag"]: flag for flag in document["flags"]}
        self.assertEqual(list(flags), ["file", "--site", "--zone", "--limit", "--force", "--city", "--reason"])
        self.assertEqual(flags["file"], {"flag": "file", "type": "text", "description": "", "required": True, "positional": True})
        self.assertEqual(flags["--site"], {"flag": "--site", "type": "choice", "short": "-s", "description": "país", "required": True,
                                           "values": [{"value": "BR"}, {"value": "AR"}]})
        self.assertEqual((flags["--zone"]["type"], flags["--force"]["type"], flags["--city"]["type"]), ("many", "toggle", "choice"))
        self.assertEqual((flags["--limit"]["type"], flags["--limit"]["default"], flags["--limit"]["description"]), ("number", "5", "hasta 5"))
        self.assertEqual((flags["--reason"]["required"], flags["--reason"]["when"]), (True, {"--site": ["BR"]}))
        self.assertTrue(document["json"])

    def test_an_inverse_toggle_is_not_on_by_default(self):
        parser = parser_with((("--no-cache",), {"action": "store_false", "dest": "cache"}), (("--force",), {"action": "store_true"}),
                             (("--color",), {"action": argparse.BooleanOptionalAction, "default": True}))
        self.assertEqual([(flag["flag"], flag["default"]) for flag in argparse_schema(parser, version="1.0.0")["flags"]],
                         [("--no-cache", False), ("--force", False), ("--color", True)])

    def test_describes_subcommands_once_and_rejects_unknown_names(self):
        parser = AgentArgumentParser(prog="tool")
        commands = parser.add_subparsers(dest="command")
        commands.add_parser("create", aliases=["new"], help="Crea.").add_argument("--name", required=True)
        commands.add_parser("list", help="Lista.")
        document = argparse_schema(parser, version="1.0.0")
        self.assertEqual([(entry["name"], entry["description"], len(entry["flags"])) for entry in document["commands"]], [("create", "Crea.", 1), ("list", "Lista.", 0)])
        with self.assertRaisesRegex(ValueError, "no tiene --otro"):
            argparse_schema(parser, version="1.0.0", required={"--otro": True})


class ParserTest(unittest.TestCase):
    def test_translates_each_error_with_its_code(self):
        parser = parser_with((("-s", "--site"), {"choices": ["BR", "AR"], "required": True}), (("--id",), {"required": True}), (("--count",), {"type": int}),
                             (("--range",), {"nargs": 5}), (("--token",), {}))
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--all", action="store_true")
        group.add_argument("--one", action="store_true")
        valid = ["--site", "BR", "--id", "1"]
        for arguments, code, message in (
                ([], "missing_flags", "Faltan --site y --id."), (["--site", "BR"], "missing_flags", "Falta --id."),
                (["--sitio", "BR"], "unknown_flag", "No existe --sitio."),
                (["--site", "CL", "--id", "1"], "invalid_value", "--site: «CL» no es válido. Usá BR, AR."),
                ([*valid, "--count", "dos"], "invalid_value", "--count: el valor no es del tipo esperado (int)."),
                ([*valid, "--range", "1"], "missing_value", "--range necesita 5 valores."), ([*valid, "--token"], "missing_value", "--token necesita un valor."),
                ([*valid, "--all", "--one"], "conflict", "--one no va junto con --all."),
                ([*valid, "--tok=secreto"], "unknown_flag", "No existe --tok."), ([*valid, "secreto"], "unexpected_argument", "Sobra un valor sin flag.")):
            with self.subTest(arguments=arguments), self.assertRaises(ParserExit) as caught:
                parser.parse_args(arguments)
            self.assertEqual((caught.exception.code, caught.exception.error_code, caught.exception.message), (2, code, message))

    def test_the_retry_command_completes_what_was_given_without_repeating_a_free_value(self):
        parser = AgentArgumentParser(prog="tool")
        create = parser.add_subparsers(dest="command").add_parser("create")
        for names, properties in ((("--site",), {"choices": ["BR", "AR"], "required": True}), (("--name",), {"required": True}), (("--token",), {}),
                                  (("--zone",), {"choices": ["n", "s"], "required": True}), (("--yes",), {"action": "store_true"})):
            create.add_argument(*names, **properties)
        for arguments, expected in ((["create", "--site", "BR", "--token", "abc123", "--yes"], "tool create --site BR --token <valor> --yes --name <name> --zone <n|s>"),
                                    (["create", "--token=abc123", "--zone=n"], "tool create --token <valor> --zone n --site <BR|AR> --name <name>")):
            with self.subTest(arguments=arguments), self.assertRaises(ParserExit) as caught:
                parser.parse_args(arguments)
            self.assertEqual(caught.exception.details["retry_command"], expected)

    def test_the_retry_command_keeps_the_subcommand_after_global_options(self):
        parser = AgentArgumentParser(prog="tool")
        parser.add_argument("--region", choices=["us", "eu"])
        parser.add_argument("--profile")
        parser.add_argument("--verbose", action="store_true")
        parser.add_argument("--range", nargs=2)
        parser.add_subparsers(dest="command").add_parser("deploy").add_argument("--token", required=True)
        for given, shown in ((["--region", "us"], "--region us"), (["--verbose"], "--verbose"), (["--range", "1", "2"], "--range <valor> <valor>"),
                             (["--profile", "deploy"], "--profile <valor>"), (["--region=eu"], "--region eu")):
            with self.subTest(given=given), self.assertRaises(ParserExit) as caught:
                parser.parse_args([*given, "deploy"])
            self.assertEqual(caught.exception.details["retry_command"], f"tool {shown} deploy --token <token>")

    def test_the_retry_command_keeps_compact_short_options(self):
        parser = AgentArgumentParser(prog="tool")
        parser.add_argument("-v", action="count")
        parser.add_argument("-q", action="store_true")
        parser.add_argument("-k", "--key")
        parser.add_argument("-z", choices=["n", "s"])
        parser.add_argument("--token", required=True)
        for given, shown in ((["-vv"], "-vv"), (["-vq"], "-vq"), (["-vkabc123"], "-vk <valor>"), (["-vk", "abc123"], "-vk <valor>"), (["-qzn"], "-qz n")):
            with self.subTest(given=given), self.assertRaises(ParserExit) as caught:
                parser.parse_args(given)
            self.assertEqual(caught.exception.details["retry_command"], f"tool {shown} --token <token>")

    def test_an_error_does_not_reach_the_next_action(self):
        first = CommandResult()
        first.error = {"code": "expired", "message": "Venció."}
        self.assertNotIn("Venció", json.dumps(CommandResult().document(1), ensure_ascii=False))


class RunTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.script = Path(directory.name) / "cupones.py"
        self.script.write_text(CLI, encoding="utf-8")
        self.environment = dict(os.environ, PYTHONPATH=str(PROMPTS / "python"), PYTHONIOENCODING="utf-8")

    def run_cli(self, *arguments):
        result = subprocess.run([sys.executable, self.script, *arguments], env=self.environment, capture_output=True, encoding="utf-8", timeout=30)
        return result.returncode, result.stdout, result.stderr

    def document(self, *arguments):
        status, output, _ = self.run_cli("--json", *arguments)
        return status, json.loads(output)

    def test_every_run_gives_one_document_with_the_cause(self):
        self.assertEqual(self.document("--site", "BR"), (0, {"ok": True, "data": {"site": "BR"}, "warnings": []}))
        status, parser_error = self.document("--site", "BR", "--range", "hoy")
        self.assertEqual((status, parser_error["error"]), (2, {"code": "missing_value", "message": "--range necesita 2 valores.", "flag": "--range"}))
        status, shown = self.document("--site", "BR", "--mode", "shown")
        self.assertEqual((status, shown["error"]), (1, {"code": "expired", "message": "El cupón 12 ya venció.", "info_command": "cupones --help"}))
        status, silent = self.document("--site", "BR", "--mode", "silent")
        self.assertEqual((status, silent["error"]["message"]), (3, "La acción terminó con código 3 sin informar la causa."))
        status, crash = self.document("--site", "BR", "--mode", "crash")
        self.assertEqual((status, crash["error"]["message"]), (1, "Falló sin un motivo previsto (RuntimeError): sin conexión con token=••••••"))

    def test_without_json_errors_go_to_stderr(self):
        status, output, error = self.run_cli("--site", "CL")
        self.assertEqual((status, output), (2, ""))
        self.assertRegex(error, r"^usage: cupones [\s\S]*error: --site: «CL» no es válido\. Usá BR, AR\.\n$")

    def test_without_json_missing_flags_show_the_retry_command(self):
        status, _, error = self.run_cli()
        self.assertEqual(status, 2)
        self.assertRegex(error, r"\nReintentá: cupones --site <BR\|AR>\n$")

    def test_the_auditor_finds_positionals_in_the_help(self):
        positionals = ('parser.add_argument("file", help="archivo")\nparser.add_argument("zone", choices=["norte", "sur"])\n'
                       'parser.add_argument("output", metavar="DESTINO", nargs="?")\n'
                       'parser.add_argument("--no-cache", action="store_false", dest="cache", help="sin caché")\n'
                       'parser.add_argument("--color", action=argparse.BooleanOptionalAction, default=True, help="con color")\n')
        self.script.write_text(CLI.replace('parser.add_argument("--version"', positionals + 'parser.add_argument("--version"'), encoding="utf-8")
        _, schema, _ = self.run_cli("--help", "--json")
        self.assertEqual([flag["flag"] for flag in json.loads(schema)["flags"] if flag.get("positional")], ["file", "zone", "DESTINO"])
        self.test_the_schema_drives_the_auditor()

    def test_the_schema_drives_the_auditor(self):
        result = subprocess.run([sys.executable, AUDIT, "--all", "--json", "--", sys.executable, self.script], env=self.environment, capture_output=True, encoding="utf-8", timeout=120)
        report = json.loads(result.stdout)
        # Un CLI con argparse no pregunta lo que falta y su ayuda trae ejemplos y códigos solo si se escriben en `epilog`.
        self.assertEqual({finding["rule"] for finding in report["findings"]}, {"CLI062", "CLI110"}, report["findings"])
        self.assertTrue({"CLI009", "CLI057", "CLI059", "CLI060", "CLI061", "CLI067", "CLI070"} <= set(report["passed"]))


if __name__ == "__main__":
    unittest.main()
