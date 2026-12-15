import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import os
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import ensure_tools  # noqa: E402
from terminal_style import StepPrinter  # noqa: E402
from test_skill_version import PublishedSkill, SKILL_TEXT  # noqa: E402
import skill_version  # noqa: E402
from constants import SKILL_VERSION_CHECK_SKIP_ENVIRONMENT as SKIP_ENVIRONMENT  # noqa: E402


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

    def test_ribbon_requires_a_working_drawtext_filter(self):
        for code, output, ready in [(0, " T. drawtext V->V Draw text", True),
                                    (0, " .. drawbox V->V drawtext", False),
                                    (1, " T. drawtext V->V", False)]:
            with self.subTest(code=code, output=output):
                run = run_from({"ffmpeg -hide_banner -filters": (code, output)})
                requirement, = ensure_tools.collect_requirements(
                    None, which_from("ffmpeg", "ffprobe", "brew"), run, False, "Darwin")
                self.assertEqual(requirement["ok"], ready)
                if not ready:
                    self.assertIn("ffmpeg-full", requirement["manual"])
                    self.assertIn("PATH", requirement["manual"])

    def test_requirements_without_project_only_cover_ffmpeg(self):
        requirements = ensure_tools.collect_requirements(None, which_from("ffmpeg"), run_from({}), False, "Linux")
        self.assertEqual([(item["id"], item["ok"]) for item in requirements], [("ffmpeg", False)])
        self.assertIn("ffprobe", requirements[0]["detail"])


class SkillUpdateTests(unittest.TestCase):
    def requirement(self, installed, published, agent, *available):
        skill = PublishedSkill(SKILL_TEXT.format(version=published))
        self.addCleanup(skill.close)
        return ensure_tools.skill_update_requirement(
            installed, lambda: skill_version.fetch_remote_version(skill.url), agent,
            which_from(*available))

    def test_current_or_newer_skill_passes(self):
        self.assertTrue(self.requirement("1.5.0", "1.5.0", "claude", "claude")["ok"])
        self.assertTrue(self.requirement("1.6.0", "1.5.0", None)["ok"])

    def test_stale_skill_carries_the_update_commands_of_the_detected_agent(self):
        claude = self.requirement("1.0.0", "1.5.0", "claude", "claude")
        self.assertFalse(claude["ok"])
        self.assertIn("1.5.0", claude["detail"])
        self.assertEqual(list(claude["commands"]), [
            ["claude", "plugin", "marketplace", "update", "golfo-marketplace"],
            ["claude", "plugin", "update", "golfo-android@golfo-marketplace"]])
        self.assertEqual(list(self.requirement("1.0.0", "1.5.0", "codex", "codex")["commands"]),
                         [["codex", "plugin", "marketplace", "upgrade", "golfo-marketplace"]])
        self.assertEqual(list(self.requirement("1.0.0", "1.5.0", "hermes", "hermes")["commands"]),
                         [["hermes", "plugins", "update", "golfo-android"]])

    def test_stale_skill_of_a_known_agent_without_its_cli_is_left_as_instructions(self):
        requirement = self.requirement("1.0.0", "1.5.0", "claude")
        self.assertFalse(requirement["ok"])
        self.assertNotIn("commands", requirement)
        for command in ("claude plugin update golfo-android@golfo-marketplace",
                        "codex plugin marketplace upgrade golfo-marketplace",
                        "hermes plugins update golfo-android", "reiniciá"):
            self.assertIn(command, requirement["manual"])

    def test_stale_copy_no_agent_installed_only_warns(self):
        requirement = self.requirement("1.5.0", "1.6.0", None, "claude")
        self.assertTrue(requirement["ok"])
        self.assertEqual(requirement["level"], "warning")
        self.assertIn("1.6.0", requirement["detail"])
        self.assertIn("claude plugin update golfo-android@golfo-marketplace", requirement["detail"])

    def test_skipping_the_check_never_reads_the_remote(self):
        def fail_if_fetched():
            raise AssertionError("the remote must not be read")
        requirement = ensure_tools.skill_update_requirement(
            "1.0.0", fail_if_fetched, "claude", which_from("claude"), skip_check=True)
        self.assertTrue(requirement["ok"])
        self.assertEqual(requirement["level"], "warning")

    def test_without_network_it_warns_instead_of_failing(self):
        requirement = ensure_tools.skill_update_requirement(
            "1.0.0", lambda: (None, "URLError: timed out"), "claude", which_from("claude"))
        self.assertTrue(requirement["ok"])
        self.assertEqual(requirement["level"], "warning")
        self.assertIn("no pude compararla", requirement["detail"])

    def test_requirements_list_the_skill_first(self):
        skill = {"id": "skill", "ok": True, "detail": "skill 1.0.0", "command": None}
        requirements = ensure_tools.collect_requirements(None, which_from("ffmpeg", "ffprobe"),
                                                         run_from({}), False, "Linux", False, skill)
        self.assertEqual([item["id"] for item in requirements], ["skill", "ffmpeg"])


