# Aceleradores: atajos, command palette, buscadores y accesos rápidos

Un acelerador acorta el camino de quien repite una tarea sin cambiar el camino visible de quien la hace por primera vez (heurística «Flexibilidad y eficiencia de uso» de Nielsen). Solo rinde donde hay repetición: antes de agregar uno, mirar la frecuencia de la tarea en el paso 1 de la skill.

## Contenido

- [Atajos de teclado](#atajos-de-teclado)
- [Command palette](#command-palette)
- [Buscador de configuraciones](#buscador-de-configuraciones)
- [Buscador global en la barra de navegación](#buscador-global-en-la-barra-de-navegación)
- [Accesos rápidos](#accesos-rápidos)

## Atajos de teclado

**Cuándo valen.** Una acción que se hace muchas veces por sesión; usuarios recurrentes; tareas con las manos en el teclado (carga de datos, punto de venta, editores); moverse entre ítems de una lista. **Cuándo no.** Acciones raras (nadie las aprende), apps de uso ocasional, y acciones destructivas sin deshacer en una sola tecla. Los universales (Escape, Enter, Tab, `/` para buscar) valen siempre.

**Convenciones.** Usar las que el usuario ya conoce antes que inventar:

| Atajo | Uso habitual | Cuidado |
|---|---|---|
| Ctrl/Cmd+K | Abrir la command palette o el buscador | En editores de texto enriquecido suele ser «insertar enlace»: con el foco en el editor, respetarlo |
| `/` | Enfocar el buscador | Solo fuera de campos de texto |
| Escape | Cerrar popover, menú o diálogo; limpiar la búsqueda | Nunca descarta trabajo sin aviso |
| Enter / Ctrl/Cmd+Enter | Enviar el formulario / enviar desde un área de texto | — |
| Ctrl/Cmd+S | Guardar en editores | Prevenir el «Guardar página» del navegador solo ahí |
| `?` | Mostrar la lista de atajos | Solo fuera de campos de texto |
| Una letra (`n` nuevo, `e` editar, `j`/`k` siguiente y anterior, `g` y después `i` para ir a una sección) | Usuarios expertos en listas | WCAG 2.1.4 (nivel A): deben poder apagarse o reasignarse, o activarse solo con el foco en el componente |
| Flechas, Inicio, Fin | Moverse en listas, grillas y menús | Un solo elemento con tabindex por grupo (*roving tabindex*) |

**No pisar.** Lo que el navegador no deja interceptar o el usuario espera de él: Ctrl/Cmd+T, W, N, Tab, L, R, P y F (salvo un buscador propio que encuentre lo que el del navegador no ve, como una lista virtualizada). Lo del sistema operativo (Cmd+Q, Cmd+H, Alt+F4). Alt+letra en Windows, que abre menús del navegador. Las teclas de una letra chocan con el control por voz y con los lectores de pantalla en modo de foco: por eso la regla de WCAG 2.1.4.

**Descubrimiento.** Un atajo que nadie ve no existe. Mostrarlo en el tooltip del botón, junto al ítem del menú y en la paleta; una hoja de atajos con `?`; `aria-keyshortcuts` en el control. Mostrar ⌘ en macOS y Ctrl en el resto, detectando la plataforma.

**Implementación.**

- Un solo registro de atajos con alcance (global, de la vista, del componente con foco), no listeners sueltos por componente que se pisan entre sí.
- Ignorar el atajo cuando el foco está en `input`, `textarea`, `select` o `contenteditable` (salvo combinaciones con modificador pensadas para ahí), durante la composición de un método de entrada (`event.isComposing`) y, para acciones que no se repiten, con `event.repeat`.
- `event.key` para atajos mnemónicos (la letra que dice el atajo, sea cual sea la distribución del teclado: en un teclado español `/` es Shift+7 y `event.key` sigue siendo `/`); `event.code` solo para atajos por posición.
- Si el proyecto ya tiene una librería de atajos o un registro, usarla.

**Test.** El atajo hace la acción; no se dispara mientras se escribe en un campo; si es de una tecla, se puede apagar; aparece en el tooltip y en la lista de atajos.

## Command palette

**Cuándo vale.** Muchos destinos y acciones (como referencia, más de quince o veinte entre páginas, acciones y entidades); usuarios recurrentes o de teclado; navegación profunda. **Cuándo no.** Una app de cuatro o cinco pantallas. Nunca reemplaza la navegación visible: es un acelerador para quien ya sabe qué quiere.

**Qué incluye.** Un único lugar para todo lo que se puede hacer o visitar:

- destinos: páginas, secciones y configuraciones individuales;
- acciones: «Nuevo producto», «Registrar venta», «Cambiar tema», «Cerrar sesión»;
- entidades: productos, clientes o pedidos, con búsqueda remota;
- al abrirla vacía: recientes y sugeridos.

Cada resultado dice qué es (tipo), dónde vive («Configuración › Facturación») y su atajo si tiene uno: así la paleta enseña los atajos.

**Búsqueda.** Tolerante a acentos, mayúsculas y errores de tipeo; con sinónimos del dominio («proveedor» encuentra «Contactos»); ordenada por coincidencia y después por frecuencia o recencia. Enter ejecuta; Ctrl/Cmd+Enter abre un destino en otra pestaña.

**Fuente única.** El índice se arma desde la misma definición de rutas, acciones y permisos que usa la navegación, filtrado por los permisos de quien la abre. Una página nueva entra sola; una lista escrita a mano se desactualiza en el primer cambio.

**Accesibilidad y descubrimiento.** Diálogo con el patrón combobox de WAI-ARIA (campo + lista, `aria-activedescendant`, cantidad de resultados anunciada). Un campo o botón visible en la barra («Buscar… Ctrl K») para que se descubra con el puntero. Los estados de búsqueda (cargando resultados remotos, sin resultados, error) salen de la sección «Búsqueda» de `ui-ux-flow-patterns`.

## Buscador de configuraciones

**Cuándo vale.** Más de unas veinte opciones, o repartidas en varias páginas o pestañas (como en VS Code, Claude Code o la configuración del sistema operativo).

**Cómo.** Indexa etiqueta, descripción y sinónimos de cada opción; filtra en el lugar mostrando solo las que coinciden con su sección como encabezado; cada resultado lleva a la opción exacta con un enlace directo y la resalta. Las configuraciones también entran en la command palette, si la hay.

## Buscador global en la barra de navegación

**Cuándo vale.** La entidad central del producto (productos en un gestor de stock, clientes en un CRM, pedidos) se consulta desde cualquier pantalla y en medio de otras tareas.

**Cómo.** Siempre visible en la barra, enfocable con `/`. Los resultados muestran en la misma lista los datos que se vienen a consultar (stock, precio, estado), así muchas consultas se responden sin abrir el detalle. Acciones rápidas desde el resultado (ver, editar, vender). Enter abre el primero; «Ver todos los resultados» lleva a la búsqueda completa.

Es distinto del filtro de una lista: el filtro acota la vista actual; el buscador global salta a cualquier entidad desde cualquier lugar.

## Accesos rápidos

- **Recientes**: lo último editado o visitado, en la paleta, en el buscador al enfocarlo vacío o en la barra lateral.
- **Fijados o favoritos** en la barra lateral, elegidos por el usuario.
- **Acción principal a un clic** desde cualquier pantalla («+ Nueva venta» en la barra), con su atajo.
- **Enlaces directos** que abren el destino exacto, incluido un diálogo (`?nuevo=producto`), para compartir o volver.
- **Volver a donde estaba**: después de una interrupción (iniciar sesión, crear algo en otra sección), regresar al punto exacto y no al inicio.

Criterio: la tarea más frecuente queda a un clic o a un atajo desde cualquier pantalla.
