"""Búsqueda por relevancia del select, el multiselect y el armador de la ayuda: qué coincide, en qué orden, qué letras se
marcan y qué se sugiere ante un error de tipeo. Funciones puras. Todo cambio va también en `filtering.mjs`, con su caso
en `tests/filtering-parity.test.mjs`."""

import unicodedata
from typing import Dict, FrozenSet, List, NamedTuple, Optional, Sequence, Tuple

from .text import normalize_for_match, strip_ansi

# Niveles de coincidencia, del mejor al peor.
AT_WORD_START, INSIDE_WORD, WORD_INITIALS, BY_TERMS, IN_DESCRIPTION, WITH_TYPOS = range(6)
# Dentro de un término: contiguo al inicio de una palabra, contiguo en otro lugar o con las letras sueltas.
SCATTERED = 2
SUGGESTIONS_TITLE = "¿Quisiste decir?"
MAXIMUM_SUGGESTIONS = 3
# Largo mínimo del término y errores que se le perdonan. Con tres letras, `des` sugeriría «estado».
TYPO_LIMITS = ((6, 2), (4, 1))
# Los primeros criterios de `rank` miden la coincidencia. Las opciones recientes desempatan antes que el resto.
QUALITY_CRITERIA = 6


class FilterMatch(NamedTuple):
    """`rank`: nivel, errores de tipeo, términos fuera de orden, nivel de los términos, bloques, dispersión, posición,
    palabras a medias, acentos o mayúsculas distintos y largo. Menor primero. `characters` son las posiciones visibles que
    coinciden."""

    rank: Tuple[int, ...]
    characters: FrozenSet[int]


class FilteredChoices(NamedTuple):
    """`indexes`: las opciones a mostrar, en orden. Las primeras `matches` coinciden y el resto son sugerencias. `groups`
    y `subgroups` son pares de posición y título, y `characters`, lo que se marca en cada opción, por índice."""

    indexes: List[int]
    matches: int
    groups: List[Tuple[int, str]]
    characters: Dict[int, FrozenSet[int]]
    subgroups: Sequence[Tuple[int, str]] = ()


class _Label:
    """El texto normalizado y de qué carácter visible sale cada letra."""

    def __init__(self, label):
        self.visible = list(strip_ansi(label))
        self.text, self.origins = "", []
        for index, character in enumerate(self.visible):
            normalized = normalize_for_match(character)
            self.text += normalized
            self.origins += [index] * len(normalized)

    def starts_word(self, index):
        return index == 0 or not self.text[index - 1].isalnum()

    def ends_word(self, index):
        return index + 1 == len(self.text) or not self.text[index + 1].isalnum()

    def characters(self, positions):
        """Caracteres visibles de esas letras, con los acentos sueltos que las siguen para no partir un grafema."""
        shown = {self.origins[position] for position in positions}
        for index in sorted(shown):
            following = index + 1
            while following < len(self.visible) and unicodedata.category(self.visible[following]).startswith("M"):
                shown.add(following)
                following += 1
        return frozenset(shown)

    def differs(self, positions, typed):
        """Si lo escrito tiene otros acentos o mayúsculas que la etiqueta."""
        shown = "".join(self.visible[index] for index in sorted(self.characters(positions)))
        return int(unicodedata.normalize("NFC", shown) != unicodedata.normalize("NFC", typed))


class _Candidate(NamedTuple):
    tier: int
    positions: Tuple[int, ...]

    @property
    def first(self):
        return self.positions[0]

    @property
    def last(self):
        return self.positions[-1]

    @property
    def blocks(self):
        return 1 + sum(1 for previous, current in zip(self.positions, self.positions[1:]) if current != previous + 1)

    @property
    def gaps(self):
        return self.last - self.first + 1 - len(self.positions)


def _candidates(label, term):
    """Una coincidencia por cada aparición de la primera letra, con las siguientes en orden."""
    found = []
    for start, letter in enumerate(label.text):
        if letter != term[0]:
            continue
        if label.text.startswith(term, start):
            found.append(_Candidate(AT_WORD_START if label.starts_word(start) else INSIDE_WORD, tuple(range(start, start + len(term)))))
            continue
        positions = [start]
        for expected in term[1:]:
            following = label.text.find(expected, positions[-1] + 1)
            if following < 0:
                break
            positions.append(following)
        if len(positions) == len(term):
            found.append(_Candidate(SCATTERED, tuple(positions)))
    return found


def _terms(query):
    """Cada palabra escrita con su versión normalizada."""
    pairs = [(typed, normalize_for_match(typed)) for typed in query.split()]
    return [(typed, term) for typed, term in pairs if term]


