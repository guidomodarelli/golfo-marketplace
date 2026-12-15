"""Detect, and on request install, what editing a demo and rendering its cursor need.

With `--record` it also checks adb, which record_demo.py drives the device with; when it
is missing it installs it with the system package manager (Homebrew first), so it updates
with the rest of the system, and only without a manager downloads the official Android SDK
Platform-Tools into the SDK folder.

Without `--install` it only reports what is missing and the exact commands that would
install it. With `--install` (how the skill runs it, without asking) it installs only what
is missing: FFmpeg, FFprobe and unzip with the system package manager, Node.js, the
latest `hyperframes` and `gsap` inside the project and the Chrome that HyperFrames
renders with.

It also compares the installed `metadata.version` of the skill with the one published on
`main` (the URL can be swapped with `GOLFO_SKILL_REMOTE_URL`). A stale skill is a missing
requirement: with `--install` the update command of the agent that installed it runs when
that is certain (the copy lives in its plugin folder and its CLI exists), otherwise the
commands of every agent are printed. Open sessions must restart to load the new version.
Without network it only warns that it could not compare. A copy that no agent installed
(a repository checkout, CI) only warns that it is behind: it is not a requirement, because
no agent command could update it. Setting `GOLFO_SKILL_SKIP_VERSION_CHECK` to any
non-empty value skips the comparison, and the network, altogether (repository CI sets it).

Exit codes: 0 everything present, 1 something missing (nothing installed),
2 an installation failed, 64 invalid arguments.
"""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from constants import (
    HYPERFRAMES_PRIVATE_ENVIRONMENT,
    NODE_INSTALL_MAJOR,
    NODE_MINIMUM_VERSION,
    PACKAGE_TAG,
    PROJECT_PACKAGES,
    SKILL_VERSION_CHECK_SKIP_ENVIRONMENT,
)
from skill_version import (
    AGENT_UPDATES,
    detect_agent,
    fetch_remote_version,
    installed_skill_version,
    parse_version,
)
from terminal_style import StepPrinter
import android_sdk

EXIT_MISSING = 1
EXIT_INSTALL_FAILED = 2
EXIT_USAGE = 64

# Package names per system package manager, in the order they are tried.
SYSTEM_PACKAGES = {
    "ffmpeg": {"brew": "ffmpeg", "winget": "Gyan.FFmpeg", "choco": "ffmpeg", "pacman": "ffmpeg",
               "apt-get": "ffmpeg", "dnf": "ffmpeg", "zypper": "ffmpeg"},
    "unzip": {"brew": "unzip", "pacman": "unzip", "apt-get": "unzip", "dnf": "unzip",
              "zypper": "unzip"},
    # adb (Android SDK Platform-Tools): through a manager it updates with the rest of the system.
    "adb": {"brew": "--cask android-platform-tools", "winget": "Google.PlatformTools", "choco": "adb",
            "pacman": "android-tools", "apt-get": "adb", "dnf": "android-tools",
            "zypper": "android-tools"},
    "node": {"brew": "node", "winget": "OpenJS.NodeJS.LTS", "choco": "nodejs-lts",
             "pacman": "nodejs npm", "apt-get": "nodejs npm", "dnf": "nodejs npm",
             "zypper": "nodejs npm"},
}
MANAGER_ORDER = ("brew", "winget", "choco", "pacman", "apt-get", "dnf", "zypper")
NEEDS_ROOT = {"pacman", "apt-get", "dnf", "zypper"}


def run_quiet(command, cwd=None):
    """Run a command and return `(exit code, stdout)`; a missing program gives 127."""
    try:
        completed = subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                                   env={**os.environ, **HYPERFRAMES_PRIVATE_ENVIRONMENT})
    except OSError:
        return 127, ""
    return completed.returncode, completed.stdout


def system_install_command(tool, which, is_root, system_name):
    """Return the command that installs a system tool, or None when no manager fits.

    A Linux manager runs through `sudo` unless the process is already root. Node.js goes
    through mise first when it is present, because its shims shadow a system Node.js.
    """
    if tool == "node" and which("mise"):
        return ["mise", "use", "-g", f"node@{NODE_INSTALL_MAJOR}"]
    for manager in MANAGER_ORDER:
        package = SYSTEM_PACKAGES[tool].get(manager)
        if not package or not which(manager):
            continue
        if manager == "winget" and system_name != "Windows":
            continue
        names = package.split()
        command = {
            "brew": ["brew", "install", *names],
            "winget": ["winget", "install", "--exact", "--id", *names,
                       "--accept-package-agreements", "--accept-source-agreements"],
            "choco": ["choco", "install", "-y", *names],
            "pacman": ["pacman", "-S", "--needed", "--noconfirm", *names],
            "apt-get": ["apt-get", "install", "-y", *names],
            "dnf": ["dnf", "install", "-y", *names],
            "zypper": ["zypper", "--non-interactive", "install", *names],
        }[manager]
        if manager in NEEDS_ROOT and not is_root:
            command = ["sudo", *command]
        return command
    return None


