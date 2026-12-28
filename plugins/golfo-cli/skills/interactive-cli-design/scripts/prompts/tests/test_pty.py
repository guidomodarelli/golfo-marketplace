"""Escenarios en una pseudoconsola real contra los dos ejemplos (Node y Python), con las mismas teclas.

Cubre F2 antes, durante y después de cada pregunta, filtro, ventana, mínimo del multiselect, «Otro…» con
validación, secreto, confirmación escribiendo el nombre, Ctrl+C (130), SIGTERM (143, POSIX), modo plano con menú
numerado y modo agente. Correr con `python -m unittest discover -s tests -p "test_*.py"` desde `scripts/prompts`.
"""

import base64
from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
import tempfile
import shutil
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../../tools/cli-audit"))
from pty_harness import PTY_UNAVAILABLE_REASON, PtyProcess, ScreenEmulator  # noqa: E402

PROMPTS_DIRECTORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEP_MS = "700"
CLEARED_VARIABLES = ("CI", "NO_COLOR", "FORCE_COLOR", "AI_AGENT", "CLAUDECODE", "CODEX_SESSION_ID", "CODEX_THREAD_ID",
                     "HERMES_AGENT", "PROMPTS_DEMO_AGENT", "TIEMPO_AGENT", "CODEX_CI")
VIOLET = "38;2;178;132;255"
ORANGE = "38;2;255;160;90"
SECRET = "abcd1234"

IMPLEMENTATIONS = {
    "node": ["node", os.path.join("node", "example.mjs")],
    "python": [sys.executable, os.path.join("python", "example.py")],
}


