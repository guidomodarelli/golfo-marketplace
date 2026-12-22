# Catálogo de simplificaciones

Patrones sacados del historial de una app real de uso diario, un mapa de trabajo personal que pasó de varias vistas y paneles a una sola superficie donde se hace todo. Cada uno dice qué se hizo, por qué simplifica y qué hay que cuidar. Son evidencia de un producto, no leyes: usar el que encaje con la tarea.

- [Sacar superficies](#sacar-superficies)
- [Llevar la acción al dato](#llevar-la-acción-al-dato)
- [Que lo haga el sistema](#que-lo-haga-el-sistema)
- [Un solo camino para encontrar](#un-solo-camino-para-encontrar)
- [Que nada se mueva solo](#que-nada-se-mueva-solo)
- [Menos ruido](#menos-ruido)
- [Lo que se simplificó de más](#lo-que-se-simplificó-de-más)

## Sacar superficies

| Antes | Después | Qué cuidar |
|---|---|---|
| Cinco vistas sobre los mismos datos (hoy, reunión diaria, línea de tiempo, tablero y mapa) | Una sola, que abre directo, sin selector | Primero lograr que la vista que queda haga todo; recién después sacar las otras. Lo que aportaban (filtrar por período, copiar un resumen) pasó a ser un filtro o una acción |
| Panel general de edición al costado, con interruptor, comando y preferencia para mostrarlo | Cada dato se edita donde se ve. Antes de borrarlo, el panel se volvió opcional | Buscar qué era accesible **solo** ahí (la actividad de una nota) y darle otro lugar |
| Una función que ya no se usaba, con botones, avisos, vista previa y servidor propio | Retirada entera | Sacar también comandos, atajos, ayuda, textos y mensajes que la nombran. Los datos guardados y los respaldos siguen siendo legibles |
| Contenido dentro de una tarjeta con borde, fondo, título repetido y scroll propio | Ocupa toda la ventana, con una barra compacta | Un solo scroll y un solo título por vista |
| Ajustes en una ventana flotante | Una página plana: índice, buscador y una sección por vez | Conservar los borradores al cambiar de sección |

Al retirar una pantalla, sus enlaces viejos llevan al destino equivalente y nunca a un error. Retirar en dos pasos (opcional, después afuera) muestra si alguien la extraña.

## Llevar la acción al dato

- **Cada dato visible es su propio control.** Un clic en el estado, la fecha o la persona abre su selector encima, y una tecla hace lo mismo. Cómo entrar y salir de la edición: [direct-manipulation.md](direct-manipulation.md).
- **Alta en ráfaga.** «Agregar» abre un campo; Enter crea y deja otro listo debajo. Pegar varias líneas crea un elemento por línea y respeta la sangría.
- **Escribir los datos en el nombre.** Una sintaxis corta (`#tipo @persona !fecha`) carga todo sin tocar otro campo, con vista previa de lo que entendió. Es un acelerador: los selectores siguen estando.
- **Editar el resultado, no su código.** El texto con formato se edita con formato, y un diagrama, tocando el dibujo. La versión en código queda para quien la quiera.
- **El primer clic responde ya.** Esperar para saber si viene un doble clic demoraba medio segundo cada apertura. Se ejecuta el clic simple y, si llega el segundo, se revierte y se edita (la mediana bajó de 505 a 8 ms).
- **Varios a la vez.** Seleccionar con un rectángulo y mover el grupo, con un solo «Deshacer» para todo, en lugar de repetir la acción.
- **Marcar algo como hecho completa lo de adentro,** en un paso que dice cuántos cambió y se deshace entero.

## Que lo haga el sistema

- **Sugerir en vez de preguntar.** El tipo de un elemento nuevo sale de sus hermanos y de lo que el usuario suele elegir. Solo preselecciona: se cambia con un clic y nada más depende de eso.
- **Heredar.** Un valor que se repite en toda una rama se define una vez arriba.
- **Recordar dónde estaba** (posición, sección, borrador) al volver o recargar.
- **Guardar y respaldar solo,** y avisar únicamente cuando falla o falta un permiso.
- **Ordenar por lo que importa ahora** (lo que está en curso primero), con orden manual donde el usuario lo eligió.

## Un solo camino para encontrar

- Un buscador global que junta destinos, acciones y contenido, sin distinguir tildes. Dos buscadores con el mismo atajo confunden: el global se queda con Ctrl/Cmd+K y el local usa `/`.
- Un menú contextual largo se agrupa por tarea y suma un campo para filtrar. Lo más usado queda en el primer nivel, y una acción única no se esconde en un submenú.
- Los atajos salen de una sola definición, que alimenta el menú, la ayuda y los tooltips, y se muestran como en la plataforma del usuario (`⌘K` o `Ctrl+K`).

## Que nada se mueva solo

- Los avisos flotan en una esquina: no empujan el contenido.
- Abrir o cerrar un panel no cambia la posición de lo que se estaba mirando. El texto en edición tiene la misma medida que el texto leído.
- Entrar, salir y pasar de un elemento a otro usan el mismo movimiento y la misma duración. Con movimiento reducido, se llega de inmediato.
- El zoom mantiene bajo el puntero lo que estaba bajo el puntero.
- La acción principal sigue a la vista al desplazarse, y su destino no cambia por un movimiento mínimo.

## Menos ruido

- Lo esperable va neutro y lo que pide atención lleva color con su texto. Un «al día» en verde en cada fila no informa nada.
- Un dato vacío no se dibuja, o aparece solo en el elemento elegido como «Agregar descripción».
- Un color de acento, un tema y un título por pantalla, si nadie necesita más.
- Una acción que se repite en todas partes va sin fondo: se encuentra igual y no compite con el contenido.
- El control nativo del sistema (la fecha, por ejemplo) antes que uno propio, si alcanza.

## Lo que se simplificó de más

Vueltas atrás del mismo proyecto. Revisarlas antes de repetir el error:

- **Borrar sin confirmar.** Se sacó la confirmación porque existía «Deshacer», y después volvió: ahora cada borrado se confirma en un popover junto al botón, y «Deshacer» sigue. Mover, renombrar o cambiar un estado no se confirman. Para borrar, seguir la regla del proyecto; si no hay, decidir con `ui-ux-flow-patterns`.
- **La ayuda en un popover angosto.** Una lista larga de atajos no entraba bien contra el borde y pasó a un diálogo centrado. Lo anclado es para contenido corto.
- **Una acción demasiado discreta.** «Agregar» se perdía al desplazarse; se le dio fondo, quedó con demasiado peso y terminó sin fondo, pero más alta y siempre a la vista. Bajarle el ruido a un control no es achicarlo.
- **Gestos sin equivalente.** Todo lo que se arrastra también se hace desde el menú y con teclado.
