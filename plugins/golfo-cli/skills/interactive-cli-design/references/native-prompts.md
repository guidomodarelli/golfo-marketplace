# Prompts propios: módulos listos, memoria, secretos y Ctrl+C

Para cuando el proyecto no tiene librería de prompts y no conviene sumar una, o la que tiene no filtra ni dibuja en stderr. **No se escriben de cero: se instalan los módulos de [`scripts/prompts/`](../scripts/prompts/)**, en Node (ESM, sin dependencias, Node 18+) y en Python (3.8+, sin dependencias), que ya cumplen el contrato de este archivo y están probados en pseudoconsolas reales de Linux y en una ConPTY de Windows. Lo que sigue a los módulos es el contrato que garantizan: sirve para revisar un cambio, para adaptarlos sin romperlos y para escribir el equivalente en otro lenguaje.

## Índice

1. [Módulos listos](#módulos-listos) · [Uso en Node](#uso-en-node) · [Uso en Python](#uso-en-python) · [Un componente por vez](#un-componente-por-vez) · [Qué garantizan](#qué-garantizan) · [Adaptarlos al proyecto](#adaptarlos-al-proyecto)
2. [Contrato del menú con flechas y filtro](#contrato-del-menú-con-flechas-y-filtro) · [Ventana de opciones](#ventana-de-opciones) · [Títulos de grupo](#títulos-de-grupo) · [Menú de acciones y búsqueda en todo](#menú-de-acciones-y-búsqueda-en-todo) · [Mouse](#mouse) · [Leyenda de teclas](#leyenda-de-teclas) · [Multiselect con filtro](#multiselect-con-filtro) · [Opción «Otro…»](#opción-otro) · [Confirm, input y secreto](#confirm-input-y-secreto) · [Menú numerado de respaldo](#menú-numerado-de-respaldo)
3. [Teclas globales: una sola sesión de teclado](#teclas-globales-una-sola-sesión-de-teclado) · [Elegir un atajo](#elegir-un-atajo)
4. [Trampas del menú](#trampas-del-menú)
5. [Recordar respuestas](#recordar-respuestas)
6. [Secretos](#secretos) · [Del wrapper al programa](#del-wrapper-al-programa)
7. [Ctrl+C una sola vez](#ctrlc-una-sola-vez)

## Módulos listos

| Carpeta | Qué hay |
|---|---|
| `scripts/prompts/node/` | `index.mjs` (lo que se importa), `prompts.mjs` (la sesión y los prompts), `keyboard.mjs` (modo crudo único), `keys.mjs` (teclas), `mouse.mjs` (clic y rueda), `filtering.mjs` (búsqueda), `matching.mjs` (opciones y grupos), `action-menu.mjs` (menú de acciones), `recent-choices.mjs` (lo elegido antes), `legend.mjs`, `flow.mjs` (captura), `definition.mjs`, `command-line.mjs`, `definition-help.mjs` y `run-cli.mjs` ([definición única](definition.md)), `terminal-ui.mjs`, `terminal-controls.mjs`, `terminal-time.mjs`, `terminal-reports.mjs` y `terminal-text.mjs` ([componentes](../../../tools/terminal-ui/README.md)), `style.mjs` (capacidades y tema), `text.mjs` (ancho visible) y `example.mjs`. Incluye el encabezado, sus recursos JSON y `time-demo.mjs` |
| `scripts/prompts/python/` | El paquete `cli_prompts/` con los mismos módulos, `argparse_agent.py` ([CLIs con `argparse`](definition.md#un-cli-que-ya-usa-argparse)) y los ejemplos `example.py` y `time_demo.py` |
| `scripts/prompts/tests/` | Lógica pura (`logic.test.mjs`, `test_logic.py`) y escenarios en PTY real contra los dos ejemplos (`test_pty.py`, con `tools/cli-audit/pty_harness.py` del plugin) |

Instalalos con [`kit.py install`](../../../tools/cli-audit/README.md#la-copia-del-kit), por ejemplo en `src/prompts/` o `tool/cli_prompts/`, sin cambiarles la estructura. No edites la copia: lo propio del proyecto va en las opciones de la sesión (`theme`, `messages`, `shortcuts`), así `kit.py update` la pone al día sin conflictos. Después leé el ejemplo del mismo stack: es un CLI completo con flags, paridad, error de exit 2 con todos los flags que faltan, pasos con spinner, atajo F2 y comando equivalente. Para verlo andar: `node scripts/prompts/node/example.mjs` o `python scripts/prompts/python/example.py`.

La sesión se presenta en un renglón en stderr. Solo si el usuario pide un encabezado fijo, activalo con `fixedHeader: true` o `fixed_header=True`. Pasale el nombre, la versión real y una descripción. Para definir `font`, `effect` o `palette` y editar los colores con Ctrl+P y Tab, usá el [estilo del encabezado](../../../tools/terminal-ui/README.md#estilo-del-encabezado). Para `--help` en stdout pasá el árbol `Help` a `showHelp` o `show_help` con esos mismos datos. `session.print` agrega un componente al historial, `session.live` reemplaza el componente transitorio y `session.live(null)` o `session.live(None)` lo borra. Aplicá el [contrato del encabezado](../../../tools/cli-audit/README.md#contrato-del-encabezado-fijo).

Para elegir una hora o una pausa, usá [`session.time`](../../../tools/terminal-ui/README.md#selector-de-tiempo). Probá `node scripts/prompts/node/time-demo.mjs` o `python3 scripts/prompts/python/time_demo.py` desde la carpeta de la skill. En la raíz del marketplace también funciona `pnpm demo:time`. Para probar la variante con encabezado fijo, agregá `--fixed-header` a la demo.

### Uso en Node

```js
import { createPromptSession, PromptUnavailableError } from './prompts/index.mjs';

const session = createPromptSession({
  toolName: 'release',                 // decide RELEASE_AGENT
  noInput: values['no-input'],
  version: '2.4.0', description: 'Publica servicios en el entorno elegido.',
  onInterrupt: () => (createdIds.length ? `Cancelado. Quedó creado: ${createdIds.join(', ')}` : undefined),
});
if (!session.canPrompt && missingFlags.length) {
  session.close();
  fail(`faltan ${missingFlags.join(', ')} y no puedo preguntar (${session.blockerDescription}).`); // exit 2
}
try {
  const environment = values.environment ?? await session.select({ message: '¿A qué entorno?', choices, flag: '--environment' });
  const services = values.services ?? await session.multiselect({ message: '¿Qué servicios?', choices: serviceChoices, minimum: 1, flag: '--services' });
  const tag = values.tag ?? await session.select({ message: '¿Etiqueta?', choices: tags, other: { validate: validateTag, placeholder: '2.3.0-rc1' }, flag: '--tag' });
  const token = await session.secret({ message: 'Token', validate: validateToken, flag: '--token-file' });
  if (environment === 'produccion') await session.typedConfirmation({ message: 'Nombre del primer servicio', expected: services[0], flag: '--confirm' });
  const accepted = await session.confirm({ message: '¿Publico?', defaultValue: false, flag: '--yes' });
  // …efectos…
} finally {
  session.close(); // restaura modo y cursor; obligatorio, también si falla
}
```

`select` devuelve el `value` elegido (o el texto escrito en «Otro…»), `multiselect` la lista de valores en el orden de `choices`, `text` y `secret` el texto, `confirm` un booleano. `session.painter` pinta el resto de la salida con el mismo tema y `session.setTheme(tema)` lo cambia y redibuja la pregunta abierta. El JSDoc de `prompts.mjs` tiene cada opción.

### Uso en Python

```python
from cli_prompts import Choice, Other, PromptSession, PromptUnavailableError

session = PromptSession(tool_name="release", no_input=args.no_input,
                        version="2.4.0", description="Publica servicios en el entorno elegido.")
if not session.can_prompt and missing_flags:
    fail(f"faltan {', '.join(missing_flags)} y no puedo preguntar ({session.blocker_description}).")  # exit 2
with session:  # Ctrl+C → 130, SIGTERM → 143, y la terminal restaurada en toda salida
    environment = args.environment or session.select("¿A qué entorno?", choices, flag="--environment")
    services = args.services or session.multiselect("¿Qué servicios?", service_choices, minimum=1, flag="--services")
    tag = args.tag or session.select("¿Etiqueta?", tags, other=Other(validate_tag, "2.3.0-rc1"), flag="--tag")
    token = session.secret("Token", validate=validate_token, flag="--token-file")
    accepted = session.confirm("¿Publico?", default=False, flag="--yes")
```

Mismos prompts y nombres en `snake_case` (`typed_confirmation`, `set_theme`, `blocker_description`). Un atajo corre en el hilo lector: si dibuja, usa `session.write`, que comparte el lock con el redibujo. Las docstrings de `prompts.py` tienen cada parámetro.

### Un componente por vez

La sesión decide qué preguntar y qué hacer con la respuesta. Para cambiar cómo se ve, seguí la [API declarativa](../../../tools/terminal-ui/README.md#preguntas-selectores-y-ayuda). Las vistas pasan propiedades a `TextPrompt`, `ListHeading`, `Option`, `EmptyState` y `Legend`. En Python distinguí `cli_prompts.Shortcut`, que registra una acción global, de `cli_prompts.terminal_ui.Shortcut`, que participa en la leyenda.

Para una lista nueva con filtro que deba integrarse al controlador, usá `selection_page` o `selectionPage`. Le pasás el título, las opciones, el foco, la navegación y el pie. Pasale `groups`, `subgroups` y `matches` de `filter_choices` o `filterChoices`. Presentá `content` y usá `size` para avanzar de página y `fits` para pasar al menú numerado. El alto incluye las opciones de varias líneas. Al retroceder, `History` recibe solo las respuestas vigentes.

Cada fila se copia tal cual dentro del `try`/`finally` (Node) o el `with session:` (Python) de arriba. TTY, `NO_COLOR`, agente, CI, Windows y Ctrl+C ya los resuelve la sesión: no hay que pasar flags ni chequearlos en cada pregunta. Para elegir entre extender un control o componer uno nuevo, aplicá la [regla de la biblioteca](../scripts/prompts/AGENTS.md).

| Componente | Node | Python |
|---|---|---|
| Sí o no | `await session.confirm({ message: '¿Sigo?', defaultValue: true, flag: '--yes' })` | `session.confirm("¿Sigo?", default=True, flag="--yes")` |
| Una opción | `await session.select({ message: '¿Entorno?', choices: [{ value: 'staging', icon: '🧪' }, { value: 'produccion', label: 'producción', icon: '🚨' }], flag: '--environment' })` | `session.select("¿Entorno?", [Choice("staging", icon="🧪"), Choice("produccion", "producción", icon="🚨")], flag="--environment")` |
| Varias opciones | `await session.multiselect({ message: '¿Servicios?', choices: [{ value: 'api' }, { value: 'web' }], minimum: 1, flag: '--services' })` | `session.multiselect("¿Servicios?", [Choice("api"), Choice("web")], minimum=1, flag="--services")` |
| Una opción o texto libre | `await session.select({ message: '¿Etiqueta?', choices: [{ value: 'latest' }], other: { validate: validateTag, placeholder: '2.3.0-rc1' }, flag: '--tag' })` | `session.select("¿Etiqueta?", [Choice("latest")], other=Other(validate_tag, "2.3.0-rc1"), flag="--tag")` |
| Texto | `await session.text({ message: 'Mensaje', placeholder: 'en una línea', validate: validateMessage, flag: '--message' })` | `session.text("Mensaje", placeholder="en una línea", validate=validate_message, flag="--message")` |
| Secreto | `await session.secret({ message: 'Token', validate: validateToken, flag: '--token-file' })` | `session.secret("Token", validate=validate_token, flag="--token-file")` |
| Escribir el nombre para confirmar | `await session.typedConfirmation({ message: 'Nombre del servicio', expected: 'billing', flag: '--confirm billing' })` | `session.typed_confirmation("Nombre del servicio", "billing", flag="--confirm billing")` |
| Atajo global | `createPromptSession({ toolName, shortcuts: [{ keys: ['f2'], legend: ['F2', 'tema'], action: nextTheme }] })` | `PromptSession(tool_name, shortcuts=[Shortcut(("f2",), next_theme, ("F2", "tema"))])` |

`validate` devuelve el error o nada y comparte la validación del flag. `flag` identifica el dato faltante. Usá `icon` para el emoji de cada opción.

## Captura y revisión

- Agrupar el menú principal largo por recurso («¿Qué sección querés abrir?»). Enfocar la primera acción al entrar. Usar nombres de acciones legibles. En el catálogo técnico ordenar GET, PATCH, POST, PUT y DELETE, anteponiendo el método si identifica la operación.
- `session.capture(step)` llama a `step(respuestas)` por cada pregunta. En Node esperar la promesa. Elegir la siguiente pregunta según las respuestas vigentes, incluso en ramas anidadas. Terminar devolviendo `None` o `undefined`. Ejecutar fuera de la captura. Ver los ejemplos ejecutables en `scripts/prompts/tests/flow.py` y `flow.mjs`.
- Ctrl+A reabre el paso anterior y descarta desde esa respuesta. Ctrl+S vuelve al menú principal sin borrar preferencias. Usar siempre estas dos teclas, para que todos los CLIs se manejen igual. Se cambian con `navigationKeys: { back: 'ctrl+t', menu: 'ctrl+g' }` o `navigation_keys={"back": "ctrl+t", "menu": "ctrl+g"}`, y la leyenda los sigue. La sesión rechaza una tecla que [no se puede usar](#elegir-un-atajo) o que ya tiene dueño. Ofrecer Volver atrás y Volver al menú principal en ese orden, sin destinos duplicados. Los módulos les ponen el [ícono de la fuente](../../../tools/cli-audit/README.md#controles-interactivos), no un emoji; con `NERD_FONT=0` van `←` y `⌂`. En plano aceptar `:atras` y `:menu` y conservar lo impreso. Al iniciar una escritura retirar comandos y atajos.
- En `text` usar `local=True` o `local: true` con `validate` solo para validación pura. Pasar el formato en `placeholder`: se ve [debajo de la pregunta](#confirm-input-y-secreto), y el error lo reemplaza mientras escribe. Conservar cursor, texto y respuestas previas. Validar rutas, archivos o red al aceptar. Mostrar el valor aceptado (ID, correo, fecha o código). Usar `secret` para credenciales y ocultarlas también en los errores.
- En `select` pasar `details` como mapa de valor a texto para plan, contrato, requisitos, ayuda, historial o predeterminados. Enter abre una consulta, ↑/↓ y PgUp/PgDn recorren todas las filas. Enter o Esc vuelven al mismo filtro y foco. En plano imprimir todo. Para componer un detalle propio usá `detail_panel` o `detailPanel`. La [capa superpuesta](../../../tools/terminal-ui/README.md#una-tecla-un-atajo-y-una-leyenda) resuelve el tamaño, el espacio antes del cierre y la restauración del fondo. `transient` evita fijar una decisión auxiliar. Una consulta nunca ejecuta ni confirma.
- Para datos persistentes seguir [Predeterminados por operación](flags-and-config.md#predeterminados-por-operación). Para peticiones seguir [Antes del primer efecto](remote-actions.md#antes-del-primer-efecto).

### Qué garantizan

- **Dibujan en stderr**, así `tool > plan.json` sigue siendo interactivo y stdout queda para los datos.
- **Nunca preguntan sin poder:** sin terminal en stdin o stderr, con `--no-input`, en CI, con `TERM=dumb` o bajo un agente (aunque haya pseudoconsola), cada prompt lanza `PromptUnavailableError` con el flag; el CLI junta los faltantes y sale con 2 ([Decisión de modo](../SKILL.md#decisión-de-modo)).
- **Una sola sesión de teclado** en modo crudo para toda la corrida, con atajos globales que andan durante los pasos y dentro de cada pregunta ([Teclas globales](#teclas-globales-una-sola-sesión-de-teclado)).
- **Cada respuesta queda en una línea** `✓ pregunta › respuesta` (sin color, `+ pregunta: respuesta`); la lista, la leyenda y los errores se borran al responder; el secreto se resume como `••••••`.
- **Ctrl+C** borra la pregunta abierta, restaura cursor y modo, dice «Cancelado: no se cambió nada.» (o lo que devuelva `onInterrupt` / `on_interrupt`) y sale con 130; el segundo Ctrl+C se ignora; SIGTERM sale con 143; en Windows, Ctrl+Break cuenta como Ctrl+C.
- **Windows:** Node toma el modo crudo una sola vez y nunca usa `readline`; Python lee con `msvcrt` y apaga `ENABLE_PROCESSED_INPUT` mientras dura la sesión, así Ctrl+C llega como tecla aunque el proceso padre ignore la señal.
- **Emojis de las opciones.** El componente aplica [el contrato de los selectores](../../../tools/cli-audit/README.md#controles-interactivos). El filtro ignora el emoji y la respuesta entrega el `value`.
- **Color y forma** según `vivid-visual-output` (`references/terminal.md`): mismo orden de capacidades (`NO_COLOR`, `FORCE_COLOR`, CI, agente) y mismo formato de tema que su kit.

### Adaptarlos al proyecto

- **Tema:** pasar el `THEME` del carácter del proyecto (`theme` en la sesión), con la forma del kit de `vivid-visual-output`; los glifos se cambian en `theme.glyphs`. No redefinir colores en los módulos.
- **Textos:** `messages` en la sesión reemplaza cualquier texto fijo (`DEFAULT_MESSAGES`), por ejemplo para otro idioma.
- **Encabezado existente.** Solo si el proyecto ya es dueño del encabezado, pasá su `surface`, sus `shortcuts` y su interceptor (`interceptKey` o `intercept_key`). El dueño lo abre y lo cierra. Usá `reservedRows` o `reserved_rows` únicamente para una reserva externa sin superficie. La sesión normal mide las filas por sí misma.
- **Lo que no se toca:** la sesión única de teclado, el dibujo en stderr y el chequeo de `canPrompt`. Si un cambio los necesita, es una señal de que el CLI quiere otra cosa (una TUI de pantalla completa), no de que haya que romperlos.
- **Tests:** copiar también `tests/` y apuntar `test_pty.py` al CLI del proyecto. Los escenarios en PTY son los casos `iii`, `lll`, `ooo`, `ppp`, `qqq` y `rrr` de [verification.md](verification.md#matriz).

## Contrato del menú con flechas y filtro

Flechas solo si se puede preguntar y hay color (sin `NO_COLOR`, `TERM` distinto de `dumb`); si no, [menú numerado](#menú-numerado-de-respaldo).

| Tecla | Efecto |
|---|---|
| ↑ / ↓ | Mueve el resaltado dentro de lo visible, en círculo |
| Enter | Elige la resaltada. Si el filtro no dejó nada, no hace nada (o abre «Otro…» con lo escrito) |
| Letras o texto pegado | Se suman al filtro. Sin mayúsculas ni acentos: `mexico` encuentra `México`. Los dígitos también son texto: no saltan a una opción |
| Backspace | Borra la última letra |
| Ctrl+W, ⌥⌫ (macOS), Ctrl+⌫ o Alt+⌫ (Windows y Linux) | Borra la última palabra |
| Ctrl+U, ⌘⌫ (macOS), Ctrl+Inicio (Windows) | Borra todo lo escrito |
| Esc | Limpia el filtro |
| Ctrl+R | [Busca en todas las acciones](#menú-de-acciones-y-búsqueda-en-todo), si el CLI usa `menu` |
| Ctrl+C | Cancela: exit 130 |

- **Orden del filtro:** primero lo que coincide al inicio de una palabra, después en el medio, las iniciales (`vdr` encuentra «Ver documentación del recurso»), las palabras sueltas en cualquier orden (`rec cre`) y al final lo que solo está en la descripción. A igual relevancia va antes lo elegido hace poco y después el orden original. Sin ese orden, en un menú de subcomandos escribir `s` deja resaltado `up` porque su descripción dice «hasta», y no `status`.
- **Se filtra y se mide sin escapes:** si no, `m` o un dígito coinciden con el código de color de la etiqueta.
- **Lo tipeado va en el renglón de la pregunta**, después de `›`, en el acento y en negrita.
- **Las letras que coinciden se marcan:** en vídeo inverso en la fila enfocada y subrayadas en las demás. Dos marcas distintas del color, para que el foco se siga distinguiendo.
- **Error de tipeo:** si nada coincide pero algo se parece (`crera`), se ofrece bajo el título `── ¿Quisiste decir?`.
- **Filtro sin resultados:** una fila atenuada `nada coincide. Probá con otro filtro.`, nunca una lista vacía.
- **Lo elegido antes** se guarda con las preferencias del encabezado, como huellas: ni la pregunta ni la opción se leen en el archivo. Un secreto o un texto libre no se guardan.
- **El resaltado vuelve a la primera coincidencia** cada vez que cambia el filtro.
- **Las teclas de navegación se atienden antes que el filtro** y nunca caen en él: el lector las devuelve con nombre (`enter`, `up`).
- **La marca va antes de la descripción** (`status  (último usado) …`): al cortar la fila a `columnas - 1` se pierde el final de la descripción y no la marca.
- **Cuando el color es parte del dato** (producción en rojo), la fila resaltada conserva su color y se marca con `❯` y negrita.

### Ventana de opciones

Mostrar toda la lista cuando cabe. Si desborda, desplazar la ventana con el foco.

```text
? ¿Qué servicios publico? · 1 marcada
  ↑ 3 más
  ◯ geolocation    ubicación de choferes
❯ ◉ notifications  push, mail y SMS
  ◯ search         índices de búsqueda
  ↓ 5 más

 ↑/↓  mover    Espacio  marcar    Enter  confirmar
```

- **Selección múltiple** con ◯ libre y ◉ marcada, y un puntero independiente para el foco. Al recorrer la lista con Inicio, Fin, PgUp o PgDn se conservan las marcas. En listas largas, mostrar posición y total. Al limpiar el filtro conservar el resultado enfocado o, sin resultados, la posición previa.
- **El resaltado queda en el medio** mientras se puede, y la ventana se pega al principio o al final en los bordes.
- **`↑ N más` y `↓ N más` van en su propia fila**, atenuados, solo si hay opciones de ese lado, y cuentan en las filas que el redibujo sube.
- Restar del alto físico el encabezado fijo actual, la pregunta, los errores, la leyenda y los separadores. Medir cada opción envuelta por celdas. Los títulos y los indicadores también ocupan filas. Recalcular al cambiar tamaño o filtro.
- **Antes de rendirse, hacer lugar:** si no entran tres opciones, el encabezado se achica o se oculta (`reserve_free_rows` o `reserveFreeRows`) y vuelve al responder. Si sigue sin alcanzar, se sacan los títulos y la leyenda y queda una opción a la vista. El menú numerado es solo para cuando ni eso entra.
- **En el menú numerado no hay ventana:** se listan todas.

### Títulos de grupo

```text
? ¿Qué querés hacer en Cupones?
── Crear
❯ 🎁 Crear un cupón
  📦 Crear un lote

── Modificar
  🔧 Cambiar la fecha
```

`select` recibe `groups`, con la posición de la primera opción de cada grupo y su título: `groups: [[0, 'Crear'], [2, 'Modificar']]` o `groups=[(0, "Crear"), (2, "Modificar")]`.

- **El título no es una opción:** va en la columna 0, sin foco, número ni filtro, y las flechas lo saltean.
- **Siguen a la ventana y al filtro:** cada página empieza con el título de su grupo, y al filtrar queda solo el de los grupos con resultados.
- **Se omiten solos** con menos de seis opciones o con un solo grupo en la lista entera. Ahí separar no ordena: ocupa renglones.
- **Segundo nivel:** `subgroups`, con la misma forma, agrega títulos con dos espacios de sangría dentro de cada grupo. Lo usa la búsqueda en todo; en un menú común alcanza con un nivel.
- **Agrupar por lo que la acción hace** (crear, modificar, consultar) o por recurso, en el orden de uso. Reemplaza a un submenú, no se le suma.
- `VIS039` del perfil `choices` revisa los títulos y sigue la lista a través de ellos.

### Menú de acciones y búsqueda en todo

Para un CLI con muchas acciones, `session.menu` reemplaza a los `select` encadenados de sección, acción y submenú. Devuelve el valor de la acción elegida.

```js
const action = await session.menu({ message: '¿Qué querés hacer?', sections: [
  { title: 'Recursos', icon: '📦', actions: [
    { value: 'create', label: 'Crear recurso', task: 'Crear', icon: '➕' },
    { value: 'find', label: 'Buscar recursos', task: 'Consultar', searches: [
      { value: 'by-id', label: 'Por código' }, { value: 'by-name', label: 'Por nombre' }] }] },
  { title: 'Accesos', icon: '🔑', actions: [{ value: 'grant', label: 'Dar acceso', task: 'Crear' }] },
], flag: '--action' });
```

```python
from cli_prompts import Choice, MenuAction, MenuSection

action = session.menu("¿Qué querés hacer?", [
    MenuSection("Recursos", [
        MenuAction("create", "Crear recurso", "Crear", icon="➕"),
        MenuAction("find", "Buscar recursos", "Consultar", searches=[Choice("by-id", "Por código"), Choice("by-name", "Por nombre")]),
    ], icon="📦"),
    MenuSection("Accesos", [MenuAction("grant", "Dar acceso", "Crear")], icon="🔑"),
], flag="--action")
```

```text
? Buscar en todo › rec
── Recursos
  ── Crear
❯ ➕ Crear recurso
  ── Consultar
  🔹 Buscar recursos › Por código
```

- **Ctrl+R abre una lista con todas las acciones**, con la sección como grupo y la tarea como subgrupo. Un submenú (`searches`) aparece ya resuelto: «Buscar recursos › Por código». Esc vuelve a donde estaba.
- **También desde una pregunta posterior,** si `menu` es la primera de una `session.capture` y todavía no se escribió nada. Elegir otra acción descarta las respuestas anteriores. Con texto escrito, la tecla no hace nada, para no perderlo.
- **La leyenda la anuncia solo donde funciona.** Con flags, por pipe o bajo un agente no existe.
- **La tecla se cambia** con `navigationKeys: { search: 'ctrl+t' }` o `navigation_keys={"search": "ctrl+t"}`.
- **Cada valor es único** entre todas las secciones y submenús: es el mismo que recibe el flag. `menu` rechaza un valor repetido o una sección vacía.

### Mouse

En una terminal de Linux o macOS con color, un clic elige la opción de un `select`, marca o desmarca la de un `multiselect` y contesta una confirmación. La rueda mueve el foco igual que ↑/↓.

- **En una acción destructiva hacen falta dos clics en Sí.** El primero solo mueve el foco, porque un clic que activa la ventana no puede borrar nada.
- **Es un agregado.** Todo se puede hacer con el teclado y la leyenda no lo nombra. Windows y el menú numerado no lo tienen.
- **Mientras hay una lista abierta, la terminal no selecciona texto con el mouse:** se selecciona con Shift apretado (Option en iTerm2). Por eso se prende solo en listas y confirmaciones, nunca en un campo de texto ni mientras corre un paso, y se apaga al responder, cancelar o salir.
- **Se apaga** con `PROMPT_MOUSE=0` para una persona, o con `mouse: false` o `mouse=False` en la sesión.
- **En otro lenguaje:** pedí `ESC[?1000h` con `ESC[?1006h`, ubicá el clic pidiendo la posición del cursor (`ESC[6n`) en ese momento, y restaurá los dos modos en el mismo `finally` que el cursor. Una fila calculada al dibujar queda vieja cuando la pantalla se desplaza.

### Leyenda de teclas

- **Cómo se ve** (chip de la tecla, acción atenuada, columnas alineadas, forma sin color `[Espacio] marcar`) lo define `vivid-visual-output` (`references/terminal.md`, «Bloques que se reutilizan», fila «Leyenda de teclas»).
- **Va debajo de la lista o del campo**, en su renglón y con uno en blanco antes, nunca al lado de la pregunta, y cuenta en las filas que el redibujo sube.
- `ConfirmButtons` y `ConfirmLegend` reciben el mismo foco. Las teclas que comparten acción se agrupan con una barra, por ejemplo `n / Enter` junto a «no». Mostrar Espacio solo para marcar y Backspace y Esc cuando haya algo que borrar o limpiar. Conservar la búsqueda por escritura sin anunciar «Filtrar».
- **El contador va en el encabezado** (`· 2 marcadas`), no en la leyenda.
- **En una terminal angosta se parte por pares**, nunca dentro de uno, y un renglón nuevo no empieza con el separador.
- **Se borra al responder.** Bajo un agente no hay leyenda, porque no hay prompt.

### Multiselect con filtro

- **Espacio marca y no entra al filtro**, aunque el filtro tenga texto.
- **La marca va por valor**, no por posición: filtrar `bil`, marcar `billing`, Esc y filtrar `loc` deja `billing` marcada aunque ya no se vea.
- **El encabezado dice cuántas hay** (`· 2 marcadas`), porque algunas pueden estar ocultas.
- **La respuesta resumida lleva los valores** en el orden de la lista original (`✓ ¿Qué restricciones? › geolocation, billing`), los mismos que van al comando equivalente.
- **Sin nada marcado no se preselecciona nada.** Si el flag tiene un default por compatibilidad, lo dice la ayuda. Si el vacío no vale (`minimum`), Enter no confirma y aparece `Marcá al menos N.`.

### Opción «Otro…»

Cuando la lista sugiere valores pero cualquier otro también vale (una etiqueta, una rama), la última opción es `✎ Otro…` y abre texto libre.

- **Va siempre última**, el filtro la encuentra (`otro`), y si el filtro no deja nada, Enter abre el input con lo escrito ya cargado.
- **El input usa la misma validación que el flag** y el error va junto al prompt sin cerrarlo. Esc vacía lo escrito; con el campo vacío, vuelve a la lista.
- **La respuesta resumida muestra el valor escrito**, no «Otro…».
- **Solo si el dato lo admite:** un entorno, un usuario existente o un valor de una fuente viva no la llevan. En un multiselect tampoco: lo libre va en una pregunta aparte.

### Confirm, input y secreto

- **Confirmación.** Mostrar el efecto antes de preguntar. Sí y No con iconos en una fila, ←/→ mueven el foco, Enter lo acepta y S/N contestan directamente. En plano indicar el valor inicial en mayúscula. Usar `destructive` (foco en No) solo para lo puramente destructivo: borrar, vencer o quitar. Una operación mixta arranca en Sí y dice qué pierde: «¿Reemplazo los vehículos? (quita 2 y carga 3)». `transient` retira ambos resultados de decisiones auxiliares, nunca el de una pregunta que cambia lo que sigue.
- **Loop de lista.** «¿Agregar otra invitación?», sin `transient`, con el género del elemento. Si contesta que sí, imprimir antes de la primera pregunta un encabezado con `session.print` («Invitación 2»).
- **Todo campo que se escribe se ve igual** (texto, secreto, «Otro…» y confirmación escribiendo), porque es el mismo `TextField`. En el renglón de la pregunta va solo lo escrito; un texto gris ahí se confunde con un valor cargado. `VIS041` lo revisa.

```text
? Código del recurso: ▏

  entero positivo · Enter usa 100

 Enter  confirmar
```

- **Debajo, en este orden:** la pista (`placeholder`) y el valor por defecto, un renglón en blanco y la leyenda. El aviso de validación reemplaza a la pista mientras dura, valide con cada tecla o con Enter. «Enter usa 100» se retira al escribir, porque deja de ser cierto.
- **En plano** (`NO_COLOR` o `TERM=dumb`) no se puede dibujar debajo: la pista y los comandos (`:atras`, `:menu`) van en un renglón propio antes de la pregunta.
- **Input:** la validación es la misma función que la del flag.
- **Secreto:** se lee con el mismo lector, sin eco, y se resume como `••••••`, sin mostrar su largo en la línea final ni en el comando equivalente.
- **Confirmación escribiendo el nombre:** para una acción grave. La pregunta dice qué dato es («Nombre del servicio») y la instrucción sale sola debajo («Escribí «billing» para confirmar»): no repetirla en el mensaje. El error también dice qué escribir (`No coincide: escribí «billing».`).

### Menú numerado de respaldo

Sin color (o donde no se puede redibujar) no se borran líneas: las opciones van numeradas, `(por defecto)` marca la preseleccionada y Enter vacío la elige; sin default, Enter vacío repite. Un número fuera de rango repite con el rango válido (`Elegí un número entre 1 y 3.`). Solo se aceptan dígitos ASCII: `"²".isdigit()` da `True` e `int("²")` falla. El multiselect toma números separados por coma. Cada respuesta deja `+ pregunta: respuesta`. Lo lee el mismo lector de teclas (con su propio eco), así que tampoco usa `readline` ni `input()`.

## Teclas globales: una sola sesión de teclado

Solo si se pidió, usar los tres selectores del [contrato del encabezado fijo](../../../tools/cli-audit/README.md#contrato-del-encabezado-fijo), sin capturar letras sueltas. En el índice de ayuda y sus subpantallas, registrar `f1` y mostrar ⌃X en macOS. La sesión ya conecta los tres selectores. **Solo al integrar un encabezado externo**, registrar todos los pares de `header.shortcuts` en el único lector. En Node, pasar sus secuencias a `shortcuts` de la sesión y `interceptKey: header.handlePickerKey` junto con `surface: header`. En Python, pasar `intercept_key=header.handle_picker_key, surface=header` para que los selectores de Ctrl+E, Ctrl+P y Ctrl+F conserven el filtro y el foco de la pregunta. En Python, adaptar cada diccionario con `Shortcut((*item["keys"], describe_key(item["keys"][0]).name), item["action"])`. El nombre normalizado también funciona con los códigos de `msvcrt` en Windows. Si ya se usa el lector del lanzador, seguir la demo de `vivid-visual-output` (plugin `golfo-engineering`, `references/launcher.md`), sin abrir otra sesión. Ctrl+E, Ctrl+P y Ctrl+F actúan arriba incluso dentro de un filtro. Verificar que una tecla partida entre lecturas conserve texto, selección y foco. Los prompts sobrescriben cada fila antes de borrar el sobrante para evitar parpadeos.

Un atajo que vale en todo el script (Ctrl+E para abrir efectos, `?` para la ayuda) necesita que el teclado se lea siempre, también mientras corre un paso o se responde una pregunta:

- **Se entra en modo crudo una vez**, al arrancar, y se sale una vez, al terminar o en la limpieza del corte. Ninguna pregunta lo apaga y vuelve a prender.
- **Un solo lector reparte las teclas:** Ctrl+C corta, los atajos van a su acción y el resto a la pregunta abierta; sin pregunta abierta se descartan.
- **Las preguntas son estados que reciben teclas**, no llamadas a `input()` o a `readline`. Así el atajo anda en medio de una pregunta y la pregunta se redibuja después.
- **El atajo no ensucia la pregunta:** si dibuja en otra zona, guarda y restaura el cursor (`ESC 7` / `ESC 8`).
- **Se anuncia en la zona sobre la que actúa:** los atajos del encabezado (Ctrl+E, Ctrl+P y Ctrl+F), en su propia fila según el [contrato del encabezado fijo](../../../tools/cli-audit/README.md#contrato-del-encabezado-fijo) y nunca en la leyenda de las preguntas; otro atajo global (`?` ayuda, F2 acento sin encabezado), al final de la leyenda de cada pregunta.

- **IXON se apaga una sola vez para toda la sesión** y se restaura al salir, no por tecla. Con el control de flujo prendido, Ctrl+S congela la salida y Ctrl+Q no llega: si se apaga recién al leer, entre dos preguntas el usuario puede dejar la terminal trabada. Los módulos ya lo hacen. Cómo probarlo: [Ctrl+S en una pty](verification.md#ctrls-en-una-pty).

### Elegir un atajo

La inicial de la acción, siempre que no esté en esta tabla. Si está, la de un sinónimo:

| Tecla | Por qué no |
|---|---|
| Ctrl+M, Ctrl+J | Son el byte de Enter (`0x0D`) y el salto de línea (`0x0A`) |
| Ctrl+I | Es Tab (`0x09`) |
| Ctrl+H | Es Backspace (`0x08`) en muchas terminales, y Ctrl+Backspace en otras: borra una palabra |
| Ctrl+[ | Es Esc (`0x1B`) |
| Ctrl+C, Ctrl+Z, Ctrl+\ | Son señales: cancelar, suspender y terminar |
| Ctrl+D | Fin de la entrada fuera del modo crudo |
| Ctrl+U | Vacía el campo |
| Ctrl+W | Borra una palabra |
| Ctrl+R | Reservada por `menu`: buscar en todo |
| Ctrl+A, Ctrl+S | Reservadas por la captura: volver atrás y volver al menú principal |
| Ctrl+Q | Control de flujo si IXON sigue prendido, por ejemplo por SSH o en un multiplexor |
| Ctrl+B | Prefijo de tmux: la primera pulsación no llega |
| Ctrl+E, Ctrl+P, Ctrl+F | Reservadas solo con el encabezado fijo activo |

Las que no se distinguen de otra tecla, las señales y Ctrl+U están en `control-keys.json`: `controlSequence` o `control_sequence` las rechaza, `lint.py` las marca en el código (`LINT007`) y `audit.py` en la pantalla (`CLI069`). El resto depende de la terminal y se decide a mano. Ctrl+A es el prefijo de screen y de algunos tmux: ahí hay que pulsarlo dos veces o elegir la opción de la lista. Ctrl+S funciona porque la sesión apaga IXON; un CLI que no use los módulos tiene que apagarlo también.

**Por qué no alternar modos (Node en Windows).** Apagar el modo crudo, preguntar con `readline` y volver a prenderlo deja a stdin sin entregar teclas después de la pregunta: `isRaw` y `readableFlowing` dicen que todo está bien, pero no llega ningún `data`. Reproducido en una ConPTY con Node 24 y un script mínimo: la tecla llega si el script nunca apagó el modo crudo, o si lo apagó pero leyó sin `readline`; con el ciclo completo no llega. Los módulos de Node siguen esta regla (`keyboard.mjs`) y juntan una secuencia partida entre dos lecturas (F2 llega como `O` + `Q`) antes de despacharla, con una espera corta para el Esc solo (`createKeyDecoder`); en Python, `keyboard.py` usa un solo hilo lector para toda la corrida.

## Trampas del menú

Los módulos ya las resuelven; quedan como contrato para revisar un cambio o escribir el equivalente en otro lenguaje.

- Envolver por grafemas dentro de `columnas - 1`. Contar también los saltos explícitos y limpiar las filas sobrantes antes de restaurar el contenido.
- **Esc solo:** sin un timeout corto, el lector espera para siempre el resto de una secuencia que nunca llega.
- **Varias teclas en una lectura:** Abajo y Enter llegan como `"\x1b[B\r"`; un texto pegado con Enter trae el salto. Separar una tecla por vez, y guardar lo que quedó cortado para la lectura siguiente.
- **Teclas perdidas o con eco (POSIX):** `tty.setcbreak` usa `TCSAFLUSH` por default y tira lo ya tecleado: pasarle `termios.TCSANOW` y entrar una sola vez.
- **Secuencias que el menú no usa** (Supr, Inicio, F1) se ignoran; al filtro solo se suman caracteres imprimibles.
- **Windows (`msvcrt`):** las flechas y las F llegan en dos partes (`\xe0` o `\x00` y un código: `H` arriba, `P` abajo, `<` F2); Backspace es `\x08`, Ctrl+Backspace `\x7f` (al revés que en una terminal VT: el lector los traduce), Ctrl+Inicio `\xe0w` y Esc un `\x1b` suelto. ConPTY traduce las secuencias VT que escribe un test a esas teclas.
- **Ctrl+C como señal en Windows no es confiable:** un proceso padre que ignora Ctrl+C deja la señal ignorada en todos sus hijos. Leerlo como tecla (modo crudo en Node, `ENABLE_PROCESSED_INPUT` apagado en Python) lo hace independiente de eso.
- **Fin de la entrada:** `os.read` vacío o el `end` de stdin cuentan como cancelación, no como Enter.
- **Letras como atajos:** con filtro, `j` y `k` son texto. Si el proyecto los usaba, avisarlo en el cambio.

## Recordar respuestas

- **Dónde.** `~/Library/Application Support/<herramienta>/` en macOS, `$XDG_CONFIG_HOME` (o `~/.config`) en Linux y `%APPDATA%` en Windows, con una variable de entorno que cambie la ruta, que además usan los tests. Nunca en una carpeta que otro comando del CLI limpia, como la de estado de procesos. Y esa limpieza borra solo los archivos con el nombre que ella misma escribe (`<pid>.json`): un `status` que borraba todo `.json` sin pid se llevaba el archivo de respuestas.
- **Cómo escribir.** A un temporal del mismo directorio con `mkstemp`, permisos `600` (directorio `700`) y `os.replace`. Dos corridas en paralelo no se pisan a medias, y una corrida cortada no deja un JSON roto.
- **Qué.** El último valor, o los últimos N sin repetir con el más reciente primero. Nunca un secreto: eso va al llavero del sistema.
- **Cómo ofrecerlo.** Primero en el menú, marcado («último usado») y preseleccionado, así Enter lo elige. La respuesta que queda a la vista no lleva la marca.
- **Si falla.** Leer o escribir el archivo es una comodidad: avisar en una línea con la ruta y seguir preguntando como si no existiera. Nunca terminar por eso. Un archivo ilegible no impide guardar: se reemplaza por uno nuevo, con aviso.
- **Validar lo leído.** El archivo se edita a mano o viene de una versión vieja. Cada valor recordado pasa por la misma validación que el flag y el prompt antes de ofrecerse: los inválidos se descartan con un aviso y se ofrecen los válidos. Un estado guardado tipo «ya verificado» con una forma desconocida cuenta como **no** verificado.
- **Cambios de formato.** El formato viejo se sigue leyendo (una clave `last_email` vieja se toma como lista de uno) y se reemplaza al guardar, sin pedir nada. Cada escritura relee el archivo, cambia solo su clave y conserva las demás.

Lo que el CLI crea (no lo que el usuario responde) va a un registro aparte, con lock entre procesos: [remote-actions.md](remote-actions.md#registro-de-lo-creado).

## Secretos

Pedirlo recién cuando un paso lo necesita: `--help`, `--dry-run` o un comando de solo lectura no lo piden. Antes de preguntar, buscarlo sin molestar, en este orden: el flag `--<dato>-file` o la variable documentada, el llavero del sistema (si le queda margen antes de vencer), y la herramienta oficial de login (por ejemplo `gh auth token`). Recién después, la terminal.

En bash, leer de `/dev/tty` y apagar el eco **antes** de imprimir la pregunta, para que un valor pegado enseguida tampoco se vea. Restaurar la terminal apenas termina la lectura, así las preguntas siguientes vuelven a mostrar lo que se escribe, y además en un `trap` por si la lectura se corta:

```bash
exec 3<>/dev/tty || { echo "tool: falta el token y no hay una terminal para pedirlo: usá --token-file." >&2; exit 2; }
terminal_settings=$(stty -g <&3)
trap 'stty "$terminal_settings" <&3 2>/dev/null' EXIT
trap 'exit 130' INT TERM
stty -echo <&3
printf 'Token (no se muestra): ' >&3
IFS= read -r token <&3 || token=""
stty "$terminal_settings" <&3
printf '\n' >&3
```

- Validar la forma (sin espacios, no vacío) y dar unos pocos intentos antes de fallar.
- En Python, `getpass.getpass(stream=sys.stderr)` ya lee de la terminal sin eco.
- **Llavero de macOS sin argv.** `security add-generic-password -w <secreto>` deja el valor en la lista de procesos. Mandar el comando por stdin a `security -i`. Leerlo con `security find-generic-password -s <servicio> -a <cuenta> -w`.
- Si el servicio rechaza el valor cacheado, borrarlo del llavero y pedir uno nuevo, una sola vez.

### Del wrapper al programa

Cuando un wrapper de shell resuelve el secreto (llavero, `acme get-token`, login, prompt) y el programa real está en otro lenguaje, las salidas obvias son malas: por argv queda en `ps` y en el historial; por variable de entorno queda en `/proc/<pid>/environ` y lo heredan todos los hijos; resolverlo siempre al arrancar pide login en `--help`, `--list` o `--history`. Y si el wrapper mira los argumentos para adivinar qué comandos lo necesitan, esa lógica queda duplicada y las dos copias se separan.

La salida: un **broker** en el wrapper que el programa consulta por FIFO solo cuando lo necesita.

- El wrapper crea un directorio privado con `mktemp -d`, le da `chmod 700` y adentro dos FIFOs con `mkfifo -m 600` (pedidos y respuestas). En el `trap ... EXIT` las borra junto con el broker y sus hijos: `pkill -TERM -P <pid>` antes de `kill <pid>`, para que un prompt en curso restaure la terminal.
- Lanza el broker en segundo plano y exporta **solo las rutas** de las FIFOs y el PID del broker, nunca el secreto.
- Protocolo de una línea por mensaje. Pedido: `get` o `refresh`. Respuesta: `interactive` (opcional: avisa que va a usar la terminal) y después `token <origen> <valor>` o `error`. Después de `interactive`, el broker **espera** que el programa conteste `ready` por la FIFO de pedidos, una vez que detuvo su spinner y limpió la línea: si pregunta antes, el `CLEAR_LINE` del spinner borra la pregunta.
- El broker no hace nada hasta el primer pedido. Entonces busca sin molestar (llavero con margen de vencimiento, herramienta oficial de login) y recién después usa la terminal (login interactivo, prompt sin eco).
- `refresh`: el servicio rechazó el valor cacheado. El broker lo borra del llavero y consigue uno nuevo, una sola vez. Solo se renueva un valor que vino del llavero o del login; uno pasado a mano se respeta y su rechazo es un error.
- **Qué comandos necesitan el secreto lo decide solo el programa.** El wrapper no mira los argumentos.
- Un `--token-file` o una variable explícita gana: el programa ni consulta al broker, que no toca el llavero ni la herramienta de login.
- El programa abre la FIFO de pedidos con `O_WRONLY | O_NONBLOCK`. Si da `ENXIO` (el broker todavía no la abrió), reintenta con un intervalo corto mientras el broker siga vivo (`os.kill(pid, 0)`). Si murió, error claro, sin colgarse.
- La respuesta se lee con `select` y un intervalo corto, chequeando que el broker siga vivo: así Ctrl+C sigue funcionando mientras se espera.
- El margen de vencimiento se mide leyendo el `exp` del JWT sin validar la firma (el servidor la valida igual). El valor llega al chequeo por **stdin**, nunca como argumento.

```bash
BROKER_DIRECTORY="$(mktemp -d "${TMPDIR:-/tmp}/tool-secret.XXXXXX")"
chmod 700 "$BROKER_DIRECTORY"
mkfifo -m 600 "$BROKER_DIRECTORY/requests" "$BROKER_DIRECTORY/responses"
BROKER_PROCESS_ID=""
cleanup_broker() {
	if [[ -n "$BROKER_PROCESS_ID" ]]; then
		pkill -TERM -P "$BROKER_PROCESS_ID" 2>/dev/null || true   # primero los hijos (prompt, login)
		kill "$BROKER_PROCESS_ID" 2>/dev/null || true
		wait "$BROKER_PROCESS_ID" 2>/dev/null || true
	fi
	rm -rf "$BROKER_DIRECTORY"
}
trap cleanup_broker EXIT

# cached_secret, official_login_secret, interactive_secret, store_secret y forget_secret son del proyecto:
# llavero, `acme get-token`, el prompt sin eco de arriba.
run_secret_broker() {
	local requests="$1" responses="$2" secret="" source="" request looked=""
	while true; do
		# El kill del cleanup interrumpe el read: sin silenciarlo imprime «Interrupted system call».
		{ IFS= read -r request <"$requests"; } 2>/dev/null || continue
		exec 4>"$responses"
		if [[ -z "$looked" ]]; then
			looked="yes"
			if secret="$(cached_secret)"; then source="cache"
			elif secret="$(official_login_secret)"; then source="login"; store_secret "$secret"
			else secret=""; fi
		fi
		if [[ "$request" == "refresh" ]]; then
			forget_secret
			if secret="$(official_login_secret)"; then source="login"; store_secret "$secret"; else secret=""; fi
		fi
		if [[ -z "$secret" ]]; then
			printf 'interactive\n' >&4
			{ IFS= read -r request <"$requests"; } 2>/dev/null || true   # «ready»: el spinner ya no dibuja
			if secret="$(interactive_secret)"; then source="interactive"; store_secret "$secret"; else secret=""; fi
		fi
		if [[ -n "$secret" ]]; then printf 'token %s %s\n' "$source" "$secret" >&4; else printf 'error\n' >&4; fi
		exec 4>&-
	done
}

run_secret_broker "$BROKER_DIRECTORY/requests" "$BROKER_DIRECTORY/responses" &
BROKER_PROCESS_ID=$!
export TOOL_SECRET_REQUESTS="$BROKER_DIRECTORY/requests"
export TOOL_SECRET_RESPONSES="$BROKER_DIRECTORY/responses"
export TOOL_SECRET_BROKER_PID="$BROKER_PROCESS_ID"
set +e
trap ':' INT          # Ctrl+C lo maneja el programa; el wrapper solo espera su exit code
python3 "$SCRIPT_DIRECTORY/src/main.py" "$@"
exitCode=$?
set -e
exit "$exitCode"
```

El cliente, en Python:

```python
import errno, os, select, time

POLL_INTERVAL_SECONDS = 0.05
READ_CHUNK_BYTES = 4096

class SecretBrokerError(Exception):
    pass

class SecretBroker:
    def __init__(self, requests_path, responses_path, broker_process_id, sleep=time.sleep):
        self.requests_path, self.responses_path = requests_path, responses_path
        self.broker_process_id, self.sleep = broker_process_id, sleep

    def _is_alive(self):
        try:
            os.kill(self.broker_process_id, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    def _send(self, line):
        while True:
            try:
                descriptor = os.open(self.requests_path, os.O_WRONLY | os.O_NONBLOCK)
                break
            except OSError as open_error:
                if open_error.errno != errno.ENXIO or not self._is_alive():
                    raise SecretBrokerError("SecretBroker:request: el broker no está disponible.") from None
                self.sleep(POLL_INTERVAL_SECONDS)
        try:
            os.write(descriptor, f"{line}\n".encode())
        finally:
            os.close(descriptor)

    def request(self, kind, on_interactive=lambda: None):
        """`kind` es "get" o "refresh". Devuelve (secreto, origen)."""
        self._send(kind)
        descriptor = os.open(self.responses_path, os.O_RDONLY | os.O_NONBLOCK)
        buffer = b""
        try:
            while True:
                ready, _, _ = select.select([descriptor], [], [], POLL_INTERVAL_SECONDS)
                chunk = os.read(descriptor, READ_CHUNK_BYTES) if ready else b""
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    response_kind, _, rest = line.decode().partition(" ")
                    if response_kind == "interactive":
                        on_interactive()          # detener el spinner y limpiar su línea
                        self._send("ready")       # recién ahora el broker pregunta
                    elif response_kind == "token":
                        source, _, secret = rest.partition(" ")
                        return secret, source
                    else:
                        raise SecretBrokerError("SecretBroker:request: no se pudo conseguir el secreto (ver el mensaje de arriba).")
                if not chunk:
                    if not self._is_alive():
                        raise SecretBrokerError("SecretBroker:request: el broker terminó sin responder.")
                    self.sleep(POLL_INTERVAL_SECONDS)
        finally:
            os.close(descriptor)
```

Trampas:

- **Login vencido que mezcla mensajes con el token.** Un CLI de login (`acme get-token`) con la sesión vencida escribe en stdout los mensajes del login y el token. Validar que la salida completa coincida con el patrón del token (`^(Bearer )?[A-Za-z0-9._~+/=-]+$`) antes de usarla. El error nunca incluye el valor: solo cuántas líneas tenía.
- **Llavero de macOS:** por stdin a `security -i`, como arriba.
- **Probarlo:** con binarios falsos en el `PATH` del test, que escriben un log y nunca tocan el llavero real ([verification.md](verification.md#servidor-de-prueba)).

## Ctrl+C una sola vez

El primer Ctrl+C cancela y los siguientes se ignoran. Si no, uno repetido corta el aviso de cancelación o muestra un traceback de `threading._shutdown` mientras Python cierra. Instalarlo solo en el punto de entrada, nunca al importar: en los tests cambiaría el Ctrl+C del runner.

```python
import signal

def interrupt_only_once():
    def interrupt(signal_number, frame):
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        raise KeyboardInterrupt
    signal.signal(signal.SIGINT, interrupt)
```

Un wrapper de bash que lanza el programa real no tiene que morir con el primer Ctrl+C, porque la terminal se lo manda a los dos. Con `trap ':' INT` antes de lanzarlo, el wrapper espera el exit code del hijo, que es quien informa la cancelación, y después limpia.

Con un spinner en un hilo, detenerlo y restaurar el cursor en un `finally`, así también se restaura al cancelar.
