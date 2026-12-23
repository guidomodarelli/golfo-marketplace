# Definir el CLI una sola vez

En Node y Python, `defineCli` o `define_cli` recibe los parámetros, sus reglas y sus efectos. De esa definición salen el parser, la validación, los errores, el comando equivalente y el JSON para agentes. Agregá un flag ahí y no en cada lugar que lo usa. Los módulos vienen con los [prompts](native-prompts.md#módulos-listos) y no tienen dependencias.

## Índice

1. [Ejemplo](#ejemplo)
2. [Parámetros](#parámetros)
3. [Reglas entre parámetros](#reglas-entre-parámetros)
4. [Correr el CLI](#correr-el-cli)
5. [Ayuda que arma el comando](#ayuda-que-arma-el-comando)
6. [Errores de la definición](#errores-de-la-definición)
7. [Esquema de `--help --json`](#esquema-de---help---json)
8. [Un CLI que ya usa `argparse`](#un-cli-que-ya-usa-argparse)
9. [Otros lenguajes](#otros-lenguajes)

## Ejemplo

```js
import { choice, commandParts, defineCli, many, missingError, parseCommandLine, secret, text, toggle } from './prompts/index.mjs';

const cli = defineCli({
  name: 'publicar', version: '1.0.0', description: 'Publica servicios.', effects: 'write',
  params: {
    environment: choice(['staging', 'produccion'], { description: 'Entorno de destino', required: true }),
    services: many(['api', 'web'], { description: 'Servicios a publicar', minimum: 1, required: true }),
    token: secret({ description: 'Token de despliegue', required: true }),
    confirm: text({ description: 'Nombre para confirmar', required: true, when: { environment: 'produccion' } }),
    dryRun: toggle({ short: 'n', description: 'Muestra el plan sin publicar' }),
    yes: toggle({ short: 'y', description: 'Publica sin confirmar', confirms: true }),
  },
  conflicts: [['yes', 'dryRun']],
});

const parsed = parseCommandLine(cli, ['--environment', 'staging', '--services', 'api,web']);
console.log(parsed.values.services.join(' '));
console.log(missingError(cli, parsed.values).retryCommand);
console.log(commandParts(cli, parsed.values).join(' '));
```

```python
from cli_prompts import choice, define_cli, many, missing_error, parse_command_line, secret

cli = define_cli(
    name="publicar", version="1.0.0", description="Publica servicios.", effects="write",
    params={
        "environment": choice(["staging", "produccion"], description="Entorno de destino", required=True),
        "services": many(["api", "web"], description="Servicios a publicar", minimum=1, required=True),
        "token": secret(description="Token de despliegue", required=True),
    })
parsed = parse_command_line(cli, ["--environment", "staging"])
print(missing_error(cli, parsed.values).retry_command)
```

`parsed.problems` trae **todos** los errores de uso, con `code`, `message`, `flag`, los valores válidos y una sugerencia cuando un nombre se parece. Si no está vacío, salí con 2 antes de cualquier efecto. `--help` tiene prioridad sobre los errores.

## Parámetros

La clave da el nombre del flag. `dryRun` y `dry_run` generan `--dry-run`. No hay abreviaturas de nombres largos.

| Constructor | Línea de comandos | Propiedades propias |
|---|---|---|
| `choice(opciones)` | `--x valor` | `open` acepta otro valor |
| `many(opciones)` | `--x a,b`, repetible, `none` para vacío | `minimum` |
| `text()`, `path()` | `--x texto` | |
| `number()` | `--x 5`, solo enteros | `minimum`, `maximum` |
| `time(inicial)` | `--x 2:15` | Las unidades de `inicial` |
| `toggle()` | `--x`, o `--no-x` si el valor por defecto es verdadero | `confirms` si reemplaza una confirmación |
| `secret()` | `--x-file ruta`. `--x valor` se rechaza sin mostrarlo | |

Todos llevan `description` y admiten `short`, `required`, `default`, `argument`, `when`, `question` y `placeholder`. Una opción es un texto o `{ value, label, description, icon }`. `pattern` es una expresión que debe coincidir entera, con `hint` como mensaje. `validate(valor, valores)` devuelve el problema o nada, y se usa igual para el flag y la pregunta. `sensitive` es para un dato que puede traer un secreto, como un encabezado. Su valor no aparece en mensajes ni comandos. `positional` admite el valor sin nombre, en el orden de la definición.

## Reglas entre parámetros

- `when: { environment: 'produccion' }` limita dónde corresponde el flag. Admite una lista de valores. Pasarlo fuera de lugar es un error, salvo que falte elegir el dato del que depende.
- `conflicts: [['yes', 'dryRun']]` nombra los que no van juntos.
- `effects` es `read`, `write` o `destroy`. El último exige un interruptor con `confirms`.
- `waits: { deploy: { attempts: 4, seconds: 120 } }` guarda los límites de cada espera. Usalos en el reintento y mostralos con `waitNote(cli, 'deploy', intento)`. Si no hay límite, omitilo.
- `commands` tiene la misma forma por subcomando, con su propia `description`. Hereda los parámetros generales.
- `exitCodes` y `errors` suman los códigos propios. `json: true` habilita `--json`.

## Correr el CLI

`runCli` o `run_cli` resuelve la corrida entera y devuelve el código de salida. Atiende `--help`, `--version`, `--no-input` y `--json`, informa los errores de uso, pregunta lo que falta con el control de cada tipo, lee los secretos de su archivo y termina con el comando equivalente. El ejemplo completo es `example.mjs` o `example.py`.

```js
process.exitCode = await runCli(cli, {
  async run({ session, values, command }) {
    await publish(values);
    return { text: 'publicado', data: { services: values.services } };
  },
});
```

- `run` recibe los valores ya validados. Los secretos llegan leídos. Devuelve `text` para stdout, o `data` y `warnings` para `--json`.
- `prepare(session)` corre antes de preguntar. Usalo para lecturas, nunca para efectos.
- `session` lleva las opciones de la sesión de prompts, como `shortcuts` u `onInterrupt`.
- Lanzá `CliError(código, mensaje, { exitCode, done, resumeCommand })` ante un fallo previsto. Otro error sale con su traza.
- Si `run` crea o cambia algo, anotalo al momento: `progress.done.push(id)` y `progress.resumeCommand = comando` (`context.progress.done.append(id)` y `context.progress.resume_command` en Python). Una cancelación con Ctrl+C o `SIGTERM`, o un fallo, lo informa en stderr o en `done` y `resume_command` del JSON.
- `--json` puede devolver también `cancelled` y `unexpected`. `error_codes` ya los incluye.
- La pregunta usa `question`, o `description` si falta. Puede ser una función de los valores ya elegidos. Con `ask(session, values)` reemplazás el control y devolvés el valor.
- Un interruptor con `confirms` se pregunta como confirmación. Responder que no termina con 1 sin llamar a `run`. Con `effects: 'destroy'`, Enter elige «no».
- No llames a `process.exit` ni a `sys.exit` dentro de `run`: saltea la restauración de la terminal.

## Ayuda que arma el comando

En una terminal con color y al menos 16 filas, `--help` abre una lista de flags. La persona busca, suma cada flag con el mismo control que usa la corrida y ve el comando crecer. Con pipe, CI, agente, `NO_COLOR` o `--no-input` sale la tabla de texto. No hay nada que programar: sale de la definición.

- **No ejecuta nada.** Al salir escribe el comando en stdout. También lo copia, lo copia con `--dry-run`, lo guarda como script de bash, zsh o PowerShell, o como plantilla.
- **Muestra lo que falta y lo que no combina.** Los flags excluidos por `when` o `conflicts` siguen a la vista con el motivo, y no se pueden sumar.
- **Pegar un comando** lo descompone en flags para entenderlo o editarlo.
- **Los secretos no entran.** De `secret` se pide la ruta del archivo. De `sensitive` queda el lugar vacío, y así no se puede guardar como script.

Poné `icon` en cada parámetro para reconocerlo de un vistazo. Para usar la vista fuera de `runCli`, está `openHelp(definition, { tool })` u `open_help(definition, tool=...)`.

## Errores de la definición

La definición se valida al cargar el programa e informa todo junto en `DefinitionError.problems`.

| Regla | Qué detecta |
|---|---|
| `DEF001` | Nombre fuera de kebab-case, repetido o reservado (`help`, `version`, `no-input`, `json` y el `no-` que apaga cada interruptor) |
| `DEF002`, `DEF003` | Corto de más de una letra o repetido. `-h` y `-V` están reservados |
| `DEF004` | Falta una descripción, el nombre o la versión |
| `DEF005` | Lista de opciones vacía, repetida o imposible de escribir en el flag |
| `DEF006` | Secreto declarado como dato común, o con valor por defecto |
| `DEF007` | Valor por defecto que no pasa la validación |
| `DEF008` | Propiedades que se contradicen, como `required` con `default` |
| `DEF009`, `DEF010` | `when` o `conflicts` con un parámetro que no existe, o dos obligatorios que se excluyen |
| `DEF011`, `DEF012` | Efecto desconocido, o acción que borra sin confirmación |
| `DEF013` | Límite de espera que no es un entero positivo |

## Esquema de `--help --json`

Es lo que lee `cli-audit --all`. `describeCli` y `describe_cli` lo generan completo. Un documento mínimo:

```json
{
  "name": "cupones", "version": "2.0.0", "json": true,
  "flags": [
    { "flag": "--site", "type": "choice", "required": true, "values": [{ "value": "BR" }, { "value": "AR" }] },
    { "flag": "--limit", "type": "number", "default": "10" },
    { "flag": "--yes", "type": "toggle" }
  ],
  "commands": [
    { "name": "expire", "flags": [{ "flag": "--reason", "type": "text", "required": true, "when": { "--site": ["BR"] } }] }
  ]
}
```

| Campo de la raíz | Qué decide en el auditor |
|---|---|
| `name`, `version` | Obligatorios. `name` da la variable `<TOOL>_AGENT` y `version` se compara con `--version` |
| `flags` | Obligatorio. Los flags generales, que heredan todos los subcomandos. Sin `--help`, `--version`, `--json` ni `--no-input` |
| `commands` | Los subcomandos, cada uno con `name` y sus `flags` |
| `json` | Con `true`, prueba también un error con `--json` |

| Campo de un flag | Qué decide en el auditor |
|---|---|
| `flag`, `type` | Obligatorios. `type` es `choice`, `many`, `number`, `time`, `toggle`, `text`, `path` o `secret`. A los cuatro primeros, que son cerrados, les manda un valor inválido |
| `values` | Lista de `{ "value", "description" }`. El error de un valor inválido tiene que nombrar el primero |
| `required` | Tiene que figurar en el error de faltantes |
| `when` | Flag del que depende y sus valores. No exige ni prueba un flag condicional |
| `open` | Acepta un valor fuera de `values`, así que no prueba uno inválido |
| `positional` | Se puede pasar sin nombre. En `flag` va el que muestra la ayuda (`file` en `argparse`). Queda fuera de los faltantes y de los inválidos |
| `default` | Con un valor, no cuenta como faltante. En un `toggle` con `true`, la ayuda muestra `--no-x` |

Para quien lee el documento sirven además `short`, `argument`, `description`, `conflicts`, `secret`, `confirms`, `effects`, `exit_codes` y `error_codes`.

## Un CLI que ya usa `argparse`

Si no conviene pasarlo a `define_cli`, `argparse_schema` arma ese documento desde el parser y `run_argparse` da el resto del contrato: errores en español con código, un solo documento por corrida con `--json` y códigos de salida.

```python
import sys
from cli_prompts import AgentArgumentParser, argparse_schema, run_argparse

SITES = ["BR", "AR"]  # acá, la lista que hoy se valida a mano

parser = AgentArgumentParser(prog="cupones", description="Administra cupones.")
parser.add_argument("--version", action="version", version="2.0.0")
parser.add_argument("--json", action="store_true", help="un documento en stdout")
parser.add_argument("--no-input", action="store_true", help="no preguntar")
parser.add_argument("--site", required=True, help="país")
parser.add_argument("--reason", help="motivo, obligatorio en BR")

schema = argparse_schema(parser, version="2.0.0", values={"--site": SITES}, required={"--reason": {"--site": "BR"}})

def run(arguments, result):
    if arguments.site not in SITES:
        result.show_error(f"--site: valor inválido. Usá {', '.join(SITES)}.", "invalid_value")
        return 2
    if arguments.site == "BR" and not arguments.reason:
        result.show_error("Falta --reason.", "missing_flags", info_command="cupones --help")
        return 2
    result.data = {"site": arguments.site}

sys.exit(run_argparse(parser, run, schema=schema))
```

- `values` y `required` describen lo que se valida fuera del parser, sin validarlo. Un flag que no existe en el parser falla al armar el esquema. Lo declarado con `help=argparse.SUPPRESS` queda afuera.
- La ayuda termina sola con la sección «Uso desde agentes y scripts»: la variable que fuerza el modo y los `error.code`, incluidos los de `errors`.
- `result.show_error` muestra el error y lo guarda para el JSON. `result.done` y `result.resume_command` cuentan lo hecho si falla después.
- No pregunta lo que falta. Para eso resolvé los valores con `PromptSession` dentro de `run`, o pasá a `define_cli`.

## Otros lenguajes

En Go, Rust o shell conservá el parser del proyecto y generá el [mismo esquema](#esquema-de---help---json) desde sus propias estructuras. No copies a mano los flags en un JSON aparte, porque se desactualiza.
