import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import ensure_tools  # noqa: E402
from terminal_style import StepPrinter  # noqa: E402


def which_from(*available):
    return lambda name: f"/usr/bin/{name}" if name in available else None


def run_from(outputs):
    """Command runner for a fixed set of answers; unknown commands behave as missing."""
    def run(command, cwd=None):
        return outputs.get(" ".join(command), (127, ""))
    return run


class SystemInstallCommandTests(unittest.TestCase):
    def test_linux_manager_uses_sudo_unless_root(self):
        which = which_from("pacman")
        self.assertEqual(ensure_tools.system_install_command("ffmpeg", which, False, "Linux"),
                         ["sudo", "pacman", "-S", "--needed", "--noconfirm", "ffmpeg"])
        self.assertEqual(ensure_tools.system_install_command("ffmpeg", which, True, "Linux"),
                         ["pacman", "-S", "--needed", "--noconfirm", "ffmpeg"])

    def test_node_prefers_mise_because_its_shims_shadow_system_node(self):
        self.assertEqual(
            ensure_tools.system_install_command("node", which_from("mise", "apt-get"), False, "Linux"),
            ["mise", "use", "-g", "node@24"])

    def test_brew_and_apt_package_lists(self):
        self.assertEqual(ensure_tools.system_install_command("ffmpeg", which_from("brew"), False, "Darwin"),
                         ["brew", "install", "ffmpeg"])
        self.assertEqual(ensure_tools.system_install_command("node", which_from("apt-get"), False, "Linux"),
                         ["sudo", "apt-get", "install", "-y", "nodejs", "npm"])

    def test_winget_only_on_windows_and_none_without_a_manager(self):
        self.assertIsNone(ensure_tools.system_install_command("ffmpeg", which_from("winget"), False, "Linux"))
        self.assertEqual(
            ensure_tools.system_install_command("ffmpeg", which_from("winget"), False, "Windows")[:4],
            ["winget", "install", "--exact", "--id"])
        self.assertIsNone(ensure_tools.system_install_command("unzip", which_from(), False, "Linux"))


class StatusTests(unittest.TestCase):
    def test_node_must_meet_the_hyperframes_minimum_and_have_npm(self):
        self.assertFalse(ensure_tools.node_status(run_from({}))[0])
        old = run_from({"node --version": (0, "v20.11.0\n"), "npm --version": (0, "10\n")})
        self.assertIn("anterior", ensure_tools.node_status(old)[1])
        no_npm = run_from({"node --version": (0, "v24.1.0\n")})
        self.assertIn("falta npm", ensure_tools.node_status(no_npm)[1])
        ready = run_from({"node --version": (0, "v24.1.0\n"), "npm --version": (0, "11.0.0\n")})
        self.assertEqual(ensure_tools.node_status(ready), (True, "Node.js 24.1.0"))

    def test_project_package_must_match_the_latest_release(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.assertFalse(ensure_tools.project_package_status(project, "gsap", run_from({}), True)[0])
            manifest = project / "node_modules" / "gsap" / "package.json"
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps({"version": "3.14.2"}))
            behind = run_from({"npm view gsap@latest version": (0, "3.15.0\n")})
            self.assertIn("detrás", ensure_tools.project_package_status(project, "gsap", behind, True)[1])
            current = run_from({"npm view gsap@latest version": (0, "3.14.2\n")})
            self.assertTrue(ensure_tools.project_package_status(project, "gsap", current, True)[0])
            offline = run_from({})
            ok, detail = ensure_tools.project_package_status(project, "gsap", offline, True)
            self.assertTrue(ok)
            self.assertIn("no respondió", detail)

    def test_chrome_status_reads_the_doctor_report(self):
        report = json.dumps({"checks": [{"name": "Chrome", "ok": True, "detail": "/cache/chrome"}]})
        run = run_from({"npx --no-install hyperframes doctor --json": (0, report)})
        self.assertEqual(ensure_tools.chrome_status(Path("."), run),
                         (True, "Chrome de HyperFrames: /cache/chrome"))
        self.assertFalse(ensure_tools.chrome_status(Path("."), run_from({}))[0])

    def test_requirements_without_project_only_cover_ffmpeg(self):
        requirements = ensure_tools.collect_requirements(None, which_from("ffmpeg"), run_from({}), False, "Linux")
        self.assertEqual([(item["id"], item["ok"]) for item in requirements], [("ffmpeg", False)])
        self.assertIn("ffprobe", requirements[0]["detail"])


class CommandLineTests(unittest.TestCase):
    def test_invalid_arguments_exit_with_usage_code(self):
        completed = subprocess.run([sys.executable, str(SCRIPTS / "ensure_tools.py"), "--bogus"],
                                   capture_output=True, text=True)
        self.assertEqual(completed.returncode, ensure_tools.EXIT_USAGE)

    def test_plain_output_has_no_escape_codes_and_color_output_does(self):
        plain, colored = io.StringIO(), io.StringIO()
        for stream, use_color in ((plain, False), (colored, True)):
            printer = StepPrinter(2, stream=stream, use_color=use_color)
            printer.step(1, "Detectar")
            printer.status("missing", "falta ffmpeg")
            printer.summary(False, "Faltan herramientas")
        self.assertNotIn("\033[", plain.getvalue())
        self.assertIn("[1/2] Detectar", plain.getvalue())
        self.assertIn("✖ falta ffmpeg", plain.getvalue())
        self.assertIn("\033[", colored.getvalue())


if __name__ == "__main__":
    unittest.main()
