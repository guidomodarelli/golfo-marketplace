---
name: ui-simplification
description: 'KISS para interfaces: menos piezas y menos pasos por tarea. Cargarla SIEMPRE antes de escribir código o responder, aunque el cambio parezca simple (con `~/.work`, solo a pedido), cuando el pedido agregue, cambie o saque: un modal o panel para editar un valor, un selector de otra entidad, un formulario, un setting, una lista que se ordena, una página, un buscador, atajos de teclado o command palette (Ctrl/Cmd+K), o una acción que se repite. También al pedir «simplificá esta pantalla», «está recargada», «que se edite ahí mismo», «arrastrar para ordenar», revisar usabilidad o productividad, «cuántos clics» lleva algo, o cuando se pierden filtros, scroll o lo cargado al ir y volver. Resuelve en el código con edición en el lugar, arrastre (Pragmatic drag and drop), alta inline, popover, valores por defecto y aceleradores, y mide el recorrido. No en CLIs, backend ni cambios solo de color. Estados y feedback: ui-ux-flow-patterns; ideas o lógica: kiss.'
license: MIT
metadata:
  version: "2.0.0"
  author: "Guido Modarelli"
  category: "frontend"
  tags: "kiss, simplicity, inline-edit, drag-and-drop, ux, usability, productivity, interaction-cost, fitts-law, keyboard-shortcuts, command-palette, popover, inline-create"
  command: "/ui-simplification"
  plugin-dependencies: "golfo-kit, golfo-web"
---

# UI simple: menos piezas, menos pasos, menos distancia

Una UI puede ser correcta y aun así cara de usar. El **costo de interacción** es la suma del esfuerzo físico (clics, teclas, distancia que recorre el puntero, scroll, pasar la mano del teclado al mouse) y mental (decidir, buscar con la vista, recordar un dato de otra pantalla, reencontrar dónde estaba) que el usuario paga para lograr lo que vino a hacer. Esta skill encuentra ese costo, lo mide antes y después y lo baja en el código.

Dos casos reales muestran el tipo de problema:

- **Gestor de stock.** Para cargar un producto sin la categoría o el proveedor creados, había que cerrar el producto (perdiendo lo cargado), ir a Categorías, crearla, volver y empezar de nuevo. La solución fue llevar el alta al lugar donde se descubre que falta: una opción «Nueva categoría» dentro del desplegable, que deja el borrador intacto y la categoría elegida, y después «Crear «texto buscado»» cuando lo escrito no coincide con ninguna opción.
- **Editor de guiones.** El botón «45 s» abría una hoja lejos del botón (abajo en el celular, centrada en la compu, con la página difuminada) para elegir una sola cosa: la duración. Pasó a un popover pegado al botón, sin «Listo»: el puntero recorre una fracción de la distancia y el contexto queda a la vista.

La pregunta guía es siempre la misma: **¿cuánto le cuesta al usuario la tarea más frecuente, y qué parte de ese costo no aporta nada?**

## Primero sacar, después acelerar

Cada modal, botón, pantalla u opción es algo que el usuario ve, entiende y descarta. Ante cada pieza, la que se pide agregar o la que ya está, parar en el **primer escalón que resuelve la tarea**:

1. **No hacerla.** ¿Alguien la necesita hoy? ¿El sistema ya lo sabe o lo puede hacer solo?
2. **Usar lo que hay.** Un componente, un gesto o un lugar que el usuario ya conoce de esta app.
3. **Tocar el dato.** [Editarlo donde se lee, arrastrarlo o personalizarlo donde se usa](references/direct-manipulation.md); crearlo en el hueco donde va a quedar.
4. **Un control junto al dato.** Un botón o un popover pegado, que aplica al momento.
5. **Una superficie aparte.** Panel, página o modal, solo cuando la tarea lo exige ([elegir el contenedor](references/container-choice.md)).

| Si hay o te piden | Probar primero | Conservar lo anterior cuando |
|---|---|---|
| Botones «subir» y «bajar», o un campo «orden» | Arrastrar, con una alternativa sin arrastre | El orden sale de un dato (fecha, precio) |
| Botón «Nuevo» que abre un formulario | Escribir el nombre en su lugar y crear con Enter; el resto se completa después | Hay datos obligatorios sin valor por defecto razonable |
| «¿Seguro que querés…?» para mover, renombrar o cambiar un estado | Hacerlo y ofrecer «Deshacer» | Borra algo (seguir la regla del proyecto; si confirma, en un popover junto al botón), no se puede deshacer, cuesta plata o afecta a terceros |
| Una opción de configuración | Elegir un buen valor por defecto y no preguntar | Hay usuarios reales que necesitan valores distintos |
| Varios botones con el mismo peso | Una acción principal; las raras, en un menú | Son alternativas igual de frecuentes |
| Tarjetas, bordes, íconos y títulos que repiten lo obvio | Texto, espacio y alineación | El contenedor separa cosas que se confundirían |
| Texto que explica cómo usar un control | Cambiar el control o su nombre hasta que no haga falta | Avisa una consecuencia que no se ve |
| Dos vistas que muestran lo mismo | Una sola, donde se puede hacer todo | Responden preguntas distintas (un mapa y un calendario) |

