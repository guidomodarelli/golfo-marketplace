"""El linter estático y los casos generados desde el esquema, con un CLI correcto y otro que rompe cada regla."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PROMPTS = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parents[6] / "golfo-cli/tools/cli-audit"
sys.path.insert(0, str(TOOLS))
from pty_harness import PTY_UNAVAILABLE_REASON

# El auditor mide pausas, y en Windows no puede saber si el programa todavía no tuvo su turno.
MAXIMUM_WORKERS = 2 if sys.platform == "win32" else 8

needs_pty = unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
needs_termios = unittest.skipIf(sys.platform == "win32", "las demos de esta prueba usan termios, señales o un shell de POSIX")

# Regla → (Node, Python) que la incumplen y su versión corregida.
CASES = {
    "LINT008": [
        ("a.py", "requests.post(address, json=data)", "requests.post(address, json=data, timeout=10)\nrequests.get(address, **options)"),
        ("a.py", "urllib.request.urlopen(request)", "urllib.request.urlopen(request, None, 5)"),
        ("a.mjs", "await fetch(address, { method: 'POST' });", "await fetch(address, { signal: AbortSignal.timeout(5000) });\nawait fetch(address, options);\nawait client.fetch(address);"),
        ("a.mjs", "await fetch(address);", "import { fetch } from './client.mjs';\nawait fetch(address);")],
    "LINT009": [
        ("a.py", "if os.environ.get('CI'):\n    pass", "if os.environ.get('CI', '').lower() in ('1', 'true'):\n    pass\nif os.environ.get('NO_COLOR'):\n    pass"),
        ("a.py", "is_color = bool(os.getenv('FORCE_COLOR'))", "is_color = os.getenv('FORCE_COLOR') not in (None, '', '0')"),
        ("a.py", "plain = 1 if 'CI' in os.environ else 0", "plain = 1 if 'NO_COLOR' in os.environ else 0"),
        ("a.mjs", "const isColor = Boolean(process.env.FORCE_COLOR);", "const isColor = isEnabled(process.env.FORCE_COLOR);"),
        ("a.mjs", "if (!process.env.CI) start();", "if (process.env.CI !== 'true') start();")],
    "LINT010": [
        ("a.py", "session = PromptSession()\nname = input('Nombre: ')", "session = PromptSession()\nname = session.text('Nombre', flag='--name')"),
        ("a.mjs", "const session = createPromptSession();\nrl.question('Nombre: ', save);", "const session = createPromptSession();\nawait session.text({ message: 'Nombre', flag: '--name' });")],
    "LINT011": [
        ("a.py", "for delay in DELAYS:\n    try:\n        requests.post(address, json=data, timeout=5)\n        break\n    except requests.Timeout:\n        time.sleep(delay)",
         "for delay in DELAYS:\n    try:\n        requests.post(address, json=data, timeout=5)\n        break\n    except requests.Timeout:\n        if find_order(reference): break\n        time.sleep(delay)\n"
         "for delay in DELAYS:\n    try:\n        requests.post(address, json=data, timeout=5)\n    except ConnectionRefusedError:\n        time.sleep(delay)\n"
         "for item in items:\n    try:\n        requests.post(address, json=item, timeout=5)\n    except requests.Timeout:\n        raise"),
        ("a.mjs", "for (const delay of DELAYS) {\n  try {\n    await fetch(address, { method: 'POST', signal });\n    break;\n  } catch {\n    await sleep(delay);\n  }\n}",
         "for (const delay of DELAYS) {\n  try {\n    await fetch(address, { method: 'POST', signal });\n    break;\n  } catch {\n    if (await findOrder(reference)) break;\n    await sleep(delay);\n  }\n}\n"
         "for (const delay of DELAYS) {\n  try {\n    await fetch(address, { signal });\n  } catch {\n    await sleep(delay);\n  }\n}\n"
         "for (const item of items) {\n  await fetch(address, { method: 'POST', signal }).catch(showError);\n}\n"
         "for (const item of items) {\n  await fetch(address, { method: 'POST', signal }).catch(() => { sleep(1); });\n}"),
        ("a.mjs", "for (const delay of DELAYS) {\n  try {\n    await fetch(address, { method: 'POST', signal });\n    break;\n  } catch ({ status }) {\n    await sleep(delay);\n  }\n}",
         "for (const delay of DELAYS) {\n  try {\n    await fetch(address, { method: 'POST', signal });\n    break;\n  } catch ({ status }) {\n    throw new Error(status);\n  }\n}")],
    "LINT012": [
        ("a.py", "try:\n    send()\nexcept requests.HTTPError as error:\n    fail(f'No pude crear el pedido: {error}')",
         "try:\n    send()\nexcept requests.HTTPError as error:\n    fail(f'No pude crear el pedido: HTTP {error.response.status_code}')\ntry:\n    load()\nexcept ValueError as error:\n    fail(str(error))"),
        ("a.py", "try:\n    send()\nexcept (urllib.error.URLError, ValueError) as error:\n    fail(str(error))",
         "try:\n    send()\nexcept (urllib.error.URLError, ValueError) as error:\n    raise ClientError('crear el pedido') from error")],
    "LINT014": [
        ("a.py", "name = questionary.text('Nombre').ask()\nrun(name)", "name = questionary.text('Nombre').ask()\nif name is None: stop()\nrun(name)"),
        ("a.mjs", "import * as p from '@clack/prompts';\nconst name = await p.text({ message: 'Nombre' });",
         "import * as p from '@clack/prompts';\nconst name = await p.text({ message: 'Nombre' });\nif (p.isCancel(name)) stop();")],
    "LINT001": [
        ("a.mjs", "const cli = defineCli({ params: { tag: text({}), extra: text({}) } });\nrun(({ values }) => values.tag + values.otra);",
         "const cli = defineCli({ params: { tag: text({}), dryRun: toggle({}) } });\nrun(({ values: { tag, dryRun } }) => tag + dryRun + Object.values(tag));"),
        ("a.py", "p.add_argument('--tag')\np.add_argument('--extra')\nargs = p.parse_args()\nprint(args.tag, args.otra)",
         "p.add_argument('--tag')\np.add_argument('--dry-run')\nargs = p.parse_args()\nprint(args.tag, args.dry_run)")],
    "LINT002": [
        ("a.mjs", "function publish() {\n  if (failed) process.exit(1);\n}", "main().then(code => { process.exit(code); });\nif (isMain) { process.exit(await main()); }"),
        ("a.mjs", "async function publish() {\n  process.exit(1);\n}", "async function main() {\n  if (failed) process.exit(1);\n}\nmain();"),
        ("a.mjs", "function main() {\n  function publish() {\n    process.exit(1);\n  }\n  publish();\n}", "function main() {\n  function publish() {\n    return 1;\n  }\n  for (const item of items) {\n    if (publish()) {\n      process.exit(1);\n    }\n  }\n}"),
        ("a.mjs", "const main = async () => {\n  items.forEach((item) => {\n    process.exit(1);\n  });\n};", "const main = async () => {\n  items.forEach((item) => {\n    send(item);\n  });\n  process.exit(1);\n};"),
        ("a.py", "def publish():\n    sys.exit(1)", "def main():\n    return 1\nif __name__ == '__main__':\n    sys.exit(main())"),
        ("a.py", "def main():\n    def stop():\n        sys.exit(1)", "def main():\n    if failed:\n        sys.exit(1)")],
    "LINT003": [
        ("a.mjs", "console.log(`[${step}/3] Publicando`);", "process.stderr.write(`[${step}/3] Publicando`);\nconsole.log(`${name}: ${total}`);"),
        ("a.py", "print('Uploading images...')", "print('Uploading images...', file=sys.stderr)\nprint('Nothing to upload')"),
        ("a.py", "print(f'✓ {name} publicado')", "print(f'✓ {name} publicado', file=sys.stderr)\nprint(f'{name}: {total}')")],
    "LINT004": [
        ("a.mjs", "log(`Reintento ${attempt} de 5`);", "log(`Reintento ${attempt} de ${MAXIMUM}`); // intento 2 de 5"),
        ("a.py", "log('intento {} de 5'.format(attempt))", "log(f'intento {attempt} de {MAXIMUM}')  # intento 2 de 5")],
    "LINT005": [
        ("a.mjs", "program.option('--path <p>', 'ruta');\nimport 'commander';\nrmSync(target, { recursive: true });",
         "program.option('--path <p>', 'ruta').option('--dry-run', 'plan');\nimport 'commander';\nrmSync(target, { recursive: true });"),
        ("a.py", "p.add_argument('--template')\na = p.parse_args()\nshutil.rmtree(a.template)",
         "p.add_argument('--template')\na = p.parse_args()\nprint(a.template)\nshutil.rmtree(tmp_directory)\nshutil.rmtree(tempfile.gettempdir())"),
        ("a.py", "p.add_argument('--path')\na = p.parse_args()\nshutil.rmtree(a.path)",
         "p.add_argument('--path')\np.add_argument('--force')\na = p.parse_args()\nif a.force: shutil.rmtree(a.path)")],
    "LINT006": [
        ("a.mjs", "await session.select({ message: '¿Dónde?', choices });", "await session.select({ message: '¿Dónde?', choices, flag: '--environment' });"),
        ("a.py", "name = input('¿Nombre? ')", "session.text('¿Nombre?', flag='--name')\nsession.select('¿Dónde?', choices, None, None, '--environment')")],
    "LINT007": [
        ("a.mjs", "createPromptSession({ navigationKeys: { menu: 'ctrl+m' } });", "createPromptSession({ navigationKeys: { back: 'ctrl+t', menu: 'ctrl+l' } });"),
        ("a.mjs", "const shortcuts = [{ keys: ['\\x08'], legend: ['Ctrl+H', 'historial'], action: open }];",
         "const shortcuts = [{ keys: ['f2', '\\x14'], action: open }];\nconst table = { keys: ['\\r'] };"),
        ("a.py", "PromptSession('demo', navigation_keys={'back': 'ctrl+j'})", "PromptSession('demo', navigation_keys={'back': 'ctrl+t'})"),
        ("a.py", "shortcuts = [Shortcut(('\\t',), toggle, ('Ctrl+I', 'info'))]", "shortcuts = [Shortcut(('f2', '\\x14'), toggle, ('F2', 'info'))]")],
}
# Su primer interruptor viene activo: la ayuda y el armador lo nombran con el flag que lo apaga.
NEGATED_CLI = '''
import sys
sys.path.insert(0, {package!r})
from cli_prompts import define_cli, run_cli, toggle
sys.exit(run_cli(define_cli(name="compilar", version="1.0.0", description="Compila.", examples=["compilar --no-cache"], params={{"cache": toggle(default=True, description="Usa la caché")}}),
        lambda context: None))
'''
BASIC_RULES = {"CLI009", "CLI010", "CLI057", "CLI058", "CLI059", "CLI060", "CLI070", "VIS001", "VIS002"}
# Un parser corriente: no conoce --no-input, `--site` es parte del nombre de `--site-id` y la variante elige qué hace con un error.
STRICT_CLI = '''
import json, sys
VARIANT, WIDE = {variant!r}, {wide!r}
KNOWN = ("--site", "--site-id", "--help", "--json", "--version")
FLAGS = [{{"flag": "--site", "type": "text", "required": True}}, {{"flag": "--site-id", "type": "text", "required": True}}]
arguments = sys.argv[1:]
if "--help" in arguments:
    if "--json" in arguments: print(json.dumps({{"name": "estricto", "version": "1.0.0", "json": True, "flags": FLAGS}}))
    else: print("estricto 1.0.0\\n  --site <valor>\\n  --site-id <valor>\\n  --version\\n  --help\\n  --json" + WIDE)
    sys.exit(0)
if "--version" in arguments: print("1.0.0"); sys.exit(0)
unknown = next((argument for argument in arguments if argument.startswith("--") and argument not in KNOWN), None)
problem = f"No conozco {{unknown}}. Mirá --help." if unknown else "Falta --site-id." if VARIANT == "prefijo" else "Faltan --site y --site-id."
if "--json" in arguments:
    if VARIANT == "sin-causa": print(json.dumps({{"ok": False}}))
    elif VARIANT == "no-json": print("roto")
    else: print(json.dumps({{"schemaVersion": 1, "ok": False, "error": {{"message": problem}}}}))
else: print(problem, file=sys.stderr)
sys.exit(1 if VARIANT == "codigo" and "--json" in arguments else 2)
'''
FAULTY_CLI = '''
import json, sys
flags = [{"flag": "--environment", "type": "choice", "required": True, "values": [{"value": "staging"}]}, {"flag": "--yes", "type": "toggle"}]
if "--json" in sys.argv and "--help" in sys.argv: print(json.dumps({"name": "roto", "version": "1.0.0", "flags": flags}))
elif "--help" in sys.argv: print("\\x1b[1muso\\x1b[0m: roto --environment <valor>")
elif "--version" in sys.argv: print("otra")
else: print("publicado")
'''


def run_tool(script, *arguments, env=None):
    result = subprocess.run([sys.executable, TOOLS / script, "--json", *arguments], capture_output=True, encoding="utf-8", timeout=60,
                            env={**os.environ, **(env or {})})
    return result.returncode, result.stdout and json.loads(result.stdout), result.stderr


class LintTest(unittest.TestCase):
    def lint(self, name, source):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / name
            path.write_text(source, encoding="utf-8")
            status, report, error = run_tool("lint.py", path)
            self.assertIn(status, (0, 1), error)
            self.assertEqual(status, int(bool(report["findings"])))
            return [(finding["rule"], finding["line"]) for finding in report["findings"]]

    def test_each_rule_rejects_the_fault_and_accepts_the_fix(self):
        for rule, samples in CASES.items():
            for name, faulty, fixed in samples:
                with self.subTest(rule=rule, file=name):
                    self.assertEqual({found for found, _ in self.lint(name, faulty)}, {rule})
                    self.assertEqual(self.lint(name, fixed), [])

    def test_an_exception_needs_a_reason(self):
        fault = "console.log('✓ listo');"
        self.assertEqual(self.lint("a.mjs", "// cli-lint: permitir LINT003 el aviso es el resultado\n" + fault), [])
        self.assertEqual(self.lint("a.mjs", "// cli-lint: permitir LINT003\n" + fault), [("LINT000", 1), ("LINT003", 2)])
        self.assertEqual(self.lint("a.py", "print('✓ listo')  # cli-lint: permitir LINT003 el aviso es el resultado"), [])

    def test_reads_regular_expressions_templates_and_comments_without_losing_the_line(self):
        source = "const quote = /[`'\"/]/g;\nconst text = `a ${list.map(item => `{${item}}`).join('')}\n`;\n/* console.log('✓')\n */\nconsole.log('✓ listo');"
        self.assertEqual(self.lint("a.mjs", source), [("LINT003", 6)])

    def test_braces_inside_an_interpolation_do_not_hide_the_rest_of_the_file(self):
        for inner in ("foo('{')", "foo(\"}\")", "/* { */ foo", "foo(/[{]/)", "{ a: { b: 1 } }.a", "foo(`${bar('{')}`)"):
            with self.subTest(inner=inner):
                self.assertEqual(self.lint("a.mjs", "const x = `${" + inner + "}`;\nconsole.log('✓ listo');"), [("LINT003", 2)])

    def test_a_deletion_can_be_the_first_token(self):
        for call in ("unlink(target);", "rmSync(target);"):
            self.assertEqual(self.lint("a.mjs", call + "\nimport 'commander';\nprogram.option('--path <p>', 'ruta');"), [("LINT005", 1)])

    def test_set_defaults_adds_attributes_that_are_not_flags(self):
        source = "p.add_argument('--tag')\np.set_defaults(func=run)\nargs = p.parse_args()\nargs.func(args.tag)"
        self.assertEqual(self.lint("a.py", source), [])
        self.assertEqual(self.lint("a.py", source.replace("args.func(", "args.otra(")), [("LINT001", 4)])

    def test_http_query_params_are_not_flag_definitions(self):
        http = "response = requests.get(url, params={'include_archived': 'false', 'page': 2}, timeout=5)\nprint(response)"
        self.assertEqual(self.lint("a.py", http), [])
        definition = "cli = build(params={'tag': text(), 'extra': text()})\nvalues = cli.parse()\nprint(values['tag'])"
        self.assertEqual(self.lint("a.py", definition), [("LINT001", 1)])

    def test_relates_files_and_reports_what_it_cannot_read(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "cli.mjs").write_text("export const cli = defineCli({ params: { tag: text({}) } });", encoding="utf-8")
            self.assertEqual(run_tool("lint.py", root)[0], 1)
            (root / "run.mjs").write_text("export const run = ({ tag }) => tag;", encoding="utf-8")
            (root / "deploy.go").write_text("package main", encoding="utf-8")
            status, report, _ = run_tool("lint.py", root)
            self.assertEqual((status, report["unchecked"]), (0, [str(root / "deploy.go")]))
            (root / "roto.py").write_text("def (", encoding="utf-8")
            self.assertEqual(run_tool("lint.py", root)[0], 2)
            self.assertEqual(run_tool("lint.py", root / "no-existe")[0], 2)

    def test_the_examples_comply(self):
        for example in (PROMPTS / "node/example.mjs", PROMPTS / "python/example.py"):
            status, report, error = run_tool("lint.py", example)
            self.assertEqual(status, 0, report or error)


@unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
class ContractTest(unittest.TestCase):
    def audit(self, *command):
        with tempfile.TemporaryDirectory() as directory:
            return run_tool("audit.py", "--all", "--", *command, env={"VIVID_LAUNCHER_CONFIG_DIR": directory})

    def test_both_examples_pass_and_fill_the_review(self):
        for command in (["node", PROMPTS / "node/example.mjs"], [sys.executable, PROMPTS / "python/example.py"]):
            with self.subTest(command=str(command[1])):
                status, report, error = self.audit(*command)
                self.assertEqual(status, 0, error or report["findings"])
                self.assertEqual([row["row"] for row in report["review"] if row["status"] == "passed"], ["R1", "R3", "R6", "R10"])
                self.assertTrue({"CLI009", "CLI063", "CLI064", "CLI065", "CLI066", "CLI067"} <= set(report["passed"]))

    def test_a_toggle_on_by_default_is_shown_with_the_flag_that_turns_it_off(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "compilar.py"
            path.write_text(NEGATED_CLI.format(package=str(PROMPTS / "python")), encoding="utf-8")
            status, report, error = self.audit(sys.executable, path)
            self.assertEqual(status, 0, error or report["findings"])
            self.assertTrue({"CLI057", "CLI063", "CLI064", "CLI065", "CLI066"} <= set(report["passed"]))

    def test_each_contract_fault_names_its_own_rule(self):
        cases = {"": set(), "prefijo": {"CLI060"}, "no-json": {"CLI009"}, "codigo": {"CLI010"}, "sin-causa": {"CLI070"}, "ancha": {"VIS002"}}
        with tempfile.TemporaryDirectory() as directory, ThreadPoolExecutor(len(cases)) as pool:
            def audit(variant):
                path = Path(directory) / f"estricto-{variant}.py"
                path.write_text(STRICT_CLI.format(variant=variant, wide="\\n" + "ayuda " * 20 if variant == "ancha" else ""), encoding="utf-8")
                return self.audit(sys.executable, path)
            for (variant, expected), (status, report, error) in zip(cases.items(), pool.map(audit, cases)):
                with self.subTest(variant=variant):
                    self.assertIn(status, (0, 1), error)
                    # El resto del contrato (preguntas, modo agente, ayuda) lo prueba test_audit_agents.
                    self.assertEqual({item["rule"] for item in report["findings"]} & BASIC_RULES, expected, report["findings"])

    def test_a_cli_that_ignores_its_schema_fails_each_case(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "roto.py"
            path.write_text(FAULTY_CLI, encoding="utf-8")
            status, report, error = self.audit(sys.executable, path)
            self.assertEqual(status, 1, error)
            self.assertTrue({"CLI010", "CLI057", "CLI058", "CLI059", "CLI060", "CLI061", "CLI062"} <= {item["rule"] for item in report["findings"]})
            self.assertEqual([row["row"] for row in report["review"] if row["status"] == "failed"], ["R1", "R3", "R6", "R10"])
            path.write_text("print('sin esquema')", encoding="utf-8")
            status, _, error = self.audit(sys.executable, path)
            self.assertEqual(status, 2)
            self.assertIn("--help --json", error)


if __name__ == "__main__":
    unittest.main()
