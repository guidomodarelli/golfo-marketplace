# Tocar el dato: editar, ordenar y personalizar en el lugar

- [Edición en el lugar](#edición-en-el-lugar)
- [Arrastrar para ordenar](#arrastrar-para-ordenar)
- [Personalizar donde se usa](#personalizar-donde-se-usa)

## Edición en el lugar

El texto se vuelve campo en su sitio, con la misma tipografía y el mismo tamaño, para que nada alrededor se mueva.

- **Entrar:** clic en el texto si no hace otra cosa. Si el clic ya abre o selecciona, doble clic más un camino visible (un lápiz, «Renombrar» en el menú) y F2 si la app usa atajos. El disparador es un `<button>`, para que funcione con teclado.
- **Salir:** Enter guarda, Escape descarta y, al perder el foco, se guarda lo válido. Si el proyecto ya tiene otra convención, seguirla. En un texto de varias líneas, Shift+Enter agrega una línea. Ignorar Enter durante la composición de un método de entrada (`event.isComposing`).
- **Escape no puede terminar guardando.** Al desmontar el campo se puede disparar `blur`: marcar la cancelación antes de cerrar y que el guardado la respete.
- **Escape no puede terminar guardando.** Al desmontar el campo se puede disparar `blur`: marcar la cancelación antes de cerrar y que el guardado la respete.
- **Un alta vacía o sin confirmar se descarta** al salir: crear algo sin querer es peor que volver a escribirlo.
- **Si falla,** el error va junto al campo y lo escrito no se pierde.
- **Al terminar,** el foco vuelve al texto, salvo que el usuario haya hecho clic en otro lado.
- **Sin botones** «Guardar» y «Cancelar» para un solo campo: son las piezas que esto vino a sacar. En táctil, la tecla «Listo» del teclado y tocar afuera cumplen esa función.

Tests: Enter guarda, Escape restaura el valor, un valor inválido no se guarda y se explica, y se puede entrar y salir solo con teclado.

## Arrastrar para ordenar

**Qué librería.** La que el proyecto ya use. Si no usa ninguna, [Pragmatic drag and drop](https://github.com/atlassian/pragmatic-drag-and-drop) (`@atlaskit/pragmatic-drag-and-drop`): funciona con cualquier framework y es la elegida por el dueño de este marketplace. Es una preferencia para la web; en mobile nativo se usa la del sistema o la del framework. No migrar un arrastre propio que ya anda solo por cambiar de librería.

**La receta** (probada en Chromium con la versión 4.0.2 y `@atlaskit/pragmatic-drag-and-drop-hitbox` 3.0.1). Cada ítem se puede arrastrar y recibir; un único monitor por lista aplica el cambio:

```js
import { combine } from '@atlaskit/pragmatic-drag-and-drop/combine';
import { draggable, dropTargetForElements, monitorForElements } from '@atlaskit/pragmatic-drag-and-drop/element/adapter';
import { attachClosestEdge, extractClosestEdge } from '@atlaskit/pragmatic-drag-and-drop-hitbox/closest-edge';
import { getReorderDestinationIndex } from '@atlaskit/pragmatic-drag-and-drop-hitbox/util/get-reorder-destination-index';

const DRAG_KIND = 'project'; // Propio de cada lista, para que no acepte ítems de otra.

/** Devuelve la limpieza: en React, retornarla desde el efecto del ítem. */
export function bindReorderItem({ element, id, axis }) {
  const showDropEdge = (edge) => {
    if (edge) element.dataset.dropEdge = edge; // El CSS dibuja la línea donde va a caer.
    else delete element.dataset.dropEdge;
  };
  return combine(
    draggable({ element, getInitialData: () => ({ kind: DRAG_KIND, id }) }),
    dropTargetForElements({
      element,
      canDrop: ({ source }) => source.data.kind === DRAG_KIND && source.data.id !== id,
      getData: ({ input }) => attachClosestEdge({ id }, {
        element, input, allowedEdges: axis === 'horizontal' ? ['left', 'right'] : ['top', 'bottom'],
      }),
      onDrag: ({ self }) => showDropEdge(extractClosestEdge(self.data)),
      onDragLeave: () => showDropEdge(null),
      onDrop: () => showDropEdge(null),
    }),
  );
}

/** Uno por lista. `getIds` devuelve el orden vigente en el momento de soltar. */
export function bindReorderList({ axis, getIds, onMove }) {
  return monitorForElements({
    canMonitor: ({ source }) => source.data.kind === DRAG_KIND,
    onDrop: ({ source, location }) => {
      const target = location.current.dropTargets[0];
      if (!target) return; // Soltó afuera: no cambia nada.
      const ids = getIds();
      const startIndex = ids.indexOf(source.data.id);
      const indexOfTarget = ids.indexOf(target.data.id);
      if (startIndex < 0 || indexOfTarget < 0) return;
      const destination = getReorderDestinationIndex({
        startIndex, indexOfTarget, closestEdgeOfTarget: extractClosestEdge(target.data), axis,
      });
      if (destination !== startIndex) onMove(startIndex, destination);
    },
  });
}
```

**Lo que la hace simple de usar:**

- Se arrastra el ítem entero. Una manija aparte, solo si adentro hay texto seleccionable o controles.
- Mientras se arrastra se ve dónde va a caer. Al soltar queda guardado, sin «Guardar orden», y se puede deshacer.
- **Alternativa sin arrastrar, siempre** (WCAG 2.5.7 la pide): «Mover arriba» y «Mover abajo» en el menú del ítem, o que la manija sea ese menú. La [guía de accesibilidad de la librería](https://atlassian.design/components/pragmatic-drag-and-drop/accessibility-guidelines) prefiere acciones de menú antes que flechas. Las dos llaman al mismo `onMove`, y después el foco vuelve al ítem o a su disparador.
- Un solo ítem no se ordena: sin arrastre ni acciones de mover.

Tests: en un navegador real, arrastrar un ítem a otra posición y ver el orden guardado; moverlo con el teclado da el mismo resultado; soltarlo afuera no cambia nada. jsdom no implementa el arrastre nativo, así que ahí solo se prueba `onMove` y la alternativa de teclado.

## Personalizar donde se usa

Lo que se personaliza se cambia en el mismo lugar donde se usa, no en «Configuración».

Ejemplo real, las reacciones rápidas de una app de mapa de trabajo: la fila de emojis tiene un botón para elegir otro y un lápiz. El lápiz no abre nada: la misma fila pasa a editarse, con una línea que dice «Arrastrá para ordenar o tocá para cambiar». «Restablecer» vuelve al inicio y «Listo» sale. El usuario ve el resultado mientras lo arma porque está tocando la fila real.

- El modo de edición solo hace falta si tocar el ítem ya hace otra cosa (acá, reaccionar). Si no, editar directo, sin modo.
- En modo edición se nota que cambió y se ve cómo salir.
- Cada cambio se guarda al momento; «Restablecer» aparece activo solo si hay algo para restablecer.