def _contiguous_match(label, terms):
    found = [(candidate, separator.join(typed for typed, _ in terms))
             for separator in ("", " ") for candidate in _candidates(label, separator.join(term for _, term in terms))
             if candidate.tier != SCATTERED]
    if not found:
        return None
    best, typed = min(found, key=lambda pair: (pair[0].tier, pair[0].first))
    return FilterMatch((best.tier, 0, 0, 0, 1, 0, best.first, int(not label.ends_word(best.last)),
                        label.differs(best.positions, typed), len(label.text)), label.characters(best.positions))


def _initials_match(label, terms):
    letters = "".join(term for _, term in terms)
    positions = []
    for index, letter in enumerate(label.text):
        if len(positions) < len(letters) and letter == letters[len(positions)] and label.starts_word(index):
            positions.append(index)
    if len(letters) < 2 or len(positions) < len(letters):
        return None
    initials = _Candidate(WORD_INITIALS, tuple(positions))
    typed = "".join(typed for typed, _ in terms)
    return FilterMatch((WORD_INITIALS, 0, 0, 0, initials.blocks, initials.gaps, initials.first, 1,
                        label.differs(positions, typed), len(label.text)), label.characters(positions))


def _terms_match(label, terms):
    chosen = []
    for _, term in terms:
        previous = chosen[-1] if chosen else None

        def preference(candidate):
            if previous is None:
                return (0, candidate.tier, candidate.blocks, candidate.gaps, candidate.first)
            distance = max(0, candidate.first - previous.last - 1, previous.first - candidate.last - 1)
            return (int(candidate.first <= previous.last), candidate.tier, candidate.blocks, candidate.gaps + distance, candidate.first)

        found = _candidates(label, term)
        if not found:
            return None
        chosen.append(min(found, key=preference))
    disorder = sum(1 for previous, current in zip(chosen, chosen[1:]) if current.first <= previous.last)
    placed = sorted(chosen, key=lambda candidate: candidate.first)
    spread = sum(candidate.gaps for candidate in chosen)
    spread += sum(max(0, current.first - previous.last - 1) for previous, current in zip(placed, placed[1:]))
    positions = [position for candidate in chosen for position in candidate.positions]
    return FilterMatch((
        BY_TERMS, 0, disorder, sum(candidate.tier for candidate in chosen), sum(candidate.blocks for candidate in chosen), spread,
        placed[0].first, sum(1 for candidate in chosen if candidate.tier == SCATTERED or not label.ends_word(candidate.last)),
        sum(label.differs(candidate.positions, typed) for candidate, (typed, _) in zip(chosen, terms)), len(label.text),
    ), label.characters(positions))


def filter_match(label: str, query: str) -> Optional[FilterMatch]:
    """Cómo coincide una etiqueta con lo escrito, sin mayúsculas ni acentos, o `None`. De mejor a peor: todo junto al
    inicio de una palabra, todo junto en otro lugar, las iniciales de las palabras (`vdr` es «Ver documentación del
    recurso») y cada término por su lado, en cualquier orden, entero o con sus letras en orden."""
    terms = _terms(query)
    if not terms:
        return FilterMatch((0,) * 10, frozenset())
    normalized = _Label(label)
    return _contiguous_match(normalized, terms) or _initials_match(normalized, terms) or _terms_match(normalized, terms)


def _prefix_distances(first, second):
    """La distancia de edición de `first` a cada principio de `second`, desde el vacío hasta entero."""
    before, previous, row = [], [], list(range(len(second) + 1))
    for i in range(1, len(first) + 1):
        before, previous, row = previous, row, [i] + [0] * len(second)
        for j in range(1, len(second) + 1):
            row[j] = min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + (first[i - 1] != second[j - 1]))
            if i > 1 and j > 1 and first[i - 1] == second[j - 2] and first[i - 2] == second[j - 1]:
                row[j] = min(row[j], before[j - 2] + 1)
    return row


def edit_distance(first: str, second: str) -> int:
    """Damerau-Levenshtein con transposiciones contiguas: una letra de más, de menos, cambiada o invertida con su vecina
    cuenta 1."""
    return _prefix_distances(first, second)[-1]


def _closest_prefix(label, term):
    """El principio de palabra más parecido a un término, como `(errores, posiciones)`, o `None` si queda lejos."""
    allowed = next((errors for length, errors in TYPO_LIMITS if len(term) >= length), 0)
    if not allowed:
        return None
    options = []
    for start in range(len(label.text)):
        if not label.starts_word(start) or not label.text[start].isalnum():
            continue
        end = start
        while not label.ends_word(end):
            end += 1
        prefix = label.text[start:min(end + 1, start + len(term) + allowed)]
        options += [(errors, start, abs(size - len(term)), size)
                    for size, errors in enumerate(_prefix_distances(term, prefix)) if errors <= allowed]
    if not options:
        return None
    errors, start, _, size = min(options)
    return errors, tuple(range(start, start + size))


