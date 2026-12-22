# Elegir el contenedor de una edición o consulta

Dónde se abre lo que el usuario necesita para cambiar o consultar algo decide cuánto viaja su vista y su puntero, cuánto contexto pierde y cuántos clics le cuesta cerrar. Esta guía es para **tareas** (editar, elegir, consultar, crear). El diálogo como **canal de feedback** (confirmar algo irreversible, avisar de un conflicto) lo decide `ui-ux-flow-patterns`.

## Preguntas, en orden

1. **¿El usuario tiene que decidir antes de seguir, o el error sería irreversible?** → Diálogo modal. Bloquea a propósito.
2. **¿Cambia un valor sobre el propio dato** (el nombre de un ítem, una cantidad en una celda, un estado)? → Edición en el lugar.
3. **¿Son pocos controles (uno a tres) ligados a un botón, y el cambio se aplica al momento?** → Popover anclado al botón. En pantallas compactas, hoja inferior.
4. **¿Es una lista de acciones sobre un objeto?** → Menú desplegable o contextual, anclado.
5. **¿Es un formulario mediano o un detalle que se consulta mientras se mira la lista?** → Panel lateral (drawer); la lista queda a la vista.
6. **¿Es largo, se comparte por enlace, o es la tarea principal de ese momento?** → Página propia, con su URL.

## Tabla de contenedores

| Contenedor | Distancia desde el disparador | Contexto | Cierre | No usar para |
|---|---|---|---|---|
| Edición en el lugar | Nula: el control aparece donde estaba el valor | Todo visible | Enter guarda, Escape descarta, perder el foco guarda o descarta según la convención del proyecto | Valores que necesitan varios campos juntos |
| Popover anclado | Mínima: junto al botón, del lado con espacio | Visible, sin fondo bloqueante | Clic afuera o Escape; el cambio ya se aplicó | Advertencias (se descartan sin querer), decisiones obligatorias, contenido con scroll largo, formularios |
| Menú (desplegable, contextual) | Mínima; el contextual aparece donde está el puntero | Visible | Elegir una opción, clic afuera o Escape | Contenido que no son acciones u opciones |
| Panel lateral | Media: borde de la pantalla | La lista o la página siguen a la vista | Botón de cierre, Escape; si edita, guardar explícito o automático | Una decisión de un solo valor (sobra) |
| Hoja inferior (móvil) | Baja en el celular: zona del pulgar | Parcial | Deslizar hacia abajo, tocar afuera, Escape | Escritorio con puntero (queda lejos de todo) |
| Diálogo modal | Alta: centro de la pantalla | Tapado a propósito | Acciones explícitas, Escape equivale a cancelar | Ajustes frecuentes y no bloqueantes |
| Página | Cambio de pantalla | Se pierde, salvo que la URL lo conserve | Navegar atrás | Ajustes chicos que interrumpen otra tarea |

## Reglas de cada contenedor

- **Popover.** Anclado al disparador, sin tapar el disparador ni lo que se necesita ver; no se abre uno desde otro (cerrar el actual antes). El disparador expone `aria-expanded` y `aria-controls` o `aria-haspopup`. Si tiene controles, el foco entra al primero al abrir y vuelve al disparador al cerrar; no atrapa el foco porque no es modal. En la web, el atributo `popover` con posicionamiento por anclaje, o el primitivo del proyecto (Radix, Floating UI, el de su librería de componentes).
- **Edición en el lugar.** El valor se ve como texto con una pista de que es editable (ícono al foco o al pasar el mouse, cursor); el control conserva el ancho para que la fila no salte; el error queda junto al campo y no descarta lo escrito. Cómo se entra, se guarda y se sale: [direct-manipulation.md](direct-manipulation.md#edición-en-el-lugar).
- **Panel lateral.** Si deja usar la página de atrás, no es modal: no atrapa el foco. Si la bloquea, se comporta como un diálogo.
- **Diálogo modal.** Foco al abrir, foco atrapado, Escape cierra, foco de vuelta al disparador (detalles en `ui-ux-flow-patterns`). Un diálogo anidado para un alta inline se justifica porque la tarea de atrás espera ese dato.

## Pantallas chicas y táctiles

La distancia se mide desde donde está el dedo, no desde el botón. En un celular sostenido con una mano, una hoja inferior queda en la zona del pulgar y puede ser **más cercana** que un popover anclado a un botón de arriba. Por eso:

- En anchos compactos el popover pasa a hoja inferior (Apple recomienda no usar popovers en tamaños compactos), con el mismo contenido y el mismo cierre sin «Listo» si el cambio se aplica al momento.
- Las acciones primarias de la tarea frecuente van abajo, al alcance del pulgar, con áreas de toque de 44 × 44.
- Lo que solo aparece al pasar el mouse no existe en táctil: tiene que tener otro camino visible.

## Cómo comparar dos opciones

Medir con el [medidor](journey-measurement.md#medir-en-el-navegador) las dos variantes del mismo recorrido (abrir, cambiar el valor, volver a la tarea): distancia total del puntero, objetivos tocados y su índice de dificultad. Si no se pueden medir las dos, comparar el índice de dificultad de Fitts del primer movimiento (del disparador al primer control): `log2(distancia / ancho + 1)`.
