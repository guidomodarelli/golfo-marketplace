# Definir el CLI una sola vez

En Node y Python, `defineCli` o `define_cli` recibe los parámetros, sus reglas y sus efectos. De esa definición salen el parser, la validación, los errores, el comando equivalente y el JSON para agentes. Agregá un flag ahí y no en cada lugar que lo usa. Los módulos vienen con los [prompts](native-prompts.md#módulos-listos) y no tienen dependencias.

## Índice

1. [Ejemplo](#ejemplo)
2. [Parámetros](#parámetros)
3. [Reglas entre parámetros](#reglas-entre-parámetros)
4. [Correr el CLI](#correr-el-cli)
5. [Ayuda que arma el comando](#ayuda-que-arma-el-comando)
6. [Errores de la definición](#errores-de-la-definición)
7. [Otros lenguajes](#otros-lenguajes)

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

## Otros lenguajes

En Go, Rust o shell conservá el parser del proyecto y generá la misma forma que `describeCli` desde sus propias estructuras. Los campos por flag son `flag`, `short`, `type`, `argument`, `description`, `required`, `values`, `default`, `when`, `conflicts`, `secret` y `confirms`. Omití los que no correspondan. No copies a mano los flags en un JSON aparte, porque se desactualiza.