def node_status(run):
    code, output = run(["node", "--version"])
    version = parse_version(output) if code == 0 else None
    if version is None:
        return False, "Node.js no está disponible"
    label = ".".join(map(str, version))
    if version < NODE_MINIMUM_VERSION:
        minimum = ".".join(map(str, NODE_MINIMUM_VERSION))
        return False, f"Node.js {label} es anterior a la mínima de HyperFrames ({minimum})"
    npm_code, _ = run(["npm", "--version"])
    if npm_code != 0:
        return False, f"Node.js {label} está, pero falta npm"
    return True, f"Node.js {label}"


def installed_package_version(project, package):
    manifest = project / "node_modules" / package / "package.json"
    try:
        return json.loads(manifest.read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError):
        return None


def project_package_status(project, package, run, node_ready):
    """A package is current when it is installed at the version npm tags as latest."""
    installed = installed_package_version(project, package)
    if installed is None:
        return False, f"{package} no está instalado en el proyecto"
    if not node_ready:
        return True, f"{package} {installed} (no se pudo comparar con la última sin npm)"
    code, output = run(["npm", "view", f"{package}@{PACKAGE_TAG}", "version"])
    latest = output.strip()
    if code != 0 or not latest:
        return True, f"{package} {installed} (npm no respondió; no se comparó con la última)"
    if installed != latest:
        return False, f"{package} {installed} está detrás de la última ({latest})"
    return True, f"{package} {installed} (última)"


def chrome_status(project, run):
    code, output = run(["npx", "--no-install", "hyperframes", "doctor", "--json"], cwd=project)
    try:
        outcomes = json.loads(output).get("checks") or json.loads(output).get("outcomes") or []
    except ValueError:
        outcomes = []
    for outcome in outcomes:
        if "chrome" in str(outcome.get("name", "")).lower():
            detail = outcome.get("detail") or ""
            return bool(outcome.get("ok")), f"Chrome de HyperFrames: {detail}".strip()
    if code != 0:
        return False, "Chrome de HyperFrames: no se pudo consultar `hyperframes doctor`"
    return False, "Chrome de HyperFrames: `hyperframes doctor` no lo reportó"


def adb_requirement(which, is_root, system_name):
    """adb through the package manager when there is one, else the official SDK download."""
    adb = android_sdk.find_adb(which=which)
    command = system_install_command("adb", which, is_root, system_name) or [
        sys.executable, str(Path(__file__).with_name("android_sdk.py")), "install",
        str(android_sdk.default_sdk_root())]
    return {
        "id": "adb", "ok": bool(adb),
        "detail": f"adb ({adb})" if adb else "falta adb (Android SDK Platform-Tools)",
        "command": command,
    }


def update_instructions():
    """Every agent's update commands, one line each, for when the agent is not certain."""
    return "; ".join(f"{update['label']}: " + " && ".join(" ".join(command)
                                                          for command in update["commands"])
                     for update in AGENT_UPDATES.values())


def skill_update_requirement(installed, fetch_remote, agent, which, skip_check=False):
    """The skill is current when its `metadata.version` reaches the published one.

    Without network (or a readable answer) it still passes, as a warning: the check must
    not stop an edit. A stale skill carries the update commands of the agent that
    installed it; when that agent is not certain, or its CLI is missing, it carries the
    instructions of all of them for the user to run. A copy no agent installed
    (`agent` is None: a checkout, CI) is never a requirement, only a warning, and
    `skip_check` skips the comparison without reading the remote at all.
    """
    if skip_check:
        return {"id": "skill", "ok": True, "level": "warning", "command": None,
                "detail": f"skill {installed or '?'} (comparación con la publicada omitida)"}
    published, reason = fetch_remote()
    if published is None or installed is None:
        why = reason or "no se pudo leer la versión instalada"
        return {"id": "skill", "ok": True, "level": "warning", "command": None,
                "detail": f"skill {installed or '?'} (no pude compararla con la publicada: {why})"}
    if (parse_version(installed) or ()) >= (parse_version(published) or ()):
        return {"id": "skill", "ok": True, "command": None,
                "detail": f"skill {installed} (última publicada)"}
    detail = f"skill {installed} está detrás de la publicada ({published})"
    if agent is None:
        return {"id": "skill", "ok": True, "level": "warning", "command": None,
                "detail": f"{detail}; esta copia no la instaló un agente: actualizala con el "
                          f"comando de tu agente ({update_instructions()})"}
    update = AGENT_UPDATES[agent]
    if not which(update["commands"][0][0]):
        return {"id": "skill", "ok": False, "command": None, "detail": detail,
                "manual": f"actualizala con el comando de tu agente ({update_instructions()}) "
                          "y reiniciá las sesiones abiertas"}
    return {"id": "skill", "ok": False, "detail": detail, "agent": update["label"],
            "commands": update["commands"], "command": update["commands"][0]}


