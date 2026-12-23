"""Una copia vieja del kit: se avisa, se pone al día sola y lo que alguien modificó no se pierde."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[5] / "tools/cli-audit"
HISTORY = json.loads((TOOLS / "kit-history.json").read_text(encoding="utf-8"))
PROMPTS = Path(__file__).resolve().parents[1]
SOURCES = {"node": PROMPTS / "node", "python": PROMPTS / "python/cli_prompts"}
MANUAL = "// cambio del proyecto\n"


def run(tool, *arguments):
    result = subprocess.run([sys.executable, TOOLS / tool, *map(str, arguments)], capture_output=True, encoding="utf-8", timeout=30)
    if not result.stdout:
        raise AssertionError(f"{tool} no escribió nada: {result.stderr}")
    return result.returncode, json.loads(result.stdout)


class KitTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name)
        self.copy = self.project / "src/prompts"

    def install(self, runtime="node"):
        status, report = run("kit.py", "install", "prompts", runtime, self.copy)
        self.assertEqual((status, report["ok"]), (0, True), report)

    def age(self, name):
        """Deja un módulo como en una versión publicada antes: la historia de prueba conoce ese contenido."""
        content = b"export const old = true;\n"
        (self.copy / name).write_bytes(content)
        return hashlib.sha256(content).hexdigest()[:12]

    def test_installs_every_module_and_the_copy_is_current(self):
        for runtime, source in SOURCES.items():
            with self.subTest(runtime=runtime):
                self.copy = self.project / runtime
                self.install(runtime)
                names = {path.name for path in source.iterdir() if path.name in HISTORY["prompts"]}
                self.assertEqual({path.name for path in self.copy.iterdir()}, names)
                self.assertEqual(run("kit.py", "check", self.copy)[0], 0)
                # Los módulos del kit no son código del proyecto.
                status, report = run("lint.py", "--json", self.copy)
                self.assertEqual((status, report["findings"], report["files"]), (0, [], []))

    def test_warns_about_an_old_copy_and_updates_it(self):
        plugin = self.project / "plugin"
        shutil.copytree(TOOLS, plugin / "tools/cli-audit", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(TOOLS.parent / "terminal-ui", plugin / "tools/terminal-ui")
        shutil.copytree(SOURCES["node"], plugin / "skills/interactive-cli-design/scripts/prompts/node")
        self.install()
        old = self.age("matching.mjs")
        history = json.loads(json.dumps(HISTORY))
        history["prompts"]["matching.mjs"].insert(0, old)
        (plugin / "tools/cli-audit/kit-history.json").write_text(json.dumps(history), encoding="utf-8")
        (self.copy / "flow.mjs").unlink()
        tools = plugin / "tools/cli-audit"

        status, report = run(tools / "lint.py", "--json", self.project / "src")
        self.assertEqual((status, [finding["rule"] for finding in report["findings"]]), (1, ["LINT016"]), report)
        self.assertEqual(run(tools / "kit.py", "check", self.project / "src")[0], 1)

        # Con un módulo modificado no se escribe nada: mezclar versiones rompe el kit.
        (self.copy / "style.mjs").write_text(MANUAL, encoding="utf-8")
        status, report = run(tools / "kit.py", "update", self.project / "src")
        self.assertEqual((status, report["copies"][0]["conflicts"], report["copies"][0]["updated"]), (1, ["style.mjs"], []))
        self.assertEqual((self.copy / "style.mjs").read_text(encoding="utf-8"), MANUAL)
        self.assertFalse((self.copy / "flow.mjs").exists())

        status, report = run(tools / "kit.py", "update", self.project / "src", "--replace", "style.mjs")
        self.assertEqual((status, report["copies"][0]["updated"]), (0, ["flow.mjs", "matching.mjs", "style.mjs"]))
        for name in ("flow.mjs", "matching.mjs", "style.mjs"):
            self.assertEqual((self.copy / name).read_bytes(), (SOURCES["node"] / name).read_bytes())
        self.assertEqual(run(tools / "lint.py", "--json", self.project / "src")[0], 0)

    def test_restores_a_missing_module_when_the_rest_is_current(self):
        for runtime, name in (("node", "flow.mjs"), ("python", "flow.py"), ("node", "palettes.json")):
            with self.subTest(runtime=runtime, name=name):
                self.copy = self.project / runtime / name.replace(".", "-")
                self.install(runtime)
                (self.copy / name).unlink()
                status, report = run("kit.py", "check", self.copy)
                self.assertEqual((status, report["ok"], report["copies"][0]["missing"]), (1, False, [name]))
                self.assertEqual([finding["rule"] for finding in run("lint.py", "--json", self.copy)[1]["findings"]], ["LINT016"])
                status, report = run("kit.py", "update", self.copy)
                self.assertEqual((status, report["copies"][0]["updated"]), (0, [name]))
                self.assertEqual(run("kit.py", "check", self.copy)[0], 0)

    def test_a_modified_copy_is_not_an_old_one(self):
        self.install()
        (self.copy / "style.mjs").write_text(MANUAL, encoding="utf-8")
        status, report = run("lint.py", "--json", self.copy)
        self.assertEqual((status, report["findings"], report["unchecked"]), (0, [], [str(self.copy / "style.mjs")]))

    def test_leaves_a_file_with_the_same_name_alone(self):
        self.project.joinpath("kit.py").write_text("print('mi kit')\n", encoding="utf-8")
        self.assertEqual(run("kit.py", "update", self.project), (0, {"ok": True, "copies": []}))


if __name__ == "__main__":
    unittest.main()
