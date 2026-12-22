"""Lo que se eligió antes en cada pregunta, para desempatar la búsqueda. Va en el archivo de preferencias del CLI y guarda
solo huellas: ni la pregunta ni la opción se pueden leer ahí. Todo cambio va también en `recent-choices.mjs`."""

import hashlib

from .pinned_header import read_preferences, save_preferences

PREFERENCE = "recentChoices"
MAXIMUM_QUESTIONS = 50
MAXIMUM_CHOICES = 10
FINGERPRINT_LENGTH = 16


def _fingerprint(*parts):
    return hashlib.sha256("\0".join(parts).encode("utf-8", "replace")).hexdigest()[:FINGERPRINT_LENGTH]


class RecentChoices:
    """`config_file` es el archivo de preferencias, o `None` para no recordar nada."""

    def __init__(self, config_file, *, read_only=False):
        self.config_file = config_file
        self.read_only = read_only

    def _saved(self):
        """Las preguntas guardadas. Una forma desconocida cuenta como vacía: el archivo se puede editar a mano."""
        saved = read_preferences(self.config_file).get(PREFERENCE)
        if not isinstance(saved, dict):
            return {}
        return {question: [choice for choice in choices if isinstance(choice, str)]
                for question, choices in saved.items() if isinstance(choices, list)}

    def of(self, question, values):
        """Los valores ya elegidos en esta pregunta, del más nuevo al más viejo."""
        remembered = self._saved().get(_fingerprint(question), [])
        by_fingerprint = {_fingerprint(question, value): value for value in values}
        return [by_fingerprint[choice] for choice in remembered if choice in by_fingerprint]

    def remember(self, question, values):
        """Suma lo elegido adelante de lo anterior. Puede lanzar `OSError` si el archivo no se puede escribir."""
        if not self.config_file or self.read_only or not values:
            return
        saved, key = self._saved(), _fingerprint(question)
        chosen = [_fingerprint(question, value) for value in values]
        previous = saved.pop(key, [])
        updated = [*chosen, *(choice for choice in previous if choice not in chosen)][:MAXIMUM_CHOICES]
        if updated == previous:
            return
        questions = {key: updated, **dict(list(saved.items())[:MAXIMUM_QUESTIONS - 1])}
        save_preferences(self.config_file, **{PREFERENCE: questions})
