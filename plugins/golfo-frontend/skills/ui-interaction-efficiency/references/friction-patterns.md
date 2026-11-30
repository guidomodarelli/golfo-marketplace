# Catálogo de fricciones

Cada patrón trae la **señal** (cómo se reconoce en el código o en el recorrido), **por qué cuesta**, la **solución**, **cuándo no** aplicarla y el **test** que deja el recorrido nuevo protegido. Las cifras de costo salen de [journey-measurement.md](journey-measurement.md).

## Contenido

1. [Dependencia sin salida (alta inline)](#1-dependencia-sin-salida-alta-inline)
2. [Contenedor lejos del disparador](#2-contenedor-lejos-del-disparador)
3. [Destino profundo o difícil de encontrar](#3-destino-profundo-o-difícil-de-encontrar)
4. [Acción frecuente escondida o lejos](#4-acción-frecuente-escondida-o-lejos)
5. [Reingreso de datos que el sistema ya sabe](#5-reingreso-de-datos-que-el-sistema-ya-sabe)
6. [Contexto perdido](#6-contexto-perdido)
7. [Elección larga sin búsqueda ni orden útil](#7-elección-larga-sin-búsqueda-ni-orden-útil)
8. [Pasos de ceremonia](#8-pasos-de-ceremonia)
9. [Carga de datos que obliga a soltar el teclado](#9-carga-de-datos-que-obliga-a-soltar-el-teclado)
10. [Objetivos chicos, juntos o en túneles](#10-objetivos-chicos-juntos-o-en-túneles)

## 1. Dependencia sin salida (alta inline)

**Señal.** Un formulario tiene un selector de una entidad relacionada (clave foránea: categoría, proveedor, cliente, etiqueta, proyecto, unidad, depósito) y la única forma de crearla está en otra ruta o pantalla. En el código: el selector solo lista lo existente y el alta vive en otra página; el desplegable muestra «No hay categorías» sin acción; un test end-to-end navega a otra sección y vuelve.

**Por qué cuesta.** El usuario descubre que falta algo **en el medio** de su tarea. Salir a crearlo suma pantallas, lo obliga a recordar qué estaba haciendo y, si el formulario no guarda borrador, a cargar todo de nuevo. Es el peor patrón del catálogo porque combina `sale-del-contexto`, `ida-y-vuelta`, `pierde-lo-cargado` y `reingreso`.

**Solución: la escalera.** De peor a mejor, según la evolución real del caso del gestor de stock:

| Escalón | Cómo funciona | Qué resuelve y qué deja |
|---|---|---|
| 0. Salir y volver | Cerrar el formulario, ir a la sección, crear, volver y rehacer | Nada: es el punto de partida |
| 1. Botón junto al selector | «Nueva categoría» al lado del campo abre un diálogo anidado; al guardar, el borrador sigue intacto y la nueva queda elegida | Resuelve la pérdida y la ida y vuelta; agrega un objetivo más al formulario, lejos de donde el usuario descubre la falta |
| 2. Acción dentro del desplegable | Una opción fija al final de la lista, «+ Nueva categoría», abre el mismo alta | El usuario la encuentra justo donde mira cuando ve que falta; un objetivo menos en el formulario |
| 3. Crear desde lo escrito | Si lo que escribió en la búsqueda no coincide con ninguna opción, al final aparece «Crear «Textiles»»; crea con ese texto y la deja elegida | Cero tipeo extra: el nombre ya estaba escrito. Si la entidad necesita más datos obligatorios, abre el alta con el nombre precargado |

Llegar al escalón 3 cuando la entidad se crea solo con el nombre (etiquetas, categorías simples, clientes ocasionales en una venta); quedarse en el 2 con el nombre precargado cuando pide más datos.

**Reglas de implementación.**

- Solo si la persona tiene permiso de crear esa entidad; sin permiso, la opción no aparece (no deshabilitada sin motivo).
- Comparar lo escrito contra las opciones sin distinguir mayúsculas, acentos ni espacios repetidos: si hay coincidencia exacta normalizada, ofrecer elegirla y no crear un duplicado.
- La creación espera al servidor: el control muestra «Creando…», ignora un segundo Enter y, si falla, muestra el error junto al selector y **conserva el texto escrito**. Qué se ve en cada estado sale de `ui-ux-flow-patterns`; si la creación puede ser optimista, de `optimistic-action-mutations`.
- Al terminar, la entidad nueva queda elegida, aparece en las demás listas que la muestran (invalidar la caché correspondiente) y el foco vuelve al selector.
- El borrador del formulario padre nunca se pierde: el alta es un diálogo anidado, un panel o una creación directa, no una navegación.
- La opción que abre un diálogo lleva `aria-haspopup="dialog"`; el diálogo anidado tiene su propio nombre accesible («Nueva categoría»). El patrón de teclado del combobox sigue funcionando: flechas hasta la acción y Enter la ejecuta.
- Si al crearse la entidad cambian valores heredados del formulario (por ejemplo, el recargo de la categoría), reflejarlo en el momento.

**Cuándo no.** Entidades que requieren un proceso propio (alta de un usuario con invitación por mail, un proveedor que pasa por aprobación): ahí el alta inline crea un pendiente o un borrador, o el selector explica cómo conseguirla, pero no simula un alta completa.

**Test.** End-to-end que llena varios campos del formulario, crea la entidad desde el selector y comprueba que los campos conservan sus valores, que la entidad quedó elegida y que se guarda con el formulario. Otro que escribe un nombre existente con otra capitalización y no ofrece crear un duplicado.

## 2. Contenedor lejos del disparador

**Señal.** Un control abre un modal centrado, una hoja inferior en escritorio o una página nueva para ajustar uno a tres valores; el contenedor tiene un solo campo y un botón «Listo» o «Aceptar»; el fondo se difumina y tapa justo lo que el usuario necesita ver para decidir.

**Por qué cuesta.** La vista y el puntero viajan desde el botón hasta el centro de la pantalla (más distancia en la ley de Fitts), el fondo esconde el contexto, y cerrar suma un objetivo más. Para un ajuste frecuente, ese costo se paga cada vez.

**Solución.** Popover anclado al disparador, del lado donde hay espacio, sin tapar el botón ni lo que se necesita ver; sin fondo bloqueante; se cierra con clic afuera o Escape y aplica el cambio al momento, así que no necesita «Listo». Para un valor sobre el propio dato (un nombre, una cantidad en una celda), edición en el lugar. La decisión completa entre contenedores está en [container-choice.md](container-choice.md).

**Caso real.** En el editor de guiones, «Cuánto dura» pasó de una hoja (abajo en el celular, centrada en la compu, con la página difuminada) a un popover pegado al botón «45 s», con el mismo contenido. Sin «Listo»: se cierra tocando afuera o con Escape. El foco va al control al abrir y vuelve al botón al cerrar.

**Cuándo no.** Una decisión que hay que tomar antes de seguir o que no se puede deshacer (diálogo modal, según `ui-ux-flow-patterns`); un formulario de varios campos (panel lateral o página); una pantalla compacta donde el popover no entra (hoja inferior: en el celular queda en la zona del pulgar).

**Test.** El contenedor se abre al activar el botón, queda posicionado junto a él (sin fondo modal), Escape lo cierra y el foco vuelve al disparador; el valor elegido se refleja sin un paso de confirmación.

## 3. Destino profundo o difícil de encontrar

**Señal.** Páginas o configuraciones a tres niveles o más; una barra lateral con muchas entradas; configuraciones repartidas en pestañas sin buscador; la misma entidad (un producto, un cliente) se busca entrando primero a su sección; el usuario pregunta «¿dónde estaba…?».

**Por qué cuesta.** Cada nivel es un clic y una decisión (buscar con la vista entre las opciones), y obliga a recordar dónde vive cada cosa en lugar de reconocerla.

**Solución.** Según el caso, en [accelerators.md](accelerators.md): command palette (Ctrl/Cmd+K) para destinos y acciones, buscador de configuraciones, buscador global de la entidad central en la barra de navegación, recientes y fijados, y enlaces directos que abren el destino exacto.

**Cuándo no.** Una app con cuatro o cinco pantallas: la navegación visible ya es un clic y una paleta no se aprende.

**Test.** Desde cualquier pantalla, el atajo abre el buscador, escribir parte del nombre (sin acentos) encuentra el destino y Enter llega a él.

## 4. Acción frecuente escondida o lejos

**Señal.** La acción más usada de cada fila vive dentro de un menú «…»; el botón «Guardar» está arriba de un formulario largo que el usuario termina abajo; las acciones aparecen solo al pasar el mouse (no existen en una pantalla táctil); el botón primario es chico o está pegado a uno destructivo.

**Por qué cuesta.** Un menú intermedio duplica los objetivos (abrir y elegir) y esconde la opción; un botón lejos del último campo obliga a recorrer toda la pantalla.

**Solución.** Sacar a la vista la acción principal (una o dos por fila); barra de acciones fija al pie de los formularios largos o el botón justo después del último campo; acciones de fila visibles o reveladas también con el foco del teclado; menú contextual (clic derecho o toque largo) como acelerador en listas densas, nunca como único camino; selección múltiple y acción masiva cuando la misma acción se repite fila por fila.

**Cuándo no.** No sacar todo a la vista: cada opción visible suma tiempo de decisión (ley de Hick-Hyman) y ruido. Las acciones raras o destructivas se quedan en el menú.

**Test.** La acción frecuente es alcanzable sin abrir un menú y por teclado; la masiva actúa sobre todas las filas elegidas.

## 5. Reingreso de datos que el sistema ya sabe

**Señal.** Un formulario arranca vacío cuando hay un valor obvio (la fecha de hoy, el depósito que el usuario usa siempre, la moneda de la empresa, la categoría del último producto que cargó); el alta abierta desde una búsqueda no precarga lo buscado; una carga en lote reabre el formulario de cero; el mismo dato se pide en dos pasos.

**Por qué cuesta.** Tipear es el operador más caro del recorrido (un carácter por tecla) y retipear lo que el sistema ya tiene es puro costo, con riesgo de error.

**Solución.** Valores sugeridos con su origen visible («heredado de la categoría», «el último que usaste»); recordar la última elección por usuario; precargar desde la búsqueda; «Guardar y crear otro» que conserva los campos compartidos y devuelve el foco al primero; duplicar un ítem; edición masiva; pegar varias filas o importar.

**Cuándo no.** Un valor por defecto no puede esconder una decisión importante (un precio, el destinatario de un pago, una cantidad a facturar): ahí el campo queda vacío o el sugerido se muestra como tal y se confirma.

**Test.** Abrir el alta desde una búsqueda precarga el texto; «Guardar y crear otro» conserva los campos compartidos y limpia los propios.

## 6. Contexto perdido

**Señal.** Abrir un detalle reemplaza la lista y al volver se pierden filtros, página y scroll; cancelar o un error borra lo cargado; consultar un dato (el stock de un producto en medio de una venta) obliga a salir del formulario; los «links» son botones que navegan, así que no se pueden abrir en otra pestaña.

**Por qué cuesta.** Reconstruir el contexto (volver a filtrar, buscar la fila, recordar qué faltaba) cuesta más que la tarea que lo interrumpió.

**Solución.** Filtros, orden y página en la URL; restaurar el scroll al volver; detalle en un panel lateral junto a la lista; borrador guardado al salir y ofrecido al volver; consulta rápida en un popover o tarjeta flotante sin salir del formulario; enlaces reales (`<a href>`) para lo que es navegación.

**Cuándo no.** Datos sensibles que no deben quedar en la URL ni en un borrador local (ver las reglas de privacidad del proyecto).

**Test.** Filtrar, abrir un detalle y volver conserva el filtro y la fila a la vista; recargar la página con la URL mantiene el filtro.

## 7. Elección larga sin búsqueda ni orden útil

**Señal.** Un `<select>` con decenas de opciones en orden alfabético cuando tres se usan siempre; un desplegable propio que no deja escribir para filtrar; dos o tres opciones escondidas detrás de un desplegable.

**Por qué cuesta.** Recorrer una lista larga con la vista crece con cada opción; abrir un desplegable para ver tres opciones es un clic de más.

**Solución.** Combobox con búsqueda desde unas diez opciones, con la coincidencia resaltada y tolerante a acentos; los más usados o recientes arriba; preseleccionar lo más probable. Para dos a cinco opciones, controles visibles (botones segmentados, radios): se ven y se eligen con un solo clic.

**Test.** Escribir parte del nombre sin acentos filtra; flechas y Enter eligen; las opciones frecuentes aparecen primero.

## 8. Pasos de ceremonia

**Señal.** Un botón «Editar» que hay que tocar antes de poder cambiar un campo; un asistente de varios pasos obligatorio también para el usuario que ya sabe qué cargar; diálogos de confirmación para acciones que se pueden deshacer; un «Guardar» aparte para un interruptor.

**Por qué cuesta.** Cada paso que no aporta información ni seguridad es un clic, una decisión y una espera.

**Solución.** Edición directa con guardado automático (su indicador de estado según `ui-ux-flow-patterns`); el asistente para la primera vez y una «ficha completa» para el recurrente; deshacer en lugar de confirmar para lo reversible (la regla está en `ui-ux-flow-patterns`); interruptores que aplican al momento.

**Cuándo no.** Cambios que tienen que revisarse juntos antes de aplicarse (una configuración de facturación, una migración): ahí el «Guardar» explícito protege.

## 9. Carga de datos que obliga a soltar el teclado

**Señal.** En un formulario que se completa muchas veces seguidas (punto de venta, carga de stock, registro de horas) hay un desplegable propio que no responde al teclado, Enter no envía, el foco no va al primer campo al abrir, el orden de Tab salta, o hay que tomar el mouse para «Agregar ítem».

**Por qué cuesta.** Cada cambio entre teclado y mouse suma el movimiento de la mano y un apuntado (unos 1,5 s en KLM). En cien cargas por día, son minutos.

**Solución.** Comboboxes con teclado completo (escribir, flechas, Enter); Enter envía el formulario y Ctrl/Cmd+Enter el área de texto; foco en el primer campo al abrir; foco en el lugar lógico después de guardar; atajo para «Guardar y crear otro» y para agregar una línea. Ver [atajos](accelerators.md#atajos-de-teclado).

**Test.** El recorrido completo de una carga se hace solo con teclado.

## 10. Objetivos chicos, juntos o en túneles

**Señal.** Íconos de 16 px sin área clickeable alrededor; acciones pegadas entre sí o junto a una destructiva; submenús que se abren al pasar el mouse y se cierran si el puntero se desvía; el área clickeable es solo el texto y no toda la fila.

**Por qué cuesta.** Un objetivo chico tarda más en alcanzarse y se erra más (ley de Fitts); un submenú por hover obliga a llevar el puntero por un pasillo angosto (ley de dirección o *steering law*) y castiga el desvío.

**Solución.** Área de toque de al menos 24 × 24 px CSS (WCAG 2.5.8, nivel AA) y 44 × 44 en táctil; separar las acciones destructivas; filas y tarjetas enteras clickeables cuando abren lo mismo; submenús que se abren con clic o que toleran el desvío (triángulo de tolerancia hacia el submenú).

**Test.** Medir con el [medidor](journey-measurement.md#medir-en-el-navegador) el tamaño de los objetivos del recorrido: ninguno por debajo del mínimo.