def ffmpeg_requirement(which, run, is_root, system_name):
    """Probe the binary used by the ribbon before starting a recording."""
    missing = [binary for binary in ("ffmpeg", "ffprobe") if not which(binary)]
    if missing:
        return {"id": "ffmpeg", "ok": False, "detail": f"falta {', '.join(missing)}",
                "command": system_install_command("ffmpeg", which, is_root, system_name)}
    code, filters = run(["ffmpeg", "-hide_banner", "-filters"])
    if code == 0 and any(line.split()[1:2] == ["drawtext"] for line in filters.splitlines()):
        return {"id": "ffmpeg", "ok": True, "detail": "FFmpeg con drawtext y FFprobe",
                "command": None}
    detail = (f"ffmpeg -hide_banner -filters falló (código {code})" if code
              else "FFmpeg sin drawtext para la cinta")
    manual = "Usá un FFmpeg con drawtext en el PATH"
    if system_name == "Darwin" and which("brew"):
        manual += ' (brew install ffmpeg-full y export PATH="$(brew --prefix ffmpeg-full)/bin:$PATH")'
    return {"id": "ffmpeg", "ok": False, "detail": detail, "manual": manual, "command": None}


def collect_requirements(project, which, run, is_root, system_name, record=False,
                         skill_requirement=None):
    """Return every requirement with its status and the command that would install it."""
    requirements = [skill_requirement] if skill_requirement else []
    if record:
        requirements.append(adb_requirement(which, is_root, system_name))
    requirements.append(ffmpeg_requirement(which, run, is_root, system_name))
    if project is None:
        return requirements
    if system_name == "Linux":
        requirements.append({
            "id": "unzip", "ok": bool(which("unzip")),
            "detail": "unzip (extrae el Chrome de HyperFrames)" if which("unzip") else "falta unzip",
            "command": system_install_command("unzip", which, is_root, system_name),
        })
    node_ok, node_detail = node_status(run)
    requirements.append({
        "id": "node", "ok": node_ok, "detail": node_detail,
        "command": system_install_command("node", which, is_root, system_name),
    })
    for package in PROJECT_PACKAGES:
        package_ok, package_detail = project_package_status(project, package, run, node_ok)
        requirements.append({
            "id": package, "ok": package_ok, "detail": package_detail,
            "command": ["npm", "install", "--save-exact", "--no-fund", "--no-audit",
                        f"{package}@{PACKAGE_TAG}"],
        })
    hyperframes_ready = installed_package_version(project, "hyperframes") is not None
    chrome_ok, chrome_detail = (chrome_status(project, run) if hyperframes_ready
                                else (False, "Chrome de HyperFrames: se instala después de HyperFrames"))
    requirements.append({
        "id": "chrome", "ok": chrome_ok, "detail": chrome_detail,
        "command": ["npx", "--no-install", "hyperframes", "browser", "ensure"],
    })
    return requirements


def ensure_package_json(project):
    manifest = project / "package.json"
    if not manifest.exists():
        manifest.write_text(json.dumps({"private": True}, indent=2) + "\n", encoding="utf-8")


def install(requirement, project, printer):
    commands = requirement.get("commands") or [requirement["command"]]
    command = commands[0]
    if command is None:
        printer.status("error", f"{requirement['id']}: no encontré un gestor de paquetes "
                                f"compatible; instalalo a mano y volvé a correr el script")
        return False
    cwd = None
    if requirement["id"] in PROJECT_PACKAGES or requirement["id"] == "chrome":
        project.mkdir(parents=True, exist_ok=True)
        ensure_package_json(project)
        cwd = project
    for command in commands:
        printer.status("changed", f"{requirement['id']}: {' '.join(command)}")
        try:
            completed = subprocess.run(command, cwd=cwd,
                                       env={**os.environ, **HYPERFRAMES_PRIVATE_ENVIRONMENT})
        except OSError as error:
            printer.status("error", f"{requirement['id']}: no se pudo ejecutar {command[0]} ({error})")
            return False
        if completed.returncode != 0:
            printer.status("error", f"{requirement['id']}: `{' '.join(command)}` terminó con "
                                    f"código {completed.returncode}")
            return False
    return True


