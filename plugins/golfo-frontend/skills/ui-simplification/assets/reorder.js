/**
 * Ordenar una lista arrastrando, con Pragmatic drag and drop. Se copia tal cual al proyecto.
 *
 * Dependencias: @atlaskit/pragmatic-drag-and-drop y @atlaskit/pragmatic-drag-and-drop-hitbox.
 * `kind` identifica la lista, para que no acepte ítems de otra. `axis` es 'vertical' u 'horizontal'.
 */
import { combine } from '@atlaskit/pragmatic-drag-and-drop/combine';
import { draggable, dropTargetForElements, monitorForElements } from '@atlaskit/pragmatic-drag-and-drop/element/adapter';
import { attachClosestEdge, extractClosestEdge } from '@atlaskit/pragmatic-drag-and-drop-hitbox/closest-edge';
import { getReorderDestinationIndex } from '@atlaskit/pragmatic-drag-and-drop-hitbox/util/get-reorder-destination-index';

/** Hace que un ítem se arrastre y reciba a otros. Devuelve la limpieza: en React, retornarla desde el efecto. */
export function bindReorderItem({ element, id, kind, axis }) {
  const showDropEdge = (edge) => {
    if (edge) element.dataset.dropEdge = edge; // El CSS dibuja la línea donde va a caer.
    else delete element.dataset.dropEdge;
  };
  return combine(
    draggable({ element, getInitialData: () => ({ kind, id }) }),
    dropTargetForElements({
      element,
      canDrop: ({ source }) => source.data.kind === kind && source.data.id !== id,
      getData: ({ input }) => attachClosestEdge({ id }, {
        element, input, allowedEdges: axis === 'horizontal' ? ['left', 'right'] : ['top', 'bottom'],
      }),
      onDrag: ({ self }) => showDropEdge(extractClosestEdge(self.data)),
      onDragLeave: () => showDropEdge(null),
      onDrop: () => showDropEdge(null),
    }),
  );
}

/** Aplica el cambio al soltar; va uno por lista. `getIds` devuelve el orden vigente. Devuelve la limpieza. */
export function bindReorderList({ kind, axis, getIds, onMove }) {
  return monitorForElements({
    canMonitor: ({ source }) => source.data.kind === kind,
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

/** La alternativa sin arrastrar («Mover arriba» es `offset: -1`). En los extremos no hace nada. */
export function moveItemBy({ id, offset, getIds, onMove }) {
  const ids = getIds();
  const startIndex = ids.indexOf(id);
  const destination = startIndex + offset;
  if (startIndex >= 0 && destination >= 0 && destination < ids.length) onMove(startIndex, destination);
}
