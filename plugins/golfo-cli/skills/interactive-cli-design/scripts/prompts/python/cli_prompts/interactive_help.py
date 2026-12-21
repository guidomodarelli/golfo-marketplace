"""Ayuda interactiva: buscar flags, sumarlos con sus valores y llevarse el comando. Nunca lo ejecuta.
Todo cambio va también en `node/interactive-help.mjs`."""

import json
import os
import sys

from .clipboard import copy_text
from .command_builder import COMMAND_ROW, CommandBuilder
from .command_line import UsageError
from .matching import Choice
from .parameter_prompts import edit_parameter
from .pinned_header import launcher_config_file
from .prompts import PromptSession
from .style import Painter, detect_color_depth, prompt_availability

MINIMUM_ROWS = 16
EXECUTABLE = 0o755
# Cómo se escribe un script en cada shell: citado, extensión, encabezado, corte de renglón y final.
SCRIPTS = {
    "bash": ("posix", "sh", "#!/usr/bin/env bash\nset -euo pipefail\n\n", " \\\n  ", "\n"),
    "zsh": ("posix", "zsh", "#!/usr/bin/env zsh\nset -euo pipefail\n\n", " \\\n  ", "\n"),
    # PowerShell 5.1 lee los acentos solo si el archivo trae BOM.
    "powershell": ("powershell", "ps1", "\ufeff$ErrorActionPreference = 'Stop'\n\n", " `\n  ", "\nexit $LASTEXITCODE\n"),
}


def can_open_help(definition, *, no_input=False):
    """Hace falta una terminal completa: con pipe, CI, agente o `--no-input` la ayuda sale en texto."""
    if not sys.stdout.isatty() or not prompt_availability(definition.name, no_input, sys.stdin, sys.stderr, os.environ).allowed:
        return False
    rows = os.get_terminal_size(sys.stderr.fileno()).lines
    return rows >= MINIMUM_ROWS and not Painter(detect_color_depth(sys.stderr, definition.name)).plain


def script_text(builder, kind):
    """Contenido del script para `bash`, `zsh` o `powershell`."""
    shell, _, header, separator, footer = SCRIPTS[kind]
    return header + separator.join(builder.parts(shell)) + footer