def describe_pending(requirement):
    """What the user would run (or do) to satisfy a missing requirement."""
    if requirement.get("manual"):
        return requirement["manual"]
    commands = requirement.get("commands") or [requirement["command"]]
    if commands[0] is None:
        return "sin gestor compatible"
    return " && ".join(" ".join(command) for command in commands)


def report_status(printer, requirement):
    kind = ("done" if requirement["ok"] and not requirement.get("level")
            else requirement.get("level") or "missing")
    printer.status(kind, requirement["detail"])


def ask_confirmation(missing, stream_in=None):
    stream_in = stream_in or sys.stdin
    if not stream_in.isatty():
        return False
    names = ", ".join(requirement["id"] for requirement in missing)
    answer = input(f"¿Instalo {names}? [s/N] ").strip().lower()
    return answer in {"s", "si", "sí", "y", "yes"}


class UsageParser(argparse.ArgumentParser):
    """argparse with exit code 64 for invalid arguments, apart from install failures (2)."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


class SingleValueAction(argparse.Action):
    """Store an option that may appear once: a repeated `--project` would silently keep
    only the last folder and leave the other one without its packages."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(f"{option_string} prepares one project per run: run the installer "
                         "once for each project (title card, cursor)")
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = UsageParser(description=__doc__,
                         formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", type=Path, action=SingleValueAction,
                        help="HyperFrames project (title card or cursor); adds Node.js, "
                             "packages and Chrome. One per run")
    parser.add_argument("--record", action="store_true",
                        help="also check adb, to record the demo from the device (record_demo.py)")
    parser.add_argument("--install", action="store_true",
                        help="install only what is missing, without asking")
    parser.add_argument("--no-input", action="store_true",
                        help="never ask; without --install only report")
    args = parser.parse_args(argv)
    project = args.project.resolve() if args.project else None
    is_root = hasattr(os, "geteuid") and os.geteuid() == 0
    system_name = platform.system()

    printer = StepPrinter(total_steps=2)
    printer.banner("Herramientas para editar la demo" + (" y renderizar el cursor" if project else ""))
    printer.step(1, "Detectar lo que hace falta")
    try:
        installed_version = installed_skill_version()
    except ValueError:
        installed_version = None
    skill_requirement = skill_update_requirement(installed_version, fetch_remote_version,
                                                 detect_agent(), shutil.which,
                                                 bool(os.environ.get(
                                                     SKILL_VERSION_CHECK_SKIP_ENVIRONMENT)))
    requirements = collect_requirements(project, shutil.which, run_quiet, is_root, system_name,
                                        args.record, skill_requirement)
    for requirement in requirements:
        report_status(printer, requirement)
    missing = [requirement for requirement in requirements if not requirement["ok"]]

    printer.step(2, "Instalar lo que falta")
    if not missing:
        printer.status("skipped", "no falta nada")
        printer.summary(True, "Todo listo")
        return 0
    if not args.install and not (not args.no_input and ask_confirmation(missing)):
        for requirement in missing:
            printer.status("skipped", f"{requirement['id']}: {describe_pending(requirement)}")
        printer.summary(False, "Faltan herramientas. Seguí los pasos indicados o usá --install para las automáticas"
                               + (" (la skill se actualiza con su comando y se reinicia la sesión)"
                                  if any(item["id"] == "skill" for item in missing) else ""))
        return EXIT_MISSING
    manual = [requirement for requirement in missing if requirement.get("manual")]
    for requirement in missing:
        if requirement in manual:
            continue
        if not install(requirement, project, printer):
            printer.summary(False, f"No se pudo instalar {requirement['id']}")
            return EXIT_INSTALL_FAILED
        if requirement["id"] == "skill":
            printer.status("warning", f"Reiniciá las sesiones abiertas de {requirement['agent']} "
                                      "para que carguen la versión nueva de la skill")
    # The skill update lands in a new folder: this running copy stays at its old version.
    remaining = [requirement for requirement in collect_requirements(
        project, shutil.which, run_quiet, is_root, system_name, args.record)
        if not requirement["ok"]]
    if remaining:
        for requirement in remaining:
            printer.status("error", requirement["detail"])
            if requirement.get("manual"):
                printer.status("warning", describe_pending(requirement))
        printer.summary(False, "Algo sigue faltando después de instalar (por ejemplo, una "
                               "terminal nueva para ver el PATH actualizado)")
        return EXIT_INSTALL_FAILED
    if manual:
        for requirement in manual:
            printer.status("warning", f"{requirement['id']}: {describe_pending(requirement)}")
        printer.summary(False, "Instalé lo que faltaba, pero la skill sigue desactualizada: "
                               "actualizala a mano")
        return EXIT_MISSING
    printer.summary(True, "Instalación completa")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nCancelado.", file=sys.stderr)
        sys.exit(130)
