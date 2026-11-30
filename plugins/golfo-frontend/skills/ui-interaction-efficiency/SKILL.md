---
name: ui-interaction-efficiency
description: 'Productividad y eficiencia de interacción de una UI: mide cuánto le cuesta al usuario cumplir cada tarea (pasos, pantallas, idas y vueltas, salir de un formulario para crear algo y volver, datos que retipea, distancia y tamaño de lo que apunta, cambios entre teclado y mouse) y lo resuelve en el código: alta inline desde el selector («+ Nueva categoría», «Crear «texto»»), popover anclado al botón en lugar de un modal lejano, edición en el lugar, atajos de teclado, command palette (Ctrl/Cmd+K), buscador global o de configuraciones y accesos rápidos. Usar al pedir revisar la usabilidad, la productividad o «cuántos clics» lleva una pantalla o un flujo, y sin pedido explícito (con `~/.work`, solo a pedido) al crear o modificar, en cualquier stack, un selector de una entidad que puede no existir, un modal o panel para editar pocos valores, una página o setting nuevo, o una acción que se repite mucho. No decide estados de carga, vacío o error ni el canal de feedback (ui-ux-flow-patterns).'
license: MIT
metadata:
  version: "1.0.0"
  author: "Guido Modarelli"
  category: "frontend"
  tags: "ux, usability, productivity, interaction-cost, fitts-law, keyboard-shortcuts, command-palette, popover, inline-create"
  command: "/ui-interaction-efficiency"
  plugin-dependencies: "golfo-web"
---

# Eficiencia de interacción: menos pasos, menos distancia, menos idas y vueltas

Una UI puede ser correcta y aun así cara de usar. El **costo de interacción** es la suma del esfuerzo físico (clics, teclas, distancia que recorre el puntero, scroll, pasar la mano del teclado al mouse) y mental (decidir, buscar con la vista, recordar un dato de otra pantalla, reencontrar dónde estaba) que el usuario paga para lograr lo que vino a hacer. Esta skill encuentra ese costo, lo mide antes y después y lo baja en el código.

Dos casos reales muestran el tipo de problema:

- **Gestor de stock.** Para cargar un producto sin la categoría o el proveedor creados, había que cerrar el producto (perdiendo lo cargado), ir a Categorías, crearla, volver y empezar de nuevo. La solución fue llevar el alta al lugar donde se descubre que falta: una opción «Nueva categoría» dentro del desplegable, que deja el borrador intacto y la categoría elegida, y después «Crear «texto buscado»» cuando lo escrito no coincide con ninguna opción.
- **Editor de guiones.** El botón «45 s» abría una hoja lejos del botón (abajo en el celular, centrada en la compu, con la página difuminada) para elegir una sola cosa: la duración. Pasó a un popover pegado al botón, sin «Listo»: el puntero recorre una fracción de la distancia y el contexto queda a la vista.

La pregunta guía es siempre la misma: **¿cuánto le cuesta al usuario la tarea más frecuente, y qué parte de ese costo no aporta nada?**

## Gate de máquina de trabajo (`~/.work`)

Primer paso, antes de leer cualquier referencia: aplicar el gate de [`references/work-machine-gate.md`](../../references/work-machine-gate.md). Con `~/.work` esta skill corre solo a pedido. Cuenta como pedido explícito, por ejemplo, «revisá qué tan productiva es esta pantalla», «¿cómo hago para que cargar un producto lleve menos pasos?» o «agregá atajos y un Ctrl+K»; sumar un campo, un modal o una página por otro motivo, no.

## Modo según el alcance

