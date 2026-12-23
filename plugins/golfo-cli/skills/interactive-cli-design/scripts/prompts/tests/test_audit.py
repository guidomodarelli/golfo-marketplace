"""Prueba el linter distribuido por ambos plugins con capturas y CLIs reales."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[6]
ENGINEERING = ROOT / "golfo-engineering"
PROMPTS = Path(__file__).resolve().parents[1]
AUDIT = Path("tools/cli-audit/audit.py")
# Corta un auditor colgado; no mide velocidad. Con la máquina cargada, un perfil largo pasa los 18 s.
HANG_LIMIT_SECONDS = 60
LAUNCHER = ENGINEERING / "skills/vivid-visual-output/scripts/launcher"


class AuditTest(unittest.TestCase):
    def run_audit(self, *args, status=0, plugin="golfo-cli"):
        config = tempfile.TemporaryDirectory()
        self.addCleanup(config.cleanup)
        result = subprocess.run([sys.executable, ROOT / plugin / AUDIT, "--json", *args],
                                env=dict(os.environ, VIVID_LAUNCHER_CONFIG_DIR=config.name, RELEASE_STATUS_AGENT="0", PROMPTS_DEMO_AGENT="0", TIEMPO_AGENT="0", MOUSE_DEMO_AGENT="0", FIELD_DEMO_AGENT="0", PYTHONPATH=str(PROMPTS / "python"), PROMPTS_DEMO_STEP_MS="100"),
                                timeout=HANG_LIMIT_SECONDS, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        self.assertTrue(result.stdout, result.stderr)
        return json.loads(result.stdout)

    def test_prompt_keys_match_the_launcher_in_both_languages(self):
        sys.path.insert(0, str(PROMPTS / "python"))
        from cli_prompts.style import Painter
        keys = ["↑/↓", "Enter", "escribí", "Espacio", "Esc"]
        script = """import {createPainter} from './style.mjs';
        process.stdout.write(JSON.parse(process.argv[1]).map(createPainter(24).key).join('|'));"""
        node = subprocess.check_output(["node", "--input-type=module", "-e", script, json.dumps(keys)],
                                       cwd=PROMPTS / "node")
        self.assertEqual(node, "|".join(Painter(24).key(key) for key in keys).encode())
        self.assertIn(b"\x1b[48;2;", node)

    def test_keys_compare_visible_styles_in_any_language(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "keys"
            args = ("--profile", "keys", "--key", "Tab", "--key", "Return", "--capture", snapshot)
            style = "\x1b[1;48;2;0;12;34;38;5;252m"
            first = style + " Ctrl+Tab \x1b[0m " + style + " Tab \x1b[0m next "
            for second, expected in [(style + " Return ", None), (style + "Return", "VIS015"),
                                     (style + "\x1b[22m Return ", "VIS015"),
                                     (style + "\x1b[44m Return ", "VIS015"),
                                     (style + "\x1b[33m Return ", "VIS015"), ("", "VIS017")]:
                snapshot.write_text(first + second + "\x1b[0m", encoding="utf-8")
                report = self.run_audit(*args, status=int(bool(expected)))
                self.assertIn("VIS014", report["unchecked"])
                self.assertEqual([item["rule"] for item in report["findings"]], [expected] if expected else [])

    def test_launcher_rejects_misplaced_keys_missing_description_and_plain_prompt(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "header"
            keys = " ".join(f"\x1b[1;37;44m F{index} \x1b[0m" for index in range(2, 6))
            for content in (f"{keys}\r\nv1.2.3 · Ejecuta", f"{keys}\r\n\r\nv1 · Ejecuta", f"{keys}\r\n\r\n\r\n\r\nv1 · Ejecuta",
                            f"{keys}\r\n\r\nv1.2.3", f"v1.2.3 · Versión\r\n{keys}", f"\r\n{keys}\r\nv1 · Ejecuta"):
                snapshot.write_text(f"DEMO\r\n{content}\r\nEnter elegir", encoding="utf-8")
                report = self.run_audit("--profile", "launcher", "--capture", snapshot, status=1)
                self.assertIn("VIS014", [item["rule"] for item in report["findings"]])
                self.assertIn("VIS021", report["unchecked"])
            self.assertIn("VIS015", [item["rule"] for item in report["findings"]])

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_time_picker_and_default_prompt_header(self):
        for program, script in [("node", "node/time-demo.mjs"), (sys.executable, "python/time_demo.py")]:
            command = [program, PROMPTS / script]
            header = self.run_audit("--profile", "launcher", "--at", "Hora de inicio", "--", *command)
            self.assertTrue({"VIS007", "VIS014", "VIS021", "VIS022", "VIS038"} <= set(header["passed"]))
            for arguments, question in [([], "Hora de inicio"), (["--start", "2:15"], "Duración de la pausa")]:
                report = self.run_audit("--profile", "time", "--at", question, "--", *command, *arguments)
                self.assertTrue({"VIS037", "CLI054", "CLI055", "CLI056"} <= set(report["passed"]))

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_header_audit_rejects_an_inert_palette_editor(self):
        program = """import time
print("Ctrl+E efectos  Ctrl+P paletas  Ctrl+F fuentes")
print("│ Paletas  Tab personalizar │")
print("Hora de inicio", flush=True)
try:
    time.sleep(10)
