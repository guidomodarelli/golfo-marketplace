# Componentes declarativos de terminal

Los prompts y el lanzador usan los mismos componentes en Python y Node. Conservá juntos `terminal_ui.py` y `terminal_text.py`, o `terminal-ui.mjs` y `terminal-text.mjs`. Están junto al código de cada kit. En un proyecto que usa ambos kits importá una sola copia por lenguaje. En el marketplace se editan en `shared/tools/terminal-ui` y se distribuyen con `pnpm sync-shared-files`.

## Una tecla, un atajo y una leyenda

`Key` dibuja una tecla. `KeyGroup` separa las alternativas con una barra atenuada. `Shortcut` combina el grupo con su descripción. Por ejemplo, `[Enter] / [Esc] cerrar` se compacta a `[Enter]/[Esc] cerrar` si falta espacio. Si las teclas juntas tampoco entran, `KeyGroup(("Enter", "Esc"), wrap=True)` en Python y `KeyGroup(["Enter", "Esc"], { wrap: true })` en Node las reparten en dos filas sin cortarlas. Un acorde como `Ctrl+K` se pasa como una sola cadena. `Legend` acepta esos atajos o pares y los alinea por ancho visible. El modo `layout="row"` conserva el orden horizontal. El tema se inyecta en el renderizador. Por defecto las teclas aparecen entre corchetes. Usá `keycap` solo en RGB, o el pintor del kit según las capacidades de la terminal.

```python
from terminal_ui import Legend, Overlay, Panel, Shortcut, TerminalUI, Text

ui = TerminalUI()
close = Shortcut(("Enter", "Esc"), "cerrar")
help_lines = ui.render(Legend([close]), 80)
panel = Panel(Text("Plan"), Legend([close], margin={"top": 1}))
frame = Overlay(panel, 80, 12).compose(ui, help_lines)
restored = Overlay(None, 80, 12).compose(ui, help_lines)
```

```js
import { createTerminalUI, Legend, Overlay, Panel, Shortcut, Text } from './terminal-ui.mjs';

const ui = createTerminalUI();
const close = Shortcut(['Enter', 'Esc'], 'cerrar');
const help = ui.render(Legend([close]), 80);
const panel = Panel([Text('Plan'), Legend([close], { margin: { top: 1 } })]);
const viewport = { columns: 80, rows: 12 };
const frame = Overlay(panel, viewport).compose(ui, help);
const restored = Overlay(null, viewport).compose(ui, help);
```

## Composición

- `margin` reserva filas arriba y abajo y celdas a izquierda y derecha (`top`, `bottom`, `left`, `right`). Vale cero por defecto. Se aplica en la instancia que lo recibe y no se hereda. En una leyenda, un margen vacío o de cero en un atajo conserva la alineación por columnas. Si un atajo requiere espacio adicional, la leyenda usa filas y mantiene la separación entre los atajos que caben juntos. En el ejemplo solo hay una fila extra dentro del panel.
- `Stack` apila bloques, `Row` salta entre hijos completos e `Inline` produce una línea lógica para que el consumidor la ajuste. `gap` separa hijos. Python recibe hijos posicionales y propiedades nombradas. Node recibe un arreglo y un objeto de propiedades.
- `Button` representa una acción con foco. `Option` añade una descripción y, si se pasa un estado de marcado, un `Checkbox`. `Question`, `Answer`, `Field` y `Feedback` usan el pintor del prompt. Pasá `masked` para secretos y guardá solo un resumen oculto.
- `Panel` agrega el borde. El contenido extenso se pagina antes de componerlo con el ancho interior del panel (ancho de la capa menos cuatro celdas). El borde recorta cualquier desborde residual. En resúmenes estáticos, usá `title` para rotular el borde y `overflow="unframed"` para mostrar rutas completas fuera del marco.
- `Overlay` centra el panel. En cada cambio de foco, contenido o tamaño, recalculá el fondo y componé de nuevo. Al cerrar, entregá ese fondo sin panel. Para anidar capas, usá el resultado de la anterior como fondo. En superficies con cursor absoluto, `draw` devuelve la capa posicionada y la superficie vuelve a pintar el fondo al cerrar. La sesión conserva el único lector de teclado y restaura el cursor.
