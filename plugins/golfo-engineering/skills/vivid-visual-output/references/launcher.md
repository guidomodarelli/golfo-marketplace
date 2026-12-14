# Lanzador: efectos, galería y encabezado fijo

Cargar esta referencia al armar el primer lanzador de un proyecto, al cambiar su efecto o al sumar un encabezado fijo a un script largo. Lo básico del lanzador (el wordmark de 2 filas, la línea de meta, cuándo baja a una línea, el brillo de la espera de arranque y los kits de los cuatro lenguajes) vive en [terminal.md](terminal.md#2-anatomía-de-una-corrida); acá está lo que se suma encima.

## Índice

1. [Los scripts](#1-los-scripts)
2. [Elegir el efecto: la galería](#2-elegir-el-efecto-la-galería)
3. [Tamaño y ancho](#3-tamaño-y-ancho)
4. [Encabezado fijo y F2](#4-encabezado-fijo-y-f2)
5. [Usar los módulos en un CLI de Node](#5-usar-los-módulos-en-un-cli-de-node)
6. [Usar los módulos en un CLI de Python](#6-usar-los-módulos-en-un-cli-de-python)
7. [Otros lenguajes](#7-otros-lenguajes)
8. [Verificar](#8-verificar)

## 1. Los scripts

`scripts/launcher/` trae el lanzador ya resuelto, en Node y en Python (3.9 o más nuevo), sin dependencias obligatorias y con la misma salida byte a byte: cada `.mjs` tiene su `.py` (`pinned-header.mjs` → `pinned_header.py`), más `console.py` con lo que en Node da el runtime (`parse_arguments` con las reglas y los errores de `util.parseArgs`, `prepare_output` con UTF-8 y VT en la consola de Windows, `is_terminal`). El ancho visible, el color y el modo agente están en el kit de terminal (`scripts/terminal/kit.mjs` y `kit.py`). Se usan como módulos, no se reescriben: la forma de leer el teclado, el redibujo y la degradación ya están probados en una pseudoconsola real.

| Archivo | Para qué |
|---|---|
| `effects.mjs` | Wordmark en medios bloques, `fittingCanvas` (el tamaño que entra) y los siete efectos: `chispas`, `brasas`, `estrellas`, `aparicion`, `escaner`, `ola` y `brillo` (el de los kits). `createTheme` toma los colores del proyecto |
| `screensaver.mjs` | Adaptador opcional de [ttfx](https://github.com/omacom/ttfx). Descubre el catálogo local y devuelve cuadros, sin entregar el control de la terminal al proceso hijo |
| `gallery.mjs` | La galería interactiva para elegir el efecto del proyecto |
| `keyboard.mjs` | Una sola sesión de teclado: modo crudo una vez, teclas completas aunque lleguen partidas, Ctrl+C al corte y atajos globales |
| `picker.mjs` | Selector con filtro, vista previa y leyenda de atajos (en Python, `picker.py`) |
| `display-font.json` | Fuente del encabezado fijo compartida por Node y Python |
| `pinned-header.mjs` | El encabezado fijo arriba, animado toda la corrida, con F2 y Shift+F2 y la elección guardada |
| `demo.mjs` | El ejemplo completo para copiar: encabezado fijo, una lista, una confirmación y pasos con spinner |

**Integración mínima para otro proyecto.** Desde la raíz de la skill, instalar una sola vez el conjunto del lenguaje. El instalador imprime JSON y admite `--dry-run`. Si devuelve 1 y lista `conflicts`, comparar esos archivos con la fuente antes de actualizar. No escribe sobre ellos.

```bash
python3 scripts/launcher/install-launcher.py node /ruta/proyecto/src/console
python3 scripts/launcher/install-launcher.py python /ruta/proyecto/launcher
```

Usar `createLauncher` o `create_launcher` con el lector del proyecto si acepta `addShortcuts` o `add_shortcuts`. Para un lector diferente, usar `createPinnedHeader` o `create_pinned_header` y adaptar `header.shortcuts` una sola vez. Para dibujar solo un efecto, `fittingCanvas` y `createAnimation` de `effects.mjs` (snake_case en Python) devuelven un lienzo y un objeto con `frame(ms)`. No requieren teclado.

**Salvapantallas de Omarchy.** El degradado del texto debe ir de la esquina superior izquierda a la inferior derecha, independientemente del movimiento. Verificar que cambie el color en una misma fila y en una misma columna, también durante la animación. Con `ttfx` en PATH, la galería, F2, el modo automático y `--launcher-effect` incorporan los efectos de `ttfx --help` (37 en 0.5.1). Sin el ejecutable se mantienen los siete propios. `omarchy.json` aporta las paletas independientemente del motor. Ejemplo directo desde la skill, `node scripts/launcher/demo.mjs --launcher-effect matrix --auto`. El adaptador entrega solo texto y colores SGR. Muestrea un ciclo de hasta 300 cuadros dentro de 12 MiB y 750 ms de generación, también para efectos que dependen del reloj. Si no obtiene un cuadro válido, conserva el nombre quieto.

## 2. Elegir el efecto: la galería

**Una sola vez por proyecto**, cuando la skill arma su primer lanzador. Con el efecto ya elegido (una constante `PROJECT_LAUNCHER_EFFECT` en el proyecto), no se vuelve a abrir salvo que la persona pida cambiarlo.

1. Fijar antes el carácter del proyecto (paso 3 del flujo de la skill) y escribir sus colores en un JSON temporal: `gradientFrom`, `gradientTo`, `highlight`, `accent` y `muted` como `[r, g, b]`, y `ember` como tres colores. Así la galería muestra los efectos con la paleta real, no con la de ejemplo.
2. Pedirle a la persona que la abra en su terminal, porque necesita una terminal interactiva y la elección es suya. Desde un agente, darle el comando listo en un bloque para copiar:
   ```powershell
   node <skill>/scripts/launcher/gallery.mjs --name release-status --version 2.3.0 --description "Publica los servicios del monorepo." --theme <tema.json> --output <elección.json>
   ```
   Enter pasa al siguiente efecto, `m` abre el menú y `/` busca por nombre (Esc limpia, Enter reproduce), `f` marca favoritos y `e` elige.
3. Leer `<elección.json>` (`{"effect": "brasas"}`) y dejar el efecto como constante del proyecto, junto a los colores. Salida con código 1 = salió sin elegir: preguntar si se queda `brillo`, el de los kits.
4. Si la persona no puede abrirla (CI, sesión sin terminal, no está), usar `brillo` y decirlo en el cierre, con el comando para elegir después.

Sin terminal interactiva la galería sale con código 2 y un error claro. No simularla ni elegir por la persona.

## 3. Tamaño y ancho

- **El lanzador de arranque queda en 2 filas** (la regla «Dos filas, no más» de terminal.md): va arriba de los pasos y uno más grande los empuja fuera de la pantalla. Con un efecto de esta referencia, pasar `requestedSize: 1, compact: true` a `fittingCanvas`: `compact` saca las filas de margen de partículas, que si no suman 2 o 4 filas según el efecto.
- **El encabezado fijo mide la ventana al abrir y al redimensionar.** Con espacio y glifos disponibles, usa el mosaico de seis puntos por celda de `display-font.json`. En los demás casos escala la máscara 5×7 hasta 180 columnas y un tercio del alto para el dibujo. Si falta espacio vuelve a la fuente compacta del lanzador. Si tampoco entra, usa el alias opcional `shortName` o `short_name` sin cambiar el comando ni su configuración. La misma máscara alimenta los efectos propios, la pausa y los de Omarchy. Probar nombres cortos y largos al achicar y agrandar con una pregunta activa.
- **Si el margen de partículas no entra**, `fittingCanvas` lo saca antes de bajar de tamaño; si ni el tamaño 1 entra, devuelve `null` y va la línea de texto del lanzador.
- **Mismo lienzo para todos los efectos** (`uniformSize: true`, también en la galería): el encabezado fijo usa `compact: true` para reservar el espacio que indica el contrato de la leyenda. Conserva el margen horizontal común y la galería conserva también el vertical, así el wordmark no se mueve al cambiar de efecto, ni de alto ni de costado, y los pasos de abajo no saltan.

## 4. Encabezado fijo y F2

- **F2 / Shift+F2** recorren los efectos. **F4 / Shift+F4** cambian la paleta del nombre sin tocar los colores de estados y preguntas. Ambas elecciones detienen la rotación. F2, F3, F4, los recorridos inversos y Enter en los modales guardan juntos el efecto, el modo y la paleta. F5 solo pausa la sesión.
- **F5** deja el nombre quieto y pausa la rotación. F5 reanuda el modo anterior. Elegir un efecto, una paleta o cambiar de modo también reanuda el movimiento. El teclado y la pregunta siguen activos en pausa.
- **F3** alterna manual y automático. El modo inicial es manual. Para empezar en automático pasar `automatic: true` en Node o `automatic=True` en Python (en las demos, `--auto`). El modo automático avanza un efecto y una paleta cada 12 segundos de encabezado visible, sin escrituras de configuración. El ciclo incluye el tema del proyecto y las 24 paletas de Omarchy 4.0.0.alpha instaladas al preparar el catálogo. `omarchy.json` contiene, en orden, accent, cyan, green, yellow, red y magenta de cada `themes/*/colors.toml`. Son combinaciones del lanzador, no una dependencia del salvapantallas de Omarchy.
- **Parpadeo.** El módulo omite filas idénticas, sobrescribe antes de limpiar el sobrante y agrupa cada actualización en una escritura sincronizada (DEC 2026). Probar también en terminales que ignoran esa secuencia. No envolver cada cuadro en otro borrado ni agregar otro temporizador.

Para scripts largos, de varios pasos o con preguntas en el medio, donde el brillo de la espera de arranque se corta enseguida. El encabezado queda arriba, animado toda la corrida, y el resto de la salida hace scroll debajo (`ESC[top;bottomr`).

- **Solo con TTY, color de 24 bits y animación posible.** `pin()` lo comprueba solo (`canPinHeader`: sin `NO_COLOR`, sin `TERM=dumb`, fuera de CI y con `getColorDepth()` de 24) y devuelve `false` si falta algo. Sin eso, el lanzador de siempre, en texto o en bloques quietos.
- **Solo si hay lugar**: con menos de `MINIMUM_SCROLL_ROWS` (8) filas libres debajo, `pin()` devuelve `false` sin tocar la terminal, y el script sigue con el lanzador normal. El teclado arranca igual: es el único lector de las preguntas, y sin encabezado fijo F2 no hace nada. Igual queda atento al tamaño de la ventana y aparece solo en cuanto entra.
- **Corre en la pantalla alternativa**, como vim o htop (`ESC[?1049h`): la terminal no reacomoda ni manda al historial lo que el encabezado dibujó. Al soltarlo (`unpin()`) vuelve a la pantalla normal y deja ahí el encabezado quieto (si entra a lo ancho) y las líneas que se escribieron, para que el historial conserve la corrida. ConPTY de Windows no le pasa la pantalla alternativa a la terminal que lo aloja: ahí lo que evita el parpadeo es el redibujo de abajo.
- **Sigue a la ventana mientras se redimensiona.** En cada cambio (Node escucha `resize`; Python mide el tamaño en el hilo de la animación) redibuja todo en una sola escritura sincronizada (`ESC[?2026h` … `ESC[?2026l`), sin borrar la pantalla entera (`ESC[2J` en ConPTY deja la pantalla en blanco en medio del arrastre): las filas del encabezado se sobrescriben y al final se borra lo que sobra. Redibuja el encabezado al tamaño más grande que entra, debajo las últimas líneas fijas y el bloque vivo. Mientras se arrastra el borde redibuja enseguida, cada `RESIZE_REDRAW_MS` (10 ms) como mucho, porque la terminal ya partió o unió las filas viejas, y una vez más cuando el tamaño queda quieto `RESIZE_SETTLE_MS` (70 ms). Las filas del encabezado van sin espacios al final, así la terminal tiene menos filas que partir al achicar.
- **Si deja de entrar, queda en pausa, no se suelta.** Sin lugar, se dibujan solo las líneas y el bloque vivo, sin región de scroll; al volver a agrandar, el encabezado reaparece. Solo `unpin()` lo suelta para siempre.
- **Lo de debajo se escribe con `print` y `live`**, para que el redibujo lo pueda reponer: `print(texto)` agrega líneas fijas (se guardan las últimas `TRANSCRIPT_MAXIMUM_LINES`, 1000) y `live(líneas)` reemplaza el bloque que cambia (la pregunta con su leyenda, el spinner), borrándolo por filas físicas aunque una línea larga ocupe dos. `live([])` lo vacía. `write(texto)` escribe crudo y no se repone: solo para secuencias de control.
- **Orden y estilo obligatorios.** Aplicar el [contrato del encabezado fijo](../../../tools/cli-audit/README.md#contrato-del-encabezado-fijo). En macOS usar los ocho equivalentes con Control del contrato. Conservar todas las secuencias de cada acción de `header.shortcuts`. Para Ctrl+F2 y Ctrl+F4 usar `createLauncher` o `create_launcher`. Si el lector es propio, pasar cada tecla tras Ctrl+C y antes de los atajos a `header.handlePickerKey(sequence)` o `header.handle_picker_key(sequence)`. Si devuelve verdadero, la lista consumió esa tecla. Los atajos del encabezado se anuncian solo arriba.
- **La elección se guarda** en la configuración del usuario (`%APPDATA%`, `~/Library/Application Support` o `$XDG_CONFIG_HOME`, en `<herramienta>/launcher.json`, con escritura atómica) y la próxima corrida arranca con ella. Orden para elegir el efecto de una corrida (`resolveEffect`): el flag `--launcher-effect`, después lo guardado y después el del proyecto. Un archivo roto avisa en una línea y sigue con el del proyecto.
- **F2 anda en todo momento, también mientras se responde una pregunta**, porque el script usa una sola sesión de teclado: modo crudo una vez, un solo lector, y las preguntas dibujadas con ese mismo lector (`keyboard.mjs`). Nunca apagar el modo crudo para preguntar con `readline`: en Node sobre Windows, stdin deja de entregar teclas después (interactive-cli-design, plugin golfo-cli, `references/native-prompts.md` → «Teclas globales: una sola sesión de teclado»).
- **Al terminar, en un error o con Ctrl+C**, `unpin()` deja el degradé quieto, devuelve el scroll normal y el cursor. Llamarlo desde el mismo `restoreTerminal` que apaga el teclado.

## 5. Usar los módulos en un CLI de Node

```js
import { createTheme } from './console/effects.mjs';
import { createKeyboard } from './console/keyboard.mjs';
import { createLauncher, launcherConfigFile } from './console/pinned-header.mjs';

const PROJECT_LAUNCHER_EFFECT = 'brasas'; // el que se eligió en la galería
const THEME = createTheme({ gradientFrom: [255, 170, 90], gradientTo: [230, 80, 120], accent: [255, 170, 90] });

const configFile = launcherConfigFile('release-status', { overrideDirectory: process.env.RELEASE_STATUS_CONFIG_DIR });
const keyboard = createKeyboard({ onInterrupt: interrupt });
const header = createLauncher({ keyboard, name: 'release-status', version, description, configFile,
  theme: THEME, projectEffect: PROJECT_LAUNCHER_EFFECT, requested: options.launcherEffect, onWarning: warn });

function restoreTerminal() {
  keyboard.stop();
  header.unpin();
}

// Sin encabezado fijo, el lanzador de siempre (scripts/terminal/kit.mjs): renderLauncher solo arma las líneas.
if (!header.pin()) ui.stream.write(`${renderLauncher(ui, tool).lines.join('\n')}\n`);
keyboard.start(); // siempre: es el único lector de las preguntas, haya o no encabezado fijo
// ... cada pregunta se registra con keyboard.setActivePrompt({ onKey }) y se dibuja con el mismo lector
```

`demo.mjs` tiene una lista y una confirmación dibujadas así, para copiar.

## 6. Usar los módulos en un CLI de Python

El mismo armado con los `.py`, en snake_case. `header.shortcuts` es una lista de diccionarios con `keys` y `action`, y `create_theme` recibe las mismas claves que en Node:

```python
import os

from effects import create_theme
from keyboard import create_keyboard
from pinned_header import create_launcher, launcher_config_file

PROJECT_LAUNCHER_EFFECT = "brasas"  # el que se eligió en la galería
THEME = create_theme({"gradientFrom": (255, 170, 90), "gradientTo": (230, 80, 120), "accent": (255, 170, 90)})

config_file = launcher_config_file("release-status", override_directory=os.environ.get("RELEASE_STATUS_CONFIG_DIR"))
keyboard = create_keyboard(on_interrupt=interrupt)
header = create_launcher(keyboard, "release-status", version, description, PROJECT_LAUNCHER_EFFECT,
                         requested=options.get("launcher-effect"), config_file=config_file, theme=THEME, on_warning=warn)


def restore_terminal():
    keyboard.stop()
    header.unpin()


# Sin encabezado fijo, el lanzador de siempre (scripts/terminal/kit.py): render_launcher solo arma las líneas.
if not header.pin():
    ui.stream.write("\n".join(render_launcher(ui, name, version, description).lines) + "\n")
keyboard.start()  # siempre: es el único lector de las preguntas, haya o no encabezado fijo
# ... cada pregunta se registra con keyboard.set_active_prompt(prompt) y se dibuja con el mismo lector
```

`demo.py` tiene la misma lista y la misma confirmación, para copiar.

## 7. Otros lenguajes

Los kits de PowerShell y bash de terminal.md traen el brillo; para otro efecto ahí, portar solo el elegido desde `effects.mjs` (su `frame` y el lienzo de medios bloques) a la función de brillo del kit, con su mismo contrato de espera. En esos dos, el encabezado fijo y F2 no están: el efecto se cambia con el flag `--launcher-effect`.

## 8. Verificar

- `pnpm run test:vivid-launcher` corre los tests de tamaños, efectos, teclado, encabezado fijo y galería, y la paridad Node ↔ Python del encabezado (`tests/launcher-parity.test.mjs`: los mismos pasos tienen que escribir los mismos bytes; `LAUNCHER_PYTHON` elige el Python, la CI prueba el 3.9).
- En una pseudoconsola real (ConPTY en Windows, `script` o un PTY en Linux y macOS), correr `demo.mjs --fast` y apretar F2 durante un paso, en la lista, partido en dos lecturas (`ESC O` y después `Q`) y en la confirmación: las cuatro tienen que cambiar el efecto y el script tiene que terminar con código 0.
- Sin flags y luego con `--auto`, probar F3 sobre la lista, F4 con la confirmación abierta y la vuelta a manual. Con 10 filas, `pin()` no fija el encabezado y el script sigue igual; al agrandar la ventana, el encabezado aparece.
- Achicar la ventana hasta que el encabezado no entre y volver a agrandarla, también arrastrando rápido el borde: el encabezado vuelve, sin restos de filas partidas, con las últimas líneas y la pregunta en su lugar.
- Con `NO_COLOR`, un pipe o sin TTY: una línea de texto, sin escapes, sin animación ni F2.
