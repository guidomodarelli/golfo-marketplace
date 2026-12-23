"""Un CLI del kit con número, identificador, secreto, flag condicional y archivo de configuración. `STRICT_DEMO_FAULT` elige
qué regla de `--all` rompe."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from cli_prompts import choice, command_builder, define_cli, definition, interactive_help, number, path, run_cli, secret, text

FAULT = os.environ.get("STRICT_DEMO_FAULT", "")
EXIT_USAGE = 2
FEW_ROWS = 6

if FAULT == "numero":
    strict_integer = definition._parse_integer
    definition._parse_integer = lambda typed: 2 if typed == "²" else strict_integer(typed)
if FAULT == "filas":
    interactive_help.MINIMUM_ROWS = FEW_ROWS
if FAULT == "motivo":
    explained = command_builder.CommandBuilder.block_reason
    command_builder.CommandBuilder.block_reason = lambda self, item: explained(self, item) and "no disponible"


def usage_error(message):
    sys.stderr.write(f"estricto: {message}\n")
    if "--json" in sys.argv:
        print(json.dumps({"ok": False, "error": {"code": "invalid_value", "message": message}}))
    sys.exit(EXIT_USAGE)


def flags_from(source):
    """Los flags que equivalen al archivo de configuración. Un `null` cuenta como ausente."""
    try:
        data = json.loads(Path(source).read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        usage_error("--config no es JSON válido." if FAULT == "posicion" else f"--config: JSON inválido en la línea {error.lineno}, columna {error.colno}.")
    if not isinstance(data, dict):
        if FAULT == "lista":
            return []
        usage_error("--config tiene que ser un objeto.")
    if "token" in data:
        usage_error(f"--config: token «{data['token']}» no va ahí." if FAULT == "secreto-config" else "--config: el secreto no va en el archivo. Pasá --token-file.")
    return [f"--{key.replace('_', '-')}={value}" for key, value in data.items() if value is not None or FAULT == "null" and key == "environment"]


CLI = define_cli(
    name="estricto", version="1.0.0", description="Reparte créditos.", json=True, examples=["estricto --environment staging --count 2 --token-file token.txt"],
    params={
        "environment": choice(["staging", "prod"], description="Entorno", required=True),
        "count": number(description="Cantidad", required=True),
        "userId": number(description="Usuario", minimum=1),
        "reason": text(description="Motivo", when={"environment": "prod"}),
        "token": text(description="Token") if FAULT == "argumento" else secret(description="Archivo con el token", required=True),
        "config": path(description="Archivo de configuración"),
    })

arguments = sys.argv[1:]
position = next((index for index, argument in enumerate(arguments) if argument == "--config"), None)
if position is not None and position + 1 < len(arguments):
    arguments += flags_from(arguments[position + 1])
if FAULT == "eco":
    known = next((index for index, argument in enumerate(arguments) if argument.split("=")[0] == "--token"), None)
    if known is not None:
        usage_error(f"no reconozco {' '.join(arguments[known:known + 2])}.")
sys.exit(run_cli(CLI, lambda context: None, argv=arguments))
