"""Reglas del linter estático y lo que cada lector anota de un archivo."""

import json
import re
from collections import namedtuple
from pathlib import Path

RULES = {
    "LINT000": ("La excepción no dice por qué", "Escribí el motivo después del código: cli-lint: permitir LINT003 motivo."),
    "LINT001": ("Un flag no coincide con su definición", "Declaralo en la definición o en el parser, o quitá el que no se usa."),
    "LINT002": ("Sale del proceso fuera del punto de entrada", "Devolvé el código o lanzá un error y dejá que el punto de entrada cierre la sesión y salga."),
    "LINT003": ("Un aviso o el progreso va a stdout", "Escribilo en stderr (>&2 en shell, [Console]::Error en PowerShell). stdout queda para los datos del resultado."),
    "LINT004": ("El máximo de intentos está escrito a mano en el mensaje", "Mostrá la misma constante que limita el reintento. Con defineCli, waitNote."),
    "LINT005": ("Borra datos y no ofrece confirmar ni ensayar", "Agregá --dry-run y un flag que confirme, como --yes o --force."),
    "LINT006": ("Una pregunta no nombra su flag", "Pasá el flag equivalente para que la corrida se pueda repetir sin terminal."),
    "LINT007": ("Un atajo usa una tecla que ya significa otra cosa", "Elegí otra letra: la terminal o el campo de texto ya usan esa combinación."),
    "LINT008": ("Un pedido de red no tiene límite de tiempo", "Pasá timeout en Python, signal: AbortSignal.timeout(ms) en Node, --max-time en curl o -TimeoutSec en PowerShell."),
    "LINT009": ("Lee mal lo que admite la terminal", "FORCE_COLOR=0 y CI=false significan que no: compará el valor y no solo si la variable existe. En shell, leé el ancho con "
                "stty size </dev/tty y guardá [ -t 1 ] fuera de $(…)."),
    "LINT010": ("Lee el teclado fuera de la sesión", "Usá la sesión del kit para todas las preguntas. Dos lectores se quitan las teclas."),
    "LINT011": ("Repite un POST sin saber si llegó", "Antes de repetirlo leé el estado real, o reintentá solo si el error prueba que no llegó."),
    "LINT012": ("Muestra el texto de una excepción HTTP", "Puede traer la URL con el token o el cuerpo. Escribí la operación y el código de estado."),
    "LINT013": ("Oculta el cursor y no asegura volver a mostrarlo", "Mostralo en trap … EXIT, en el nivel superior del script. En PowerShell, en finally."),
    "LINT014": ("Una pregunta cancelada sigue con un valor vacío", "Salí con 130 si se canceló: || exit 130 con gum, isCancel con clack y None con questionary."),
    "LINT015": ("Un secreto viaja en los argumentos de otro programa", "Queda a la vista en ps. Pasalo por stdin o por un archivo: curl --header @archivo o --config -."),
    "LINT016": ("La copia del kit quedó vieja o le faltan módulos", "Actualizala con: python3 tools/cli-audit/kit.py update <carpeta>. No pisa los módulos que modificaste."),
}
CONTROL_KEYS = {key.lower(): reason for group in json.loads((Path(__file__).resolve().parents[1] / "terminal-ui" / "control-keys.json")
                                                            .read_text(encoding="utf-8")).values() for key, reason in group.items()}
CONTROL_OFFSET = 0x40
SKIPPED_DIRECTORIES = {"node_modules", ".git", "dist", "build", "coverage", "__pycache__", ".venv", "venv"}
EXCEPTION = re.compile(r"cli-lint: permitir (LINT\d{3})(.*)")
HOLE = "\0"  # lugar de un valor interpolado dentro de un texto
STATUS = re.compile(r"(?:\x1b\[[\d;]*m|\s|\0)*(?:[✓✔✖✗⚠▲⏳❌]|(?:error|aviso|warning)\b|\[[\d\0]+/[\d\0]+\]|\w+(?:ando|iendo|yendo|ing)\b.*(?:…|\.{3})\s*$)", re.IGNORECASE)
WRITTEN_LIMIT = re.compile(r"\b(?:re)?(?:intento|attempt)\s+(?:\0|%[ds]|\{\w*\})\s*(?:de|of|/)\s*\d+", re.IGNORECASE)
CONFIRMATIONS = {"force", "yes", "dryrun", "confirm", "confirms"}
CAPABILITY_VARIABLES = {"CI", "FORCE_COLOR"}
# `mkdtemp`, `tmpDir` y `temporary`, pero no «attempt», «template», «temperature» ni «tempo».
TEMPORARY = re.compile(r"(?<!at)te?mp(?![lte]|o(?!r))|scratch", re.IGNORECASE)

Finding = namedtuple("Finding", "rule file line detail")


def normalized(key):
    return re.sub(r"[-_]", "", key).lower()


class Facts:
    """Lo que un archivo declara, lee y hace. Las relaciones entre archivos se resuelven al final."""

    def __init__(self, path):
        self.path = path
        self.declared = {}  # clave normalizada → (nombre, línea)
        self.confirming = set()
        self.reads = []  # (nombre, línea)
        self.mentions = {}  # clave normalizada → veces que aparece
        self.deletions = []
        self.raw_prompts = []
        self.cancellable = []  # preguntas que al cancelar devuelven un valor vacío
        self.has_session = False
        self.passes_all = False
        self.findings = []
        self.exceptions = {}

    def add(self, rule, line, detail=""):
        self.findings.append(Finding(rule, self.path, line, detail))

    def declare(self, name, line, confirms=False):
        self.declared.setdefault(normalized(name), (name, line))
        if confirms:
            self.confirming.add(normalized(name))

    def mention(self, name):
        key = normalized(name.lstrip("-"))
        self.mentions[key] = self.mentions.get(key, 0) + 1

    def message(self, text, line):
        if WRITTEN_LIMIT.search(text):
            self.add("LINT004", line, text.replace(HOLE, "…").strip()[:60])

    def shortcut(self, key, line):
        """`key` es un nombre como `ctrl+m` o el byte que manda."""
        name = f"ctrl+{chr(ord(key) + CONTROL_OFFSET).lower()}" if len(key) == 1 and ord(key) < 0x20 else key.lower()
        if name in CONTROL_KEYS:
            self.add("LINT007", line, f"{name}: {CONTROL_KEYS[name]}")

    def finish(self):
        if self.has_session:
            for line, name in self.raw_prompts:
                self.add("LINT010", line, name)

    def comment(self, text, line):
        match = EXCEPTION.search(text)
        if match and match[2].strip(" */#:-"):
            self.exceptions.setdefault(match[1], set()).update((line, line + 1))
        elif match:
            self.add("LINT000", line, match[1])
