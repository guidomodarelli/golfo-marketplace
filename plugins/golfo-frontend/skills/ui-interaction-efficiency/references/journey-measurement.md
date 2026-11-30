# Medir el recorrido de una tarea

Cómo pasar de «se siente engorroso» a un costo con números, antes y después del cambio. Los números sirven para **comparar variantes del mismo recorrido**, no como verdad absoluta: los usuarios nuevos tardan más que el modelo y los expertos menos.

## Contenido

- [Tabla de recorrido](#tabla-de-recorrido)
- [Estimar el tiempo (KLM)](#estimar-el-tiempo-klm)
- [Distancia y tamaño: ley de Fitts](#distancia-y-tamaño-ley-de-fitts)
- [Cantidad de opciones y pasillos](#cantidad-de-opciones-y-pasillos)
- [Medir en el navegador](#medir-en-el-navegador)
- [Cargar el medidor](#cargar-el-medidor)
- [Priorizar](#priorizar)
- [Ejemplo completo](#ejemplo-completo)

## Tabla de recorrido

Un recorrido empieza en el momento en que el usuario decide hacer la tarea y termina cuando la ve hecha. Una fila por paso:

| # | Pantalla o contenedor | Acción | Operadores KLM | Marcas |
|---|---|---|---|---|
| 1 | Productos › diálogo «Nuevo producto» | Clic en «Cerrar» | P B | `pierde-lo-cargado` |
| 2 | Barra lateral | Buscar y elegir «Categorías» | M P B | `sale-del-contexto` |

Marcas, una o varias por paso:

- `ida-y-vuelta`: vuelve a una pantalla por la que ya pasó en la misma tarea.
- `sale-del-contexto`: deja la pantalla o el contenedor donde estaba la tarea principal.
- `pierde-lo-cargado`: descarta lo que el usuario ya había escrito o elegido.
- `reingreso`: tipea o elige algo que el sistema ya tenía.
- `cambio-de-mano`: pasa del teclado al mouse o al revés.

Al pie, el resumen del recorrido: pasos, pantallas distintas, segundos estimados, distancia del puntero (si se midió) y cantidad de cada marca.

## Estimar el tiempo (KLM)

El modelo de pulsaciones (*Keystroke-Level Model*, Card, Moran y Newell) estima cuánto tarda un usuario que ya sabe hacer la tarea, sumando operadores:

| Operador | Qué es | Segundos |
|---|---|---|
| K | Tecla presionada y soltada | 0,28 (usuario promedio; 0,12 un experto en tipeo) |
| P | Apuntar con el mouse a un objetivo | 1,1 (promedio; el real depende de distancia y tamaño, ver Fitts) |
| B | Clic: presionar y soltar el botón | 0,2 |
| H | Llevar la mano del teclado al mouse o al revés | 0,4 |
| M | Prepararse mentalmente: decidir, buscar con la vista, recordar | 1,35 |
| R | Esperar al sistema | El medido |

Poner una M antes de cada paso que empieza una sub-tarea nueva o exige decidir o buscar: elegir de una lista, encontrar un botón que no se tenía a la vista, recordar un valor para tipearlo. No va una M por cada tecla de una palabra ni antes del clic esperado que sigue a la acción anterior (como «Guardar» al terminar el último campo).

Tipear una palabra de n caracteres cuesta n·K, más una H si la mano venía del mouse. Ese es el operador que más crece: por eso el reingreso de datos domina el costo de los recorridos malos.

## Distancia y tamaño: ley de Fitts

El tiempo de apuntar crece con la distancia hasta el objetivo y baja con su tamaño. Para comparar dos variantes alcanza con el **índice de dificultad**:

```text
ID = log2(distancia / tamaño + 1)      (en bits; tamaño = el lado menor del objetivo)
```

Un popover pegado al botón que lo abre y un modal centrado con el mismo control dan, por ejemplo (valores ilustrativos en una ventana de 1280 × 800): botón en (200, 700) y control de 24 px de alto; en el modal, el control queda en (640, 400) → distancia ≈ 532 px, ID ≈ 4,5 bits; en el popover, en (200, 640) → distancia 60 px, ID ≈ 1,8 bits. A eso el modal le suma un objetivo más para cerrar («Listo»).

Consecuencias directas: lo que se usa seguido va cerca de donde está la atención y del último objetivo tocado; los objetivos frecuentes son grandes (botones con ícono y texto, filas enteras clickeables); los bordes y esquinas de la pantalla son objetivos «infinitos» en escritorio porque el puntero se frena ahí; el menú contextual aparece donde está el puntero (distancia casi nula).

## Cantidad de opciones y pasillos

- **Ley de Hick-Hyman**: el tiempo de decidir entre n opciones que hay que leer crece con log2(n + 1). Mostrar todo cuesta; agrupar y ordenar por frecuencia ayuda. Cuando el usuario ya sabe el nombre de lo que busca, escribirlo en un buscador le gana a recorrer cualquier lista.
- **Ley de dirección** (*steering law*): recorrer un pasillo angosto (un submenú que se abre al pasar el mouse) tarda en proporción a su largo dividido su ancho, y un desvío lo cierra. Evitar submenús en cascada por hover, o tolerar el desvío hacia el submenú.

## Medir en el navegador

El medidor [`scripts/interaction-recorder.js`](../scripts/interaction-recorder.js) se evalúa en la página y registra la tarea mientras se recorre con input real:

```js
interactionRecorder.start('Cargar producto con categoría nueva (antes)')
// ... recorrer la tarea con clics y teclado reales ...
const before = interactionRecorder.stop()
// ... después del cambio, la misma tarea ...
const after = interactionRecorder.stop()
interactionRecorder.compare(before, after)
```

El reporte trae: `pointerActions`, `pointerTravelPx` (línea recta entre clics consecutivos, el mínimo que recorre la mano), `meanIndexOfDifficulty` y `maxIndexOfDifficulty` (Fitts por movimiento), `smallTargets` (objetivos de menos de 24 px, WCAG 2.5.8), `keystrokes`, `typedCharacters`, `commandKeys`, `handSwitches`, `scrollGestures`, `scrolledPx`, `layersOpened` (diálogos, menús, listas y popovers abiertos), `screenChanges`, `screensVisited`, `revisitedScreens` (las idas y vueltas), `estimatedPhysicalSeconds` (KLM sin los operadores M, que hay que sumar desde la tabla) y `steps`, la secuencia de pasos para armar la tabla de recorrido.

Lo tipeado se cuenta pero nunca se guarda: el reporte y el `sessionStorage` no llevan contraseñas ni datos personales.

Límites: mide el camino recorrido, no el tiempo de leer ni de buscar con la vista; un recorrido automatizado no reproduce las dudas de un usuario nuevo. Para comparar la versión actual con la nueva, medir la actual **antes** de cambiar el código (o en un worktree del commit anterior).

## Cargar el medidor

El mecanismo de navegador de la sesión sale de la fila «Verificar en un navegador» de [`agent-capabilities.md`](../../../references/agent-capabilities.md).

- **Herramienta de JavaScript del navegador del agente** (Claude in Chrome, el navegador integrado de la app de escritorio, un MCP de Chrome DevTools): leer el archivo y evaluar su contenido en la página. Después de una navegación completa (no de una ruta de una app de una sola página), evaluarlo otra vez: la grabación sigue desde `sessionStorage`.
- **Playwright por terminal**: `await context.addInitScript({ path: '<ruta>/interaction-recorder.js' })` antes de navegar; se reinstala solo en cada documento. Después, `page.evaluate(() => interactionRecorder.start('…'))`.
- **Herramientas cuyo evaluate corre en un alcance aislado o de solo lectura** (por ejemplo `tab.playwright.evaluate` de Codex): no pueden instalar listeners en la página; usar Playwright por terminal.

Recorrer la tarea con **input real**: los clics y teclas de la herramienta del navegador o `click`/`keyboard` de Playwright. Un `element.click()` desde JavaScript no dispara `pointerdown` y no se cuenta. Con la herramienta del navegador, hacer clic por **referencia de elemento** (la que devuelve su búsqueda o su árbol de accesibilidad) y no por coordenadas: las coordenadas de una captura pueden estar escaladas y caer fuera del control. El texto que esas herramientas insertan sin eventos de tecla se cuenta igual, como tipeo. Sin ningún navegador, la tabla y el KLM salen del código y las distancias quedan sin medir.

Qué cuenta como objetivo de un clic: el control interactivo más cercano (botón, enlace, campo, opción, elemento con rol); si no hay, el bloque más externo con cursor de mano (una tarjeta o un `div` con `onClick`); si tampoco, el «fondo de la página», que suma distancia pero no índice de dificultad.

## Priorizar

```text
prioridad = frecuencia (veces por semana) × ahorro (segundos por vez) ÷ esfuerzo (1 chico, 2 mediano, 3 grande)
```

Una fricción que hace perder lo cargado o retipear se prioriza aunque la cuenta dé baja: además de tiempo, produce errores y abandono.

## Ejemplo completo

Tarea: cargar un producto cuya categoría no existe, desde el momento en que el usuario descubre que falta (valores estimados con KLM).

| Recorrido | Pasos | Pantallas | ~s KLM | Marcas |
|---|---|---|---|---|
| Salir y volver: cerrar el producto, ir a Categorías, crear «Textiles», volver a Productos, abrir «Nuevo producto», volver a cargar 5 campos y elegir la categoría | 9 | 3 | ≈ 43 | `pierde-lo-cargado`, `sale-del-contexto`, `ida-y-vuelta`, `reingreso` ×5 |
| Crear desde lo escrito: abrir el selector, escribir «Textiles», elegir «Crear «Textiles»» con ↓ y Enter | 3 + espera | 1 | ≈ 6 + R | ninguna |

Cuenta del segundo: abrir el selector P B (1,3) + escribir H + 8 K (2,64) + ver que falta y elegir M + 2 K (1,91) ≈ 5,9 s más la espera del servidor. La mayor parte del primero es el reingreso de los cinco campos (≈ 26 s): por eso conservar el borrador ya era la mitad de la mejora, aun antes de llevar el alta al selector.