Más patrones, con lo que hubo que cuidar en cada uno y lo que se simplificó de más: [catálogo de simplificaciones](references/simplification-catalog.md). Leerlo al simplificar una pantalla entera, retirar una vista o unificar caminos.

Un **lienzo infinito** (mover y acercar un mapa) es simple cuando importa la posición o la relación entre las cosas. Para buscar, comparar u ordenar datos, lo es más una lista.

**Simple no es escondido.** Todo gesto (doble clic, arrastre, hover) tiene un camino visible o de teclado. No se sacan errores, avisos de consecuencias irreversibles, etiquetas accesibles ni permisos. Lo mismo se hace igual en toda la app. Quitar una función con usuarios se propone, no se decide. Si el usuario eligió una pieza a propósito, hacer lo que pidió y nombrar la alternativa en una línea.

Al reemplazar una pieza, **borrar la vieja** con su estado, sus textos y sus tests: dejar los dos caminos suma en vez de restar.

## Gate de máquina de trabajo (`~/.work`)

Primer paso, antes de leer cualquier referencia: aplicar el gate de [`references/work-machine-gate.md`](../../references/work-machine-gate.md). Con `~/.work` esta skill corre solo a pedido. Cuenta como pedido explícito, por ejemplo, «revisá qué tan productiva es esta pantalla», «¿cómo hago para que cargar un producto lleve menos pasos?» o «agregá atajos y un Ctrl+K»; sumar un campo, un modal o una página por otro motivo, no.

## Modo según el alcance

