---
name: interactive-cli-design
description: "Diseña e implementa CLIs con encabezado fijo, flags y modo interactivo. Decide el modo según argumentos, TTY y CI, da paridad entre flags y preguntas, elige el control según el dato (confirm, radio, lista con búsqueda, multiselect, hora, input, secreto) y verifica exit codes, stdout/stderr, Ctrl+C, modo agente y --json en una pseudoconsola real. Usar siempre, sin pedido explícito (con `~/.work`, solo a pedido), al crear o modificar un CLI, subcomando, script con argumentos, wizard, instalador o menú que reciba o pregunte datos, en Node, Python, Go, Rust, bash, zsh o PowerShell, aunque el pedido solo diga agregar un flag, «que pregunte si falta un dato», «hacelo interactivo» o «que lo pueda usar un agente». Siempre carga vivid-visual-output, dueña de cómo se ve la salida (color, spinner, tablas): retocar solo eso no dispara esta skill. Tampoco en TUIs de pantalla completa, scripts sin entradas ni slash commands de agentes."
license: MIT
metadata:
  version: "1.28.0"
  author: "Guido Modarelli"
  category: "developer-experience"
  tags: "cli, flags, interactive, prompts, wizard, tty, exit-codes, node, python, go, rust, shell"
  command: "/interactive-cli-design"
  plugin-dependencies: "golfo-engineering"
---

# Interactive CLI Design

Un CLI increíble sirve a dos públicos con el mismo comando: a una persona le pregunta lo que falta, y a un script nunca lo deja colgado. Esta skill fija ese contrato y lo prueba en una pseudoconsola real, porque un prompt que funciona por pipe no prueba nada.

## Gate de máquina de trabajo (`~/.work`)

Primer paso, antes de leer cualquier referencia: aplicar el gate de [`references/work-machine-gate.md`](../../references/work-machine-gate.md). Con `~/.work` esta skill corre solo a pedido. Cuenta como pedido explícito, por ejemplo, «hacé interactivo este CLI» o «que el script pregunte lo que falta y tenga `--no-input`»; sumarle un flag a un script como parte de otro cambio, no.

## Flujo

