"""Un CLI cuyo único dato obligatorio es un número: con uno válido ya actúa. Cada acción queda anotada en `COUNT_DEMO_LOG`.
`COUNT_DEMO_FAULT` acepta otra escritura del número (`numero`) o corta en el primer flag que no existe (`primer-error`)."""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from cli_prompts import define_cli, definition, number, run_cli

FAULT = os.environ.get("COUNT_DEMO_FAULT", "")
EXIT_USAGE = 2
UNKNOWN_FLAG = "--cli-audit-desconocido"

if FAULT == "numero":
    strict_integer = definition._parse_integer
    definition._parse_integer = lambda typed: 2 if typed == "²" else strict_integer(typed)
if FAULT == "primer-error" and UNKNOWN_FLAG in sys.argv and "--help" not in sys.argv:
    sys.stderr.write(f"✗ error: No existe {UNKNOWN_FLAG}.\n  Corré contar --help\n")
    sys.exit(EXIT_USAGE)


def act(context):
    with open(os.environ["COUNT_DEMO_LOG"], "a", encoding="utf-8") as log:
        log.write(" ".join(sys.argv[1:]) + "\n")


CLI = define_cli(name="contar", version="1.0.0", description="Reparte créditos.", examples=["contar --count 2"],
                 params={"count": number(description="Cantidad", required=True)})
sys.exit(run_cli(CLI, act))