class CommandLineTests(unittest.TestCase):
    def run_script(self, remote_url, *arguments):
        environment = {**os.environ, "NO_COLOR": "1",
                       skill_version.SKILL_REMOTE_URL_ENVIRONMENT: remote_url}
        return subprocess.run([sys.executable, str(SCRIPTS / "ensure_tools.py"), *arguments],
                              capture_output=True, text=True, env=environment)

    def run_with_tools(self, remote_url, extra_environment=None):
        """Run from the checkout (no agent installed it) with fake ffmpeg and ffprobe present."""
        with tempfile.TemporaryDirectory() as bin_directory:
            for tool in ("ffmpeg", "ffprobe"):
                tool_path = Path(bin_directory) / tool
                tool_path.write_text("#!/bin/sh\necho ' T. drawtext V->V'\n")
                tool_path.chmod(0o755)
            environment = {**os.environ, "NO_COLOR": "1", "HOME": bin_directory,
                           "PATH": bin_directory + os.pathsep + os.environ["PATH"],
                           skill_version.SKILL_REMOTE_URL_ENVIRONMENT: remote_url}
            environment.pop(SKIP_ENVIRONMENT, None)
            environment.update(extra_environment or {})
            return subprocess.run([sys.executable, str(SCRIPTS / "ensure_tools.py"),
                                   "--no-input"], capture_output=True, text=True, env=environment)

    def test_a_stale_development_checkout_warns_and_exits_zero(self):
        skill = PublishedSkill(SKILL_TEXT.format(version="99.0.0"))
        self.addCleanup(skill.close)
        completed = self.run_with_tools(skill.url)
        self.assertIn("está detrás de la publicada (99.0.0)", completed.stdout)
        self.assertIn("claude plugin update golfo-android@golfo-marketplace", completed.stdout)
        self.assertIn("hermes plugins update golfo-android", completed.stdout)
        self.assertEqual(completed.returncode, 0, completed.stdout)

    def test_the_skip_variable_never_queries_the_network(self):
        skill = PublishedSkill(SKILL_TEXT.format(version="99.0.0"))
        self.addCleanup(skill.close)
        completed = self.run_with_tools(skill.url, {SKIP_ENVIRONMENT: "1"})
        self.assertIn("comparación con la publicada omitida", completed.stdout)
        self.assertNotIn("99.0.0", completed.stdout)
        self.assertEqual(completed.returncode, 0, completed.stdout)

    def test_a_current_skill_and_a_dead_server_never_block_on_the_skill(self):
        skill = PublishedSkill(SKILL_TEXT.format(version="0.0.1"))
        self.addCleanup(skill.close)
        self.assertIn("(última publicada)", self.run_script(skill.url, "--no-input").stdout)
        offline = self.run_script("http://127.0.0.1:9/SKILL.md", "--no-input")
        self.assertIn("no pude compararla con la publicada", offline.stdout)
        self.assertNotIn("está detrás", offline.stdout)

    def test_invalid_arguments_exit_with_usage_code(self):
        completed = subprocess.run([sys.executable, str(SCRIPTS / "ensure_tools.py"), "--bogus"],
                                   capture_output=True, text=True)
        self.assertEqual(completed.returncode, ensure_tools.EXIT_USAGE)

    def test_a_repeated_project_is_rejected_instead_of_dropping_one(self):
        completed = subprocess.run([sys.executable, str(SCRIPTS / "ensure_tools.py"),
                                    "--project", "titulo", "--project", "cursor"],
                                   capture_output=True, text=True)
        self.assertEqual(completed.returncode, ensure_tools.EXIT_USAGE)
        self.assertIn("once for each project", completed.stderr)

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