**Usá un único [encabezado fijo](../../tools/cli-audit/README.md#contrato-del-encabezado-fijo)** cuando el comando pregunta, abre un menú o muestra su ayuda. Si todo llega por flags o solo imprime un informe, alcanza con un renglón de presentación. Las [sesiones del kit](references/native-prompts.md#módulos-listos) lo gestionan automáticamente. Para personalizarlo, consultá el [estilo del encabezado](../../tools/terminal-ui/README.md#estilo-del-encabezado).

Para crear o modificar controles de terminal, seguí la [regla de composición](scripts/prompts/AGENTS.md) y usá la [API declarativa de la biblioteca](../../tools/terminal-ui/README.md). Usá los controles del kit también en las ayudas, los menús numerados y los ejemplos. La sesión mantiene el foco y los datos. La vista declara propiedades, incluidos tema y márgenes por instancia.

1. **Leer lo que existe.** Parser de argumentos, librería de prompts, helpers de consola, carpeta de constantes y reglas de `AGENTS.md` o `CLAUDE.md`. Usar primero lo que el proyecto ya tiene; si no tiene librería de prompts (o la suya no filtra ni dibuja en stderr), instalar los módulos de [`scripts/prompts/`](scripts/prompts/) (Node y Python, sin dependencias) con [`kit.py`](../../tools/cli-audit/README.md#la-copia-del-kit) y usar sus componentes: **usá el módulo, no lo reescribas** ni dibujes un prompt propio, aunque parezca más corto. Así todos los CLIs se comportan igual. Si el proyecto ya tiene una copia, ponela al día vos con `kit.py update` antes de tocar el CLI: es parte del trabajo y no se le pide al usuario. Una dependencia nueva es una decisión explícita y se dice en el reporte. En un cambio puntual, además del encabezado, aplicar estas reglas a lo que el cambio toca y sugerir el resto al final.
2. **Inventariar los parámetros y las esperas.** Por cada parámetro: nombre, tipo, valores válidos, en qué acciones es obligatorio, su default (fijo o generado) y si es secreto o destructivo. De esa tabla salen las flags, los widgets, la validación y la ayuda. En un CLI nuevo de Node o Python escribila como código con [`defineCli`](references/definition.md), que rechaza al cargar cortos repetidos, valores por defecto inválidos y secretos expuestos, y corré el programa con [`runCli`](references/definition.md#correr-el-cli). En uno existente, proponelo sin migrarlo de paso. Por cada operación que espera, reintenta o tarda (una API, un build, un polling), aunque el pedido no hable de la salida: qué estados puede mostrar, cuántos intentos hace como máximo, si tiene tope de tiempo y si el avance se puede medir, leídos de las constantes que usa el código. De ahí sale qué dice cada espera ([esperas y reintentos](references/output-contract.md#esperas-y-reintentos)).
3. **Decidir el modo** con la tabla de la sección siguiente.
4. **Cargar la referencia del stack** de la sección [Stacks](#stacks).
5. **Cargar y aplicar `vivid-visual-output`, siempre.** Todo CLI que pasa por esta skill tiene salida que mira una persona: como mínimo la ayuda, los prompts y los errores. Esta skill decide qué sale, cuándo y por qué stream; aquella decide cómo se ve, y viene en el plugin `golfo-engineering`. No reemplazarla por un piso propio («con `NO_COLOR` alcanza»), aunque el pedido hable solo de flags o dé lo visual por resuelto: sin ella la ayuda queda sin el carácter del proyecto y la degradación sin CI, pipes ni modo agente. Una restricción explícita del usuario o del proyecto (sin color, solo ASCII) se aplica dentro de aquella, que la hace prevalecer, no salteándola. Lo que solo consume otro programa (`--json`) queda sin decoración, y eso también lo decide aquella.
6. **Implementar en tres capas** ([Paridad](#paridad)).
7. **Verificar ejecutando** Al diseñar controles, leer las [reglas de controles interactivos](../../tools/cli-audit/README.md#controles-interactivos) y elegir los perfiles con [qué corre en cada CLI](../../tools/cli-audit/README.md#qué-corre-en-cada-cli). En CLIs nuevos o existentes, aplicar el [linter de comportamiento](../../tools/cli-audit/README.md) a los perfiles pertinentes antes y después del cambio. Al editar un CLI, mantener versión y descripción. Probar siempre el encabezado con `launcher` y `keys` en una pregunta real o con la captura que corresponda. Para el selector de tiempo sumar `time`. Toda regla verificable debe tener una comprobación ejecutable que otro modelo pueda repetir. Si falta, agregarla con su comando, casos positivo y negativo y resultado legible por máquina. Entregar el comando completo de `tools/cli-audit/audit.py --json` para reproducir cada perfil; el de `launcher` incluye los `--initial-*` del proyecto si cambió la fuente, la paleta o el efecto del kit. Corregir cada hallazgo reproducible y repetir. Separar reglas aprobadas, incumplidas, sin evaluar y las que no corresponden a este CLI. Completar la [matriz de verificación](references/verification.md). Lo que no se corrió no está verificado.
8. **Revisar antes de entregar** con [Revisión antes de entregar](#revisión-antes-de-entregar).
9. **Cerrar** con el reporte de la sección [Cierre](#cierre).

## Decisión de modo

Evaluar en orden. Gana la primera fila que aplica.

| # | Situación | Comportamiento | Exit |
|---|---|---|---|
| 1 | `--help`, `-h` o `--version` | En una terminal humana, la ayuda deja [armar el comando](references/definition.md#ayuda-que-arma-el-comando) y lo entrega sin correrlo. En cualquier otro modo y para la versión, imprime en stdout sin preguntar. Nunca ejecuta acciones | 0 |
| 2 | Flag desconocido o valor inválido | Error en stderr con el flag y los valores válidos. stdout vacío. No cae a preguntar, aunque haya terminal: el usuario dio un dato explícito y hay que decirle que está mal | 2 |
| 3 | Exige un subcomando y no se pasó ninguno | Con terminal, menú de subcomandos, y se sigue evaluando desde la fila 4 con el elegido. Sin terminal, ayuda breve en stderr | 2 sin terminal |
| 4 | No falta nada obligatorio | Corre directo, sin prompts | 0 o 1 |
| 5 | Falta algo y no se puede preguntar | Falla enseguida, sin colgarse, y nombra en una línea **todos** los flags faltantes | 2 |
| 6 | Falta algo y hay terminal | Pregunta y al final imprime el comando equivalente | 0, 1 o 130 |

**Valores que se validan contra datos vivos** (una lista que trae una API, los AVDs instalados, los estados de un entorno) solo se conocen después de consultar. Si el valor tiene la forma correcta pero no existe ahí: con terminal, avisar y preguntarlo de la lista real; sin terminal, exit 2 con los parecidos («¿Quisiste decir `inactive`?») y el comando `--list` para verlos todos. Se valida antes del primer efecto y la lista no se copia en el código: [references/remote-actions.md](references/remote-actions.md#valores-de-una-fuente-viva). Un valor con forma inválida sigue siendo la fila 2.

**Se puede preguntar** solo si stdin y stderr son terminales, no se pasó `--no-input`, `CI` no está definida (o vale `0` o `false`, sin importar mayúsculas) y `TERM` no es `dumb`. Se mira stderr y no stdout porque ahí se dibujan los prompts: `tool > plan.json` sigue siendo interactivo y el archivo queda limpio.

**Modo agente.** Tampoco se puede preguntar bajo un agente (Claude Code, Codex, Hermes), **aunque stdin y stderr sean terminales**: algunos corren los comandos en una pseudoconsola, y ahí el chequeo de TTY dice «persona». Se activa por entorno, sin flag `--agent`: un agente no conoce una flag propia antes de leer la ayuda, y `--no-input` y `--json` ya cubren lo que haría. `<TOOL>_AGENT=1` lo fuerza y `<TOOL>_AGENT=0` lo apaga. Las señales y el helper de cada stack: `vivid-visual-output` (`references/terminal.md`, «Modo agente»); qué cambia: [Modo agente](#modo-agente).

**Puede correr sin flags** el CLI cuyos parámetros tienen todos un default seguro y que, corrido así, no destruye, no publica y no cobra (`git status`, `ls`). Si el default haría algo difícil de deshacer, no es seguro: va por la fila 6.

**Qué preguntar en la fila 6:**

- Sin ningún argumento: el wizard completo, obligatorios y opcionales, con el default preseleccionado.
- Con algún flag: solo lo obligatorio que falta. Quien ya pasó flags no quiere un interrogatorio; lo opcional toma su default.
- Un solo valor posible: no preguntar, usarlo e informarlo.
- Lo que vino por flag no se vuelve a preguntar ni se pisa, aunque la pregunta siguiente dependa de él. El comando equivalente trae los dos: lo pasado y lo respondido.
- **Ordenar por dependencia.** Primero lo que cambia las opciones o el riesgo de lo que sigue: si el entorno decide qué regiones existen, el entorno va antes que la región. Así ninguna respuesta invalida una anterior.
- **Recordar lo que se repite.** Si una respuesta suele ser la misma entre corridas (el último AVD, el mail de siempre), ofrecerla primero y que Enter la elija. Se guarda solo en la máquina, nunca un secreto, y si el archivo no se puede leer se avisa y se pregunta como siempre: [references/native-prompts.md](references/native-prompts.md#recordar-respuestas).
- **Sin defaults implícitos cuando elegir mal cuesta** (producción contra test, crear contra reusar). Con flags se elige siempre, y para «lo de siempre» hay un valor con nombre (`--user nuevo`, `--email auto`), así un script lo dice explícito y no por omisión.

## Flags

**Universales.** Todo CLI lleva `-h, --help` y `--version`. Si puede preguntar, también `--no-input`. El corto de versión es opcional y conviene `-V`, porque `-v` es ambiguo entre verbose y versión. La versión sube cada vez que cambian flags, preguntas o salida: es lo que cita quien reporta un problema.

**Condicionales.** Solo si el CLI hace eso. Cada flag se mantiene para siempre, así que lo que no se necesita no se agrega.

| Si el CLI… | Flag |
|---|---|
| Tiene defaults o confirmaciones que un script quiera aceptar | `-y, --yes`. Lo obligatorio sin default sigue fallando |
| Pisa o borra algo | `-f, --force`, en lugar de la confirmación |
| Hace cambios grandes o remotos, difíciles de revisar después | `-n, --dry-run`. Muestra el plan aunque falle una lectura que no es imprescindible: los pasos que conoce y el error, en vez de no mostrar nada. Si el servidor decide un dato intermedio, una rama por cada valor posible |
| Lee los valores de un archivo de configuración | `-c, --config <ruta>`. El archivo pasa por la misma validación que los flags, y los flags pisan lo del archivo. Tipos, `null`, errores con línea y columna y el secreto fuera del archivo: [flags-and-config.md](references/flags-and-config.md#archivo-de-configuración) |
| Da una salida que consume otro programa, o lo puede usar un agente | `--json`: un solo documento JSON en stdout por corrida, también al fallar, con `ok`, `error.code` y el comando para reintentar o seguir. [agent-mode.md](references/agent-mode.md#--json-un-documento-por-corrida) |
| Tiene esperas de más de un minuto | `--timeout <segundos>`: al pasarlo sale con lo hecho y el comando para seguir, nunca se queda colgado |
| Escribe un archivo | `-o, --output`, con `-` para stdout |
| Lee un archivo | Aceptar `-` para stdin |
| Hace mucho ruido de progreso | `-q, --quiet` |
| Recibe un secreto | `--<dato>-file <ruta>` o stdin |
| Tiene un multiselect | `--<dato> a,b`, repetible, con `none` para la lista vacía |
| Acepta valores que salen de una fuente viva (estados, regiones, versiones) | `--list`: los muestra y termina, sin efectos ni secretos |
| Depende de permisos de servicios externos que el usuario pide por separado | `--check-access` (o el subcomando `doctor`): lista lo que falta, con el link para pedirlo, sin efectos. [references/preflight.md](references/preflight.md) |
| Crea recursos que después hay que volver a encontrar (usuarios de prueba, entornos, IDs) | Guardar cada alta, `--history [N]` para listarlas, `--output-dir <ruta>` y `--no-save`. [remote-actions.md](references/remote-actions.md#registro-de-lo-creado) |
| Crea o modifica recursos con estado | `--status <id>`: el estado de cualquier recurso del entorno, sin efectos |

**Forma:**

- Usar un parser de verdad: el de la [definición](references/definition.md) o el del stack. A mano se pierden `--x=valor`, `--`, los errores y los flags en cualquier orden.
- Toda flag tiene nombre largo. Los cortos, solo para las frecuentes, y de una sola letra: `-ss` choca con el valor pegado de `-s`.
- Preferir flags a posicionales, salvo el operando principal (`cp origen destino`).
- **Sin abreviaturas de flags.** Varios parsers aceptan `--tok` por `--token` (`argparse` por default; desactivarlo con `allow_abbrev=False`). Una abreviatura que hoy es única deja de serlo al sumar un flag, y un secreto pasado como `--tok=x` se escapa del filtro que lo saca del comando guardado.
- Usar los nombres de la lista estándar de [clig.dev](https://clig.dev/#arguments-and-flags) antes de inventar uno.
- Alias de un mismo dato, combinaciones sin sentido, obligatorios según la acción e IDs numéricos: [references/flags-and-config.md](references/flags-and-config.md).

**Atajo del comando.** Un nombre largo que se escribe todo el día gana un atajo de 2 o 3 letras, instalado como segundo ejecutable y buscado antes en los tres sistemas y en Homebrew. La persona elige entre candidatos: [flags-and-config.md](references/flags-and-config.md#atajo-del-comando).

**Ayuda.** Aplicar la [ayuda para personas y agentes](../../tools/cli-audit/README.md#ayuda-y-componentes-reutilizables). La variante plana va a stdout y tiene, en este orden: qué hace en una línea, uno o dos ejemplos, las flags con su default y valores válidos, qué pasa sin flags y los códigos de salida. Cada subcomando tiene la suya. Va en una tabla de dos columnas de hasta 80, con cada papel distinguido por una paleta chica y con el mismo formato sin color. `definition-help` ya la arma en Node y Python. En otro stack, leé el [formato de la ayuda](references/output-contract.md#formato-de-la-ayuda).

## Paridad

Lo que garantiza que preguntar y pasar flags den el mismo resultado es que la acción no sepa de dónde vino cada valor:

```text
parseFlags(argv)        → valores parciales. Error de uso: exit 2
resolveMissing(valores) → pregunta lo que falta, o exit 2 si no se puede
run(valores)            → actúa
```

- **Cada pregunta tiene su flag, y cada flag de dato su pregunta.** El prompt nunca es la única entrada.
- **Una sola validación.** La misma función valida el flag, el prompt, el archivo de configuración y lo recordado, con los valores válidos en constantes. Un dato que el CLI genera por default pasa por ella también ([remote-actions.md](references/remote-actions.md#datos-generados-por-default)).
- **Preguntar todo antes de actuar.** Sin efectos hasta la última respuesta. Así Ctrl+C no deja nada a medias. Escribir archivos a un temporal y renombrar. Decidir también, antes del primer efecto, lo que puede hacer fallar un paso posterior: si el tercer paso no se va a poder hacer con lo elegido, preguntarlo o fallar antes de crear el primero. Si la acción crea algo: plan y confirmación en el wizard, buscar si ya existe, ordenar los pasos para no dejar huérfanos y nunca sustituir lo pedido en silencio ([remote-actions.md](references/remote-actions.md#antes-del-primer-efecto)).
- **Imprimir el comando equivalente** en stderr al final de la corrida, cuando se preguntó algo. Reproduce el resultado sin una sola pregunta, con los defaults escritos y las comillas de la plataforma, y nunca muestra un secreto: va como `--token-file <ruta>`. `runCli` y `run_cli` lo hacen. Con otra librería o en otro stack: [comando equivalente](references/output-contract.md#comando-equivalente).

## Widget según el dato

| Dato | Widget | Flag | Cuidado |
|---|---|---|---|
| Sí o no | Confirm | `--x`, `--no-x` | Foco inicial en Sí en todo lo que agrega o modifica, también si reemplaza datos: «¿Reemplazo los vehículos? (quita 2 y carga 3)» arranca en Sí. En No solo lo puramente destructivo: borrar, vencer, quitar. Acepta `s`/`y` y `n`; otra respuesta repite la pregunta |
| Pocas opciones exclusivas | Radio (select) | `--x <valor>` | En una TTY capaz, mostrarlas juntas con foco visible: ↑/↓ mueve el foco y Enter elige. Nunca exigir escribir un número para elegir; menú numerado solo como respaldo en terminales que no permiten redibujar. |
| Muchas opciones o dinámicas | Lista con búsqueda | `--x <valor>` | Sin filtro, 20 opciones son 20 flechazos. Escribir filtra sin importar mayúsculas ni acentos, así que las letras no son atajos (`j`/`k`). Primero lo que coincide al inicio de una palabra y al final lo que solo está en la descripción. Más opciones que filas: ventana que sigue al resaltado con `↑ N más` / `↓ N más` ([Ventana de opciones](references/native-prompts.md#ventana-de-opciones)). Si cualquier otro valor también vale, última opción `✎ Otro…` con texto libre y la validación del flag ([Opción «Otro…»](references/native-prompts.md#opción-otro)). Sin librería: `select` de los [módulos de prompts](references/native-prompts.md#módulos-listos), que ya filtra, abre la ventana y trae el respaldo numerado |
| Varias opciones | Multiselect | `--x a,b` | Decir qué tecla marca. Decidir si vacío vale: varias librerías lo prohíben por default. Sin nada marcado no se preselecciona nada; si el flag tiene un default por compatibilidad, la ayuda lo dice. Con 10 opciones o más, filtro como en la lista con búsqueda: Espacio sigue marcando (no entra al filtro), las marcadas persisten aunque el filtro las oculte, el encabezado cuenta `· 2 marcadas` y la respuesta resumida lleva los valores (`✓ ¿Qué restricciones? › geolocation, billing`), según [native-prompts.md](references/native-prompts.md#multiselect-con-filtro) |
| Lista libre | Input separado por comas, o pregunta repetida | `--x a,b` | Mostrar lo acumulado |
| Hora, minutos o duración | [`session.time` y `TimePicker`](../../tools/terminal-ui/README.md#selector-de-tiempo) | `--start <h:m>` o `--pause <m:s>` | Declarar las unidades con `initial`, por ejemplo `[ 2 h ] [ 15 m ]`. Validar también los flags con `parseTime` o `parse_time`. |
| Texto o número | Input con validación | `--x <valor>` | El error va junto al prompt y no lo cierra |
| Ruta | Input con autocompletado, si la librería lo tiene | `--x <ruta>` | Validar que exista si se va a leer |
| Secreto | Input enmascarado | `--x-file <ruta>` o stdin | Nunca por argv: queda en `ps` y en el historial. Por variable de entorno también se filtra |
| Acción peligrosa | Confirm con default «no». Si es grave, escribir el nombre | `--force` o `--confirm=<nombre>` | Sin terminal y sin el flag: exit 2, nunca seguir. Producción, con cartel y escribiendo el nombre: [remote-actions.md](references/remote-actions.md#antes-del-primer-efecto) |

- **Orden de las acciones de un menú: por uso.** «Ordenar por dependencia» es para las preguntas; las acciones de un menú (y las variantes de una acción, como «con un test user nuevo» y «para un usuario existente») van de la más usada a la menos usada. Lo que es solo de un entorno no lo repite en la etiqueta («(solo release)») si el flujo ya lo avisa al elegirla.
- **Menús de dos niveles como máximo.** Primero la sección y después la acción, con las acciones de la segunda lista separadas por títulos (`── Crear`, `── Modificar`). Sin un tercer menú antes del formulario. Cuándo agrupar y cómo: [títulos de grupo](references/native-prompts.md#títulos-de-grupo).
- **Muchas acciones: `session.menu`.** Resuelve sección, acción y submenú, y suma Ctrl+R para [buscar en todas](references/native-prompts.md#menú-de-acciones-y-búsqueda-en-todo).
- **Un campo muestra solo lo escrito.** La pista, el valor por defecto y la leyenda van [debajo de la pregunta](references/native-prompts.md#confirm-input-y-secreto), nunca al lado.
- **Volver, siempre igual.** En un flujo de varias preguntas, **Ctrl+A** vuelve al paso anterior y **Ctrl+S** al menú principal, y las dos opciones cierran cada lista con el ícono de la fuente, nunca con un emoji. `session.capture` ya lo hace: [captura y revisión](references/native-prompts.md#captura-y-revisión).
- **Una pregunta que repite la anterior no se hace.** Si queda una sola respuesta posible, seguí con ella («Cupones › Cupones» no decide nada).
- **Loops de «agregar otro».** La pregunta nombra el elemento con su género («¿Agregar otra invitación?»), la respuesta queda a la vista y cada elemento nuevo abre con su encabezado («Invitación 2»). Una confirmación con la respuesta oculta se lee como una pregunta repetida.
- **Mouse.** Con los módulos, un clic elige y la rueda mueve el foco. El teclado alcanza siempre para todo: [mouse](references/native-prompts.md#mouse).
- **Listas interactivas.** Aplicar los perfiles `choices` y `menu` del [contrato compartido](../../tools/cli-audit/README.md#controles-interactivos), incluida la alineación y los emojis. Para casillas sumar `checklist` y `multiselect`. Lo que hacen las teclas (filtrar, volver, buscar en todo, responder) se prueba con los perfiles de [filtros, respuestas y menús](../../tools/cli-audit/README.md#filtros-respuestas-y-menús).
- **Cada respuesta queda en una sola línea,** `✓ pregunta › respuesta`, con unidad o «sin límite», y la leyenda muestra solo las teclas que valen en ese estado. Los módulos ya lo hacen; con otra librería, seguí [preguntas y teclado](references/output-contract.md#preguntas-y-teclado).
- **Sin librería de prompts** (o cuando la del proyecto no filtra ni dibuja en stderr): **usar los módulos de [`scripts/prompts/`](scripts/prompts/)**, no reescribirlos. Se instala el del stack, Node (ESM) o Python (3.8+), y se parte de su ejemplo: [uso y garantías](references/native-prompts.md#módulos-listos). En otro lenguaje, ese archivo es el contrato a cumplir. Aplicá el selector también a menús de acciones sin subcomandos. En PTY real, probá ↑, ↓ y Enter sin escribir números; comprobá que quedó elegida la acción esperada y que Ctrl+C restaura cursor y modo de entrada.
- **Un secreto se pide recién cuando hace falta**, no al arrancar, desde la terminal y sin eco. Caché, llavero y wrappers: [secretos](references/native-prompts.md#secretos).

## Contrato de salida

- **Encabezado según la corrida.** El [contrato compartido](../../tools/cli-audit/README.md#contrato-del-encabezado-fijo) lo fija en las preguntas y en `--help`, y pide un renglón en los comandos breves. Reutilizá el encabezado al pasar del menú al subcomando. En otras terminales conservá la degradación prevista para cada stream.
- **stdout lleva datos. stderr, todo lo demás:** prompts, progreso, avisos y errores. Varias librerías dibujan en stdout por default, y ahí `tool | jq` se rompe. Cada referencia dice si hay que cambiarlo y cómo.
- **Códigos de salida**, documentados en la ayuda: `0` bien, `1` falló, `2` uso incorrecto (también datos faltantes sin terminal), `130` cancelado. Una falla propia del dominio puede tener su código si un script necesita distinguirla.
- **Cancelar.** Ctrl+C sale con 130 y `SIGTERM` con 143, con el cursor visible y el aviso de que no se cambió nada. Si ya hubo efectos, lista lo hecho con sus identificadores y el comando para seguir. Revisar cada prompt: un aviso de cancelación sin chequear sigue el wizard con basura. Segundo Ctrl+C, Windows, wrappers e hilos: [cancelación](references/output-contract.md#cancelación).
- **Pasos opcionales.** Si falla un paso que no es necesario para el resultado, avisar qué no se hizo y cómo completarlo, seguir, marcarlo pendiente y salir con 0. Antes del recurso principal solo se tolera su error esperado; después, cualquiera: [remote-actions.md](references/remote-actions.md#pasos-opcionales).
- **Releer después de cambiar.** Después de un cambio remoto que el paso siguiente da por hecho, leer el estado real: una API responde 500 y lo aplica, o 200 y no ([remote-actions.md](references/remote-actions.md#releer-después-de-cambiar)).
- **Esperas y reintentos.** Reintentar solo lo pasajero, con esperas crecientes y tope, y un POST solo si se prueba que no llegó. El paso dice qué espera, el intento actual y el máximo, tomado de la constante que ejecuta los reintentos. Si la operación no tiene tope, no se inventa uno. Un chequeo que no respondió no es un «ok». Antes de escribir una espera, leé [esperas y reintentos](references/output-contract.md#esperas-y-reintentos).
- **Resultado vacío.** Una consulta sin resultados no es un error: exit 0, stdout vacío (con `--json`, el documento con la lista vacía) y en stderr qué se buscó y cómo ampliarlo («Ningún recurso en BR con estado inactive. Probá sin --status»).
- **Errores.** Una línea con qué falló y qué hacer: el flag, los valores válidos y `Corré tool --help`. El stack trace, solo detrás de `--debug`. Sin datos sensibles: ni el cuerpo de una respuesta que trae credenciales generadas ni el mensaje de una excepción HTTP, que puede traer el token ([remote-actions.md](references/remote-actions.md#errores-sin-datos-sensibles)). Tampoco el valor de un flag que suele llevar un token aunque no se declare secreto, como un header: el error nombra el flag y su posición (`--header número 2`), no el valor.

Cómo se ve todo esto (paleta, spinner, tablas, lanzador, emojis, ancho, `NO_COLOR`) es de la skill `vivid-visual-output`, que el paso 5 del [Flujo](#flujo) carga siempre. Su procedimiento no se repite acá: se sigue el de ella.

## Modo agente

Un agente usa el CLI sin poder contestar y paga cada línea en tokens. En modo agente ([cuándo se activa](#decisión-de-modo)) el CLI:

- **Nunca se bloquea:** sin prompts, pager, editor, navegador ni login interactivo. Sin secreto, exit 2 con cómo pasarlo.
- **Da errores que se corrigen en un intento:** exit 2 con todos los flags que faltan, sus valores válidos (o el comando que los lista) y un comando listo para completar.
- **Dice la causa en stdout:** con `--json`, `error.message` lleva el motivo concreto y nunca manda a mirar stderr.
- **Es determinista:** no usa respuestas recordadas ni defaults implícitos.
- **Sale corto y plano**, aunque haya pseudoconsola: sin lanzador, spinner, color ni emojis; una línea por paso.
- **Confirma solo por flag:** una acción peligrosa sin su flag es exit 2, con el flag exacto y la sugerencia de `--dry-run`.
- **Respeta un tope de espera** y sale con lo hecho al pasarlo.

Detalle, forma del JSON, lista cerrada de `error.code` y la sección «Uso desde agentes y scripts» del `--help`: [references/agent-mode.md](references/agent-mode.md).

## Stacks

Cargar solo la referencia del stack en uso. Cada una tiene parser, detección de terminal, widgets, dibujo en stderr, cancelación y trampas.

| Stack | Parser | Prompts | Referencia |
|---|---|---|---|
| Node | `node:util` `parseArgs` | `@clack/prompts` o `@inquirer/prompts` | [references/node.md](references/node.md) |
| Python | Typer o `argparse` (con [puente al esquema](references/definition.md#un-cli-que-ya-usa-argparse)) | `questionary` | [references/python.md](references/python.md) |
| Go | `cobra` | `huh` | [references/go.md](references/go.md) |
| Rust | `clap` | `inquire` | [references/rust.md](references/rust.md) |
| bash, zsh, PowerShell | `case` o `param` | `gum` o lo nativo | [references/shell.md](references/shell.md) |
| Node o Python sin librería de prompts | El del stack | Los módulos de `scripts/prompts/` (instalarlos con `kit.py`); en otro lenguaje, su contrato | [references/native-prompts.md](references/native-prompts.md) |
| Cualquiera que crea o cambia recursos por API | El del stack | Permisos, pasos opcionales, reintentos, registro de lo creado | [references/remote-actions.md](references/remote-actions.md) y [references/preflight.md](references/preflight.md) |

En otro stack, aplicar el mismo contrato y leer la documentación actual de sus librerías antes de usar su API.

## Revisión antes de entregar

Lo que más se pierde al implementar no es una regla rara sino una de las básicas, porque el código «anda» cuando se lo prueba a mano con flags. Antes de entregar, recorrer cada fila **que el cambio toca**, comprobarla ejecutando el CLI (no leyendo el código) y corregir lo que falle antes de seguir. La regla y el detalle viven en la sección citada; acá solo está cómo se ve que se cumplió.

Empezá por las herramientas de [cli-audit](../../tools/cli-audit/README.md), desde la raíz del plugin. La primera pone al día la copia del kit, si hay una. La segunda lee el código de Node, Python o shell. La tercera prueba el CLI desde su esquema y completa R1, R3, R6 y R10. Corregí lo que marquen y seguí a mano con las demás filas.

```bash
python3 tools/cli-audit/kit.py update <carpeta del proyecto>
python3 tools/cli-audit/lint.py <archivos del CLI>
python3 tools/cli-audit/audit.py --all -- <comando>
```

| # | Aplica si | Se comprueba con | Pasa si |
|---|---|---|---|
| R1 | Siempre | Casos `c`, `g` y `j` de la [matriz](references/verification.md#matriz) | Sin terminal nunca pregunta ni se cuelga: exit 2 con **todos** los flags faltantes en una línea, o con el flag inválido y sus valores ([Decisión de modo](#decisión-de-modo)) |
| R2 | Pregunta algo | Casos `b` y `d` | Cada pregunta tiene su flag y cada flag de dato su pregunta, con la misma función de validación; con teclas y con flags da el mismo resultado, y al final se imprime el comando equivalente sin secretos ([Paridad](#paridad)) |
| R3 | Pregunta algo | Casos `f` y `r` | Ctrl+C sale con 130 y el cursor visible; antes de la última respuesta no hubo efectos, y después lista lo hecho y cómo seguir ([Contrato de salida](#contrato-de-salida)) |
| R4 | Tiene un menú o un selector | Casos `iii`, `ggg`, `lll`, `ooo`, `ppp`, `qqq`, `grupos` y `mouse` | Se elige con ↑/↓ y Enter, sin escribir números, y queda elegida la opción esperada; la leyenda de teclas va debajo con solo las teclas que aplican y se borra al responder; un multiselect de 10 o más filtra sin perder las marcadas; una lista más alta que la terminal muestra una ventana con `↑ N más` / `↓ N más`; «Otro…» resume el valor escrito ([Widget según el dato](#widget-según-el-dato)) |
| R5 | Pregunta algo | Caso `jjj` | Cada respuesta queda en una sola línea `✓ pregunta › respuesta`, con unidad o «sin límite» si quedó vacía, sin un `+ 300` suelto |
| R6 | Siempre | Casos `a` y `h` | stdout solo lleva datos; `--help` es la tabla de dos columnas y, por pipe o con `NO_COLOR`, sale sin escapes y sin cortar ([Ayuda](#flags)) |
| R7 | Procesa varios elementos | Caso `kkk` | El cierre agrupa por resultado (errores, pendientes, hechos, omitidos) con título y contador; lo repetido dice su motivo una sola vez y cada error conserva su identificador (`vivid-visual-output`, «Los lotes se cierran por resultado») |
| R8 | Espera o reintenta | Casos `ccc`, `mm` y `mmm` | El paso dice qué espera y el intento actual con el máximo que sale de la constante, sin inventar un tope que el código no tiene; un POST que falló se relee antes de repetirse |
| R9 | Llama a servicios con permisos | Casos `u`, `z` y `ee` | Un `403` nombra la operación y el permiso o grupo que la respuesta identifica, sin inventar grupos ni mostrar cuerpos o tokens ([preflight.md](references/preflight.md)) |
| R10 | Siempre | Casos `ag1` y `ag4` | Bajo un agente, aunque haya pseudoconsola, no pregunta y sale plano ([Modo agente](#modo-agente)) |
| R11 | Interfaz de terminal | Caso `rrr` | El encabezado queda fijo y el atajo anda durante un paso, dentro de cada pregunta y después de responderla, también en Windows ([Teclas globales](references/native-prompts.md#teclas-globales-una-sola-sesión-de-teclado)) |

El reporte lleva una línea por fila, con su estado y la evidencia en pocas palabras. Contar cómo se verificó sin este bloque no alcanza: quien lee no puede ver qué regla quedó sin probar.

```text
Revisión antes de entregar
✓ R1 sin terminal: exit 2, «faltan --snapshot y --force»
✓ R4 node-pty: ↓, ↓, Enter eligió snap-03
· R5 sin correr: no hay pseudoconsola en este entorno; queda el caso jjj para correr a mano
n/a R7 restaura un solo snapshot por corrida
✗ R6 --help por pipe salía con escapes → corregido, vuelto a correr: ✓
```

Una fila que no se pudo correr va como `· sin correr` con el motivo, nunca como `✓`. Una que falló se corrige y se vuelve a correr antes de entregar. Cómo se ve cada salida lo revisa además el cierre de `vivid-visual-output`, que no se repite acá.

## Cierre

Sumar al reporte, en pocas líneas: el bloque de [Revisión antes de entregar](#revisión-antes-de-entregar), las flags elegidas y por qué, y los demás casos de la matriz que corrieron, con su resultado. Si el proyecto tiene tests, dejar automatizados los casos sin terminal, que no necesitan un PTY. Si el CLI llama a APIs, los flujos se prueban contra un servidor HTTP local, no mockeando el cliente: [references/verification.md](references/verification.md#servidor-de-prueba). Suma también el cierre de `vivid-visual-output`: el carácter usado o reusado y sus chequeos.

## Fuentes

Las reglas se apoyan en [clig.dev](https://clig.dev), las [POSIX Utility Syntax Guidelines](https://pubs.opengroup.org/onlinepubs/9799919799/basedefs/V1_chap12.html), los [GNU Coding Standards](https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html), [no-color.org](https://no-color.org) y el comportamiento real de `gh` y `create-vite`. Ante una duda que esta skill no cubre, leer esas fuentes en vez de improvisar.