except KeyboardInterrupt:
    raise SystemExit(130)
"""
        report = self.run_audit("--profile", "launcher", "--at", "Hora de inicio", "--",
                                sys.executable, "-c", program, status=1)
        self.assertIn("VIS038", [item["rule"] for item in report["findings"]])

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_time_audit_rejects_incorrect_spacing_and_inert_arrows(self):
        for fields, rule in [("[2H] [15M]", "VIS037"), ("[ 24 h ] [ 15 m ]", "VIS037"),
                             ("[ 2 h ] [ 15 m ]", "CLI054")]:
            script = f"""import time
print("Inicio\\n{fields}\\n↑/↓ horas  ←/→ unidad  E editar  Enter confirmar", flush=True)
try:
    time.sleep(10)
except KeyboardInterrupt:
    raise SystemExit(130)
"""
            report = self.run_audit("--profile", "time", "--at", "Inicio", "--", sys.executable, "-c", script, status=1)
            self.assertIn(rule, [item["rule"] for item in report["findings"]])

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_picker_notice_preserves_height_and_metadata(self):
        sys.path.insert(0, str(ENGINEERING / AUDIT.parent))
        from pty_harness import PtyProcess, ScreenEmulator
        for program, script in [("node", "demo.mjs"), (sys.executable, "demo.py")]:
            with tempfile.TemporaryDirectory() as directory:
                env = dict(os.environ, VIVID_LAUNCHER_CONFIG_DIR=directory, RELEASE_STATUS_AGENT="0", TERM="xterm-256color", COLORTERM="truecolor")
                for name in ("NO_COLOR", "CI", "FORCE_COLOR"):
                    env.pop(name, None)
                process = PtyProcess([program, str(LAUNCHER / script), "--fast"], env=env, columns=100, rows=40)
                try:
                    process.expect("¿En qué entorno")
                    before = ScreenEmulator(40, 100).feed(process.raw).viewport().splitlines()
                    row = next(index for index, line in enumerate(before) if "Ctrl+E" in line)
                    self.assertIn("Ctrl+P", before[row])
                    self.assertIn("Ctrl+F", before[row])
                    self.assertNotIn("Ctrl+G", before[row])
                    self.assertEqual(before[row - 1], "")
                    self.assertEqual(before[row + 1], "")
                    self.assertIn("v2.4.0 · Publica", before[row + 2])
                    process.send("\x05")
                    process.expect("Efectos")
                    process.send("ola")
                    view = ScreenEmulator(40, 100).feed(process.raw).viewport()
                    self.assertIn("╭─", view)
                    self.assertIn("❯ ola", view)
                    self.assertIn("· ola", view)
                    self.assertIn("¿En qué entorno", view)
                    self.assertFalse((Path(directory) / "launcher.json").exists())
                    process.send("escape", pause=0.25)
                    restored = ScreenEmulator(40, 100).feed(process.raw).viewport()
                    self.assertNotIn("╭─", restored)
                    self.assertIn("· brillo", restored)
                    self.assertIn("¿En qué entorno", restored)
                    process.send("\x05", "ola", "enter")
                    process.expect("guardado")
                    after = ScreenEmulator(40, 100).feed(process.raw).viewport().splitlines()
                    self.assertIn("ola", after[row])
                    self.assertTrue(after[row + 1].startswith("✦ "))
                    self.assertEqual(after[row + 2], before[row + 2])
                    process.send("ctrl_c")
                    self.assertEqual(process.wait(), 130)
                finally:
                    process.close()

    def test_capture_points_to_wrong_row_suggests_replacement_and_hides_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "screen"
            snapshot.write_text("Elegí\r\n❯ [x] confidencial\r\n  [ ] segunda", encoding="utf-8")
            report = self.run_audit("--profile", "checklist", "--capture", snapshot, status=1)
            finding = next(item for item in report["findings"] if item["rule"] == "CLI001")
            self.assertEqual((finding["row"], finding["actual"]), (2, "[x]"))
            self.assertIn("◉", finding["fix"])
            self.assertIn("CLI005", report["unchecked"])
            self.assertNotIn("confidencial", json.dumps(report))

    def test_capture_ignores_previous_question_and_checks_current_focus_color(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "list"
            old = "1 marcada\r\n\x1b[31m❯ ◉ vieja\x1b[0m" + "\r\n" * 10
            prompt = "\x1b[36m0 marcadas\x1b[0m\r\n"
            footer = " ◯ nueva\r\n↑/↓ mover Espacio marcar Enter confirmar"
            snapshot.write_text(old + prompt + "\x1b[32m❯\x1b[0m" + footer, encoding="utf-8")
            self.run_audit("--profile", "checklist", "--rows", "6", "--capture", snapshot)
            snapshot.write_text(prompt + "\x1b[31m❯\x1b[0m\r❯" + footer, encoding="utf-8")
            report = self.run_audit("--profile", "checklist", "--capture", snapshot, status=1)
            self.assertEqual([item["rule"] for item in report["findings"]], ["VIS010"])

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_scrolling_a_mark_out_of_view_preserves_the_total(self):
        steps = ["--step", "¿A qué entorno", "enter", "--step", "¿Qué servicios", "space"]
        for index in range(1, 5):
            steps.extend(["--step", f"{index}/12", "down"])
        report = self.run_audit("--profile", "checklist", "--rows", "12", *steps, "--at", "5/12",
                                "--", "node", PROMPTS / "node/example.mjs")
        self.assertIn("CLI006", report["passed"])

    def test_plain_checklist_accepts_ascii_and_rejects_ansi(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "list"
            snapshot.write_text("[x] lista", encoding="utf-8")
            self.run_audit("--profile", "no-color", "--capture", snapshot)
            snapshot.write_text("\x1b[31m[x] lista", encoding="utf-8")
            result = self.run_audit("--profile", "no-color", "--capture", snapshot, status=1)
            self.assertEqual(result["findings"][0]["rule"], "VIS001")

    def test_pipe_and_json_do_not_confuse_text_and_machine_output(self):
        for profile, code, rule in [("pipe", "print('\\x1b[31mtexto')", "VIS001"),
                                    ("pipe", "print('ñ' * 42)", "VIS002"),
                                    ("json", "print('progreso {}')", "CLI009"),
                                    ("json", "raise SystemExit(2)", "CLI010")]:
            report = self.run_audit("--profile", profile, "--columns", "40", "--", sys.executable, "-c", code, status=1)
            self.assertIn(rule, [item["rule"] for item in report["findings"]])
        self.run_audit("--profile", "json", "--", sys.executable, "-c", "print('{}')")

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_live_checklist_and_header(self):
        report = self.run_audit("--profile", "checklist", "--step", "¿A qué entorno", "enter", "--at", "¿Qué servicios",
                                "--", sys.executable, PROMPTS / "python/example.py")
        self.assertIn("CLI007", report["passed"])
        for profile in ("prompt256", "launcher"):
            report = self.run_audit("--profile", profile, "--at", "¿En qué entorno", "--", "node", LAUNCHER / "demo.mjs",
                                    "--fast", plugin="golfo-engineering")
            self.assertIn("CLI008", report["passed"])
            if profile == "launcher":
                self.assertTrue({"VIS014", "VIS015", "VIS019", "VIS021", "VIS022", "VIS023"}.issubset(report["passed"]))

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_split_header_uses_one_separator(self):
        for program, script in (("node", "demo.mjs"), (sys.executable, "demo.py")):
            report = self.run_audit("--profile", "launcher", "--columns", "40", "--rows", "44",
                                    "--at", "¿En qué entorno", "--", program, LAUNCHER / script, "--name", "me", "--fast")
            self.assertTrue({"VIS014", "VIS019", "VIS021"}.issubset(report["passed"]))

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_saved_picker_choices_survive_restart_in_both_runtimes(self):
        sys.path.insert(0, str(ENGINEERING / AUDIT.parent))
        from pty_harness import PtyProcess, ScreenEmulator
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "launcher.json"
            config.write_text('{"effect":"ola"}', encoding="utf-8")
            env = dict(os.environ, VIVID_LAUNCHER_CONFIG_DIR=directory, RELEASE_STATUS_AGENT="0", TERM="xterm-256color", COLORTERM="truecolor")
            for name in ("NO_COLOR", "CI", "FORCE_COLOR", "GOLFO_LAUNCHER_READ_ONLY"):
                env.pop(name, None)
            expected = [("ola", "manual", "tokyo-night", "original"), ("brillo", "manual", "nord", "serif"),
                        ("ola", "manual", "gruvbox", "digital")]
            changes = [("\x05", "brillo", "enter", "\x10", "nord", "enter", "\x06", "ser", "enter"),
                       ("\x06", "dig", "enter", "\x05", "ola", "enter", "\x10", "gruvbox", "enter"), ()]
            for index, (program, script) in enumerate([("node", "demo.mjs"), (sys.executable, "demo.py"), ("node", "demo.mjs")]):
                process = PtyProcess([program, str(LAUNCHER / script), "--fast"], env=env, columns=100, rows=40)
                try:
                    process.expect("¿En qué entorno")
                    screen = ScreenEmulator(40, 100).feed(process.raw).viewport()
                    for label in expected[index]:
                        self.assertIn(label, screen)
                    process.send(*changes[index])
                    process.send("ctrl_c")
                    self.assertEqual(process.wait(), 130)
                    if changes[index]:
                        self.assertEqual(json.loads(config.read_text()), dict(zip(("effect", "mode", "palette", "font"), expected[index + 1])))
                finally:
                    process.close()

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_auto_start_requires_explicit_expectation(self):
        args = ("--at", "¿En qué entorno", "--", sys.executable, LAUNCHER / "demo.py", "--auto", "--fast")
        report = self.run_audit("--profile", "launcher", *args, status=1)
        self.assertEqual([item["rule"] for item in report["findings"]], ["VIS018"])
        self.run_audit("--profile", "launcher", "--initial-mode", "auto", *args)

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_search_gallery_without_dispatching_letters_as_shortcuts(self):
        sys.path.insert(0, str(ENGINEERING / AUDIT.parent))
        from pty_harness import PtyProcess
        for program, script in [("node", "gallery.mjs"), (sys.executable, "gallery.py")]:
            with tempfile.TemporaryDirectory() as directory:
                choice = Path(directory) / "chosen.json"
                env = dict(os.environ, HOME=directory, TERM="xterm-256color", COLORTERM="truecolor")
                env.pop("NO_COLOR", None)
                env.pop("FORCE_COLOR", None)
                process = PtyProcess([program, str(LAUNCHER / script), "--name", "demo", "--output", str(choice)], env=env)
                try:
                    process.expect("siguiente")
                    process.send("m", "/", "q")
                    process.expect("Buscar / q")
                    process.send("backspace", "escaner")
                    process.expect("1 resultado")
                    process.send("enter", "e")
                    self.assertEqual(process.wait(), 0)
                    self.assertEqual(json.loads(choice.read_text())["effect"], "escaner")
                finally:
                    process.close()

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_real_prompt_session_shares_modal_and_restores_filtered_choices(self):
        sys.path.insert(0, str(ENGINEERING / AUDIT.parent))
        from pty_harness import PtyProcess, ScreenEmulator
        node = f"""