- **Modo liviano** (activación automática al crear o modificar UI). Revisar solo lo que el cambio toca con estas siete preguntas y corregir en el mismo trabajo lo que el cambio introduce:
  1. **Dependencia sin salida.** ¿Agrega o toca un selector de una entidad relacionada (categoría, proveedor, cliente, etiqueta, proyecto, depósito) que puede no existir todavía? Ofrecer el alta desde el propio selector, sin perder el borrador y dejando elegida la entidad nueva, si la persona tiene permiso de crearla ([alta inline](references/friction-patterns.md#1-dependencia-sin-salida-alta-inline)).
  2. **Contenedor lejos.** ¿Abre un modal, una hoja o una página para cambiar uno a tres valores ligados a un control? Usar un popover anclado o la edición en el lugar, salvo que sea una decisión que bloquea ([elegir el contenedor](references/container-choice.md)).
  3. **Destino nuevo.** ¿Agrega una página, sección o setting? Si el proyecto tiene command palette, buscador de configuraciones o un índice de navegación, registrarlo ahí con sus sinónimos, desde la misma fuente que la navegación ([aceleradores](references/accelerators.md)).
  4. **Acción frecuente.** ¿Agrega una acción que se repite mucho (por fila, varias veces por sesión)? Dejarla visible donde está la atención, no escondida en un menú «…» ni lejos del último campo; si el proyecto ya usa atajos, sumarle el suyo con su pista visible ([acción escondida](references/friction-patterns.md#4-acción-frecuente-escondida-o-lejos)).
  5. **Reingreso.** ¿El usuario retipea o vuelve a elegir algo que el sistema ya sabe (lo que buscó, el último valor, lo heredado)? Precargarlo o recordarlo, mostrando que es un valor sugerido ([reingreso](references/friction-patterns.md#5-reingreso-de-datos-que-el-sistema-ya-sabe)).
  6. **Contexto perdido.** ¿El flujo saca al usuario de donde estaba o, al volver, pierde lo cargado, los filtros o el scroll? Conservar el contexto ([contexto perdido](references/friction-patterns.md#6-contexto-perdido)).
  7. **Pieza que sobra.** ¿Suma un modal, un botón, una opción o un modo de edición que un escalón más bajo de [la escalera](#primero-sacar-después-acelerar) resuelve? Si nadie necesita la pieza (el pedido dice «por las dudas» o «nadie la pidió»), recomendar no hacerla antes de explicar cómo se haría.

  Aplicar lo que salga directamente en el código, sin la tabla de recorridos ni el [formato del reporte](#formato-del-reporte), que son del modo completo. Si nada aplica, no reportar nada extra; si algo aplica, una línea por hallazgo al cierre. Lo que ya estaba mal fuera del alcance del cambio va como sugerencia, sin rediseñarlo.
- **Simplificar algo puntual** (pedido explícito sobre una pantalla o un control: «está recargada», «sacá el modal», «que se ordene arrastrando»). Decir la tarea en una frase, pasar cada pieza por la escalera, implementar y [verificar](#6-verificar) con el contador de piezas. Cerrar en pocas líneas, sin el formato del reporte: qué salió, qué gesto lo reemplaza, su alternativa y qué quedó a propósito.
- **Modo completo** (pedido explícito: revisar la usabilidad o productividad, reducir pasos o clics, agregar atajos, command palette o buscadores, rediseñar un flujo por eficiencia). Seguir los pasos 0 a 6.

## 0. Leer el proyecto

Leer `DESIGN.md`, `AGENTS.md`/`CLAUDE.md` y las convenciones de `docs/`. Ubicar los primitivos que ya existen y reusarlos: ¿el selector acepta una acción o la creación desde la búsqueda?, ¿hay `Popover`, `Drawer`/`Sheet`, `Command` (cmdk o similar), una librería o un registro de atajos, un buscador global? Leer la definición de rutas y de la navegación, los permisos, y los tests end-to-end: cada uno codifica un recorrido real y es la materia prima del paso 2. Si hay analítica o logs de uso, son la mejor fuente de frecuencia.

## 1. Tareas principales y su frecuencia

Listar las tareas que el usuario viene a hacer, cada una con verbo y objeto («cargar un producto», «registrar una venta», «ajustar la duración del guion»), con su **frecuencia** (varias veces por hora, por día, por mes) y su **usuario** (primera vez, recurrente, experto con teclado). Frecuencia por costo ordena el trabajo: dos pasos de más en una tarea de todos los días pesan más que cinco en una mensual, y los aceleradores solo rinden donde hay repetición. Si la frecuencia sale del dominio y no de datos (en un punto de venta, vender es lo más frecuente), decir que es una suposición.

## 2. Mapear el recorrido actual

Por cada tarea, armar la [tabla de recorrido](references/journey-measurement.md#tabla-de-recorrido): cada paso con su pantalla o contenedor, la acción (apuntar y hacer clic, tecla, tipeo, scroll, espera, decisión) y sus marcas (`ida-y-vuelta`, `sale-del-contexto`, `pierde-lo-cargado`, `reingreso`, `cambio-de-mano`). Sacarlo del código (qué abre qué, a dónde navega cada acción, qué estado se descarta) y, si hay un servidor de desarrollo, recorrerlo en el navegador con el [medidor de interacción](references/journey-measurement.md#medir-en-el-navegador), que cuenta clics, distancia del puntero, teclas, cambios de mano, scroll y pantallas. Estimar el tiempo con el [modelo de pulsaciones (KLM)](references/journey-measurement.md#estimar-el-tiempo-klm).

## 3. Detectar fricciones

Contrastar cada recorrido con el [catálogo de fricciones](references/friction-patterns.md). Cada hallazgo lleva la tarea y el paso, el patrón, su costo (pasos, segundos estimados o píxeles) y la evidencia (`archivo:línea`, la medición o el test que recorre el flujo). Un hallazgo sin costo concreto es una opinión: medirlo o descartarlo.

## 4. Proponer con el costo antes y después

Para cada hallazgo, la solución del catálogo adaptada a los primitivos del proyecto y el recorrido propuesto con su costo, en las mismas unidades que el actual. Priorizar por **frecuencia × ahorro ÷ esfuerzo**. Cuando el cambio mueve algo que el usuario ya aprendió (un botón de lugar, un atajo), decirlo. Si conviene que el usuario elija entre variantes visuales antes de implementar, mostrarlas con `widget-ui-proposals`.

Si el pedido es solo de análisis («decime», «no toques nada»), terminar acá con el reporte. Si no, implementar en orden de prioridad lo que entra en el alcance pedido y dejar el resto como sugerencia.

## 5. Implementar

- Reusar los primitivos del proyecto; un acelerador nuevo (paleta, registro de atajos) nace en un solo lugar y se alimenta de la misma fuente que la navegación, nunca de una lista copiada a mano.
- **Un atajo no pisa los del navegador ni los del sistema** (Ctrl/Cmd+T, W, N y los demás de la [lista de reservados](references/accelerators.md)) ni se dispara al escribir en un campo. Al entregarlos, decir en una línea qué combinaciones se evitaron y por qué, para que nadie las sume después.
- **Todo camino rápido es adicional.** Cada atajo tiene su camino visible con el puntero, y cada acción con el puntero se puede hacer con el teclado. Roles, foco y nombres accesibles de popovers, comboboxes y paletas siguen `semantic-html-a11y` (plugin `golfo-web`).
- Los estados que agrega la solución (la creación inline que espera al servidor, la paleta que busca, el error que conserva lo escrito) se deciden con `ui-ux-flow-patterns`, y si la acción es optimista o confirmada por el servidor, con `optimistic-action-mutations`.
- En pantallas chicas, medir desde el pulgar: una hoja inferior puede quedar más cerca que un popover anclado a un botón de arriba ([móvil](references/container-choice.md#pantallas-chicas-y-táctiles)); el layout responsive sigue `mobile-first-responsive-layout` (plugin `golfo-web`).

## 6. Verificar

1. Volver a recorrer cada tarea cambiada y medirla igual que en el paso 2: el costo tiene que bajar en los números de la tabla, no solo «sentirse mejor».
2. Agregar o actualizar tests de comportamiento que codifiquen el recorrido nuevo, por ejemplo: «crea la categoría desde el selector del producto sin perder lo cargado y la deja elegida», «el popover abre junto al botón, Escape lo cierra y el foco vuelve al botón», «Ctrl+K abre la paleta y Enter navega», «el atajo de una tecla no se dispara mientras se escribe en un campo».
3. Recorrer con teclado solo cada camino nuevo.
4. Si se sacaron o sumaron piezas, compararlas contra la base de git:

   ```bash
   node <esta-skill>/scripts/count-ui-pieces.mjs --base origin/main src/projects
   ```

   Cuenta modales, popovers, botones y campos en JSX, Vue, Svelte y HTML (sin rutas, en todo lo que cambió). Sale con 1 si hay más modales (`KIS001`) o más piezas en total (`KIS002`), y con 2 si no pudo comparar. Una función nueva puede sumar piezas con razón: el resultado obliga a nombrar el motivo, no a borrar. Es un conteo estático y no ve los controles que un componente trae adentro.

## Compatibilidad entre agentes

La medición del paso 2 usa el navegador que exista en la sesión, según la fila «Verificar en un navegador» de [`agent-capabilities.md`](../../references/agent-capabilities.md): buscá la herramienta concreta en la sesión o en `PATH`, no te guíes por el nombre del agente. El medidor es un script que se evalúa en la página; [cómo cargarlo en cada mecanismo](references/journey-measurement.md#cargar-el-medidor). Sin navegador, el recorrido y el KLM salen del código y las distancias quedan sin medir: decirlo en **Limitaciones del agente**, nunca inventar píxeles.

## Formato del reporte

Solo en modo completo:

```markdown
## Tareas
| Tarea | Frecuencia | Usuario | Fuente de la frecuencia |

## Recorridos
| Tarea | Antes (pasos · pantallas · ~s KLM · px del puntero) | Después | Fricciones resueltas |

## Hallazgos
| # | Tarea y paso | Patrón | Costo | Solución | Estado (aplicado / sugerido) |

## Verificación
<cómo se midió cada recorrido (código, navegador y herramienta), tests y comprobaciones ejecutadas, con resultado>

## Limitaciones del agente
<solo si faltó una herramienta: qué se omitió, qué se estimó en lugar de medir y cómo verificarlo>
```

## Límites con otras skills

- `kiss` (plugin `golfo-kit`): simplificar una idea, una lógica o un proceso, sin interfaz.
- `ui-ux-flow-patterns`: qué muestra cada estado (carga, vacío, error), el canal del feedback y la regla de confirmar o deshacer. Se cargan juntas en todo cambio de UI (aquella lo indica en su descripción). Esta skill decide cuántos pasos lleva la tarea, qué contenedor usa una edición y qué aceleradores tiene; los estados de esas soluciones los decide aquella.
- `optimistic-action-mutations`: si la creación inline o el cambio en un popover se aplican de forma optimista o esperan al servidor.
- `semantic-html-a11y` (plugin `golfo-web`): semántica, roles y foco de los controles que agrega esta skill.
- `mobile-first-responsive-layout` (plugin `golfo-web`): cómo se adapta cada contenedor a pantallas chicas.
- `measured-performance-optimization` (plugin `golfo-web`): la espera del sistema cuando es lentitud medible; esta skill solo la cuenta como un paso más del recorrido.
- `widget-ui-proposals`: mostrar variantes antes de implementarlas.
