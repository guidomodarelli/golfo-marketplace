# Lanzador: efectos, galería y encabezado fijo

Cargar esta referencia al armar el primer lanzador de un proyecto, al cambiar su efecto o al sumar un encabezado fijo a un script largo. Lo básico del lanzador (el wordmark de 2 filas, la línea de meta, cuándo baja a una línea, el brillo de la espera de arranque y los kits de los cuatro lenguajes) vive en [terminal.md](terminal.md#2-anatomía-de-una-corrida); acá está lo que se suma encima.

## Índice

1. [Los scripts](#1-los-scripts)
2. [Elegir el efecto: la galería](#2-elegir-el-efecto-la-galería)
3. [Tamaño y ancho](#3-tamaño-y-ancho)
4. [Encabezado fijo y F2](#4-encabezado-fijo-y-f2)
5. [Usar los módulos en un CLI de Node](#5-usar-los-módulos-en-un-cli-de-node)
6. [Otros lenguajes](#6-otros-lenguajes)
7. [Verificar](#7-verificar)

## 1. Los scripts

`scripts/launcher/` trae el lanzador ya resuelto, en Node y sin dependencias. Se usan como módulos, no se reescriben: la forma de leer el teclado, el redibujo y la degradación ya están probados en una pseudoconsola real.

| Archivo | Para qué |
|---|---|
| `effects.mjs` | Wordmark en medios bloques, `fittingCanvas` (el tamaño que entra) y los siete efectos: `chispas`, `brasas`, `estrellas`, `aparicion`, `escaner`, `ola` y `brillo` (el de los kits). `createTheme` toma los colores del proyecto |
| `gallery.mjs` | La galería interactiva para elegir el efecto del proyecto |
| `keyboard.mjs` | Una sola sesión de teclado: modo crudo una vez, teclas completas aunque lleguen partidas, Ctrl+C al corte y atajos globales |
| `pinned-header.mjs` | El encabezado fijo arriba, animado toda la corrida, con F2 y Shift+F2 y la elección guardada |
| `demo.mjs` | El ejemplo completo para copiar: encabezado fijo, una lista, una confirmación y pasos con spinner |

La carpeta de la skill puede estar instalada en una caché de solo lectura: los scripts nunca escriben al lado suyo. Para usarlos en un proyecto, copiar `effects.mjs`, `keyboard.mjs` y `pinned-header.mjs` a la carpeta de helpers de consola del proyecto, sin cambiarles la lógica.

## 2. Elegir el efecto: la galería

**Una sola vez por proyecto**, cuando la skill arma su primer lanzador. Con el efecto ya elegido (una constante `PROJECT_LAUNCHER_EFFECT` en el proyecto), no se vuelve a abrir salvo que la persona pida cambiarlo.

1. Fijar antes el carácter del proyecto (paso 3 del flujo de la skill) y escribir sus colores en un JSON temporal: `gradientFrom`, `gradientTo`, `highlight`, `accent` y `muted` como `[r, g, b]`, y `ember` como tres colores. Así la galería muestra los efectos con la paleta real, no con la de ejemplo.
2. Pedirle a la persona que la abra en su terminal, porque necesita una terminal interactiva y la elección es suya. Desde un agente, darle el comando listo en un bloque para copiar:
   ```powershell
   node <skill>/scripts/launcher/gallery.mjs --name release-status --version 2.3.0 --description "Publica los servicios del monorepo." --theme <tema.json> --output <elección.json>
   ```
   Enter pasa al siguiente efecto, `m` abre el menú para volver a cualquiera, `f` marca favoritos y `e` elige.
3. Leer `<elección.json>` (`{"effect": "brasas"}`) y dejar el efecto como constante del proyecto, junto a los colores. Salida con código 1 = salió sin elegir: preguntar si se queda `brillo`, el de los kits.
4. Si la persona no puede abrirla (CI, sesión sin terminal, no está), usar `brillo` y decirlo en el cierre, con el comando para elegir después.

Sin terminal interactiva la galería sale con código 2 y un error claro. No simularla ni elegir por la persona.

## 3. Tamaño y ancho

- **El lanzador de arranque queda en 2 filas** (la regla «Dos filas, no más» de terminal.md): va arriba de los pasos y uno más grande los empuja fuera de la pantalla. Con un efecto de esta referencia, pasar `requestedSize: 1, compact: true` a `fittingCanvas`: `compact` saca las filas de margen de partículas, que si no suman 2 o 4 filas según el efecto.
- **El encabezado fijo crece con la ventana**: usa el ancho de la terminal con tope de 120 columnas (`MAXIMUM_HEADER_COLUMNS`) y el tamaño más grande que entra, hasta 3. Debajo de 80 columnas queda en tamaño 1. Puede crecer porque no empuja nada: los pasos corren en la región de abajo.
- **Si el margen de partículas no entra**, `fittingCanvas` lo saca antes de bajar de tamaño; si ni el tamaño 1 entra, devuelve `null` y va la línea de texto del lanzador.
- **Mismo alto para todos los efectos** (`uniformRows: true`) en el encabezado fijo: si cambiar de efecto cambiara el alto, los pasos de abajo saltarían.

## 4. Encabezado fijo y F2

Para scripts largos, de varios pasos o con preguntas en el medio, donde el brillo de la espera de arranque se corta enseguida. El encabezado queda arriba, animado toda la corrida, y el resto de la salida hace scroll debajo (`ESC[top;bottomr`).

- **Solo con TTY, color de 24 bits y animación posible.** `pin()` lo comprueba solo (`canPinHeader`: sin `NO_COLOR`, sin `TERM=dumb`, fuera de CI y con `getColorDepth()` de 24) y devuelve `false` si falta algo. Sin eso, el lanzador de siempre, en texto o en bloques quietos.
- **Solo si hay lugar**: con menos de `MINIMUM_SCROLL_ROWS` (8) filas libres debajo, `pin()` devuelve `false` sin tocar la terminal, y el script sigue con el lanzador normal. El teclado arranca igual: es el único lector de las preguntas, y sin encabezado fijo F2 no hace nada. Si la ventana se achica en medio y deja de entrar, se suelta solo; si se agranda, el encabezado no crece, porque pisaría lo que ya está dibujado debajo.
- **F2 pasa al efecto siguiente y Shift+F2 al anterior**, en el orden de la galería. La línea de meta avisa cuál quedó (`✦ brasas · … · guardado`) y el resto del tiempo muestra el chip `F2 cambia el encabezado`. Siempre ocupa una sola fila: en una ventana angosta suelta primero la descripción y después el aviso, porque una línea partida caería en la región de scroll. Cada pregunta suma `F2 encabezado` al final de su leyenda.
- **La elección se guarda** en la configuración del usuario (`%APPDATA%`, `~/Library/Application Support` o `$XDG_CONFIG_HOME`, en `<herramienta>/launcher.json`, con escritura atómica) y la próxima corrida arranca con ella. Orden para elegir el efecto de una corrida (`resolveEffect`): el flag `--launcher-effect`, después lo guardado y después el del proyecto. Un archivo roto avisa en una línea y sigue con el del proyecto.
- **F2 anda en todo momento, también mientras se responde una pregunta**, porque el script usa una sola sesión de teclado: modo crudo una vez, un solo lector, y las preguntas dibujadas con ese mismo lector (`keyboard.mjs`). Nunca apagar el modo crudo para preguntar con `readline`: en Node sobre Windows, stdin deja de entregar teclas después (interactive-cli-design, plugin golfo-cli, `references/native-prompts.md` → «Teclas globales: una sola sesión de teclado»).
- **Al terminar, en un error o con Ctrl+C**, `unpin()` deja el degradé quieto, devuelve el scroll normal y el cursor. Llamarlo desde el mismo `restoreTerminal` que apaga el teclado.

## 5. Usar los módulos en un CLI de Node

```js
import { createTheme } from './console/effects.mjs';
import { createKeyboard } from './console/keyboard.mjs';
import { createPinnedHeader, launcherConfigFile, resolveEffect } from './console/pinned-header.mjs';

const PROJECT_LAUNCHER_EFFECT = 'brasas'; // el que se eligió en la galería
const THEME = createTheme({ gradientFrom: [255, 170, 90], gradientTo: [230, 80, 120], accent: [255, 170, 90] });

const configFile = launcherConfigFile('release-status', { overrideDirectory: process.env.RELEASE_STATUS_CONFIG_DIR });
const effect = resolveEffect({ requested: options.launcherEffect, configFile, projectEffect: PROJECT_LAUNCHER_EFFECT, onWarning: warn });
const header = createPinnedHeader({ name: 'release-status', version, description, effect, configFile, theme: THEME });
const keyboard = createKeyboard({ onInterrupt: interrupt });
for (const { keys, action } of header.shortcuts) keyboard.addShortcuts(keys, action);

function restoreTerminal() {
  keyboard.stop();
  header.unpin();
}

if (!header.pin()) renderLauncher(); // el lanzador de siempre, del kit de terminal.md
keyboard.start(); // siempre: es el único lector de las preguntas, haya o no encabezado fijo
// ... cada pregunta se registra con keyboard.setActivePrompt({ onKey }) y se dibuja con el mismo lector
```

`demo.mjs` tiene una lista y una confirmación dibujadas así, para copiar.

## 6. Otros lenguajes

Los kits de PowerShell, bash y Python de terminal.md traen el brillo. Para otro efecto en esos lenguajes, portar solo el elegido desde `effects.mjs` (su `frame` y el lienzo de medios bloques) a la función de brillo del kit, con su mismo contrato de espera. El encabezado fijo y F2 quedan para Node: en esos lenguajes, el efecto se cambia con el flag `--launcher-effect`.

## 7. Verificar

- `pnpm run test:vivid-launcher` corre los tests de tamaños, efectos, teclado, encabezado fijo y galería.
- En una pseudoconsola real (ConPTY en Windows, `script` o un PTY en Linux y macOS), correr `demo.mjs --fast` y apretar F2 durante un paso, en la lista, partido en dos lecturas (`ESC O` y después `Q`) y en la confirmación: las cuatro tienen que cambiar el efecto y el script tiene que terminar con código 0.
- Con 10 filas, `pin()` no fija el encabezado y el script sigue igual.
- Con `NO_COLOR`, un pipe o sin TTY: una línea de texto, sin escapes, sin animación ni F2.
