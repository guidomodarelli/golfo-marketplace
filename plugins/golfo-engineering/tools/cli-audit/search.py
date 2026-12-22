"""Perfil `search`: escribe en el filtro de una lista y compara lo que queda, en qué orden, con qué foco y con qué marcas.

Cada regla se evalúa solo si el escenario la puede probar. Una consulta que está entera en la etiqueta no dice nada de la
búsqueda por iniciales, y una lista que entra completa no tiene contador."""
import re
import unicodedata

from listing import OTHER, is_scattered, normalized, read_list

NO_MATCH = "zzzzq"
# Texto que solo existe en los códigos de color de una etiqueta.
ESCAPE_FRAGMENTS = ("38;2;", "38;5;", "[0m")
FILTER_LABEL = re.compile(r"\b(?:filtrar|filter)\b", re.IGNORECASE)
WORD = re.compile(r"[^\W\d_]{2,}")
MINIMUM_FUZZY_LETTERS = 2


class SearchAudit:
    def __init__(self, report, process, options, settle):
        self.report, self.process, self.options, self.settle = report, process, options, settle
        self.initial = self.read()
        self.filtered_names = []

    def read(self):
        return read_list(self.process, self.options.at)

    def press(self, *keys):
        self.process.send(*keys, pause=self.settle)
        return self.read()

    def write(self, text):
        self.process.send_text(text, self.settle)
        return self.read()

    def clear(self):
        return self.press("escape") if self.read().typed else self.read()

    def check(self, rule, passed, step, actual=None):
        self.report.check(rule, bool(passed), step, actual=actual)

    def run(self):
        options = self.options
        found = self.filters()
        if found is None:
            return
        self.highlights(found)
        self.navigates(found)
        self.clear()
        self.focus()
        self.accents()
        self.hidden_text()
        self.operators()
        self.editing()
        if options.typo:
            self.typo()
        self.no_results()

    def filters(self):
        """Escribe la consulta letra por letra. Devuelve la lista filtrada o `None` si el filtro no sirve para seguir."""
        options, initial = self.options, self.initial
        counted = []
        for letter in options.query:
            view = self.write(letter)
            if view.position or view.scrolls:
                counted.append(view.counts_right)
        found = self.read()
        self.filtered_names = found.names
        if initial.position:
            # Sin contador, la lista ya entra completa y no hay total que mostrar.
            self.check("CLI080", all(counted), "contador")
        match = found.find(options.match)
        is_fuzzy = normalized(options.query) not in normalized(options.match)
        if is_fuzzy:
            self.check("CLI073", match and not match.is_suggestion, "difusa")
        hides = found.is_open and found.total < initial.total and not (options.absent and found.find(options.absent))
        self.check("CLI071", hides, "filtro", actual=found.total)
        if options.first:
            self.check("CLI072", found.focused and found.focused.contains(options.first), "orden")
        typed_row = found.typed == options.query.strip()
        self.check("VIS043", typed_row and self.is_accented(found) and not any(FILTER_LABEL.search(line) for line in found.lines[found.heading + 1:]), "escrito")
        restored = self.press("escape")
        self.check("CLI031", (match or is_fuzzy or found.scrolls) and self.is_restored(restored), "limpiar")
        if not hides or not match:
            return None
        return self.write(options.query)

    def is_restored(self, view):
        """Están todas las opciones. La ventana puede ser otra, porque sigue al foco que dejó el filtro."""
        initial = self.initial
        return view.names == initial.names or bool(initial.scrolls and view.scrolls) and view.total == initial.total

    @staticmethod
    def is_accented(view):
        """Lo escrito va en color y en negrita, después de `›`."""
        start = view.heading_text.rindex("›") + 1
        typed = [cell for cell in view.screen.screen[view.heading][start:start + len(view.typed) + 1] if cell != " "]
        return bool(typed) and all(getattr(cell, "style", (None, None, False))[0] and cell.style[2] for cell in typed)

    def highlights(self, found):
        """En cada etiqueta que contiene lo escrito, y en la buscada, quedan marcadas esas letras y ninguna otra."""
        query = sorted(normalized(self.options.query).replace(" ", ""))
        judged = [item for item in found.matches if item.contains(self.options.query)]
        match = found.find(self.options.match)
        if not judged and is_scattered(match.name, self.options.query.replace(" ", "")):
            judged = [match]
        if judged:
            wrong = next((item for item in judged if sorted(normalized(found.highlighted(item) or "")) != query), None)
            self.report.check("VIS042", wrong is None, "resaltado", row=wrong and wrong.row + 1)

    def navigates(self, found):
        """Inicio y Fin recorren lo filtrado sin tocar lo escrito."""
        if found.total < 2:
            return
        last, first = self.press("end"), self.press("home")
        self.check("CLI091", last.is_at_end and last.typed == first.typed == found.typed and first.names == found.names
                   and first.focused and first.focused.name == found.names[0], "filtro")

    def focus(self):
        initial, first = self.initial, self.options.query[0]
        if len(initial.items) < 3:
            return
        previous = self.press("down", "down").focused
        filtered = self.write(first)
        kept = filtered.focused and (filtered.focused.name == filtered.names[0] or previous and filtered.focused.name == previous.name)
        chosen = self.press("down").focused
        restored = self.press("escape")
        self.check("CLI076", kept and chosen and restored.focused and restored.focused.name == chosen.name, "foco")
        self.press("home")

    def accents(self):
        """La palabra buscada, en mayúsculas, sin acentos y con el acento como un carácter aparte."""
        words = WORD.findall(self.options.match)
        word = next((word for word in words if normalized(word) != word.casefold()), words[0] if words else "")
        if not word:
            return
        variants = {word.upper(), normalized(word), unicodedata.normalize("NFC", word), unicodedata.normalize("NFD", word)}
        missing, totals = 0, set()
        for variant in sorted(variants):
            view = self.write(variant)
            match = view.find(self.options.match)
            missing += match.is_suggestion if match else not view.scrolls  # puede haber quedado fuera de la ventana
            totals.add(view.total)
            self.clear()
        self.check("CLI079", not missing and len(totals) == 1, "mayúsculas y acentos")

    def hidden_text(self):
        leaked = False
        for fragment in ESCAPE_FRAGMENTS:
            view = self.write(fragment)
            leaked = leaked or any(not is_scattered(item.text, fragment) for item in view.matches if not item.name.startswith(OTHER))
            self.clear()
        self.check("CLI077", not leaked, "texto visible")

    def operators(self):
        """Un operador funciona como en fzf o se busca literal. Lo que no vale es aceptarlo y devolver otra cosa."""
        word = WORD.findall(self.options.match)[-1] if WORD.search(self.options.match) else ""
        if not word:
            return
        starts = self.write("^" + word).matches
        self.clear()
        excluded = self.write("!" + word).matches
        self.clear()
        literal = lambda items, text: all(text in item.text for item in items)  # noqa: E731
        self.check("CLI081", (literal(starts, "^") or all(normalized(item.name).startswith(normalized(word)) for item in starts))
                   and (literal(excluded, "!") or not any(item.contains(word) for item in excluded)), "operadores")

    def editing(self):
        """Letras y dígitos se escriben, y cada tecla de edición deja el texto que corresponde."""
        failed = "2" if self.write("2").typed != "2" else self.first_failure()
        self.check("CLI078", failed is None, failed or "edición")
        self.press("escape")

    def first_failure(self):
        """La primera tecla de edición que no deja el texto esperado, o `None`."""
        steps = [("j", lambda: self.write("j"), "2j"), ("Backspace", lambda: self.press("backspace"), "2"),
                 ("Ctrl+U", lambda: self.press("ctrl_u"), ""), ("Supr", lambda: (self.write("ab"), self.press("delete"))[1], "ab"),
                 ("Inicio", lambda: self.press("home"), "ab"), ("Tab pegado", lambda: self.write("c\td"), "abcd"),
                 ("Ctrl+W", lambda: self.press("ctrl_w"), "")]
        if not any(item.is_marked or "◯" in item.text for item in self.initial.items) and "◯" not in "".join(self.initial.lines):
            steps.append(("Ctrl+W con dos palabras", lambda: (self.write("ab cd"), self.press("ctrl_w"))[1], "ab"))
        for name, act, expected in steps:
            view = act()
            if not view.is_open or view.typed != expected:
                return name
        return None

    def typo(self):
        view = self.write(self.options.typo)
        match = view.find(self.options.match)
        self.check("CLI074", match and match.is_suggestion, "error de tipeo")
        self.clear()

    def no_results(self):
        before = self.write(self.options.query)
        empty = self.write(NO_MATCH)
        explained = empty.is_open and empty.is_empty and not empty.matches
        if self.options.answer and explained and not empty.navigation and not self.find_other():
            explained = self.press("enter").typed == empty.typed
        for _ in NO_MATCH:
            self.press("backspace")
        after = self.read()
        self.check("CLI075", explained and after.names == before.names == self.filtered_names and after.typed == before.typed, "sin resultados")
        self.clear()

    def find_other(self):
        return any(item.name.startswith(OTHER) for item in self.initial.items)


def inspect_search(report, process, options, settle):
    SearchAudit(report, process, options, settle).run()
