# Lanzador: efectos, galería y encabezado fijo

Usá este encabezado en sesiones, tareas con pasos y ayudas. Los informes y comandos breves llevan un renglón. El [contrato compartido](../../../tools/cli-audit/README.md#contrato-del-encabezado-fijo) define los controles y la degradación por stream. Para las preguntas de `interactive-cli-design`, conservá el encabezado integrado en la sesión de prompts.

## Índice

1. [Los scripts](#1-los-scripts)
2. [Elegir el efecto: la galería](#2-elegir-el-efecto-la-galería)
3. [Tamaño y ancho](#3-tamaño-y-ancho)
4. [Encabezado fijo y sus selectores](#4-encabezado-fijo-y-sus-selectores)
5. [Usar los módulos en un CLI de Node](#5-usar-los-módulos-en-un-cli-de-node)
6. [Usar los módulos en un CLI de Python](#6-usar-los-módulos-en-un-cli-de-python)
7. [Otros lenguajes](#7-otros-lenguajes)
8. [Verificar](#8-verificar)

## 1. Los scripts

`scripts/launcher/` trae el lanzador ya resuelto, en Node y en Python (3.9 o más nuevo), sin dependencias obligatorias y con la misma salida byte a byte: cada `.mjs` tiene su `.py` (`pinned-header.mjs` → `pinned_header.py`), más `console.py` con lo que en Node da el runtime (`parse_arguments` con las reglas y los errores de `util.parseArgs`, `prepare_output` con UTF-8 y VT en la consola de Windows, `is_terminal`). El ancho visible, el color y el modo agente están en el kit de terminal (`scripts/terminal/kit.mjs` y `kit.py`). Se usan como módulos, no se reescriben: la forma de leer el teclado, el redibujo y la degradación ya están probados en una pseudoconsola real.

| Archivo | Para qué |
|---|---|
| `effects.mjs` | Título en medios bloques, `fittingCanvas` para ajustar el tamaño, `LAUNCHER_EFFECTS` y `createTheme` para los colores del proyecto |
| `header-motion.mjs` | Animaciones configuradas en `header-motion.json` |
| `header-canvas.mjs` | Fuentes del título de `display-font.json` y escalado según el espacio disponible |
| `header-palette.mjs` | Editor y degradados de `palettes.json` y `omarchy.json` |
| `header-colors.mjs` | Ajusta cada paleta al [fondo claro u oscuro](../../../tools/terminal-ui/README.md#fondo-claro-u-oscuro) para que se lea con cualquier efecto y fuente |
| `screensaver.mjs` | Adaptador opcional de [ttfx](https://github.com/omacom/ttfx). Descubre el catálogo local y devuelve cuadros, sin entregar el control de la terminal al proceso hijo |
| `gallery.mjs` | La galería interactiva para elegir el efecto del proyecto. `gallery-views.mjs` contiene el menú, el reproductor y el resumen |
| `terminal-ui.mjs`, `terminal-text.mjs`, `terminal-controls.mjs`, `terminal-time.mjs`, `time-units.json`, `terminal-page.mjs`, `terminal-env.mjs`, `terminal-keyboard.mjs`, `header-controls.json` y `terminal-reports.mjs` | [Biblioteca declarativa](../../../tools/terminal-ui/README.md). Los módulos de Python usan guion bajo y extensión `.py` |
| `launcher-ui.mjs` | Tema, leyenda, avisos y composición del encabezado |
| `live-session.mjs` | `createLiveSession` o `LiveSession` comparten lector, preguntas y pasos. `printPage` o `print_page` sirve para una ayuda o un informe breve |
| `keyboard.mjs` | Una sola sesión de teclado: modo crudo una vez, teclas completas aunque lleguen partidas, Ctrl+C al corte y atajos globales |
| `picker.mjs` | Selector con filtro, vista previa y leyenda de atajos (en Python, `picker.py`) |
| `display-font.json` | Fuentes del título compartidas por Node y Python |
| `pinned-header.mjs` | El encabezado fijo arriba, animado toda la corrida, con Ctrl+E, Ctrl+P y Ctrl+F y la elección guardada |
| `demo.mjs` | El ejemplo completo para copiar: encabezado fijo, una lista, una confirmación y pasos con spinner. Con `--time` muestra el [selector de tiempo](../../../tools/terminal-ui/README.md#selector-de-tiempo) |

**Integración mínima para otro proyecto.** Desde la raíz de la skill, instalar una sola vez el conjunto del lenguaje. El instalador imprime JSON y admite `--dry-run`. Si ya hay una copia, ponela al día con [`kit.py update`](../../../tools/cli-audit/README.md#la-copia-del-kit), que no pisa los módulos modificados.

```bash
python3 scripts/launcher/install-launcher.py node /ruta/proyecto/src/console
python3 scripts/launcher/install-launcher.py python /ruta/proyecto/launcher
```

Usar `createLauncher` o `create_launcher` con el lector del proyecto si acepta `addShortcuts` o `add_shortcuts`. Para un lector diferente, usar `createPinnedHeader` o `create_pinned_header` y adaptar `header.shortcuts` una sola vez. Para dibujar solo un efecto, `fittingCanvas` y `createAnimation` de `effects.mjs` (snake_case en Python) devuelven un lienzo y un objeto con `frame(ms)`. No requieren teclado.

**Salvapantallas de Omarchy.** El degradado del texto debe ir de la esquina superior izquierda a la inferior derecha, independientemente del movimiento. Verificar que cambie el color en una misma fila y en una misma columna, también durante la animación. Con `ttfx` en PATH, la galería, Ctrl+E, el modo automático y `--launcher-effect` incorporan los efectos de `ttfx --help` (37 en 0.5.1). Sin `ttfx` siguen disponibles todos los efectos integrados de `LAUNCHER_EFFECTS`. `omarchy.json` aporta las paletas independientemente del motor. Ejemplo directo desde la skill, `node scripts/launcher/demo.mjs --launcher-effect matrix --auto`. El adaptador entrega solo texto y colores SGR. Muestrea un ciclo de hasta 300 cuadros dentro de 12 MiB y 750 ms de generación, también para efectos que dependen del reloj. Si no obtiene un cuadro válido, conserva el nombre quieto.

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

La galería requiere entrada y salida interactivas con color. Sin TTY, con `NO_COLOR` activo, `TERM=dumb` o `FORCE_COLOR=0`, explica el requisito en texto plano y sale con código 2. La demo devuelve 0 con una descripción estática. No simularla ni elegir por la persona.

## 3. Tamaño y ancho

- **En las salidas inmediatas**, `printPage` y `print_page` escriben un renglón de presentación y el contenido. En una ayuda, `fixedHeader: true` o `fixed_header=True` usan el encabezado fijo adaptable y lo liberan sin esperar a que se complete un cuadro de animación.
- **El encabezado fijo mide la ventana al abrir y al redimensionar.** En la fuente original, con espacio y glifos disponibles, usa el mosaico de seis puntos por celda de `display-font.json`. En los demás casos escala la máscara 5×7 hasta 180 columnas y un tercio del alto para el dibujo. Si falta espacio vuelve a la fuente compacta del lanzador. Si tampoco entra, usa el alias opcional `shortName` o `short_name` sin cambiar el comando ni su configuración. La misma máscara alimenta los efectos propios, la pausa y los de Omarchy. Probar nombres cortos y largos al achicar y agrandar con una pregunta activa.
- **Si el margen de partículas no entra**, `fittingCanvas` lo saca antes de bajar de tamaño; si ni el tamaño 1 entra, devuelve `null` y va la línea de texto del lanzador.
- **Mismo lienzo para todos los efectos** (`uniformSize: true`, también en la galería): el encabezado fijo usa `compact: true` para reservar el espacio que indica el contrato de la leyenda. Conserva el margen horizontal común y la galería conserva también el vertical, así el wordmark no se mueve al cambiar de efecto, ni de alto ni de costado, y los pasos de abajo no saltan.

## 4. Encabezado fijo y sus selectores

- Ctrl+E abre efectos, Ctrl+P paletas y Ctrl+F fuentes. Enter guarda la elección en modo manual. Esc cancela sin persistir. El encabezado admite inicio automático con `automatic: true` o `automatic=True` (`--auto` en la demo). La rotación cada 12 segundos cambia el efecto y la paleta. Conserva la fuente y las preferencias guardadas.
- **Estilo inicial y paleta personalizada.** Para `font`, `effect` y `palette`, seguí el [estilo del encabezado](../../../tools/terminal-ui/README.md#estilo-del-encabezado). En Ctrl+P, Tab permite editar los colores. Probá los tres selectores durante una edición y tras reiniciar la herramienta.
- **Parpadeo.** El módulo omite filas idénticas, sobrescribe antes de limpiar el sobrante y agrupa cada actualización en una escritura sincronizada (DEC 2026). Probar también en terminales que ignoran esa secuencia. No envolver cada cuadro en otro borrado ni agregar otro temporizador.

El encabezado queda arriba toda la corrida y el contenido se desplaza debajo (`ESC[top;bottomr`). En una salida inmediata no agregues esperas para mostrarlo.

- **Solo con TTY, color de 24 bits y animación posible.** `pin()` lo comprueba solo (`canPinHeader`: sin `NO_COLOR`, sin `TERM=dumb`, fuera de CI y con `getColorDepth()` de 24) y devuelve `false` si falta algo. Sin eso, el lanzador de siempre, en texto o en bloques quietos.
- **Solo si hay lugar**: si faltan filas libres para el contenido (`MINIMUM_SCROLL_ROWS` por defecto, `minimumScrollRows` o `minimum_scroll_rows` para una vista que requiere más), `pin()` devuelve `false` sin tocar la terminal, y el script sigue con el lanzador normal. El teclado arranca igual: es el único lector de las preguntas, y los atajos del encabezado quedan inactivos mientras no se vea. Igual queda atento al tamaño de la ventana y aparece solo en cuanto entra.
- **Corre en la pantalla alternativa**, como vim o htop (`ESC[?1049h`): la terminal no reacomoda ni manda al historial lo que el encabezado dibujó. Al soltarlo (`unpin()`) vuelve a la pantalla normal y deja ahí el encabezado quieto (si entra a lo ancho) y las líneas que se escribieron, para que el historial conserve la corrida. ConPTY de Windows no le pasa la pantalla alternativa a la terminal que lo aloja: ahí lo que evita el parpadeo es el redibujo de abajo.
- **Sigue a la ventana mientras se redimensiona.** En cada cambio (Node escucha `resize`; Python mide el tamaño en el hilo de la animación) redibuja todo en una sola escritura sincronizada (`ESC[?2026h` … `ESC[?2026l`), sin borrar la pantalla entera (`ESC[2J` en ConPTY deja la pantalla en blanco en medio del arrastre): las filas del encabezado se sobrescriben y al final se borra lo que sobra. Redibuja el encabezado al tamaño más grande que entra, debajo las últimas líneas fijas y el bloque vivo. Mientras se arrastra el borde redibuja enseguida, cada `RESIZE_REDRAW_MS` (10 ms) como mucho, porque la terminal ya partió o unió las filas viejas, y una vez más cuando el tamaño queda quieto `RESIZE_SETTLE_MS` (70 ms). Las filas del encabezado van sin espacios al final, así la terminal tiene menos filas que partir al achicar.
- **Si deja de entrar, queda en pausa, no se suelta.** Sin lugar, se dibujan solo las líneas y el bloque vivo, sin región de scroll; al volver a agrandar, el encabezado reaparece. Solo `unpin()` lo suelta para siempre.
- **Lo de debajo se escribe con `print` y `live`**, para que el redibujo lo pueda reponer: `print(texto)` agrega líneas fijas (se guardan las últimas `TRANSCRIPT_MAXIMUM_LINES`, 1000) y `live(líneas)` reemplaza el bloque que cambia (la pregunta con su leyenda, el spinner), borrándolo por filas físicas aunque una línea larga ocupe dos. `live([])` lo vacía. `write(texto)` escribe crudo y no se repone: solo para secuencias de control.
- **Orden y estilo obligatorios.** Aplicar el [contrato del encabezado fijo](../../../tools/cli-audit/README.md#contrato-del-encabezado-fijo). Conservar todas las secuencias de cada acción de `header.shortcuts`. Para Ctrl+E, Ctrl+P y Ctrl+F usar `createLauncher` o `create_launcher`. Si el lector es propio, pasar cada tecla tras Ctrl+C y antes de los atajos a `header.handlePickerKey(sequence)` o `header.handle_picker_key(sequence)`. Si devuelve verdadero, la lista consumió esa tecla. Los atajos del encabezado se anuncian solo arriba.
- **La elección se guarda** en la configuración del usuario (`%APPDATA%`, `~/Library/Application Support` o `$XDG_CONFIG_HOME`, en `<herramienta>/launcher.json`, con escritura atómica) y la próxima corrida arranca con ella. Orden para elegir el efecto de una corrida (`resolveEffect`): el flag `--launcher-effect`, después lo guardado y después el del proyecto. Un archivo roto avisa en una línea y sigue con el del proyecto.
- **Cada selector anda en todo momento, también mientras se responde una pregunta**, porque el script usa una sola sesión de teclado: modo crudo una vez, un solo lector, y las preguntas dibujadas con ese mismo lector (`keyboard.mjs`). Nunca apagar el modo crudo para preguntar con `readline`: en Node sobre Windows, stdin deja de entregar teclas después (interactive-cli-design, plugin golfo-cli, `references/native-prompts.md` → «Teclas globales: una sola sesión de teclado»).
- **Al terminar, en un error o con Ctrl+C**, `unpin()` deja el degradé quieto, devuelve el scroll normal y el cursor. Llamarlo desde el mismo `restoreTerminal` que apaga el teclado.

## 5. Usar los módulos en un CLI de Node

Ejecutá este ejemplo desde la carpeta instalada. El encabezado administra el cursor y la zona de scroll. El teclado se inicia una sola vez. `session.print` deja contenido fijo y `session.live` registra el componente para que se mida de nuevo al cambiar el ancho.

```js
import { createTheme } from './effects.mjs';
import { createKeyboard } from './keyboard.mjs';
import { launcherUI } from './launcher-ui.mjs';
import { createLiveSession, exitAfterOutput } from './live-session.mjs';
import { createLauncher, launcherConfigFile } from './pinned-header.mjs';
import { isAgentSession } from './terminal-env.mjs';
import { AppTitle, createTerminalUI, Notice } from './terminal-ui.mjs';

const theme = createTheme({ gradientFrom: [255, 170, 90], gradientTo: [230, 80, 120] });
const plain = createTerminalUI();
const keyboard = createKeyboard({ onInterrupt() { restore(); exitAfterOutput(130); } });
const header = createLauncher({
  keyboard, name: 'deploy', version: '2.4', description: 'Revisa la publicación.', theme,
  configFile: launcherConfigFile('deploy', { overrideDirectory: process.env.DEPLOY_CONFIG_DIR }),
  projectEffect: 'brasas', onWarning: message => console.error(plain.text(Notice(message))),
});
function restore() {
  keyboard.stop();
  header.unpin();
}
try {
  if (isAgentSession('deploy')) {
    console.log('Revisión');
  } else if (process.stdin.isTTY && header.pin()) {
    const session = createLiveSession({ header, keyboard, ui: launcherUI(theme), columns: () => process.stdout.columns || 80 });
    keyboard.start();
    session.print(Notice('Revisión'));
    await session.confirm('¿Continuar?');
  } else {
    console.log(plain.text(AppTitle('deploy', '2.4')));
  }
} finally {
  restore();
}
```

## 6. Usar los módulos en un CLI de Python

La misma vista en Python. La interrupción puede llegar en el hilo de teclado. Restaurá la terminal antes de terminar el proceso.

```python
import os
import shutil
import sys
from effects import create_theme
from keyboard import create_keyboard
from launcher_ui import launcher_ui
from live_session import LiveSession
from pinned_header import create_launcher, launcher_config_file
from terminal_env import is_agent_session
from terminal_ui import AppTitle, Notice, TerminalUI

def restore():
    keyboard.stop()
    header.unpin()

def interrupt():
    restore()
    sys.stdout.flush()
    os._exit(130)

theme = create_theme({"gradientFrom": (255, 170, 90), "gradientTo": (230, 80, 120)})
plain = TerminalUI()
keyboard = create_keyboard(on_interrupt=interrupt)
config = launcher_config_file("deploy", override_directory=os.environ.get("DEPLOY_CONFIG_DIR"))
header = create_launcher(keyboard, "deploy", "2.4", "Revisa la publicación.", theme=theme,
                         config_file=config, project_effect="brasas",
                         on_warning=lambda message: print(plain.text(Notice(message)), file=sys.stderr))
try:
    if is_agent_session('deploy'):
        print('Revisión')
    elif sys.stdin.isatty() and header.pin():
        session = LiveSession(header, keyboard, launcher_ui(theme), lambda: shutil.get_terminal_size().columns)
        keyboard.start()
        session.print(Notice("Revisión"))
        session.confirm("¿Continuar?")
    else:
        print(plain.text(AppTitle("deploy", "2.4")))
finally:
    restore()
```

Si el proyecto admite `--launcher-effect`, pasá su valor a `requested` al crear el lanzador. Para elegir entre modos de entrada y responder sin encabezado, mirá `demo.mjs` y `demo.py`. Ambos usan `session.select`, `session.confirm`, `session.step` y `session.ask` para preguntas propias. Para probar `session.time` ejecutá `node scripts/launcher/demo.mjs --time` o `python3 scripts/launcher/demo.py --time` desde la carpeta de la skill.

## 7. Otros lenguajes

El mismo contrato rige para otros lenguajes. Los fragmentos de PowerShell y bash en `terminal.md` solo incluyen la presentación estática y el brillo de inicio. Integrá el encabezado fijo con el lector de la aplicación, siguiendo `pin`, `live`, `print`, los tres selectores y `unpin`. Comprobalo en la PTY del lenguaje elegido.

## 8. Verificar

- `pnpm run test:vivid-launcher` corre los tests de tamaños, efectos, teclado, encabezado fijo y galería, y la paridad Node ↔ Python del encabezado (`tests/launcher-parity.test.mjs`: los mismos pasos tienen que escribir los mismos bytes; `LAUNCHER_PYTHON` elige el Python, la CI prueba el 3.9).
- En PTY probar los tres atajos en listas y texto, con leyenda de una y tres filas. Abrir, filtrar, previsualizar y cancelar o aceptar. Verificar una fila antes de versión y recuperación del borrador aun tras redimensionar. Repetir con `--auto` y poco alto.
- Achicar la ventana hasta que el encabezado no entre y volver a agrandarla, también arrastrando rápido el borde: el encabezado vuelve, sin restos de filas partidas, con las últimas líneas y la pregunta en su lugar.
- Con `NO_COLOR`, un pipe o sin TTY: una línea de texto, sin escapes, animación ni atajos del encabezado.
