# Componentes declarativos de terminal

La vista declara un árbol. La sesión conserva la entrada, el foco, las respuestas, el reloj y el tamaño de la terminal. El renderizador recibe el árbol y las columnas disponibles. Devuelve filas con `render` o un texto sin salto final con `text`. Podés volver a dibujar el mismo árbol al cambiar el ancho.

## Qué copiar

Los módulos están junto a los prompts de `interactive-cli-design` y en `scripts/launcher/` de `vivid-visual-output`. Usá una sola copia por lenguaje en el proyecto. En el marketplace se editan en `shared/tools/terminal-ui` y se distribuyen con `pnpm sync-shared-files`.

| Para usar | Node | Python |
|---|---|---|
| Componentes y medición | `terminal-ui.mjs` y `terminal-text.mjs` | `terminal_ui.py` y `terminal_text.py` |
| Preguntas, selectores, ayuda y paneles de detalle | Sumá `terminal-controls.mjs` | Sumá `terminal_controls.py` |
| [Tiempo](#selector-de-tiempo) | Sumá `terminal-time.mjs` y `time-units.json` | Sumá `terminal_time.py` y `time-units.json` |
| Tablas, carteles y resúmenes | Sumá `terminal-reports.mjs` e inyectá `kit.mjs` | Sumá `terminal_reports.py` e inyectá `kit.py` |

En una herramienta usá la carpeta completa de prompts o el instalador del lanzador. Ambos incluyen el [encabezado de la herramienta](../cli-audit/README.md#contrato-del-encabezado-fijo), los módulos de teclado y los archivos JSON. Los ejemplos de componentes aislados de esta página muestran solo el árbol o su serialización.

El kit de informes vive en `scripts/terminal/` de `vivid-visual-output`. Conservá `width-data.json` junto al kit. El instalador del lanzador incluye los componentes. Los ejemplos siguientes se ejecutan desde la carpeta de los módulos. Dentro del paquete de prompts de Python, anteponé `cli_prompts.` a los imports. Su `Shortcut` de teclado registra acciones. Para dibujar un atajo importá `Shortcut` de `cli_prompts.terminal_ui`.

## Una tecla, un atajo y una leyenda

`Key` representa una tecla. `KeyGroup` separa alternativas con una barra atenuada. `Shortcut` agrega la descripción y `Legend` alinea los pares por ancho visible. `Ctrl+K` es un acorde y se pasa como una sola etiqueta. Al reducir el ancho, `[Enter] / [Esc] cerrar` se compacta a `[Enter]/[Esc] cerrar`. `CloseLegend` prioriza las teclas completas si tampoco entra la acción.

```python
from terminal_ui import Legend, Overlay, Panel, Shortcut, TerminalUI, Text

ui = TerminalUI()
close = Shortcut(("Enter", "Esc"), "cerrar")
background = ui.render(Legend([close]), 80)
panel = Panel(Text("Plan"), Legend([close], margin={"top": 1}))
frame = Overlay(panel, 80, 12).compose(ui, background)
restored = Overlay(None, 80, 12).compose(ui, background)
assert restored == background
print("\n".join(frame))
```

```js
import { createTerminalUI, Legend, Overlay, Panel, Shortcut, Text } from './terminal-ui.mjs';

const ui = createTerminalUI();
const close = Shortcut(['Enter', 'Esc'], 'cerrar');
const background = ui.render(Legend([close]), 80);
const panel = Panel([Text('Plan'), Legend([close], { margin: { top: 1 } })]);
const viewport = { columns: 80, rows: 12 };
const frame = Overlay(panel, viewport).compose(ui, background);
const restored = Overlay(null, viewport).compose(ui, background);
console.assert(restored.join('\n') === background.join('\n'));
console.log(frame.join('\n'));
```

- `Overlay` centra el panel con márgenes a ambos lados. Conservá el fondo vigente, recomponelo al cambiar de tamaño y entregalo sin panel al cerrar. Para anidar capas, usá el resultado de la anterior como fondo. En una superficie con cursor absoluto, `draw` posiciona la capa y la superficie vuelve a pintar el fondo.
- `detail_panel` o `detailPanel` combina la superposición, el título, la paginación, el contador y `CloseLegend`. Recibe el desplazamiento y devuelve el primer renglón visible. Para plan, ayuda o historial dentro de `session.select` pasá `details`. El controlador ya maneja las teclas y conserva el foco.
- `Panel` recorta el desborde residual al ancho interior. En resúmenes estáticos con rutas o enlaces usá `overflow="unframed"` para conservar el dato entero. `title` rotula el borde.

## Composición y contexto

- En Python pasá los hijos como argumentos posicionales y las propiedades por nombre. En Node pasá un arreglo de hijos y un objeto de propiedades. `Stack` apila, `Row` distribuye filas sin cortar un hijo, `Inline` une fragmentos de una línea y `Columns` fija el inicio de la segunda columna en `at`. `gap` separa hijos presentes. Podés ajustar ese espacio en cada instancia, incluso con cero, sin alterar las demás.
- `margin` reserva filas arriba y abajo y celdas a izquierda y derecha con `top`, `bottom`, `left` y `right`. Por defecto vale cero y solo afecta a la instancia. Los hijos reciben el ancho restante. `Legend` admite `layout="row"` y usa filas cuando un atajo necesita un tema o márgenes propios.
- `Text` admite un `tone` semántico y un mínimo de celdas con `minimum`. `Paragraph` ajusta por palabras y `Wrap` por grafemas. `Lines` integra filas ya medidas, como el cuadro de una animación. `clip` recorta contenido prescindible. `Fit` elige la primera variante que entra y usa la última como respaldo.
- `Layout` recibe una función pura `(ui, columns)` que devuelve otro componente. Usalo si la composición depende del ancho interior. Si la necesidad es nueva, componé un control pequeño. Reservá `renderers` para integrar un motor de dibujo como el kit de informes.
- El tema define `key`, `muted`, `accent` y los roles de `tones`. `theme` en un nodo cambia esos valores para ese subárbol. En RGB podés inyectar `keycap` con el primer plano del proyecto. Para prompts reales usá `prompt_ui(session.painter)` o `promptUI(session.painter)` para respetar la profundidad de color. El tema plano conserva las teclas entre corchetes.

## Preguntas, selectores y ayuda

```python
from terminal_controls import ConfirmButtons, ConfirmLegend, Prompt
from terminal_ui import Question, Stack, TerminalUI

ui = TerminalUI()
question = Question("¿Continuar?")
legend = ConfirmLegend(False, gap=3, margin={"top": 1})
dialog = Prompt(question, ConfirmButtons(False), legend)
local = {"key": lambda label: f"<{label}>"}
print(ui.text(Stack(dialog, ConfirmLegend(True, gap=3, theme=local), gap=1), 50))
```

```js
import { ConfirmButtons, ConfirmLegend, Prompt } from './terminal-controls.mjs';
import { createTerminalUI, Question, Stack } from './terminal-ui.mjs';

const ui = createTerminalUI();
const question = Question('¿Continuar?');
const legend = ConfirmLegend(false, { gap: 3, margin: { top: 1 } });
const dialog = Prompt(question, ConfirmButtons(false), legend);
const local = { key: label => '<' + label + '>' };
console.log(ui.text(Stack([dialog, ConfirmLegend(true, { gap: 3, theme: local })], { gap: 1 }), 50));
```

| Necesidad | Componentes |
|---|---|
| Edición | `Question`, `Field`, `Feedback` y `Answer`. `TextPrompt` pone la pregunta y lo escrito en un renglón y, debajo, `hint` o el aviso (`problem`) que lo reemplaza y la leyenda. Para secretos pasá `masked` y guardá solo el resumen oculto. |
| Selección | `Option` combina foco, `Checkbox` o `Favorite` y descripción. `IconLabel` mide el ícono. `Options` alinea el grupo. `NumberedList`, `InputLabel`, `InputGuide` (la pista y los comandos, en el renglón anterior) y `Confirmation` cubren la entrada plana. `confirm_button_at` o `confirmButtonAt` dice qué botón de `ConfirmButtons` hay en una celda. |
| Menú con filtro | `ListHeading`, `Filter`, `Counter`, `Pagination`, `More` y `EmptyState`. `selection_page` o `selectionPage` mide las filas físicas, incluidas las de navegación y errores. La sesión usa `size` al avanzar de página y `fits` para elegir el respaldo numerado. Con `groups` y `subgroups` intercala `GroupTitle` en cada página, y `targets` dice qué opción ocupa cada renglón, para ubicar un clic. |
| Galería y selector | `Search`, `CountLabel` y `menu_page` o `menuPage`. `reserve` permite conservar la altura del panel al filtrar. |
| Flujo | `History` muestra las últimas respuestas vigentes encima de la pregunta. `session.capture` se ocupa de descartar respuestas y de volver atrás. |
| Tiempo | [`TimeField`, `TimePicker`, `TimePrompt` y `session.time`](#selector-de-tiempo) para una o varias unidades. |
| Preguntas en el lanzador | `InlineQuestion`, `FilterSelect`, `Checklist` y `PromptFooter` se presentan mediante `LiveSession` o `createLiveSession`. Reutilizá el único lector del encabezado. |
| Ayuda | `Help` combina uso, introducción, `HelpOptions` y pie. Cada `HelpOption` alinea un `Flag` con su descripción y se apila si falta espacio. `Flag` admite tonos separados para el nombre y el valor. |
| Repetir la acción | `EquivalentCommand` compone `IconLabel` y `Command`. Pasá `indent` y `margin` en el uso, `nerdFont` o `nerd_font` según la terminal y `multiline` solo cuando el shell acepte continuaciones. |

## Informes y progreso

```python
import sys
import kit
from terminal_reports import Definitions, Status, Summary, Table, report_ui
from terminal_ui import Stack

output = kit.create_output(sys.stdout)
ui = report_ui(kit, output)
columns = [{"title": "Servicio", "read": lambda row: row["name"]},
           {"title": "Estado", "read": lambda row: Status(row["status"]), "color_of": lambda row: row["status"]}]
table = Table(columns, [{"name": "api", "status": "done"}])
result = Summary("Publicación", Definitions([("Entorno", "pruebas")]), framed=not output.is_agent)
view = Stack(kit.Task("Compilar", state="done"), table, result, gap=1)
output.write(ui.text(view, output.layout_width) + "\n")
```

```js
import * as kit from './kit.mjs';
import { createReportUI, Definitions, Status, Summary, Table } from './terminal-reports.mjs';
import { Stack } from './terminal-ui.mjs';

const output = kit.createOutput(process.stdout);
const ui = createReportUI(kit, output);
const columns = [{ title: 'Servicio', read: row => row.name },
  { title: 'Estado', read: row => Status(row.status), colorOf: row => row.status }];
const table = Table(columns, [{ name: 'api', status: 'done' }]);
const result = Summary('Publicación', [Definitions([['Entorno', 'pruebas']])], { framed: !output.isAgent });
const view = Stack([kit.Task('Compilar', { state: 'done' }), table, result], { gap: 1 });
output.stream.write(ui.text(view, output.layoutWidth) + '\n');
```

- `AppTitle`, `Metadata` y `LaunchBanner` presentan el programa. `DangerBanner` identifica un entorno peligroso. `Notice`, `Detail`, `ResultTitle` y `Definitions` componen avisos y resultados. `Table` mide cada línea de la celda y se apila al faltar ancho. Un `Stack` como valor de una celda conserva los saltos y la alineación de las columnas vecinas. Pasá `stacked` para forzarlo. `palette` aplica la paleta del kit solo al informe que la recibe y sus hijos. Conserva las propiedades explícitas de `theme` que hereda de sus padres o declara la propia instancia.
- `Spinner` toma un cuadro. `Progress` combina indicador, `Counter`, título, tiempo y nota. `Step` y `StepDetails` muestran un paso numerado. `Command` separa los argumentos ya escapados para poder copiar el comando.
- El kit autónomo conserva `run_step` o `runStep` y sus temporizadores. El dibujo lo resuelve `Task` con `state`, `frame`, `elapsed` y `note`. En vistas propias pasá esos datos a la instancia. La sesión detiene el reloj, restaura el cursor y escribe en el canal correspondiente. Mantené JSON y datos para otros programas fuera del árbol visual.

## Selector de tiempo

Las claves de `initial` eligen los campos y el resultado conserva esas mismas claves numéricas. Declaralas incluso cuando valen cero. El orden es siempre horas, minutos, segundos. Se admite una sola unidad, dos consecutivas o las tres.

| Valor inicial en Node | Vista | Entrada plana o flag |
|---|---|---|
| `{ hours: 2 }` | `[ 2 h ]` | `2` |
| `{ minutes: 15 }` | `[ 15 m ]` | `15` |
| `{ hours: 2, minutes: 15 }` | `[ 2 h ] [ 15 m ]` | `2:15` |
| `{ minutes: 15, seconds: 30 }` | `[ 15 m ] [ 30 s ]` | `15:30` |

### Vista sin teclado

`TimeField` presenta una unidad. `TimePicker` compone las unidades y, si falta ancho, pasa al siguiente renglón entre corchetes completos. `focus`, `gap`, `margin` y `theme` son locales a la instancia.

```js
import { createTerminalUI } from './terminal-ui.mjs';
import { TimePicker } from './terminal-time.mjs';

const start = TimePicker({ hours: 2, minutes: 15 }, { focus: 'hours' });
console.log(createTerminalUI().text(start));
```

```python
from terminal_ui import TerminalUI
from terminal_time import TimePicker

start = TimePicker({"hours": 2, "minutes": 15}, focus="hours")
print(TerminalUI().text(start))
```

### Pregunta interactiva

En una sesión de prompts o del lanzador ya abierta, delegá todo el teclado a `session.time`. La sesión de prompts también acepta el nombre del `flag` equivalente.

```js
const start = await session.time({ message: 'Hora de inicio', initial: { hours: 2, minutes: 15 } });
const pause = await session.time({ message: 'Pausa', initial: { minutes: 15, seconds: 30 } });
```

```python
start = session.time("Hora de inicio", initial={"hours": 2, "minutes": 15})
pause = session.time("Pausa", initial={"minutes": 15, "seconds": 30})
```

- ↑/↓ cambia solo la unidad enfocada y vuelve al otro extremo al llegar al límite. ←/→ mueve el foco. La leyenda nombra la unidad activa.
- `E` o `e` abre un borrador numérico en ese campo. `Backspace` borra un dígito. `Enter` aplica un valor válido y devuelve el foco al selector. `Esc` descarta el borrador. Fuera de la edición, `Enter` confirma la pregunta completa.
- Horas de 0 a 23 y minutos o segundos de 0 a 59. Un error conserva el dato anterior y permite corregir el borrador. `Ctrl+E`, `Ctrl+P` y `Ctrl+F` siguen perteneciendo al encabezado.
- Validá los flags con `parseTime(text, initial)` o `parse_time(text, initial)`. `timeInput` o `time_input` serializa el resultado. Con `NO_COLOR`, la sesión de prompts acepta ese formato o Enter para el valor inicial.
- Para integrar un lector existente, creá una sola `TimeSelection(initial)`, entregale cada tecla con `input` y redibujá `TimePrompt(message, selection)`. Solo la confirmación final devuelve un valor. Usá el [perfil `time`](../cli-audit/README.md#controles-interactivos) en una PTY.

## Estilo del encabezado

Solo si el usuario pidió el encabezado fijo, podés combinar los tres ajustes. Cada menú permite escribir parte del nombre para filtrar y usar ↑/↓ para ver el resultado en el título. `Enter` guarda la elección en `launcher.json` para esa herramienta. `Esc` vuelve al estado anterior. Cambiar de estilo conserva la pregunta, el foco y cualquier valor en edición.

| Atajo | Qué cambia | Para probar |
|---|---|---|
| `Ctrl+F` | Forma de las letras del título, sin cambiar la fuente del emulador | `original`, `arcade`, `serif`, `digital`, `deco` |
| `Ctrl+E` | Movimiento del título | `brillo`, `sonar`, `espiral` y los efectos compatibles de `ttfx` si está disponible |
| `Ctrl+P` | Degradado del título | `aurora`, `tokyo-night` o `proyecto` para recuperar los colores del tema |

### Fondo claro u oscuro

Los colores de la paleta se ajustan al fondo para que el título, los textos y los efectos se lean: `readable_theme` o `readableTheme` (`header_colors.py`, `header-colors.mjs`) lleva cada color al contraste mínimo de WCAG sin cambiar su matiz. El encabezado averigua el fondo en este orden:

1. `VIVID_BACKGROUND=light` o `dark`, si está definida.
2. La respuesta de la terminal a `OSC 11`. El encabezado la pide al abrir y la consume sin que llegue a la pregunta.
3. `COLORFGBG`. Sin ningún dato, oscuro.

En el tamaño más chico, las fuentes con trama o sombra usan la letra lisa: ahí esos detalles no se distinguen.

### Crear una paleta

1. Abrí `Ctrl+P` y apretá `Tab` para editar la paleta resaltada. También podés pegar una lista que empiece con `#` en el buscador.
2. Escribí o pegá entre 2 y 8 colores `#RGB` o `#RRGGBB` separados por espacios o comas. Probá con `#5cf #a78bfa #fb7185`.
3. Para retocar un solo color, elegilo con ←/→ y escribí su reemplazo. `Tab` vuelve al conjunto. Un valor inválido queda en edición con una indicación de qué corregir.
4. Confirmá con `Enter` o descartá con `Esc`. La última paleta propia queda disponible como `personalizada`, incluso después de elegir otra.

### Definir el estilo inicial en código

Los estilos no activan el encabezado. La sesión de prompts y el encabezado admiten `font`, `effect` y `palette`. Cada opción explícita tiene prioridad al abrir. Omitila para respetar la preferencia guardada. `palette` acepta un nombre como `aurora` o una lista de colores. Estos ejemplos se ejecutan junto a los módulos de prompts de cada lenguaje en una terminal interactiva.

```js
import { createPromptSession } from './index.mjs';

const session = createPromptSession({
  toolName: 'tiempo', version: '1.0.0', description: 'Elegí la hora de inicio.',
  fixedHeader: true, font: 'arcade', effect: 'espiral', palette: ['#5cf', '#0fd', '#fb7185'],
});
try {
  const start = await session.time({ message: 'Inicio', initial: { hours: 2, minutes: 15 } });
} finally {
  session.close();
}
```

```python
from cli_prompts import PromptSession

with PromptSession(
    "tiempo", version="1.0.0", description="Elegí la hora de inicio.",
    fixed_header=True, font="arcade", effect="espiral", palette=["#5cf", "#0fd", "#fb7185"],
) as session:
    start = session.time("Inicio", initial={"hours": 2, "minutes": 15})
```

Los catálogos disponibles en el equipo se consultan en `HEADER_FONTS` de `header-canvas.mjs`, `PALETTE_NAMES` de `header-palette.mjs` y `LAUNCHER_EFFECTS` de `effects.mjs`. En Python, `header_canvas.py`, `header_palette.py` y `effects.py` exportan los mismos nombres.