import {{createPinnedHeader}} from '{(LAUNCHER / "pinned-header.mjs").as_uri()}';
import {{createPromptSession}} from '{(PROMPTS / "node/index.mjs").as_uri()}';
const header = createPinnedHeader({{name:'EMULADOR', version:'1', description:'Prueba', stream:process.stderr}});
header.pin();
const session = createPromptSession({{toolName:'demo', shortcuts:header.shortcuts, interceptKey:header.handlePickerKey}});
try {{
  const choice = await session.select({{message:'Elegí entorno', choices:[{{value:'staging'}}, {{value:'local'}}]}});
  if (choice !== 'staging') process.exitCode = 1;
}} finally {{ session.close(); header.unpin(); }}
"""
        python = f"""
import sys
sys.path[:0] = [{str(LAUNCHER)!r}, {str(PROMPTS / "python")!r}]
from pinned_header import create_pinned_header
from cli_prompts import Choice, PromptSession, Shortcut, describe_key
header = create_pinned_header('EMULADOR', '1', 'Prueba', stream=sys.stderr)
header.pin()
shortcuts = [Shortcut((*item['keys'], describe_key(item['keys'][0]).name), item['action']) for item in header.shortcuts]
try:
    with PromptSession('demo', shortcuts=shortcuts, intercept_key=header.handle_picker_key, surface=header) as session:
        assert session.select('Elegí entorno', [Choice('staging'), Choice('local')]) == 'staging'
