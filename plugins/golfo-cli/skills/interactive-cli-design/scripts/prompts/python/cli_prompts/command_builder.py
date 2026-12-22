"""Estado y vista del armador de comandos de la ayuda. No lee el teclado, no toca archivos y nunca ejecuta el comando.
Todo cambio va también en `node/command-builder.mjs`, con su caso en `tests/builder-parity.test.mjs`."""

import sys
from types import SimpleNamespace

from .command_line import (command_parts, cross_problems, excluded_by, missing_parameters, parse_command_line,
                           split_command, with_defaults)
from .definition import _as_list, applies, listed, matches, scope_of, write_value
from .definition_help import _word, parameter_note, shown_flag
from .filtering import filter_choices
from .matching import Choice, choices_show_icons, display_label, shown_characters
from .terminal_controls import selection_page
from .terminal_ui import (Command, Counter, CountLabel, Detail, EmptyState, Feedback, Legend, Notice, Option,
                          Paragraph, Question, Search, Stack, Text, Wrap)
from .terminal_keyboard import editing_labels
from .text import edited_text

COMMAND_ROW = SimpleNamespace(key="", kind="command", flag="subcomando", description="Qué acción armar.", icon=None, sensitive=None)
MAXIMUM_UNDO = 100


def _searchable(item):
    label = item.flag if item is COMMAND_ROW else "--" + shown_flag(item)
    return Choice(label, None, item.description, item.icon or "")


def _action(name, item=None):
    return SimpleNamespace(action=name, item=item)