- **Modo liviano** (activación automática al crear o modificar UI). Revisar solo lo que el cambio toca con estas seis preguntas y corregir en el mismo trabajo lo que el cambio introduce:
  1. **Dependencia sin salida.** ¿Agrega o toca un selector de una entidad relacionada (categoría, proveedor, cliente, etiqueta, proyecto, depósito) que puede no existir todavía? Ofrecer el alta desde el propio selector, sin perder el borrador y dejando elegida la entidad nueva, si la persona tiene permiso de crearla ([alta inline](references/friction-patterns.md#1-dependencia-sin-salida-alta-inline)).
  2. **Contenedor lejos.** ¿Abre un modal, una hoja o una página para cambiar uno a tres valores ligados a un control? Usar un popover anclado o la edición en el lugar, salvo que sea una decisión que bloquea ([elegir el contenedor](references/container-choice.md)).
  3. **Destino nuevo.** ¿Agrega una página, sección o setting? Si el proyecto tiene command palette, buscador de configuraciones o un índice de navegación, registrarlo ahí con sus sinónimos, desde la misma fuente que la navegación ([aceleradores](references/accelerators.md)).
  4. **Acción frecuente.** ¿Agrega una acción que se repite mucho (por fila, varias veces por sesión)? Dejarla visible donde está la atención, no escondida en un menú «…» ni lejos del último campo; si el proyecto ya usa atajos, sumarle el suyo con su pista visible ([acción escondida](references/friction-patterns.md#4-acción-frecuente-escondida-o-lejos)).
  5. **Reingreso.** ¿El usuario retipea o vuelve a elegir algo que el sistema ya sabe (lo que buscó, el último valor, lo heredado)? Precargarlo o recordarlo, mostrando que es un valor sugerido ([reingreso](references/friction-patterns.md#5-reingreso-de-datos-que-el-sistema-ya-sabe)).
  6. **Contexto perdido.** ¿El flujo saca al usuario de donde estaba o, al volver, pierde lo cargado, los filtros o el scroll? Conservar el contexto ([contexto perdido](references/friction-patterns.md#6-contexto-perdido)).

  Aplicar lo que salga directamente en el código, sin la tabla de recorridos ni el [formato del reporte](#formato-del-reporte), que son del modo completo. Si nada aplica, no reportar nada extra; si algo aplica, una línea por hallazgo al cierre. Lo que ya estaba mal fuera del alcance del cambio va como sugerencia, sin rediseñarlo.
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
- **Todo camino rápido es adicional.** Cada atajo tiene su camino visible con el puntero, y cada acción con el puntero se puede hacer con el teclado. Roles, foco y nombres accesibles de popovers, comboboxes y paletas siguen `semantic-html-a11y` (plugin `golfo-web`).
- Los estados que agrega la solución (la creación inline que espera al servidor, la paleta que busca, el error que conserva lo escrito) se deciden con `ui-ux-flow-patterns`, y si la acción es optimista o confirmada por el servidor, con `optimistic-action-mutations`.
- En pantallas chicas, medir desde el pulgar: una hoja inferior puede quedar más cerca que un popover anclado a un botón de arriba ([móvil](references/container-choice.md#pantallas-chicas-y-táctiles)); el layout responsive sigue `mobile-first-responsive-layout` (plugin `golfo-web`).

## 6. Verificar

1. Volver a recorrer cada tarea cambiada y medirla igual que en el paso 2: el costo tiene que bajar en los números de la tabla, no solo «sentirse mejor».
2. Agregar o actualizar tests de comportamiento que codifiquen el recorrido nuevo, por ejemplo: «crea la categoría desde el selector del producto sin perder lo cargado y la deja elegida», «el popover abre junto al botón, Escape lo cierra y el foco vuelve al botón», «Ctrl+K abre la paleta y Enter navega», «el atajo de una tecla no se dispara mientras se escribe en un campo».
3. Recorrer con teclado solo cada camino nuevo.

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

- `ui-ux-flow-patterns`: qué muestra cada estado (carga, vacío, error), el canal del feedback y la regla de confirmar o deshacer. Se cargan juntas en todo cambio de UI (aquella lo indica en su descripción). Esta skill decide cuántos pasos lleva la tarea, qué contenedor usa una edición y qué aceleradores tiene; los estados de esas soluciones los decide aquella.
- `optimistic-action-mutations`: si la creación inline o el cambio en un popover se aplican de forma optimista o esperan al servidor.
- `semantic-html-a11y` (plugin `golfo-web`): semántica, roles y foco de los controles que agrega esta skill.
- `mobile-first-responsive-layout` (plugin `golfo-web`): cómo se adapta cada contenedor a pantallas chicas.
- `measured-performance-optimization` (plugin `golfo-web`): la espera del sistema cuando es lentitud medible; esta skill solo la cuenta como un paso más del recorrido.
- `widget-ui-proposals`: mostrar variantes antes de implementarlas.