finally:
    header.unpin()
"""
        env = dict(os.environ, DEMO_AGENT="0", TERM="xterm-256color", COLORTERM="truecolor")
        for name in ("NO_COLOR", "CI", "FORCE_COLOR"):
            env.pop(name, None)
        # En procesos aislados, seleccionar Darwin antes de cargar los módulos reales.
        mac_node = "Object.defineProperty(process, 'platform', {value:'darwin'})"
        mac_python = "import sys; sys.platform='darwin'\n" + python
        for command, mac in [
            (["node", "--input-type=module", "-e", node], False),
            ([sys.executable, "-c", python], False),
            (["node", "--import", "data:text/javascript," + mac_node, "--input-type=module", "-e", node], True),
            ([sys.executable, "-c", mac_python], True),
        ]:
            process = PtyProcess(command, env=env, rows=40, columns=100)
            try:
                process.expect("Elegí entorno", 3)
                process.send("st")
                process.send("\x0e", "\x07", "\x02", "\x14", "\x12")
                view = ScreenEmulator(40, 100).feed(process.raw).viewport()
                self.assertNotIn("╭─", view)
                for state in ("brillo", "tokyo-night", "manual", "Ctrl+E", "Ctrl+P", "Ctrl+F"):
                    self.assertIn(state, view)
                for key, title, close in (("\x05", "Efectos", "escape"),
                                          ("\x10", "Paletas", "enter"),
                                          ("\x06", "Fuentes", "escape")):
                    process.send(key, pause=0.2)
                    opened = ScreenEmulator(40, 100).feed(process.raw).viewport()
                    self.assertIn(title, opened)
                    self.assertIn("╭─", opened)
                    process.send("down", close, pause=0.2)
                    restored = ScreenEmulator(40, 100).feed(process.raw).viewport()
                    self.assertNotIn("╭─", restored)
                    self.assertIn("Elegí entorno", restored)
                    self.assertIn("staging", restored)
                    self.assertNotIn("local", restored)
                process.send("enter")
                self.assertEqual(process.wait(), 0)
            finally:
                process.close()

    def test_choice_audit_checks_alignment_focus_color_icons_and_scroll(self):
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "choices"
            args = ("--profile", "choices", "--accent", "#5ec4b6", "--capture", capture)
            good = ("? Seleccioná · 3/6 · PgUp/PgDn\r\n  ↑ 2 más\r\n"
                    "\x1b[38;2;94;196;182m❯\x1b[0m 🧭 Sol      dato A\r\n  🧪 Pruebas  dato B\r\n  ↓ 2 más")
            capture.write_text(good, encoding="utf-8")
            report = self.run_audit(*args)
            self.assertTrue({"VIS024", "VIS025", "VIS026", "CLI017", "CLI018"}.issubset(report["passed"]))
            self.assertIn("CLI019", report["unchecked"])
            for old, new, rule in (("🧪", "sin", "VIS024"), ("Sol      ", "Sol   ", "VIS025"),
                                   ("94;196", "93;196", "VIS026"), ("3/6", "4/6", "CLI018"),
                                   ("↓ 2", "↓ 1", "CLI018"), ("PgUp/PgDn", "", "CLI017")):
                capture.write_text(good.replace(old, new), encoding="utf-8")
                invalid = self.run_audit(*args, status=1)
                self.assertIn(rule, [item["rule"] for item in invalid["findings"]])
                self.assertNotIn("dato A", json.dumps(invalid))

    def test_rating_requires_five_ordered_positions(self):
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "stars"
            for stars, status in (("★ ★ ☆ ☆ ☆", 0), ("★ ☆ ★ ☆ ☆", 1), ("☆ ☆ ☆ ☆ ☆", 1), ("★★★", 1)):
                capture.write_text(stars, encoding="utf-8")
                report = self.run_audit("--profile", "rating", "--capture", capture, status=status)
                self.assertEqual("CLI021" in report["passed"], not status)
                self.assertIn("CLI022", report["unchecked"])

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_long_menus_are_aligned_and_both_page_keys_move_the_focus(self):
        for program, path in (("node", "node/example.mjs"), (sys.executable, "python/example.py")):
            report = self.run_audit("--profile", "choices", "--rows", "12", "--step", "¿A qué entorno", "enter",
                                    "--at", "¿Qué servicios", "--", program, PROMPTS / path)
            self.assertTrue({"CLI019", "VIS024", "VIS025"}.issubset(report["passed"]))

    def test_action_icons_have_equal_visible_width(self):
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "menu"
            for icon, status in (("🛡️", 0), ("🆕", 1)):
                capture.write_text(f"Acción\r\n❯ {icon} Crear   alta\r\n  🗑️ Borrar  baja", encoding="utf-8")
                report = self.run_audit("--profile", "choices", "--capture", capture, status=status)
                self.assertIn("VIS025", report["passed"])
                self.assertEqual("VIS024" in report["passed"], not status)

    def test_menu_accepts_stars_hourglasses_and_back_icons(self):
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "menu"
            for icon, status in (("⭐", 0), ("⏳", 0), ("↩️", 0), ("A", 1)):
                capture.write_text(f"Acción\r\n❯ {icon} Elegir", encoding="utf-8")
                report = self.run_audit("--profile", "choices", "--capture", capture, status=status)
                self.assertEqual("VIS024" in report["passed"], status == 0, icon)

    def findings_of(self, screen, *options, profile="choices"):
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "menu"
            capture.write_text(screen.replace("\n", "\r\n"), encoding="utf-8")
            result = subprocess.run([sys.executable, ROOT / "golfo-cli" / AUDIT, "--json", "--profile", profile, *options, "--capture", capture],
                                    capture_output=True, encoding="utf-8", timeout=HANG_LIMIT_SECONDS)
            report = json.loads(result.stdout)
            self.assertEqual(result.returncode, int(bool(report["findings"])), result.stderr)
            return {item["rule"] for item in report["findings"]}, set(report["passed"])

    def test_group_titles_do_not_cut_the_list(self):
        create = "── Crear\n  🎁 Alta     dato\n❯ 📦 Copia    dato\n  🧪 Prueba   dato\n"
        remove = "── Quitar\n  🧹 Limpiar  dato\n  🔒 Cerrar   dato\n  🔚 Vencer   dato"
        heading = "? ¿Qué hacés? · 2/6 · PgUp PgDn\n"
        found, passed = self.findings_of(heading + create + "\n" + remove)
        self.assertEqual(found, set())
        self.assertTrue({"CLI017", "CLI018", "VIS025", "VIS039"} <= passed)
        # Las filas del otro grupo también se revisan.
        self.assertEqual(self.findings_of(heading + create + "\n" + remove.replace("🔒 ", ""))[0], {"VIS024", "VIS025"})
        self.assertEqual(self.findings_of(heading + create + remove)[0], {"VIS039"}, "sin renglón en blanco")
        self.assertEqual(self.findings_of("? ¿Qué hacés?\n" + create)[0], {"VIS039"}, "un solo grupo")
        self.assertEqual(self.findings_of(heading + create + "\n── Vacío\n\n" + remove)[0], {"VIS039"}, "grupo sin opciones")

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_text_fields_keep_the_hint_and_the_legend_below(self):
        questions = {"placeholder": "Proyecto", "validation": "Código", "secret": "Token", "phrase": "Nombre del servicio", "other": "Etiqueta"}
        for kind, question in questions.items():
            with self.subTest(kind=kind):
                hint = ("--hint", "mi-proyecto") if kind == "placeholder" else ()
                report = self.run_audit("--profile", kind, "--at", question, *hint, "--", sys.executable, PROMPTS / "tests/field_demo.py", kind)
                self.assertIn("VIS041", report["passed"])
        report = self.run_audit("--profile", "placeholder", "--at", "Proyecto", "--hint", "mi-proyecto", "--", sys.executable,
                                PROMPTS / "tests/field_demo.py", "placeholder", "--beside", status=1)
        self.assertLessEqual({"VIS041", "CLI024"}, {item["rule"] for item in report["findings"]})

    def test_a_single_choice_cannot_repeat_the_previous_answer(self):
        answered = "✓ ¿Qué sección? › 🎁 Cupones\n? ¿Qué hacés?\n"
        back = "\n  \uf060  Volver atrás"
        for options, repeats in (("❯ 🎁 Cupones  altas" + back, True), ("❯ 🎁 Crear cupón" + back, False), ("❯ 🎁 Cupones\n  🧪 Pruebas", False)):
            found, passed = self.findings_of(answered + options)
            self.assertEqual(found, {"CLI068"} if repeats else set(), options)
            self.assertEqual("CLI068" in passed, not repeats)

    def test_navigation_uses_a_font_icon_and_never_an_emoji(self):
        for icon, valid in (("\uf060 ", True), ("← ", True), ("🔙", False), ("🔹", False)):
            for gap in ("\n", "\n\n"):  # los kits dejan un renglón en blanco antes de la navegación
                found, passed = self.findings_of(f"? ¿Qué hacés?\n❯ 🎁 Crear cupón{gap}  {icon} Volver atrás\n\n Ctrl+A  Volver atrás")
                self.assertEqual(found, set() if valid else {"VIS040"}, icon)
                self.assertEqual("VIS040" in passed, valid)
                self.assertIn("VIS024", passed)

    def test_announced_shortcuts_need_their_own_byte(self):
        for key, valid in (("Ctrl+T", True), ("Ctrl+C", True), ("Ctrl+H", False), ("⌃M", False), ("Ctrl+[", False)):
            self.assertEqual(self.findings_of(f"? ¿Qué?\n❯ 🎁 Alta\n\n {key}  menú")[0], set() if valid else {"CLI069"}, key)

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_grouped_menus_of_both_kits_pass_the_list_rules(self):
        for program, script in (("node", "tests/mouse-demo.mjs"), (sys.executable, "tests/mouse_demo.py")):
            with self.subTest(program=program):
                report = self.run_audit("--profile", "choices", "--at", "Acción", "--", program, PROMPTS / script)
                self.assertTrue({"VIS039", "CLI069"} <= set(report["passed"]))

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_launcher_reads_the_initial_values_of_the_project(self):
        program = """import sys