class CommandBuilder:
    def __init__(self, definition, *, command=None, shell=None):
        self.definition, self.command = definition, command
        self.shell = shell or ("windows" if sys.platform == "win32" else "posix")
        self.values, self.past = {}, []
        self.query, self.is_searching = "", False
        self.cursor, self.page_size = 0, 1
        self.notice = None  # (mensaje, es_problema)

    @property
    def scope(self):
        return scope_of(self.definition, self.command)

    @property
    def effective(self):
        """Lo elegido más los valores por defecto, que también deciden qué flags corresponden."""
        return with_defaults(self.scope, self.values)

    @property
    def selected(self):
        return [item.key for item in self.scope.params if item.key in self.values]

    @property
    def is_started(self):
        """Hay algo para copiar o guardar: un flag elegido o un subcomando, aunque no lleve flags."""
        return bool(self.selected or self.command)

    @property
    def missing(self):
        """Las confirmaciones no cuentan: en una terminal, el CLI las pregunta."""
        needs_command = [COMMAND_ROW] if self.definition.commands and not self.command else []
        return needs_command + [item for item in missing_parameters(self.scope, self.effective) if not item.confirms]

    @property
    def problem(self):
        return next((problem["message"] for problem in cross_problems(self.scope, self.values, self.selected)), "")

    def parts(self, shell=None, *, values=None, only=None):
        """Partes del comando, ya citadas para el shell."""
        return command_parts(self.definition, self.effective if values is None else values, command=self.command,
                             shell=shell or self.shell, only=self.selected if only is None else only)

    def dry_run_parts(self):
        """El mismo comando como ensayo, o `None` si el CLI no declara `--dry-run` o ya está puesto."""
        item = next((candidate for candidate in self.scope.params if candidate.kind == "toggle" and candidate.flag == "dry-run"), None)
        if item is None or self.values.get(item.key):
            return None
        excluded = {key for group in self.scope.conflicts if item.key in group for key in group}
        values = {key: value for key, value in self.values.items() if key not in excluded}
        values[item.key] = True
        return self.parts(values=with_defaults(self.scope, values), only=list(values))

    def block_reason(self, item):
        """Motivo por el que un flag no se puede sumar ahora."""
        if item is COMMAND_ROW:
            return ""
        scope, effective = self.scope, self.effective

        def flag_of(key):
            return "--" + next(candidate.flag for candidate in scope.params if candidate.key == key)

        unmet = next(((key, expected) for key, expected in (item.when or {}).items() if not matches({key: expected}, effective)), None)
        if unmet:
            return f"solo con {flag_of(unmet[0])} {listed(map(_word, _as_list(unmet[1])))}"
        other = excluded_by(scope, item, effective)
        return "" if other is None else f"no va con {flag_of(other)}"

    @property
    def items(self):
        """Todas las filas, sin filtrar."""
        return ([COMMAND_ROW] if self.definition.commands else []) + self.scope.params

    def found(self):
        """La búsqueda sobre el flag y su descripción, con la misma relevancia y las mismas sugerencias que un select."""
        return filter_choices([_searchable(item) for item in self.items], self.query)

    @property
    def rows(self):
        items = self.items
        return [items[index] for index in self.found().indexes]

    @property
    def focused(self):
        rows = self.rows
        return rows[self.cursor] if self.cursor < len(rows) else None

    def remember(self):
        self.past = [*self.past, (self.command, self.values)][-MAXIMUM_UNDO:]

    def undo(self):
        if self.past:
            self.command, self.values = self.past.pop()
            self.cursor = min(self.cursor, max(0, len(self.rows) - 1))

    def set_value(self, key, value):
        """Cambia un valor y quita los que dejan de corresponder. `None` lo saca."""
        self.remember()
        values = {name: current for name, current in self.values.items() if name != key or value is not None}
        if value is not None:
            values[key] = value
        while True:
            effective = with_defaults(self.scope, values)
            stale = next((item.key for item in self.scope.params if item.key in values and not applies(item, effective)), None)
            if stale is None:
                break
            del values[stale]
        self.values = values

    def set_command(self, name):
        self.remember()
        self.command = name
        keys = [item.key for item in self.scope.params]
        self.values = {key: value for key, value in self.values.items() if key in keys}

    def load(self, line, shell=None):
        """Lee un comando existente para seguir editándolo. Devuelve los problemas, sin perder lo que sí se entendió."""
        words = [word for word in split_command(line, shell or self.shell) if word not in ("--help", "-h")]
        program = split_command(self.definition.command, "posix")
        names = [entry.name for entry in self.definition.commands]
        start = next((index for index, word in enumerate(words) if word.startswith("-") or word in names), 1)
        parsed = parse_command_line(self.definition, words[len(program) if words[:len(program)] == program else start:])
        self.remember()
        self.command, self.values, self.cursor = parsed.command, parsed.values, 0
        return parsed.problems

    def toggle(self, item):
        if item is COMMAND_ROW:
            return _action("edit", item)
        reason = self.block_reason(item)
        if item.key in self.values:
            self.set_value(item.key, None)
        elif reason:
            self.notice = (f"--{shown_flag(item)} {reason}.", True)
        elif item.kind == "toggle":
            self.set_value(item.key, item.default is not True)
        elif item.sensitive:
            # El valor sensible se completa al usar el comando: acá solo queda su lugar.
            self.set_value(item.key, "")
        else:
            return _action("edit", item)
        return None

    def handle_key(self, key):
        """Devuelve la acción (`edit`, `copy`, `menu` o `exit`) que tiene que resolver la sesión, o `None`."""
        last = max(0, len(self.rows) - 1)
        moves = {"up": self.cursor - 1 if self.cursor > 0 else last, "down": self.cursor + 1 if self.cursor < last else 0,
                 "home": 0, "end": last, "pageUp": max(0, self.cursor - self.page_size), "pageDown": min(last, self.cursor + self.page_size)}
        self.notice = None
        if key.name in moves:
            self.cursor = moves[key.name]
            return None
        if self.is_searching:
            if key.name == "enter":
                self.is_searching = False
            elif key.name == "escape":
                self.leave_search()
            else:
                self.query = self.query + key.text if key.text else edited_text(self.query, key.name)
                self.cursor = 0
            return None
        item, letter = self.focused, key.text.lower()
        if key.name == "escape":
            return self.leave_search() if self.query else _action("exit")
        if letter == "/":
            self.is_searching = True
        elif letter == "u":
            self.undo()
        elif letter == "c" and self.is_started:
            return _action("copy")
        elif letter == "m":
            return _action("menu")
        elif key.name == "space" and item:
            return self.toggle(item)
        elif key.name == "enter" and item:
            return _action("edit", item) if self.can_edit(item) else self.toggle(item)
        return None

    def leave_search(self):
        """Al limpiar la búsqueda, el foco queda en el mismo flag."""
        focused = self.focused
        self.query, self.is_searching = "", False
        self.cursor = next((index for index, item in enumerate(self.rows) if item is focused), 0)

    def can_edit(self, item):
        return item is COMMAND_ROW or item.kind != "toggle" and not item.sensitive and not self.block_reason(item)

    def describe(self, item):
        if item is COMMAND_ROW:
            return self.command or "obligatorio · " + listed(entry.name for entry in self.definition.commands)
        if item.key in self.values and item.kind != "toggle":
            return "se completa al usarlo" if item.sensitive else write_value(item, self.values[item.key])
        reason = self.block_reason(item)
        return reason or ("obligatorio · " if any(item is other for other in self.missing) else "") + item.description

    def legend(self, shortcuts):
        if self.is_searching:
            return Legend([("↑/↓", "mover"), ("Enter", "listo"), ("Backspace", "borrar"),
                           (editing_labels(sys.platform)["deleteWord"], "borrar palabra"), ("Esc", "limpiar")], gap=3)
        item, pairs = self.focused, []
        if item and item is not COMMAND_ROW:
            pairs.append(("Espacio", "quitar" if item.key in self.values else "sumar"))
        if item and self.can_edit(item):
            pairs.append(("Enter", "editar"))
        pairs.append(("/", "buscar"))
        if self.is_started:
            pairs.append(("C", "copiar"))
        pairs.append(("M", "más"))
        if self.past:
            pairs.append(("U", "deshacer"))
        return Legend([*pairs, ("Esc", "limpiar" if self.query else "salir"), *shortcuts], gap=3)

    def view(self, *, ui, columns, rows, painter=None, shortcuts=()):
        """Compone la página. En una ventana baja omite primero la explicación y después el comando."""
        items, missing, focused, found = self.rows, self.missing, self.focused, self.found()
        choices = [_searchable(item) for item in items]
        labels = [display_label(option, choices_show_icons(choices, True)) for option in choices]
        label_width = max(map(ui.measure, labels), default=0)
        options = [Option(labels[index], index == self.cursor, painter, label_width=label_width,
                          matched=shown_characters(labels[index], choices[index], found.characters.get(found.indexes[index], ())),
                          checked=self.command is not None if item is COMMAND_ROW else item.key in self.values,
                          description=self.describe(item)) for index, item in enumerate(items)]
        pending = Text(f"falta{'n' if len(missing) > 1 else ''} {len(missing)}", tone="accent") if missing else None
        total = len(self.scope.params) + bool(self.definition.commands)
        heading = Stack(
            Detail(Question("Armá tu comando", painter), CountLabel(len(self.selected), "flag", "flags", tone="muted"), pending),
            Search(self.query, placeholder="nombre o descripción", count=Counter(found.matches, total)) if self.is_searching or self.query else None)
        note = Paragraph(parameter_note(self.scope, focused), tone="muted", margin={"top": 1, "left": 2}) if focused and focused is not COMMAND_ROW else None
        command = Wrap(Command(self.parts(), multiline=self.shell == "posix"), margin={"top": 1, "left": 2})
        message, is_problem = self.notice or ("", False)
        shown_problem = message if is_problem else self.problem
        status = None
        if shown_problem:
            status = Feedback(shown_problem, painter, margin={"left": 2})
        elif message:
            status = Notice(message, mark="✔", margin={"left": 2})
        elif missing:
            names = ", ".join("el subcomando" if item is COMMAND_ROW else "--" + item.flag for item in missing)
            status = Notice(f"Falta {names}", mark="▲", margin={"left": 2})
        for extra in ((note, command, status), (command, status), (status,)):
            page = selection_page(ui, columns, rows, heading=heading, items=options, cursor=self.cursor, indent=2, navigation=Stack(*extra),
                                  groups=found.groups,
                                  legend=Stack(self.legend(shortcuts), margin={"top": 1}),
                                  empty=EmptyState("Ningún flag coincide.", margin={"left": 2}))
            if page.fits:
                break
        self.page_size = page.size
        return page.content