def _read_templates(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as templates_file:
        saved = json.load(templates_file)
    if not isinstance(saved, dict):
        raise ValueError("templates.json no es un objeto")
    return saved


def _problem(message):
    return message, True


class HelpActions:
    """Acciones sobre el comando armado. Cada una devuelve `(aviso, es_problema)`, o `None` si se canceló."""

    def __init__(self, definition, builder, session):
        self.definition, self.builder, self.session = definition, builder, session
        config = launcher_config_file(definition.name, os.environ.get("VIVID_LAUNCHER_CONFIG_DIR"))
        self.templates = os.path.join(os.path.dirname(config), "templates.json")

    def copy(self, parts, message="Copiado."):
        if copy_text(" ".join(parts), self.session.write) == "system":
            return message, False
        return "Enviado al portapapeles de la terminal. Si no lo tomó, usá «Mostrarlo y salir».", False

    def edit(self, item):
        builder, session = self.builder, self.session
        if item is not COMMAND_ROW:
            value = edit_parameter(session, item, builder.effective, builder.values.get(item.key))
            if value is not None:
                builder.set_value(item.key, value)
            return None
        choices = [Choice(entry.name, None, entry.description, getattr(entry, "icon", None) or "") for entry in self.definition.commands]
        name = session.select("¿Qué subcomando?", choices, builder.command)
        if name is not None:
            builder.set_command(name)
        return None

    @property
    def incomplete(self):
        """Lo que impide guardar un comando que tiene que correr solo."""
        builder = self.builder
        sensitive = [item for item in builder.scope.params if item.sensitive and item.key in builder.values]
        names = ["el subcomando" if item is COMMAND_ROW else "--" + item.flag for item in [*builder.missing, *sensitive]]
        if names:
            return _problem(f"Completá {', '.join(names)} antes de guardar.")
        return _problem(builder.problem) if builder.problem else None

    def save_script(self):
        if self.incomplete:
            return self.incomplete
        session = self.session
        kind = session.select("¿Para qué shell?", [Choice("bash", icon="🐚"), Choice("zsh", icon="🐚"), Choice("powershell", "PowerShell", icon="🪟")],
                              "powershell" if sys.platform == "win32" else "bash")
        if kind is None:
            return None
        shell, extension = SCRIPTS[kind][:2]
        path = session.text("¿Dónde lo guardo?", default=f"./{self.definition.name}.{extension}")
        if path is None:
            return None
        exists = os.path.exists(path)
        if exists and not session.confirm(f"Ya existe {path}. ¿Lo reemplazo?", destructive=True):
            return None
        with open(path, "w" if exists else "x", encoding="utf-8", newline="\n") as script_file:
            script_file.write(script_text(self.builder, kind))
        if shell == "posix":
            os.chmod(path, EXECUTABLE)
        return f"Guardado en {path}.", False

    def save_template(self):
        builder, session = self.builder, self.session
        if COMMAND_ROW in builder.missing:
            return self.incomplete
        saved = _read_templates(self.templates)
        name = session.text("Nombre de la plantilla", validate=lambda typed: None if typed.strip() else "Escribí un nombre.")
        if name is None or name in saved and not session.confirm(f"Ya existe «{name}». ¿La reemplazo?", destructive=True):
            return None
        # Un valor sensible no se guarda: se vuelve a sumar al abrir la plantilla.
        only = [item.key for item in builder.scope.params if not item.sensitive and item.key in builder.values]
        os.makedirs(os.path.dirname(self.templates), exist_ok=True)
        with open(self.templates, "w", encoding="utf-8", newline="\n") as templates_file:
            templates_file.write(json.dumps({**saved, name: " ".join(builder.parts("posix", only=only))}, ensure_ascii=False, indent=2) + "\n")
        return f"Plantilla «{name}» guardada.", False

    def open_template(self):
        saved = _read_templates(self.templates)
        if not saved:
            return _problem("Todavía no hay plantillas guardadas.")
        name = self.session.select("¿Qué plantilla abro?", [Choice(value, None, command, "📄") for value, command in saved.items()])
        return None if name is None else self.load(saved[name], "posix")

    def paste(self):
        line = self.session.text("Pegá el comando", placeholder=self.definition.command + " …")
        return self.load(line) if line else None

    def load(self, line, shell=None):
        problem = next(iter(self.builder.load(line, shell)), None)
        return _problem(problem["message"]) if problem else ("Comando cargado.", False)

    def menu(self):
        builder = self.builder
        has_flags = bool(builder.selected)
        dry_run = builder.dry_run_parts() if has_flags else None
        choices = [Choice("finish", "Mostrarlo y salir", icon="✅"), Choice("copy", "Copiar", icon="📋")] if has_flags else []
        if dry_run:
            choices.append(Choice("dry_run", "Copiar con --dry-run", "para ver el plan sin cambios", "🧪"))
        if has_flags:
            choices += [Choice("script", "Guardar como script", "bash, zsh o PowerShell", "💾"), Choice("save_template", "Guardar como plantilla", icon="⭐")]
        choices += [Choice("open_template", "Abrir una plantilla", icon="📂"), Choice("paste", "Pegar un comando", "para entenderlo o editarlo", "📥")]
        actions = {"copy": lambda: self.copy(builder.parts()), "dry_run": lambda: self.copy(dry_run, "Copiado con --dry-run."),
                   "script": self.save_script, "save_template": self.save_template, "open_template": self.open_template,
                   "paste": self.paste, "finish": lambda: "exit"}
        picked = self.session.select("¿Qué hago con el comando?", choices)
        return None if picked is None else actions[picked]()

    def run(self, request):
        """Un archivo ilegible o sin permiso se informa en la vista y no cierra lo armado."""
        try:
            if request.action == "copy":
                return self.copy(self.builder.parts())
            return self.menu() if request.action == "menu" else self.edit(request.item)
        except UsageError as error:
            return _problem(str(error))
        except ValueError:
            return _problem(f"No pude leer {self.templates}: no es un JSON válido.")
        except OSError as error:
            return _problem(f"No pude usar {error.filename} ({error.strerror}).")


def open_help(definition, *, command=None, tool):
    """Abre la ayuda y, al salir, escribe el comando armado en stdout."""
    builder = CommandBuilder(definition, command=command)
    with PromptSession(**tool) as session:
        actions = HelpActions(definition, builder, session)
        while True:
            request = session.custom("Armá tu comando", lambda frame: builder.view(**vars(frame)), builder.handle_key)
            if request.action == "exit":
                break
            outcome = session.nested(lambda: actions.run(request))
            if outcome == "exit":
                break
            builder.notice = outcome
    if builder.selected or builder.command:
        sys.stdout.write(" ".join(builder.parts()) + "\n")