sys.path.insert(0, sys.argv[1])
from cli_prompts import PromptSession
with PromptSession('prompts-demo', version='1.0.0', description='Prueba', effect='espiral', palette='nord', font='arcade') as session:
    session.confirm('¿Continuar?')
"""
        command = ("--at", "¿Continuar?", "--", sys.executable, "-c", program, PROMPTS / "python")
        report = self.run_audit("--profile", "launcher", *command, status=1)
        self.assertEqual([(item["rule"], item["actual"]) for item in report["findings"]],
                         [("VIS023", "--initial-effect espiral --initial-palette nord --initial-font arcade")])
        with tempfile.TemporaryDirectory() as directory:
            saved = Path(directory) / "launcher.json"
            saved.write_text(json.dumps({"effect": "espiral", "palette": "nord", "font": "arcade"}), encoding="utf-8")
            self.run_audit("--profile", "launcher", "--initial-from", saved, *command)
            self.run_audit("--profile", "launcher", "--initial-from", saved, "--initial-font", "original", *command, status=1)

    def test_a_broken_launcher_file_only_stops_who_names_it(self):
        with tempfile.TemporaryDirectory() as directory:
            broken = Path(directory) / "launcher.json"
            for content in ("{roto", "[]"):
                broken.write_text(content, encoding="utf-8")

                def audit(*args):
                    return subprocess.run([sys.executable, ROOT / "golfo-cli" / AUDIT, "--json", *args], timeout=HANG_LIMIT_SECONDS, capture_output=True, encoding="utf-8",
                                          env=dict(os.environ, VIVID_LAUNCHER_CONFIG_DIR=directory, PROMPTS_DEMO_AGENT="0", PYTHONPATH=str(PROMPTS / "python")))
                self.assertEqual(audit("--profile", "json", "--", sys.executable, "-c", "print('{}')").returncode, 0)
                if os.name != "nt":
                    program = ("from cli_prompts import PromptSession\nwith PromptSession('prompts-demo', version='1.0.0', description='Prueba') as session:\n"
                               "    session.confirm('¿Continuar?')")
                    command = ("--profile", "launcher", "--at", "¿Continuar?", "--", sys.executable, "-c", program)
                    current = audit(*command)
                    self.assertEqual(current.returncode, 0, current.stdout + current.stderr)
                    named = audit("--initial-from", broken, *command)
                    self.assertEqual(named.returncode, 2)
                    self.assertIn("launcher.json", named.stderr)

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_confirmation_matches_enter_to_both_button_defaults(self):
        python = """import sys