def suggestion_match(label: str, query: str) -> Optional[FilterMatch]:
    """Cómo se parece una etiqueta que no coincide a lo escrito, o `None`. Cada término tiene que coincidir o quedar a
    pocos errores de tipeo del principio de una palabra."""
    terms = _terms(query)
    normalized = _Label(label)
    errors, positions = 0, []
    for _, term in terms:
        found = _candidates(normalized, term)
        if found:
            positions += min(found, key=lambda candidate: (candidate.tier, candidate.blocks, candidate.gaps, candidate.first)).positions
            continue
        closest = _closest_prefix(normalized, term)
        if closest is None:
            return None
        errors += closest[0]
        positions += closest[1]
    if not errors:
        return None
    return FilterMatch((WITH_TYPOS, errors, 0, 0, 0, 0, min(positions), 0, 0, len(normalized.text)), normalized.characters(positions))


def _choice_match(choice, query):
    """La mejor coincidencia de la etiqueta o del valor y, si no hay, cada término en cualquiera de los textos."""
    label = filter_match(choice.shown_label, query)
    # Un valor con las letras sueltas (un id, un hash) coincidiría con casi todo sin que se vea por qué.
    value = filter_match(choice.value, query) if choice.value != choice.shown_label else None
    if value and value.rank[0] <= INSIDE_WORD and (label is None or value.rank < label.rank):
        return FilterMatch(value.rank, label.characters if label else frozenset())
    if label:
        return label
    everything = normalize_for_match(f"{choice.shown_label} {choice.value} {choice.description or ''}")
    if all(term in everything for _, term in _terms(query)):
        return FilterMatch((IN_DESCRIPTION,) + (0,) * 9, frozenset())
    return None


def filter_choices(choices: Sequence, query: str, groups: Sequence[Tuple[int, str]] = (),
                   recent: Sequence[str] = (), suggestions_title: str = SUGGESTIONS_TITLE,
                   subgroups: Sequence[Tuple[int, str]] = ()) -> FilteredChoices:
    """Las opciones que corresponde mostrar. Con texto, van por relevancia, cada una debajo de su grupo y su subgrupo, y
    los dos niveles, por su mejor coincidencia. `recent` son valores elegidos antes, del más nuevo al más viejo: desempatan entre
    coincidencias iguales. Al final van hasta tres sugerencias por errores de tipeo, con su propio título."""
    if not _terms(query):
        return FilteredChoices(list(range(len(choices))), len(choices), list(groups), {}, list(subgroups))
    matches, suggestions = {}, {}
    for index, choice in enumerate(choices):
        match = _choice_match(choice, query)
        if match:
            matches[index] = match
            continue
        suggestion = suggestion_match(choice.shown_label, query)
        if suggestion:
            suggestions[index] = suggestion

    def relevance(index):
        rank, value = matches[index].rank, choices[index].value
        recency = recent.index(value) if value in recent else len(recent)
        return (*rank[:QUALITY_CRITERIA], recency, *rank[QUALITY_CRITERIA:], index)

    starts, substarts = dict(groups), dict(subgroups)
    by_group = {}
    for index in sorted(matches, key=relevance):
        start = max((start for start in starts if start <= index), default=None)
        substart = max((substart for substart in substarts if (start or 0) <= substart <= index), default=None)
        by_group.setdefault(start, {}).setdefault(substart, []).append(index)
    indexes, titles, subtitles = [], [], []
    for start, by_subgroup in by_group.items():
        if start is not None:
            titles.append((len(indexes), starts[start]))
        # Las opciones sueltas van primero: debajo de un subgrupo parecerían suyas.
        for substart in sorted(by_subgroup, key=lambda position: position is not None):
            if substart is not None:
                subtitles.append((len(indexes), substarts[substart]))
            indexes += by_subgroup[substart]
    closest = sorted(suggestions, key=lambda index: (suggestions[index].rank, index))[:MAXIMUM_SUGGESTIONS]
    if closest:
        titles.append((len(indexes), suggestions_title))
    characters = {index: (matches.get(index) or suggestions[index]).characters for index in [*indexes, *closest]}
    return FilteredChoices(indexes + closest, len(indexes), titles, characters, subtitles)


def rank_choices(choices: Sequence, query: str) -> List[int]:
    """Solo las posiciones de las opciones que coinciden, de la más relevante a la menos. Sin texto, todas en su orden."""
    found = filter_choices(choices, query)
    return found.indexes[:found.matches]