def environment(**overrides):
    env = {name: value for name, value in os.environ.items() if name not in CLEARED_VARIABLES}
    env.update(PROMPTS_DEMO_STEP_MS=STEP_MS, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    if sys.platform != "win32":
        env.update(TERM="xterm-256color", COLORTERM="truecolor", LANG="C.UTF-8", LC_ALL="C.UTF-8")
    env.update(overrides)
    return env


@unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
class PtyScenarios:
    """Mixin: cada subclase fija `command`."""

    command = None

    def start(self, columns=100, rows=40, **env_overrides) -> PtyProcess:
        process = PtyProcess(self.command, env=environment(**env_overrides), cwd=PROMPTS_DIRECTORY, rows=rows,
                             columns=columns)
        self.addCleanup(process.close)
        return process

    def test_help_stacks_flags_and_preserves_descriptions_in_a_narrow_console(self):
        for columns, color in [(40, False), (90, True)]:
            with self.subTest(columns=columns):
                env = environment(COLUMNS=str(columns), **({} if color else {"NO_COLOR": "1"}))
                process = PtyProcess([*self.command, "--help", *(["--no-input"] if color else [])], env=env,
                                     cwd=PROMPTS_DIRECTORY, rows=80, columns=columns)
                self.addCleanup(process.close)
                self.assertEqual(process.wait(), 0)
                self.assertNotIn("Armá tu comando", process.visible)
                self.assertIn("--token-file <ruta>", process.visible)
                self.assertIn("Archivo con el token de despliegue", process.visible)
                self.assertIn("-h, --help", process.visible)
                if color:
                    self.assertNotIn("Ctrl+E", process.visible)
                    self.assertNotIn("Ctrl+P", process.visible)
                    self.assertNotIn("Ctrl+F", process.visible)
                    self.assertIn("--tag <etiqueta>         Etiqueta de las imágenes.", process.visible)
                else:
                    self.assertNotIn("\x1b", process.raw)
                    self.assertIn("--tag <etiqueta>\n  Etiqueta de las imágenes.", process.visible.replace("\r", ""))
                    self.assertTrue(all(len(line.rstrip()) <= columns for line in process.visible.splitlines()))

    def test_token_file_diagnostics_remain_visible_without_questions(self):
        with tempfile.TemporaryDirectory() as directory:
            token_file = Path(directory) / "token"
            flags = ["--environment", "staging", "--services", "api", "--tag", "beta",
                     "--message", "demo", "--yes", "--token-file", str(token_file)]
            for token, diagnostic in [(None, "no pude leer --token-file"), ("r9V", "demasiado corto")]:
                with self.subTest(diagnostic=diagnostic):
                    if token:
                        token_file.write_text(token, encoding="utf-8")
                    process = PtyProcess([*self.command, *flags], env=environment(PROMPTS_DEMO_STEP_MS="10"),
                                         cwd=PROMPTS_DIRECTORY, rows=32, columns=100)
                    self.addCleanup(process.close)
                    self.assertEqual(process.wait(), 2)
                    # Con todo resuelto por flags no pregunta: un renglón de presentación, sin tomar la pantalla.
                    if sys.platform != "win32":
                        self.assertNotIn("\x1b[?1049h", process.raw)
                    self.assertIn(diagnostic, process.visible)
                    self.assertIn("--help", process.visible)
                    self.assertEqual(process.visible.count(diagnostic), 1)
                    self.assertNotIn("r9V", process.raw)
                    self.assertNotIn("Subir imágenes", process.visible)

    def test_full_flow_with_f2_before_during_and_after_each_question(self):
        process = self.start(NERD_FONT="1")
        time.sleep(0.25)
        process.send("f2")  # durante el primer paso, antes de toda pregunta
        process.expect("¿A qué entorno publico?")
        process.expect("Enter  elegir")
        process.send("f2")  # dentro del select
        process.type_text("prod")
        process.expect("Esc  limpiar")
        process.send("enter", "f2")  # justo después de responder
        process.expect("Confirmación obligatoria")
        process.send("prod!", "enter")
        process.expect("La confirmación no coincide")
        process.send("PROD!", "enter")
        process.expect("¿Qué servicios publico?")
        self.assertNotIn("prod!", process.raw)
        self.assertNotIn("PROD!", process.raw)
        process.expect("analytics")
        self.assertNotIn("↓ 4 más", process.screen())
        process.send("enter")
        process.expect("Marcá al menos 1.")
        process.type_text("bil")
        process.send("space", "escape")
        process.type_text("loc")
        process.send("space", "f2", "enter")  # la marca de billing sobrevive al filtro
        process.expect("¿Con qué etiqueta?")
        process.send("down", "down", "down", "enter")
        process.expect("volver a la lista")
        process.type_text("x y")
        process.send("enter")
        process.expect("La etiqueta lleva letras")
        process.send("backspace", "backspace", "backspace")
        process.type_text("rc1")
        process.send("f2", "enter")
        process.expect("Mensaje del release")
        process.type_text("hola")
        process.send("f2", "enter")
        process.expect("Token de despliegue")
        process.type_text(SECRET)
        process.send("f2", "enter")
        process.expect("Escribí «billing» para confirmar")
        process.type_text("bil")
        process.send("enter")
        process.expect("No coincide")
        process.type_text("ling")
        process.send("enter")
        process.expect("¿Publico 2 servicios en producción")
        process.send("s")
        process.expect("[2/3] Subir imágenes")
        process.send("f2")  # durante un paso, después de todas las preguntas
        self.assertEqual(process.wait(20), 0, process.visible[-2000:])

        screen = process.screen()
        for summary in (
            "✓ ¿A qué entorno publico? › 🚨 producción",
            "✓ ¿Qué servicios publico? › billing, geolocation",
            "✓ ¿Con qué etiqueta? › rc1",
            "✓ Mensaje del release › hola",
            "✓ Token de despliegue › ••••••",
            "✓ Nombre del primer servicio › billing",
            "✓ ¿Publico 2 servicios en producción con la etiqueta rc1? › sí",
        ):
            self.assertIn(summary, screen)
        self.assertIn("\uf120 Para repetirlo sin preguntas:", process.visible)
        # 8 F2 en total: 8 % 3 = 2, el tercer acento.
        self.assertIn("environment=produccion services=billing,geolocation tag=rc1 accent=naranja", screen)
        self.assertNotIn("mover", screen, "la leyenda se borra al responder")
        self.assertNotIn("↓ 4 más", screen, "la lista se borra al responder")
        self.assertNotIn(SECRET, process.raw, "el secreto nunca se dibuja")
        self.assertIn(VIOLET, process.raw)
        self.assertIn(ORANGE, process.raw)

    def test_paging_uses_visible_rows_and_keeps_focus_when_clearing_filter(self):
        process = self.start(rows=14)
        process.expect("¿A qué entorno publico?")
        process.send("enter")
        process.expect("1/12 · PgUp/PgDn")
        process.send("\x1b[6~")
        process.expect("9/12 · PgUp/PgDn")
        process.send("\x1b[F", "space", "\x1b[5~")
        process.expect("4/12 · PgUp/PgDn")
        process.send("\x1b[H")
        process.type_text("pay")
        process.send("escape", "space", "enter")
        process.expect("payments, analytics")
        process.send("ctrl_c")
        self.assertEqual(process.wait(), 130)

    def test_ctrl_c_inside_a_question_erases_it_and_exits_130(self):
        process = self.start()
        process.expect("¿A qué entorno publico?")
        process.type_text("st")
        process.send("ctrl_c")
        self.assertEqual(process.wait(), 130)
        screen = process.screen()
        self.assertIn("Cancelado: no se cambió nada.", screen)
        self.assertNotIn("¿A qué entorno publico?", screen)
        self.assertGreater(process.raw.rfind("\x1b[?25h"), process.raw.rfind("\x1b[?25l"), "el cursor queda visible")

    def test_ctrl_c_during_a_step_exits_130(self):
        process = self.start()
        process.expect("Leer manifiestos")
        process.send("ctrl_c")
        self.assertEqual(process.wait(), 130)
        self.assertIn("Cancelado: no se cambió nada.", process.screen())

    def test_two_ctrl_c_in_a_row_cancel_only_once(self):
        """El segundo llega mientras la sesión se cierra: cada separación cae en otro momento del cierre."""
        def cancel(pause):
            process = self.start()
            process.expect("¿A qué entorno publico?")
            try:
                process.send("ctrl_c", "ctrl_c", pause=pause)
            except OSError:
                pass  # terminó antes de la segunda tecla
            return process.wait(), process.visible
        with ThreadPoolExecutor(8) as pool:
            for status, visible in pool.map(cancel, [0, 0.0005, 0.001, 0.002, 0.004, 0.008] * 5):
                self.assertEqual(status, 130, visible[-600:])
                self.assertNotIn("Traceback", visible)
                self.assertEqual(visible.count("Cancelado: no se cambió nada."), 1)

    @unittest.skipIf(sys.platform == "win32", "SIGTERM no existe para un proceso de una ConPTY")
    def test_sigterm_inside_a_question_exits_143(self):
        process = self.start()
        process.expect("¿A qué entorno publico?")
        process.terminate()
        self.assertEqual(process.wait(), 143)
        self.assertIn("Terminado: no se cambió nada.", process.screen())

    def test_disabled_ci_preserves_arrow_navigation(self):
        process = self.start(CI="false")
        process.expect("Enter  elegir")
        process.send("down", "enter")
        process.expect("🧪 staging")
        process.expect("¿Qué servicios publico?")
        process.send("ctrl_c")
        self.assertEqual(process.wait(), 130)

    def test_short_terminal_keeps_the_arrows_without_the_legend(self):
        # En 6 filas no entra la leyenda: el menú se achica antes de rendirse al numerado.
        process = self.start(rows=6)
        process.expect("❯ 💻 desarrollo")
        self.assertNotIn("mover", process.screen())
        self.assertNotIn("Número", process.screen())
        process.send("enter")
        process.expect("Qué servicios")
        process.send("ctrl_c")
        self.assertEqual(process.wait(), 130)

    def test_a_terminal_without_room_for_one_option_uses_the_numbered_menu(self):
        process = self.start(rows=2)
        process.expect("1) 💻 desarrollo")  # con color, el emoji va junto a la palabra
        process.expect("Número [1-3]:")
        self.assertNotIn("escribí  filtrar", process.screen())
        process.type_text("1")
        process.send("enter")
        process.expect("Números separados por coma")
        process.send("ctrl_c")
        self.assertEqual(process.wait(), 130)

    def test_without_color_falls_back_to_the_numbered_menu(self):
        process = self.start(NO_COLOR="1", NERD_FONT="0")
        process.expect("1) desarrollo")
        process.expect("Número [1-3]:")
        process.type_text("9")
        process.send("enter")
        process.expect("Elegí un número entre 1 y 3.")
        process.type_text("2")
        process.send("enter")
        process.expect("Números separados por coma")
        process.type_text("4,5")
        process.send("enter")
        process.expect("4) ✎ Otro…")
        process.type_text("4")
        process.send("enter")
        process.expect("Valor: ")
        self.assertIn("\npor ejemplo, 2.3.0-rc1\nValor:", process.screen())
        process.type_text("rc1")
        process.send("enter")
        process.expect("Mensaje del release")
        process.type_text("hola")
        process.send("enter")
        process.expect("Token de despliegue")
        process.type_text(SECRET)
        process.send("enter")
        process.expect("[S/n]:")
        process.send("enter")
        self.assertEqual(process.wait(20), 0, process.visible[-2000:])
        screen = process.screen()
        self.assertIn("$ Para repetirlo sin preguntas:", process.visible)
        self.assertIn("+ ¿A qué entorno publico?: staging", screen)
        self.assertNotIn("🧪", screen)  # sin color se omite el emoji y queda la palabra
        self.assertIn("+ ¿Qué servicios publico?: billing, geolocation", screen)
        self.assertIn("+ ¿Con qué etiqueta?: rc1", screen)
        self.assertIn("environment=staging services=billing,geolocation tag=rc1 accent=turquesa", screen)
        self.assertNotIn("\x1b[38;", process.raw, "sin color no hay secuencias de color")
        self.assertNotIn(SECRET, process.raw)

    def test_under_an_agent_never_asks_even_with_a_pseudoconsole(self):
        process = self.start(columns=200, CLAUDECODE="1")
        self.assertEqual(process.wait(), 2)
        screen = process.screen()
        self.assertIn("Faltan --environment, --services, --tag, --message, --token-file y --yes.", screen)
        self.assertIn("corre bajo un agente", screen)


@unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
class HelpScenarios(unittest.TestCase):
    """La ayuda arma el comando con los controles reales, lo guarda y nunca lo ejecuta."""

    def open_help(self, command, directory, *arguments, **overrides):
        env = environment(VIVID_LAUNCHER_CONFIG_DIR=str(directory), SSH_TTY="/dev/pts/9", **overrides)
        absolute = [command[0], os.path.join(PROMPTS_DIRECTORY, command[1])]
        process = PtyProcess([*absolute, *arguments, "--help"], env=env, cwd=str(directory), rows=36, columns=110)
        self.addCleanup(process.close)
        process.expect("Armá tu comando")
        return process

    def test_builds_copies_and_saves_a_command_without_running_it(self):
        for name, command in IMPLEMENTATIONS.items():
            with self.subTest(program=name), tempfile.TemporaryDirectory() as directory:
                (Path(directory) / "token").write_text(SECRET, encoding="utf-8")
                process = self.open_help(command, directory, "--no-existe")
                process.expect("faltan 5")
                process.send("space")  # el entorno abre su lista
                process.expect("Esc  volver")
                process.send("escape")  # volver sin elegir no cambia nada
                process.expect("0 flags · faltan 5")
                process.send("enter")
                process.expect("copia de producción")
                process.send("down", "enter")
                process.expect("1 flag · faltan 4")
                process.send("down", "enter")
                process.expect("API pública")
                process.send("space", "down", "space", "enter")
                process.expect("--services api,web")
                process.send("down", "enter")
                process.expect("la de siempre")
                process.send("enter")
                process.expect("--tag latest")
                process.send("down", "enter")
                process.expect("Mensaje del release")
                process.type_text("it's ok")
                process.send("enter")
                process.expect("4 flags · falta 1")
                process.type_text("/token")
                process.expect("1/7")
                process.send("enter", "enter")
                process.expect("ruta del archivo")
                process.type_text("no-existe")
                process.send("enter")
                process.expect("Acá va la ruta, no el secreto.")
                process.send("escape")
                process.type_text("token")
                process.send("enter")
                process.expect("5 flags")
                process.send("escape")
                process.type_text("c")
                process.expect("Enviado al portapapeles de la terminal")
                process.type_text("m")
                process.expect("Guardar como script")
                process.type_text("script")
                process.send("enter")
                process.expect("¿Para qué shell?")
                process.type_text("bash")
                process.send("enter")
                process.expect("¿Dónde lo guardo?")
                process.type_text("publicar.sh")
                process.send("enter")
                process.expect("Guardado en publicar.sh.")
                process.type_text("m")
                process.expect("Guardar como plantilla")
                process.type_text("como plantilla")
                process.send("enter")
                process.expect("Nombre de la plantilla")
                process.type_text("beta")
                process.send("enter")
                process.expect("Plantilla «beta» guardada.")
                process.send("escape")
                self.assertEqual(process.wait(), 0, process.visible[-1500:])

                expected = ["--environment staging", "--services api,web", "--tag latest", "--message 'it'\\''s ok'", "--token-file token"]
                self.assertIn(" ".join(expected), process.visible)
                self.assertNotIn("Leer manifiestos", process.visible)
                self.assertNotIn(SECRET, process.raw)
                copied = base64.b64decode(process.raw.split("\x1b]52;c;")[1].split("\x07")[0]).decode("utf-8")
                self.assertTrue(copied.endswith(" ".join(expected)), copied)
                script = Path(directory) / "publicar.sh"
                self.assertIn(" \\\n  ".join(expected), script.read_text(encoding="utf-8"))
                if sys.platform != "win32":
                    self.assertTrue(os.access(script, os.X_OK))
                    self.assertEqual(subprocess.run(["bash", "-n", str(script)], check=False).returncode, 0)
                self.assertIn("--services api,web", json.loads((Path(directory) / "templates.json").read_text(encoding="utf-8"))["beta"])

    def test_reopens_a_template_and_reports_a_broken_file(self):
        for name, command in IMPLEMENTATIONS.items():
            with self.subTest(program=name), tempfile.TemporaryDirectory() as directory:
                templates = Path(directory) / "templates.json"
                templates.write_text("{roto", encoding="utf-8")
                process = self.open_help(command, directory)
                for expected in ("no es un JSON válido", "--environment staging --yes"):
                    process.type_text("m")
                    process.expect("Abrir una plantilla")
                    process.type_text("abrir")
                    process.send("enter")
                    if expected.startswith("--"):
                        process.expect("¿Qué plantilla abro?")
                        process.send("enter")
                    process.expect(expected)
                    templates.write_text(json.dumps({"beta": "demo --environment staging --yes"}), encoding="utf-8")
                process.send("ctrl_c")
                self.assertEqual(process.wait(), 130)


DEFINED_NODE = """
import { defineCli, number, path, runCli, time, toggle } from './node/index.mjs';
const cli = defineCli({ name: 'prompts-demo', version: '1.0.0', description: 'Borra archivos.', effects: 'destroy', params: {
  retries: number({ description: 'Reintentos', required: true, minimum: 1, maximum: 5 }),
  pause: time({ minutes: 2, seconds: 5 }, { description: 'Pausa', required: true }),
  folder: path({ description: 'Carpeta', required: true }),
  force: toggle({ description: 'Sin confirmar', question: '¿Borro la carpeta?', confirms: true }) } });
process.exitCode = await runCli(cli, { run: ({ values }) => ({ text: [values.retries + 1, values.pause.minutes, values.folder].join('|') }) });
"""
DEFINED_PYTHON = """
import sys
sys.path.insert(0, 'python')
from cli_prompts import define_cli, number, path, run_cli, time, toggle
cli = define_cli(name='prompts-demo', version='1.0.0', description='Borra archivos.', effects='destroy', params={
    'retries': number(description='Reintentos', required=True, minimum=1, maximum=5),
    'pause': time({'minutes': 2, 'seconds': 5}, description='Pausa', required=True),
    'folder': path(description='Carpeta', required=True),
    'force': toggle(description='Sin confirmar', question='¿Borro la carpeta?', confirms=True)})
sys.exit(run_cli(cli, lambda context: {'text': '|'.join(map(str, [context.values['retries'] + 1, context.values['pause']['minutes'], context.values['folder']]))}))
"""


@unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
class DefinedCliScenarios(unittest.TestCase):
    """Cada tipo de parámetro abre su control y comparte la validación con el flag."""

    def test_each_kind_opens_its_control_and_a_destructive_run_defaults_to_no(self):
        for command in (["node", "--input-type=module", "-e", DEFINED_NODE], [sys.executable, "-c", DEFINED_PYTHON]):
            for answer, status in (("enter", 1), ("s", 0)):
                with self.subTest(program=command[0], answer=answer):
                    process = PtyProcess(command, env=environment(), cwd=PROMPTS_DIRECTORY, rows=30, columns=100)
                    self.addCleanup(process.close)
                    process.expect("Reintentos")
                    process.type_text("9")
                    process.send("enter")
                    process.expect("El máximo es 5.")
                    process.send("backspace")
                    process.type_text("3")
                    process.send("enter")
                    process.expect("Pausa")
                    process.send("enter")
                    process.expect("Carpeta")
                    process.type_text("a b")
                    process.send("enter")
                    process.expect("¿Borro la carpeta?")
                    process.send(answer)
                    self.assertEqual(process.wait(), status, process.visible[-1500:])
                    if status:
                        self.assertIn("Cancelado: no se cambió nada.", process.visible)
                    else:
                        self.assertIn("4|2|a b", process.visible)
                        self.assertIn("--pause 2:05", process.visible)
                        self.assertIn("--force", process.visible)


VALIDATED_NODE = """
import { choice, defineCli, runCli } from './node/index.mjs';
const cli = defineCli({ name: 'prompts-demo', version: '1.0.0', description: 'Elige.', params: {
  target: choice(['bloqueado', 'libre'], { description: 'Destino', required: true, validate: value => value === 'bloqueado' ? 'Ese destino no se puede usar.' : undefined }) } });
process.exitCode = await runCli(cli, { run: ({ values }) => ({ text: 'usado=' + values.target }) });
"""
VALIDATED_PYTHON = """
import sys
sys.path.insert(0, 'python')
from cli_prompts import choice, define_cli, run_cli
cli = define_cli(name='prompts-demo', version='1.0.0', description='Elige.', params={
    'target': choice(['bloqueado', 'libre'], description='Destino', required=True, validate=lambda value, values: 'Ese destino no se puede usar.' if value == 'bloqueado' else None)})
sys.exit(run_cli(cli, lambda context: {'text': 'usado=' + context.values['target']}))
"""


@unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
class ValidatedSelectionScenarios(unittest.TestCase):
    def test_a_rejected_selection_explains_why_and_asks_again(self):
        for command in (["node", "--input-type=module", "-e", VALIDATED_NODE], [sys.executable, "-c", VALIDATED_PYTHON]):
            with self.subTest(program=command[0]):
                process = PtyProcess(command, env=environment(), cwd=PROMPTS_DIRECTORY, rows=30, columns=100)
                self.addCleanup(process.close)
                process.expect("Destino")
                process.send("enter")
                process.expect("Ese destino no se puede usar.")
                process.send("down")
                process.send("enter")
                self.assertEqual(process.wait(), 0, process.visible[-1500:])
                self.assertIn("usado=libre", process.visible)
                self.assertNotIn("usado=bloqueado", process.visible)


MARKED_NODE = """
import { createPromptSession } from './node/index.mjs';
const session = createPromptSession({ toolName: 'prompts-demo' });
const values = await session.multiselect({ message: 'Servicios', choices: ['api', 'web', 'worker'].map(value => ({ value })), defaultValue: ['worker', 'api'] });
session.close();
console.log('elegidos=[' + values.join('|') + ']');
"""
MARKED_PYTHON = """
import sys
sys.path.insert(0, 'python')
from cli_prompts import Choice, PromptSession
with PromptSession('prompts-demo') as session:
    values = session.multiselect('Servicios', [Choice('api'), Choice('web'), Choice('worker')], default=['worker', 'api'])
print('elegidos=[' + '|'.join(values) + ']')
"""
FLAGLESS_NODE = """
import { defineCli, runCli } from './node/index.mjs';
const cli = defineCli({ name: 'servicio', version: '1.0.0', description: 'Maneja el servicio.', commands: { estado: { description: 'Muestra el estado.' } } });
process.exitCode = await runCli(cli, { argv: ['estado', '--help'], run: () => ({ text: 'corrió' }) });
"""
FLAGLESS_PYTHON = """
import sys
sys.path.insert(0, 'python')
from cli_prompts import define_cli, run_cli
cli = define_cli(name='servicio', version='1.0.0', description='Maneja el servicio.', commands={'estado': {'description': 'Muestra el estado.'}})
sys.exit(run_cli(cli, lambda context: {'text': 'corrió'}, argv=['estado', '--help']))
"""


@unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
class InlineProgramScenarios(unittest.TestCase):
    def start(self, command, **overrides):
        process = PtyProcess(command, env=environment(**overrides), cwd=PROMPTS_DIRECTORY, rows=30, columns=100)
        self.addCleanup(process.close)
        return process

    def test_the_numbered_multiselect_shows_and_keeps_the_current_selection(self):
        for command in (["node", "--input-type=module", "-e", MARKED_NODE], [sys.executable, "-c", MARKED_PYTHON]):
            for typed, result in (("", "[api|worker]"), ("0", "[]"), ("2", "[web]")):
                with self.subTest(program=command[0], typed=typed):
                    process = self.start(command, NO_COLOR="1")
                    process.expect("vacío: como está; 0: ninguna")
                    self.assertEqual(process.screen().count("(elegida)"), 2)
                    process.type_text(typed)
                    process.send("enter")
                    self.assertEqual(process.wait(), 0, process.visible[-1500:])
                    self.assertIn("elegidos=" + result, process.visible)

    def test_a_command_without_flags_can_be_saved_and_shown(self):
        for command in (["node", "--input-type=module", "-e", FLAGLESS_NODE], [sys.executable, "-c", FLAGLESS_PYTHON]):
            with self.subTest(program=command[0]), tempfile.TemporaryDirectory() as directory:
                process = self.start(command, VIVID_LAUNCHER_CONFIG_DIR=directory)
                process.expect("Armá tu comando")
                process.type_text("m")
                process.expect("Guardar como script")
                process.send("enter")
                self.assertEqual(process.wait(), 0, process.visible[-1500:])
                self.assertIn("servicio estado", process.visible)
                self.assertNotIn("corrió", process.visible)


PRESENTED_NODE = """
import { createPromptSession } from './node/index.mjs';
process.stderr.write('lanzador-propio\\n');
const session = createPromptSession({ toolName: 'prompts-demo', version: '9.9.9', presentation: process.env.PRESENTATION !== '0' });
const answer = await session.confirm({ message: '¿Seguimos?' });
session.close();
console.log('respuesta=' + answer);
"""
PRESENTED_PYTHON = """
import os, sys
sys.path.insert(0, 'python')
from cli_prompts import PromptSession
sys.stderr.write('lanzador-propio\\n')
with PromptSession('prompts-demo', version='9.9.9', presentation=os.environ.get('PRESENTATION') != '0') as session:
    answer = session.confirm('¿Seguimos?')
print('respuesta=' + str(answer).lower())
"""


@unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
class PresentationScenarios(unittest.TestCase):
    start = InlineProgramScenarios.start

    def test_a_cli_that_already_presented_itself_does_not_get_a_second_title(self):
        for command in (["node", "--input-type=module", "-e", PRESENTED_NODE], [sys.executable, "-c", PRESENTED_PYTHON]):
            for presentation, expected in (("1", 1), ("0", 0)):
                with self.subTest(program=command[0], presentation=presentation):
                    # Sin truecolor no se fija el encabezado: queda el renglón de presentación, salvo con presentation desactivada.
                    process = self.start(command, COLORTERM="", TERM="xterm", PRESENTATION=presentation)
                    process.expect("¿Seguimos?")
                    process.send("enter")
                    self.assertEqual(process.wait(), 0, process.visible[-1500:])
                    self.assertIn("lanzador-propio", process.visible)
                    self.assertEqual(process.visible.count("prompts-demo v9.9.9"), expected, process.visible[-1500:])


TIME_DEMOS = (["node", "node/time-demo.mjs"], [sys.executable, "python/time_demo.py"])


class TimeScenarios(unittest.TestCase):
    """Las mismas preguntas en ambas sesiones, con flags, teclado y entrada plana."""

    def start(self, command, *arguments, **overrides):
        config = tempfile.TemporaryDirectory()
        self.addCleanup(config.cleanup)
        env = environment(VIVID_LAUNCHER_CONFIG_DIR=config.name, **overrides)
        process = PtyProcess([*command, *arguments], env=env, cwd=PROMPTS_DIRECTORY, rows=32, columns=92)
        self.addCleanup(process.close)
        return process

    @unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
    def test_documented_header_options_are_applied_before_the_first_question(self):
        """Ejecuta los ejemplos publicados en ambas distribuciones, con preferencias previas distintas."""
        guide = (Path(PROMPTS_DIRECTORY) / "../../../../tools/terminal-ui/README.md").read_text(encoding="utf-8")
        for language, folder, command in (("js", "node", ["node", "--input-type=module", "-e"]),
                                          ("python", "python", [sys.executable, "-c"])):
            with self.subTest(language=language), tempfile.TemporaryDirectory() as directory:
                original = '{"effect":"brillo","font":"digital","palette":"aurora"}'
                preferences = Path(directory) / "launcher.json"
                preferences.write_text(original, encoding="utf-8")
                snippet = guide.split("```" + language + "\n")[-1].split("```")[0]
                process = PtyProcess([*command, snippet], env=environment(VIVID_LAUNCHER_CONFIG_DIR=directory),
                                     cwd=str(Path(PROMPTS_DIRECTORY) / folder), rows=32, columns=100)
                try:
                    process.expect("[ 2 h ] [ 15 m ]")
                    for label in ("arcade", "espiral", "personalizada"):
                        self.assertIn(label, process.screen())
                    process.send("enter")
                    self.assertEqual(process.wait(), 0)
                    self.assertEqual(preferences.read_text(encoding="utf-8"), original)
                finally:
                    process.close()

    def test_time_flags_preserve_the_result_and_do_not_open_a_prompt(self):
        def run(*flags, status=0):
            result = subprocess.run([*command, *flags], env=environment(), cwd=PROMPTS_DIRECTORY,
                                    capture_output=True, encoding="utf-8", timeout=6)
            self.assertEqual(result.returncode, status, result.stderr)
            self.assertNotIn("\x1b", result.stdout + result.stderr)
            return result

        for command in TIME_DEMOS:
            with self.subTest(command=command):
                result = run("--start", "2:05", "--pause", "15:30", "--json")
                self.assertEqual(result.stderr, "")
                self.assertEqual(json.loads(result.stdout), {"start": {"hours": 2, "minutes": 5},
                                                            "pause": {"minutes": 15, "seconds": 30}})
                self.assertEqual(run("--version").stdout.strip(), "1.0.0")
                self.assertIn("--pause <m:s>", run("-h").stdout)
                missing = run("--no-input", status=2)
                self.assertEqual(missing.stdout, "")
                self.assertIn("--start y --pause", missing.stderr)
                invalid = run("--pause", "3:60", "--json", status=2)
                self.assertIn("--pause", json.loads(invalid.stdout)["error"]["message"])
                self.assertEqual(invalid.stderr, "")
                self.assertIn("horas de 0 a 23", run("--start", "24:00", status=2).stderr)

    @unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
    def test_questions_and_help_default_to_one_line_even_in_truecolor(self):
        for command in TIME_DEMOS:
            for arguments in ([], ["--help"]):
                with self.subTest(command=command, arguments=arguments):
                    process = self.start(command, *arguments, FORCE_COLOR="3")
                    if not arguments:
                        process.expect("[ 2 h ] [ 15 m ]")
                        process.send("enter", "enter")
                    self.assertEqual(process.wait(), 0)
                    self.assertEqual(process.visible.count("tiempo v1.0.0 · "), 1)
                    self.assertNotIn("\x1b[?1049h", process.raw)
                    for shortcut in ("Ctrl+E", "Ctrl+P", "Ctrl+F"):
                        self.assertNotIn(shortcut, process.visible)

    @unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
    def test_help_pins_the_requested_header_and_a_report_uses_one_line(self):
        flags = ["--start", "2:15", "--pause", "15:30"]
        for command in TIME_DEMOS:
            with self.subTest(command=command, output="informe"):
                process = self.start(command, *flags, "--no-input")
                self.assertEqual(process.wait(), 0)
                self.assertIn("tiempo v1.0.0 · ", process.visible)
                self.assertIn("Inicio 2:15", process.visible)
                self.assertNotIn("Ctrl+E", process.visible)
                if sys.platform != "win32":
                    self.assertNotIn("\x1b[?1049h", process.raw)
            for arguments, content in [(["--help", "--fixed-header"], "--start <h:m>")]:
                with self.subTest(command=command, arguments=arguments):
                    process = self.start(command, *arguments)
                    self.assertEqual(process.wait(), 0)
                    self.assertIn(content, process.visible)
                    self.assertIn("Ctrl+E", process.visible)
                    self.assertIn("Ctrl+P", process.visible)
                    self.assertIn("Ctrl+F", process.visible)
                    self.assertGreater(process.raw.rfind("\x1b[?25h"), process.raw.rfind("\x1b[?25l"))
                    if sys.platform != "win32":
                        self.assertEqual(process.raw.count("\x1b[?1049h"), 1)
                        self.assertEqual(process.raw.count("\x1b[?1049l"), 1)
            for arguments, overrides in [([*flags, "--json"], {}), (["--version"], {}),
                                         (["--help"], {"CI": "true"}), (["--help"], {"TIEMPO_AGENT": "1"})]:
                with self.subTest(command=command, arguments=arguments, overrides=overrides):
                    process = self.start(command, *arguments, **overrides)
                    self.assertEqual(process.wait(), 0)
                    self.assertNotIn("\x1b", process.raw)
                    self.assertNotIn("Ctrl+E", process.visible)
                    if "--json" in arguments:
                        self.assertEqual(json.loads(process.visible)["start"], {"hours": 2, "minutes": 15})

    @unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
    def test_time_edit_and_header_survive_a_resize_and_restore_terminal(self):
        for command in TIME_DEMOS:
            with self.subTest(command=command):
                process = self.start(command, "--fixed-header")
                process.expect("[ 2 h ] [ 15 m ]")
                before = ScreenEmulator(32, 92).feed(process.raw).viewport()
                self.assertEqual(before.count("Ctrl+E"), 1)
                self.assertEqual(before.count("Ctrl+P"), 1)
                self.assertEqual(before.count("Ctrl+F"), 1)
                process.send("up", "right", "down", "left")
                self.assertIn("[ 3 h ] [ 14 m ]", process.screen())
                process.send("right", "e", "4", "\x10")
                process.expect("Paletas")
                offset = len(process.visible)
                process.resize(rows=34, columns=50)
                process.expect("Paletas", after=offset)
                process.send("escape", pause=0.24)
                self.assertIn("[ 3 h ] [ 4▏ m ]", process.screen())
                process.send("\x06", "dig")
                process.expect("Fuentes")
                process.send("enter")
                self.assertIn("[ 3 h ] [ 4▏ m ]", process.screen())
                process.send("5", "enter")
                self.assertIn("[ 3 h ] [ 45 m ]", process.screen())
                self.assertNotIn("Duración de la pausa", process.visible)
                process.send("enter")
                process.expect("[ 15 m ] [ 30 s ]")
                process.send("right", "E", "8", "escape", pause=0.2)
                self.assertIn("[ 15 m ] [ 30 s ]", process.screen())
                process.send("E", "5", "enter", "enter")
                self.assertEqual(process.wait(), 0)
                self.assertIn(command[1].replace(os.sep, "/"), process.visible.replace(os.sep, "/"))
                self.assertIn("--start 3:45 --pause 15:05", process.visible)
                self.assertIn("Inicio 3:45 · Pausa 15:05", process.visible)
                self.assertGreater(process.raw.rfind("\x1b[?25h"), process.raw.rfind("\x1b[?25l"))
                if sys.platform != "win32":
                    self.assertGreater(process.raw.rfind("\x1b[?1049l"), process.raw.rfind("\x1b[?1049h"))

    @unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
    def test_palette_editor_keeps_the_draft_and_shares_custom_colors(self):
        with tempfile.TemporaryDirectory() as directory:
            preferences = Path(directory) / "launcher.json"
            env = environment(VIVID_LAUNCHER_CONFIG_DIR=directory, GOLFO_LAUNCHER_READ_ONLY="0")
            for command in [*TIME_DEMOS, TIME_DEMOS[0]]:
                with self.subTest(command=command):
                    process = PtyProcess([*command, "--fixed-header"], env=env, cwd=PROMPTS_DIRECTORY, rows=28, columns=90)
                    try:
                        process.expect("[ 2 h ] [ 15 m ]")
                        previous = preferences.read_bytes() if preferences.exists() else None
                        if previous:
                            self.assertIn("personalizada", process.screen())
                            self.assertIn("arcade", process.screen())
                            self.assertIn("espiral", process.screen())
                        process.send("right", "e", "4", "\x10", "\t", "#abc #xx", "enter")
                        process.expect("Revisá los colores")
                        process.send("escape", pause=0.25)
                        self.assertEqual(previous, preferences.read_bytes() if preferences.exists() else None)
                        self.assertIn("[ 2 h ] [ 4▏ m ]", process.screen())
                        process.send("\x10", "aurora", "\t")
                        process.expect("Personalizada")
                        process.send("#5cf #a78bfa #fb7185", pause=0.25)
                        process.expect("#5cf #a78bfa #fb7185")
                        process.send("right", "right", "#0FD")
                        self.assertIn("Personalizada 2/3", process.screen())
                        process.send("\t")
                        self.assertIn("#55ccff #00ffdd #fb7185", process.screen())
                        process.send("enter", "\x06", "arcade", "enter", "\x05", "espiral", "enter")
                        self.assertIn("[ 2 h ] [ 4▏ m ]", process.screen())
                        process.send("5", "enter", "enter", "enter")
                        self.assertEqual(process.wait(), 0)
                        self.assertIn("Inicio 2:45", process.visible)
                        self.assertEqual(json.loads(preferences.read_text(encoding="utf-8")), {
                            "effect": "espiral", "font": "arcade", "palette": "personalizada", "mode": "manual",
                            "customPalette": ["#55ccff", "#00ffdd", "#fb7185"],
                        })
                    finally:
                        process.close()

    @unittest.skipIf(PTY_UNAVAILABLE_REASON, PTY_UNAVAILABLE_REASON or "")
    def test_time_partial_flags_plain_mode_and_interruption(self):
        for command in TIME_DEMOS:
            with self.subTest(command=command):
                plain = self.start(command, "--start", "1:00", NO_COLOR="1")
                plain.expect("Duración de la pausa: ")
                self.assertIn("m:s · Enter usa 15:30\nDuración de la pausa:", plain.screen())
                self.assertNotIn("Hora de inicio", plain.visible)
                plain.send("2:61", "enter")
                plain.expect("Ingresá segundos de 0 a 59.")
                plain.send("enter")
                self.assertEqual(plain.wait(), 0)
                self.assertIn("Inicio 1:00 · Pausa 15:30", plain.visible)
                self.assertNotIn("\x1b", plain.raw)
                process = self.start(command, FORCE_COLOR="2")
                process.expect("[ 2 h ] [ 15 m ]")
                process.send("e", "4", "ctrl_c")
                self.assertEqual(process.wait(), 130)
                self.assertIn("Cancelado", process.visible)
                self.assertNotIn("Ctrl+E", process.visible)
                self.assertIn("\x1b[?25h", process.raw)
                agent = self.start(command, TIEMPO_AGENT="1")
                self.assertEqual(agent.wait(), 2)
                self.assertIn("--start y --pause", agent.visible)
                self.assertNotIn("\x1b", agent.raw)


class NodePtyScenarios(PtyScenarios, unittest.TestCase):
    command = IMPLEMENTATIONS["node"]

    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            raise unittest.SkipTest("falta node en el PATH")


class PythonPtyScenarios(PtyScenarios, unittest.TestCase):
    command = IMPLEMENTATIONS["python"]

    def test_custom_prompt_can_show_its_own_detail_without_a_panel(self):
        program = """
from cli_prompts import PromptSession
from cli_prompts.prompts import Outcome
from cli_prompts.terminal_ui import TerminalUI, Text

class Help:
    detail = None

    def render(self):
        return TerminalUI().render(Text(self.detail or "Buscar ayuda"), 60)

    def handle_key(self, key):
        if key.name == "enter":
            self.detail = "Ejemplo de uso"
        elif key.name == "escape":
            return Outcome(None, "Ayuda cerrada")

with PromptSession("demo") as session:
    session._run_rich(Help())
"""
        process = PtyProcess([sys.executable, "-c", program],
                             env=environment(DEMO_AGENT="0"), cwd=os.path.join(PROMPTS_DIRECTORY, "python"))
        self.addCleanup(process.close)
        process.expect("Buscar ayuda")
        process.send("enter")
        self.assertIn("Ejemplo de uso", process.screen())
        process.send("escape")
        self.assertEqual(process.wait(), 0)
        self.assertIn("Ayuda cerrada", process.screen())



@unittest.skipIf(PTY_UNAVAILABLE_REASON or sys.platform == "win32", PTY_UNAVAILABLE_REASON or "La ConPTY recibe todo de una")
class SlowTerminalTest(unittest.TestCase):
    def test_cancelling_waits_until_the_terminal_gets_everything(self):
        """`process.exit()` tiraba lo que Node tenía en cola: el final del aviso y el escape que devuelve el cursor."""
        script = """import { createPromptSession } from './node/index.mjs';
const session = createPromptSession({ toolName: 'demo', version: '1', onInterrupt() {
  process.stderr.write('x'.repeat(40000));
  return 'Cancelado a pedido';
} });
await session.text({ message: 'Nombre' });"""
        preload = os.path.join(PROMPTS_DIRECTORY, "tests", "slow-terminal.mjs")
        process = PtyProcess(["node", "--import", preload, "--input-type=module", "-e", script], env=environment(), cwd=PROMPTS_DIRECTORY)
        self.addCleanup(process.close)
        process.expect("Nombre")
        process.send("ctrl_c")
        self.assertEqual(process.wait(), 130)
        self.assertIn("Cancelado a pedido", process.visible)
        self.assertGreater(process.raw.rfind("\x1b[?25h"), process.raw.rfind("\x1b[?25l"))


if __name__ == "__main__":
    unittest.main()