sys.path.insert(0, sys.argv[1])
from cli_prompts import PromptSession
with PromptSession('prompts-demo') as session:
    session.confirm('¿Continuar?', destructive=True)
"""
        node = """import {pathToFileURL} from 'node:url';
const {createPromptSession} = await import(pathToFileURL(process.argv[1]));
const session = createPromptSession({toolName: 'prompts-demo'});
await session.confirm({message:'¿Continuar?'});
session.close();"""
        programs = [[sys.executable, "-c", python, PROMPTS / "python"],
                    ["node", "--input-type=module", "-e", node, PROMPTS / "node/index.mjs"]]
        for program in programs:
            with self.subTest(program=program[0]):
                report = self.run_audit("--profile", "confirm", "--at", "¿Continuar?", "--", *program)
                self.assertTrue({"CLI029", "VIS030"}.issubset(report["passed"]))

    def test_confirmation_checks_the_actual_action_of_each_key(self):
        sys.path.insert(0, str(ENGINEERING / AUDIT.parent))
        from controls import confirmation_legend
        self.assertTrue(confirmation_legend("s sí   n no   Enter sí", "sí"))
        self.assertTrue(confirmation_legend("s sí   n / Enter no", "no"))
        self.assertFalse(confirmation_legend("s sí   n / Enter no", "sí"))
        self.assertFalse(confirmation_legend("s / Enter sí   n / Enter no", "no"))
        self.assertFalse(confirmation_legend("s / Enter no   n sí", "no"))

    def test_static_table_validates_alignment_without_driving_a_menu(self):
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "tabla"
            valid = "Nombre    Total\nSol           3\nLuna         15\n"
            capture.write_text(valid, encoding="utf-8")
            result = self.run_audit("--profile", "table", "--capture", capture)
            self.assertIn("VIS034", result["passed"])
            for rule in ("CLI035", "CLI036", "CLI042", "CLI047", "VIS032"):
                self.assertIn(rule, result["unchecked"])
            capture.write_text(valid.replace("Luna  ", "Luna "), encoding="utf-8")
            invalid = self.run_audit("--profile", "table", "--capture", capture, status=1)
            self.assertIn("VIS034", [item["rule"] for item in invalid["findings"]])
            self.assertIn("VIS075", result["passed"])
            capture.write_text("Nombre  Total\nSol     3\nLuna    15\n", encoding="utf-8")
            numbers = self.run_audit("--profile", "table", "--capture", capture, status=1)
            self.assertEqual({item["rule"] for item in numbers["findings"]}, {"VIS075"})
            command = "import sys; assert not sys.stdin.read(); print(" + repr(valid) + ")"
            report = self.run_audit("--profile", "table", "--", sys.executable, "-c", command)
            self.assertIn("CLI010", report["passed"])

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_invalid_controls_do_not_pass_merely_because_the_question_is_visible(self):
        program = "import time; print('Pregunta activa', flush=True); time.sleep(15)"
        for profile, expected in (("number", "CLI027"), ("radio", "CLI039"), ("switches", "CLI034"),
                                  ("states", "VIS028"), ("summary", "VIS029"), ("confirm", "VIS030")):
            with self.subTest(profile=profile):
                result = self.run_audit("--profile", profile, "--at", "Pregunta activa",
                                        "--", sys.executable, "-c", program, status=1)
                self.assertIn(expected, [item["rule"] for item in result["findings"]])

    def test_the_table_is_the_only_block_that_aligns_columns(self):
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "tabla"
            table = "Nombre    Total\nSol           3\nLuna         15\n"
            capture.write_text(f"Origen  prueba\n\n{table}\nTotal  18\n", encoding="utf-8")
            self.run_audit("--profile", "table", "--capture", capture)
            capture.write_text(f"Origen  prueba\n\n{table.replace('Luna  ', 'Luna ')}", encoding="utf-8")
            report = self.run_audit("--profile", "table", "--capture", capture, status=1)
            self.assertEqual([item["rule"] for item in report["findings"]], ["VIS034"])

    def test_plain_output_measures_80_columns_and_keeps_urls_whole(self):
        url = "https://ejemplo.test/" + "a" * 80
        for text, profile, expected in [("a " * 45, "pipe", ["VIS002"]), ("a " * 45, "agent", []), (url, "pipe", []),
                                        (f"  Ver {url}", "pipe", []), ("palabra" * 13, "pipe", ["VIS002"])]:
            with self.subTest(text=text[:12], profile=profile):
                report = self.run_audit("--profile", profile, "--", sys.executable, "-c", f"print({text!r})", status=int(bool(expected)))
                self.assertEqual([item["rule"] for item in report["findings"]], expected)

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_interactive_profiles_hide_the_agent_that_runs_them(self):
        program = ("import os, sys, time\nif any(name in os.environ for name in ('CLAUDECODE', 'AI_AGENT', 'CODEX_THREAD_ID')): sys.exit(2)\n"
                   "print('Pregunta activa', flush=True)\ntry: time.sleep(15)\nexcept KeyboardInterrupt: sys.exit(130)")
        with unittest.mock.patch.dict(os.environ, CLAUDECODE="1", AI_AGENT="1", CODEX_THREAD_ID="1"):
            report = self.run_audit("--profile", "no-color", "--at", "Pregunta activa", "--", sys.executable, "-c", program)
        self.assertIn("CLI012", report["passed"])

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_states_accept_the_glyphs_of_both_skills(self):
        for glyphs, colors, expected in [("✓–↻!✗", (32, 90, 36, 33, 31), 0), ("✔↷~!✖", (32, 90, 36, 33, 31), 0), ("✔↷~!✖", (32,) * 5, 1)]:
            lines = "\\n".join(f"\\x1b[{color}m{glyph}\\x1b[0m {word}" for glyph, color, word in zip(glyphs, colors, ("Hecho", "Omitido", "Cambio", "Aviso", "Error")))
            program = f"import sys, time\nsys.stderr.write('Estados\\n{lines}\\n'); sys.stderr.flush()\ntry: time.sleep(15)\nexcept KeyboardInterrupt: sys.exit(130)"
            with self.subTest(glyphs=glyphs, colors=colors):
                report = self.run_audit("--profile", "states", "--at", "Estados", "--", sys.executable, "-c", program, status=expected)
                self.assertEqual([item["rule"] for item in report["findings"]], ["VIS028"] if expected else [])

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_a_select_is_an_exclusive_choice_without_marks(self):
        demo = Path(__file__).with_name("list_demo.py")
        self.assertIn("CLI039", self.run_audit("--profile", "radio", "--at", "¿Qué hacemos?", "--", sys.executable, demo, "select")["passed"])

    def test_wizard_step_is_not_a_page_counter(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "wizard"
            source.write_text("? [1/3] Entorno\r\n❯ 🧪 Test\r\n  📦 Local", encoding="utf-8")
            report = self.run_audit("--profile", "choices", "--capture", source)
            self.assertIn("CLI017", report["unchecked"])
            self.assertIn("VIS024", report["passed"])

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_wide_header_keeps_controls_next_to_the_title(self):
        report = self.run_audit("--profile", "launcher", "--columns", "220", "--at", "¿En qué entorno",
                                "--", sys.executable, LAUNCHER / "demo.py", "--fast")
        self.assertTrue({"VIS035", "VIS014", "VIS019"}.issubset(report["passed"]))

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_mac_header_audit_drives_control_letters(self):
        preload = "data:text/javascript,Object.defineProperty(process,'platform',{value:'darwin'})"
        report = self.run_audit("--profile", "launcher", "--at", "¿En qué entorno", "--",
                                "node", "--import", preload, LAUNCHER / "demo.mjs", "--fast")
        self.assertTrue({"VIS007", "VIS019", "VIS021"}.issubset(report["passed"]))

    @unittest.skipIf(os.name == "nt", "la CI sin pywinpty no ofrece ConPTY")
    def test_delayed_mode_redraw(self):
        sys.path.insert(0, str(ENGINEERING / AUDIT.parent))
        from audit import wait_for_mode
        from pty_harness import PtyProcess
        script = """import time
print('⌃T  manual', end='', flush=True)
time.sleep(0.35)
print('\\r⌃T  auto 12s', flush=True)
"""
        process = PtyProcess([sys.executable, "-c", script])
        try:
            process.expect("manual")
            self.assertEqual(wait_for_mode(process, "⌃T", "auto")[1:], ("auto", 12))
            self.assertEqual(wait_for_mode(process, "⌃T", "manual")[1:], ("auto", 12))
        finally:
            process.close()

    def test_menu_key_parity(self):
        node = """
Object.defineProperty(process, 'platform', {value: process.argv[1]});
const {describeKey} = await import('./keys.mjs');
process.stdout.write(['\\x18', 'x', '\\x1bOP'].map(key => describeKey(key).name).join(','));
"""
        python = """
import importlib, sys
from cli_prompts import keys
sys.platform = sys.argv[1]
importlib.reload(keys)
print(','.join(keys.describe_key(key).name for key in ('\\x18', 'x', '\\x1bOP')), end='')
"""
        for platform in ("darwin", "linux", "win32"):
            actual = subprocess.check_output(["node", "--input-type=module", "-e", node, platform], cwd=PROMPTS / "node")
            other = subprocess.check_output([sys.executable, "-c", python, platform], cwd=PROMPTS / "python")
            self.assertEqual(actual, other)
            self.assertEqual(actual, b"f1,character,f1" if platform == "darwin" else b"unknown,character,f1")

    def test_mac_header_rejects_mixed_shortcuts(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "header"
            snapshot.write_text("DEMO\r\n\r\n ⌃N  ⌃T  ⌃F  ⌃R\r\n ⌃P  Ctrl+F2  ⌃B  ⌃G\r\n\r\n\r\nv1.0.0 · Demo", encoding="utf-8")
            report = self.run_audit("--profile", "launcher", "--capture", snapshot, status=1)
            self.assertIn("VIS019", [item["rule"] for item in report["findings"]])

    def test_long_legend_matches_between_languages(self):
        sys.path.insert(0, str(PROMPTS / "python"))
        from cli_prompts.legend import layout_legend
        from cli_prompts.style import Painter
        pairs = [("Inicio", "primera"), ("Fin", "última"), ("T", "tamaño"), ("G", "página"),
                 ("Shift+S", "sin orden"), ("V", "columnas"), ("X", "limpiar"), ("F1", "salir")]
        script = """import {layoutLegend} from './legend.mjs';
        import {createPainter} from './style.mjs';
        const painter = createPainter(24);
        const [pairs, widths] = JSON.parse(process.argv[1]);
        process.stdout.write(JSON.stringify(widths.map(width => layoutLegend(pairs, width,
          {paintKey: painter.key, paintMuted: painter.muted}))));"""
        widths = [36, 60, 80, 120]
        node = subprocess.check_output(["node", "--input-type=module", "-e", script, json.dumps([pairs, widths])],
                                       cwd=PROMPTS / "node")
        painter = Painter(24)
        expected = [layout_legend(pairs, width, painter.key, painter.muted) for width in widths]
        self.assertEqual(json.loads(node), expected)
        self.assertLess(len(expected[-1]), len(expected[0]))
        self.assertEqual(len(expected[-1]), 2)
