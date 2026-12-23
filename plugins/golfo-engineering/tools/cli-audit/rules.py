"""Reglas públicas de cli-audit. Cada hallazgo conserva su ID y explica la reparación."""

import json
from pathlib import Path
import re
import sys

from cells import width as visible_width
from pty_harness import strip_ansi

RULES = {
    "CLI001": ("Indicador de selección incorrecto", "Usá ◯ para opciones libres y ◉ para las marcadas. Reservá [ ] y [x] para texto plano."),
    "CLI002": ("Foco ambiguo", "Mostrá ❯ en una única opción y mantenelo separado de la marca."),
    "CLI003": ("Falta la guía de teclas", "Mostrá ↑/↓ para mover, Espacio para marcar y Enter para confirmar junto a la lista."),
    "CLI004": ("Falta el total de marcas", "Mostrá el contador de opciones marcadas junto a la pregunta, incluso cuando vale cero."),
    "CLI005": ("Espacio no alterna la opción enfocada", "Cambiá solo la marca de la fila enfocada y conservá el foco al redibujar."),
    "CLI006": ("La flecha no mueve el foco", "Mové ❯ a la opción siguiente sin perder las marcas existentes."),
    "CLI007": ("Contador desactualizado", "Actualizá el total al marcar y desmarcar, incluyendo las opciones ocultas por el filtro."),
    "CLI008": ("La cancelación no devuelve el código esperado", "Capturá Ctrl+C, limpiá la pregunta y salí con 130."),
    "CLI009": ("La salida no es un documento JSON", "Escribí un solo documento JSON en stdout. Mandá diagnósticos y progreso a stderr."),
    "CLI010": ("Código de salida inesperado", "Revisá el contrato de salida para la operación y usá --exit para indicar el valor esperado."),
    "CLI011": ("El comando no terminó a tiempo", "Evitá preguntas sin TTY o en CI. Acotá las esperas y comprobá el modo agente."),
    "CLI012": ("Falta la pregunta esperada", "Revisá el paso, el tamaño, la detección de agente y el texto indicado con --at o --step."),
    "CLI013": ("Cambió una marca ajena al foco", "Al pulsar Espacio conservá el estado de las demás filas de la selección."),
    "CLI014": ("La lista no volvió al estado inicial", "Al alternar dos veces la misma opción restaurá las marcas y el foco."),
    "CLI015": ("La selección y el contador no coinciden", "Si se ven todas las opciones, el total debe coincidir con la cantidad de ◉."),
    "CLI016": ("No se encontró la lista", "Usá el perfil choices sobre una lista activa con el puntero ❯."),
    "CLI017": ("Falta la posición o la ayuda de página", "Mostrá posición/total y PgUp/PgDn al tener opciones fuera de la ventana."),
    "CLI018": ("El contador y el desplazamiento no coinciden", "Indicá ↑ N más y ↓ N más con el total oculto en cada dirección."),
    "CLI019": ("La tecla de página no movió el foco esperado", "Avanzá o retrocedé a lo sumo una ventana y frená en los extremos."),
    "CLI020": ("La tecla de salida no permite salir desde el índice", "Anunciá F1 salir (⌃X en macOS) y terminá con código 0 restaurando el cursor."),
    "CLI021": ("La escala de estrellas no corresponde al valor", "Mostrá cinco posiciones, primero ★ y después ☆, y seleccioná entre una y cinco."),
    "CLI022": ("Las flechas no ajustan de a una estrella", "Usá ← y →, respetando los extremos 1 y 5."),
    "CLI023": ("No se confirmó la puntuación", "Al pulsar Enter mostrá el valor elegido como N/5."),
    "CLI024": ("Pista de entrada incorrecta", "Mostrá el ejemplo debajo de la pregunta y dejalo a la vista al escribir y al borrar."),
    "CLI025": ("Entrada sensible expuesta", "Enmascará cada carácter y omití el valor en el resumen."),
    "CLI026": ("El campo acepta letras o no avisa", "Aceptá 0–9 y un único - inicial en integer. Conservá los ceros y avisá al descartar otro carácter."),
    "CLI027": ("Ajuste horizontal inconsistente", "Mantené un solo segmento activo y actualizá el valor y la barra dentro de los límites."),
    "CLI028": ("No se conserva el orden", "Mové la opción enfocada con ←/→ y conservá su foco."),
    "CLI029": ("Confirmación ambigua", "Indicá qué opción está enfocada y mantenela al rechazar respuestas inválidas."),
    "CLI030": ("Confirmación exacta incorrecta", "Rechazá la entrada incorrecta sin continuar y enmascará la de producción."),
    "CLI031": ("Filtro incorrecto", "Mostrá la opción que coincide y recuperá la lista completa con Esc."),
    "CLI032": ("Falta el valor libre", "Agregá Otro… con entrada editable y Esc para volver."),
    "CLI033": ("Calendario sin navegación jerárquica", "Permití elegir año, mes y día con las flechas y Enter."),
    "VIS027": ("Muestras de color incompletas", "Usá una muestra distinta por fila con nombre visible y un único foco."),
    "CLI034": ("Interruptores inconsistentes", "Espacio cambia solo el interruptor enfocado. Distinguí sus estados por posición, color y Sí/No."),
    "CLI035": ("Paginación incorrecta", "Mostrá la página actual y el total y permití pasar a los siguientes registros."),
    "CLI036": ("Orden parcial o sin indicador", "Ordená la tabla completa antes de paginar e indicá la dirección en el encabezado."),
    "CLI037": ("El árbol pierde el estado", "Plegá solo la rama enfocada. Conservá las demás y restaurá los hijos al abrir."),
    "CLI038": ("Progreso incompleto", "Mostrá etapa, spinner, texto y porcentaje creciente. Al 100 % dejá la lista de etapas terminadas."),
    "CLI039": ("Selección exclusiva incorrecta", "En un select, ↑/↓ mueven un único ❯ y Enter elige. Si además hay marcas ◯ y ◉, separalas del foco y dejá una sola."),
    "VIS028": ("Estados indistinguibles", "Combiná un símbolo, una palabra y un color por estado."),
    "VIS029": ("Resumen incompleto", "Destacá el resultado en el borde de una sola caja y alineá las métricas con íconos."),
    "VIS030": ("Leyenda sí/no incompleta", "Incluí s sí, n no y el valor de Enter según el foco."),
    "CLI040": ("No se puede corregir el valor", "Mostrá el error junto al campo y conservá el texto editable hasta validarlo."),
    "CLI041": ("La tabla no recuperó su orden", "Seleccioná una columna con ←/→ y alterná ascendente, descendente y sin ordenar. Shift+S restaura la secuencia inicial."),
    "CLI042": ("No se pudo configurar la tabla", "Recalculá los totales al cambiar filas, columnas, tamaño y página de destino."),
    "VIS031": ("Hexadecimal ausente, desalineado o incorrecto", "Mostrá #RRGGBB alineado y del mismo color que la muestra en truecolor."),
    "CLI043": ("Paginación de colores incorrecta", "Mostrá posición/total y permití ir y volver con PgDn/PgUp."),
    "CLI044": ("No hay vista previa reversible", "Abrí el alta con +, mostrá el RGB y permití volver con Esc sin guardar."),
    "CLI045": ("Borrado de números incorrecto", "Anunciá Backspace borrar y Esc vaciar. Backspace quita un carácter y Esc borra también el signo."),
    "CLI047": ("Falta el segmento de filas por página", "T muestra tamaños habituales y Otro… con la cantidad activa resaltada."),
    "CLI048": ("El tamaño personalizado no se conserva", "Aplicá el entero elegido y permití desplazarse dentro de la página sin reducir su tamaño lógico."),
    "CLI046": ("Inicio o Fin no llega al extremo", "Usá Inicio y Fin para ir a la primera y última página."),
    "VIS032": ("Leyenda de tabla incompleta", "Mostrá los atajos de columna, orden, navegación, tamaño, filas, columnas, páginas, confirmación y salida."),
    "VIS033": ("La tabla no identifica la columna activa o el rango", "Resaltá el título entre corchetes y los valores de la columna. Incluí los totales y el intervalo visible."),
    "CLI049": ("Tabla no identificada", "Usá una captura de la tabla con encabezado y datos, dos espacios o separadores verticales."),
    "VIS034": ("Columnas desalineadas", "Mantené el número de columnas y alineá cada una a izquierda o derecha por celdas visibles."),
    "CLI050": ("El desplazamiento de página no coincide", "Mostrá ↑ N más y ↓ N más para las filas ocultas de la página actual."),
    "VIS035": ("Leyenda alejada del nombre", "Anclá las dos columnas al borde del dibujo y no al borde de la terminal."),
    "CLI051": ("La columna pierde su posición", "Shift+←/→ mueve la columna, su foco, su filtro y su orden."),
    "CLI052": ("No se actualizan las columnas", "En V mové con ←/→, alterná con Espacio, aplicá con Enter y descartá con Esc."),
    "CLI053": ("Combinación de filtros incorrecta", "Filtrá por la identidad de la columna, antes de ordenar y paginar. Permití alternar Y/O y limpiar."),
    "CLI054": ("Las flechas cambian otra unidad", "Mové el foco con ←/→ y ajustá solo la unidad enfocada con ↑/↓."),
    "CLI055": ("No se puede editar una unidad", "E abre la edición. Enter aplica los dígitos y deja la pregunta abierta."),
    "CLI056": ("La edición perdió el valor anterior", "Mostrá el rango junto al dato inválido y recuperá el valor con Esc."),
    "VIS038": ("La paleta no se puede personalizar", "En Ctrl+P mostrá Tab para editar colores HEX y conservá la pregunta al cancelar con Esc."),
    "VIS037": ("Falta el selector de tiempo o su leyenda", "Usá TimePicker con unidades consecutivas, como [ 2 h ] [ 15 m ], y mostrá las teclas disponibles."),
    "VIS036": ("Leyenda extensa sin columnas", "Separá los atajos largos en columnas verticales alineadas por ancho disponible."),
    "VIS024": ("Falta el emoji de una opción", "Anteponé un emoji a cada etiqueta en la lista con color."),
    "VIS025": ("Las descripciones no están alineadas", "Medí las etiquetas con emoji en celdas visibles y alineá el inicio de las descripciones."),
    "VIS026": ("El foco no usa el acento esperado", "Aplicá el color solicitado al puntero activo en truecolor."),
    "VIS001": ("Decoración en salida plana", "Desactivá ANSI, animaciones y movimientos del cursor cuando el stream no admite color."),
    "VIS002": ("Fila demasiado ancha", "Medí el ancho visible, acortá la descripción o apilá los datos antes de llegar al borde. Una URL, un mail o un ID van enteros aunque se pasen."),
    "VIS003": ("El cursor quedó oculto", "Restaurá la visibilidad del cursor en finally, también ante Ctrl+C."),
    "VIS004": ("Pantalla alternativa sin restaurar", "Devolvé la pantalla original al salir con unpin() en finally."),
    "VIS005": ("Cuadro sin cerrar", "Emparejá cada apertura DEC 2026 con su cierre en la misma escritura."),
    "VIS006": ("Borrado antes de pintar", "Sobrescribí primero las filas del encabezado y borrá solo el sobrante con CSI K."),
    "VIS007": ("Faltan controles del encabezado", "Mostrá Ctrl+E efectos, Ctrl+P paletas y Ctrl+F fuentes en la línea del encabezado."),
    "VIS008": ("Encabezado sin movimiento comprobable", "Usá el módulo de encabezado fijo con cuadros sincronizados y activá truecolor para la prueba."),
    "VIS014": ("Orden del encabezado incorrecto", "En terminales anchas alineá los atajos junto al nombre. En las demás dejá una fila vacía antes de la leyenda. Reservá una fila antes de la versión."),
    "VIS015": ("Teclas sin el mismo estilo", "Usá el mismo color de texto, fondo, negrita y espacio a ambos lados en todas las teclas."),
    "VIS019": ("Faltan combinaciones en la leyenda", "Incluí solo Ctrl+E, Ctrl+P y Ctrl+F según el contrato del encabezado fijo."),
    "VIS021": ("El selector no muestra la vista previa o no vuelve", "Ctrl+E, Ctrl+P y Ctrl+F abren listas. ↑/↓ previsualizan y Esc restaura la selección sin contestar la pregunta."),
    "VIS023": ("Efecto, paleta o fuente inicial inesperados", "Verificá --initial-effect, --initial-palette y --initial-font."),
    "VIS022": ("El selector no se superpone como modal", "Mostrá la lista en un marco centrado debajo del encabezado, sobre la pregunta existente."),
    "VIS018": ("Modo inicial inesperado", "Iniciá en manual salvo elección automática explícita. Verificá --initial-mode."),
    "VIS017": ("Falta una tecla solicitada", "Comprobá el estado de la pregunta y las etiquetas indicadas con --key."),
    "VIS010": ("El menú interactivo no distingue el foco con color", "Aplicá el acento al foco en terminales con color y conservá el puntero."),
    "VIS011": ("La pausa interrumpió la pregunta", "Dejá los atajos en el único lector y conservá la pregunta en el bloque vivo."),
    "CLI057": ("La ayuda no nombra todos los flags", "Generá la ayuda y el esquema desde la misma definición."),
    "CLI058": ("La versión no coincide con el esquema", "Imprimí la versión de la definición en stdout y salí con 0."),
    "CLI059": ("Un flag desconocido no se rechaza", "Salí con 2 antes de cualquier efecto, con stdout vacío y el flag en el error."),
    "CLI060": ("El error no nombra todos los flags que faltan", "Juntá los faltantes en un solo mensaje, con cada flag, y salí con 2."),
    "CLI061": ("Un valor inválido no se explica", "Salí con 2 y nombrá el flag y sus valores válidos. No preguntes."),
    "CLI062": ("No pregunta lo que falta", "En una terminal humana, abrí la primera pregunta en lugar de fallar o seguir sin el dato."),
    "CLI063": ("El armador no suma el flag elegido", "Al marcar un flag, sumalo al contador y al comando que se ve."),
    "CLI064": ("Deshacer no recupera el comando anterior", "Guardá el comando antes de cada cambio y restauralo con U."),
    "CLI065": ("La búsqueda de la ayuda no filtra", "Mostrá solo los flags que coinciden y recuperá la lista completa al limpiar."),
    "CLI066": ("La ayuda no entrega el comando", "Al salir, escribí el comando armado en stdout y salí con 0, sin ejecutarlo."),
    "CLI070": ("El error de --json no dice la causa", "Poné en error.message el motivo concreto, con el flag. Un agente lee stdout: no lo mandes a mirar stderr."),
    "CLI068": ("La pregunta repite la respuesta anterior", "Si queda una sola opción y es la que ya se eligió, no preguntes: seguí directo con la acción."),
    "CLI069": ("Un atajo anunciado que la terminal no distingue", "Ctrl+M, Ctrl+J, Ctrl+I, Ctrl+H y Ctrl+[ llegan como Enter, Tab, Backspace o Esc. Elegí otra letra."),
    "VIS039": ("Títulos de grupo incorrectos", "Usá al menos dos grupos y seis opciones, cada título en la columna 0 sobre su primera opción y con un renglón en blanco antes, salvo el primero. Un subgrupo va con dos espacios de sangría sobre su primera opción."),
    "VIS040": ("La navegación no usa el ícono de la fuente", "En «Volver atrás» y «Volver al menú principal» usá nf-fa-arrow_left (U+F060) y nf-fa-home (U+F015), o ← y ⌂ con NERD_FONT=0. Sin emoji."),
    "VIS041": ("Texto atenuado o leyenda al lado de un campo", "En el renglón de la pregunta dejá solo lo que se escribe. La pista, el valor por defecto y la leyenda van debajo, con un renglón en blanco antes de la leyenda."),
    "CLI071": ("El filtro no oculta lo que no coincide", "Al escribir dejá solo las opciones que coinciden. Probalo con una consulta que deje afuera alguna."),
    "CLI072": ("La mejor coincidencia no queda primera", "Ordená por relevancia: inicio de palabra, medio, iniciales, términos sueltos y, al final, la descripción. El foco va a la primera."),
    "CLI073": ("No encuentra por iniciales o términos sueltos", "Aceptá las iniciales de las palabras y los términos en cualquier orden, no solo el texto seguido."),
    "CLI074": ("Un error de tipeo no sugiere nada", "Si nada coincide, ofrecé lo parecido bajo el título «¿Quisiste decir?». La búsqueda difusa no tolera errores de tipeo."),
    "CLI075": ("El estado sin resultados es incorrecto", "Mostrá una fila atenuada que lo diga, no elijas nada con Enter y volvé a calcular la lista al borrar."),
    "CLI076": ("El foco se pierde al filtrar", "Al escribir enfocá la primera coincidencia y al limpiar conservá el elemento enfocado."),
    "CLI077": ("El filtro compara los códigos de color", "Sacá los escapes de la etiqueta antes de comparar."),
    "CLI078": ("Una tecla de edición no deja el texto esperado", "Letras y dígitos se escriben. Backspace borra uno, Ctrl+W una palabra y Ctrl+U todo. Supr, Inicio y Tab no cambian el texto."),
    "CLI079": ("La búsqueda distingue mayúsculas o acentos", "Compará en NFD, sin marcas y en minúsculas, tanto la etiqueta como lo escrito."),
    "CLI080": ("El contador no sigue al filtro", "Mostrá posición y total de las coincidencias y actualizalo con cada tecla."),
    "CLI081": ("Un operador de búsqueda devuelve otra cosa", "Hacé que ^inicio y !excluir funcionen y nombralos en la ayuda, o buscá el texto literal."),
    "CLI082": ("Las marcas no siguen al valor", "Guardá la marca por valor y no por posición. Espacio marca sin sumarse al filtro."),
    "CLI083": ("La respuesta de la selección múltiple es incorrecta", "Abrí sin marcas, avisá «Marcá al menos N.» sin confirmar y resumí los valores en el orden de la lista."),
    "CLI084": ("Marcar todo alcanza lo que el filtro oculta", "Aplicalo solo a las opciones a la vista."),
    "CLI085": ("Enter no elige la opción enfocada", "Movete con ↑/↓ y confirmá con Enter la fila que tiene ❯. No pidas un número."),
    "CLI086": ("La respuesta deja restos", "Borrá la lista, la leyenda y los errores, y dejá un solo renglón: ✓ pregunta › respuesta."),
    "CLI087": ("No se puede volver", "Ctrl+A reabre el paso anterior y Ctrl+S el menú principal, sin dejar respuestas viejas en el historial."),
    "CLI088": ("Buscar en todo no funciona", "Ctrl+R abre una lista agrupada con todas las acciones y Esc vuelve. Con texto escrito no hace nada y la leyenda no la nombra."),
    "CLI089": ("El menú numerado no valida", "Numerá desde 1, repetí la pregunta con el rango válido ante otro número o dígitos que no son ASCII, y elegí con Enter el valor (por defecto)."),
    "CLI090": ("La lista se rinde con pocas filas", "Achicá el encabezado, los títulos y la leyenda antes de pasar al menú numerado."),
    "CLI091": ("Inicio o Fin pierden el filtro o las marcas", "Llevá el foco a los extremos sin tocar lo escrito ni lo marcado."),
    "CLI092": ("Pregunta con una sola respuesta posible", "Usá ese valor, informalo y seguí."),
    "CLI093": ("No recuerda lo elegido", "Ofrecé primero y con el foco lo último elegido, marcado «último usado». Si el archivo no se puede leer, avisá y preguntá igual."),
    "CLI094": ("El elemento nuevo no se distingue del anterior", "Dejá la respuesta a la vista y abrí cada elemento con su encabezado, como «Invitación 2»."),
    "CLI095": ("Demasiados menús antes del formulario", "Usá dos niveles como máximo y separá las acciones con títulos."),
    "CLI109": ("El comando impreso no repite la corrida", "Imprimí todos los flags que respondió la persona, también los defaults, y comprobá que sin terminal dé la misma salida."),
    "CLI110": ("A la ayuda le faltan secciones", "Sumá un ejemplo completo y los códigos de salida 0, 2, 130 y 143 con su significado."),
    "CLI111": ("Un error de uso tapa la ayuda", "Con --help en cualquier posición mostrá la ayuda y salí con 0, aunque otro flag esté mal."),
    "CLI113": ("stdout redirigido no lleva solo datos", "Decidí si preguntar con stdin y stderr. Escribí las preguntas en stderr y dejá stdout para el resultado."),
    "CLI114": ("Una búsqueda vacía no se distingue de un error", "Salí con 0, dejá stdout vacío (con --json, una lista vacía) y contá en stderr qué se buscó."),
    "CLI115": ("El CLI acepta flags abreviados", "Desactivá las abreviaturas (allow_abbrev=False en argparse) y usá una sola letra en los flags cortos."),
    "CLI116": ("El error de uso muestra una traza o no apunta a la ayuda", "Escribí la causa en una línea y sumá «Corré <tool> --help»."),
    "CLI118": ("Una señal de agente o de CI no cambia el modo", "Sin preguntas y con código 2 ante CLAUDECODE, CODEX_SESSION_ID, HERMES_AGENT, <TOOL>_AGENT=1, CI o --no-input. <TOOL>_AGENT=0 las restaura."),
    "CLI119": ("El error de faltantes no alcanza para reintentar", "Listá los valores de cada flag que falta y un comando completo para rellenar."),
    "CLI120": ("El documento de error no tiene la forma esperada", "Devolvé ok false, un error.code de la lista de la ayuda y, si faltan flags, error.missing y error.retry_command. El código es el mismo que sin --json."),
    "CLI124": ("Abre un programa externo bajo un agente", "En modo agente no llames al paginador, al editor ni al navegador."),
    "CLI125": ("SIGTERM no limpia o sale con otro código", "Atendé SIGTERM igual que Ctrl+C, restaurá el cursor y salí con 143."),
    "CLI126": ("La cancelación se repite o muestra una traza", "Avisá una sola vez, ignorá el segundo Ctrl+C mientras se limpia y salí con 130 sin traza."),
    "CLI127": ("Cancelar dejó archivos", "No escribas nada antes de la última respuesta."),
    "CLI128": ("Cancelar un paso deja procesos o la línea sin limpiar", "Terminá los procesos hijos y borrá el spinner antes de salir."),
    "VIS049": ("El bloque del comando no se puede copiar", "Sangralo, poné un flag por renglón y terminá cada renglón, menos el último, con un espacio y una barra invertida."),
    "CLI096": ("Un atajo global pierde lo escrito", "Al volver del panel de efectos, repintá la pregunta con el mismo filtro y el mismo foco."),
    "CLI097": ("Ctrl+S congela la salida", "Apagá IXON mientras leés teclas, así Ctrl+S y Ctrl+Q llegan al programa."),
    "CLI098": ("Las teclas juntas o partidas se leen mal", "Separá la entrada por secuencias y no por lecturas. Esperá unos 50 ms antes de tomar un Esc suelto."),
    "CLI100": ("Cerrar la terminal cuenta como una respuesta", "Tratá el fin de la entrada y SIGHUP como una cancelación, con un código distinto de 0."),
    "CLI133": ("El secreto aparece en la salida o en una dirección", "Mandalo solo en una cabecera. No lo pongas en mensajes, comandos ni URL."),
    "CLI138": ("Repite una escritura a ciegas", "No reintentes un 4xx, salvo 429. Después de un 5xx, leé si el recurso ya existe antes de volver a escribir."),
    "CLI139": ("Una escritura fallida se da por buena o muestra una traza", "Salí con un código distinto de 0 y decí qué falló en una línea."),
    "CLI141": ("--dry-run falla o escribe", "Con --dry-run mostrá el plan, no mandes escrituras y salí con 0."),
    "VIS047": ("La leyenda no corresponde a la pregunta", "Mostrá solo las teclas que sirven en ese momento, debajo de la lista y después de un renglón en blanco."),
    "VIS048": ("La terminal no quedó como estaba", "Al salir, apagá el mouse y el pegado marcado, y restaurá la región de desplazamiento y el modo de entrada."),
    "VIS057": ("No se respeta la variable de color", "NO_COLOR con cualquier valor y FORCE_COLOR=0 quitan el color, y NO_COLOR gana. CI=false no es CI."),
    "VIS058": ("Más colores de los que admite la terminal", "Usá 24 bits solo con COLORTERM=truecolor, 256 si lo dice TERM y 16 en las demás."),
    "VIS062": ("Cambiar el tamaño rompe la pantalla", "Al recibir SIGWINCH, repintá el encabezado y la pregunta con el filtro y el foco intactos."),
    "VIS065": ("Tabla o recuadro demasiado ancho", "No pases de 80 columnas aunque la terminal sea más ancha."),
    "VIS066": ("Se pierden datos en una terminal angosta", "Apilá los datos o partí el texto entre palabras. No recortes, y dejá enteros los datos que se copian."),
    "VIS067": ("El color pasa de renglón o corta un emoji", "Cerrá el estilo al final de cada renglón y no pongas escapes adentro de un emoji compuesto."),
    "VIS070": ("Renglones en blanco de más", "Separá los bloques con un solo renglón en blanco."),
    "VIS053": ("La salida plana lleva emojis o íconos", "Sin terminal usá texto y símbolos simples como ✓, ✗ y →."),
    "VIS042": ("Las letras que coinciden no se distinguen", "Marcá esas letras, y ninguna otra, con inverso en la fila enfocada y subrayado en las demás. El color solo no alcanza."),
    "VIS043": ("Lo escrito en el filtro no se ve en la pregunta", "Mostralo después de ›, en el acento y en negrita. La leyenda no lleva «Filtrar»."),
    "VIS044": ("La ventana de opciones no se lee bien", "Atenuá ↑ N más y ↓ N más, cada uno en su fila, y dejá el foco en el centro mientras se pueda."),
    "VIS045": ("El panel de detalle está mal ubicado o pierde la lista", "Centralo con dos celdas de margen y hasta 56 de ancho. Enter y Esc vuelven al mismo filtro y foco."),
    "VIS046": ("El foco pisa un color que es parte del dato", "Conservá el color de la etiqueta y marcá la fila con ❯ y negrita."),
    "CLI099": ("Un atajo reservado anuncia otra acción", "Elegí otra letra. La lista de reservadas está en «Elegir un atajo» de native-prompts.md."),
    "CLI101": ("El mouse no funciona como el teclado", "Dejá que la rueda mueva el foco y el clic elija, pedí dos clics para borrar y apagalo en los campos y con PROMPT_MOUSE=0."),
    "CLI102": ("La confirmación no responde a sus teclas", "Arrancá en No si borra y en Sí en el resto, mové el foco con ←/→ y contestá con s o n."),
    "CLI103": ("La pista del campo no acompaña lo escrito", "Quitá «Enter usa…» al escribir, mostrá el error en su lugar y, sin color, poné la pista arriba."),
    "CLI104": ("Un secreto llega por argumento o deja ver su largo", "Aceptalo solo por archivo o stdin, no lo repitas en el error y resumilo con seis puntos."),
    "CLI105": ("«Otro…» pierde lo escrito", "Mostrala al filtrar «otro», abrí el campo con lo escrito si nada coincide y resumí el valor elegido."),
    "CLI106": ("El flag y la pregunta no validan igual", "Usá la misma función para los dos."),
    "CLI107": ("Un número acepta otra escritura", "Aceptá solo dígitos ASCII y rechazá 0 y negativos en los IDs."),
    "CLI108": ("La confirmación escrita no dice qué escribir", "Repetí en el error el texto que hay que escribir."),
    "CLI112": ("El armador no explica un flag o no entra", "Dejá a la vista el motivo de un flag que no combina y, con menos de 16 filas, imprimí la tabla."),
    "CLI117": ("El archivo de configuración no se valida", "Informá línea y columna, exigí un objeto, tratá null como ausente y rechazá un secreto sin mostrarlo."),
    "CLI121": ("Un agente usa una respuesta recordada", "Bajo un agente ignorá lo guardado y salí con 2 si falta el dato."),
    "CLI122": ("La acción peligrosa no frena sin su confirmación", "Sin el flag salí con 2 antes del primer pedido y nombrá el flag y --dry-run."),
    "CLI123": ("Falta el secreto y ya hubo pedidos", "Comprobá el secreto junto con los demás faltantes, antes del primer pedido."),
    "CLI129": ("Ctrl+C no corta si el proceso padre ignora SIGINT", "Leé Ctrl+C como tecla mientras la pregunta está abierta."),
    "CLI130": ("La nota de reintento no dice el máximo real", "Mostrá «reintentando, 2/N» con la constante que limita los intentos."),
    "CLI131": ("No respeta el tope de tiempo", "Al vencer --timeout salí con error.code timeout, lo hecho y resume_command."),
    "CLI132": ("El modo accesible redibuja la pantalla", "Escribí la pregunta y las opciones numeradas en orden, sin mover el cursor ni borrar."),
    "CLI135": ("Un valor que no existe no se corrige en un intento", "Salí con 2 antes de escribir, sugerí el parecido y nombrá --list."),
    "CLI136": ("Un permiso sin comprobar pasa por concedido", "Si la consulta falla, informalo y no salgas con 0. --check-access nunca escribe."),
    "CLI137": ("Escribe aunque la respuesta sea no o el recurso exista", "Un «no» sale con 0 sin escribir. Buscá el recurso antes de crearlo y avisá si ya está."),
    "CLI140": ("El registro de lo creado pierde datos o queda expuesto", "Guardá un archivo por alta con permisos 600, en una carpeta 700, y mostrá primero la más nueva en --history."),
    "CLI147": ("Pegar varios renglones contesta la pregunta", "Con el pegado marcado activo, tratá los saltos como texto y esperá Enter."),
    "CLI148": ("Un paso opcional corta la corrida o falla en silencio", "Avisá qué no se hizo y con qué permiso se completa, seguí y salí con 0."),
    "CLI146": ("En Windows no se comporta igual", "Tratá Ctrl+Break (SIGBREAK) como Ctrl+C e imprimí el comando con comillas que entiendan PowerShell y cmd."),
    "CLI149": ("La ayuda no explica el uso desde agentes", "Sumá una sección con la variable que fuerza el modo y los valores de error.code."),
    "CLI150": ("Una espera larga queda en silencio", "Sin terminal, escribí un renglón cada 20 s con qué se espera."),
    "VIS050": ("La ayuda no se adapta al ancho", "Limitá la tabla a 80 columnas y apilala sin perder texto en una terminal angosta."),
    "VIS051": ("La ayuda no distingue sus partes", "Diferenciá títulos y flags de las descripciones con color o peso."),
    "VIS052": ("La pregunta se mide en otro stream", "Medí el ancho en stderr, que es donde se dibuja."),
    "VIS054": ("El spinner no acompaña la espera", "Dibujá un cuadro cada 80 a 120 ms con el tiempo transcurrido, limpiá su renglón y quitalo sin terminal."),
    "VIS055": ("El spinner ignora el movimiento reducido", "Con la preferencia activa mostrá un texto quieto."),
    "VIS056": ("El comando tarda sin motivo", "Quitá las pausas y animaciones que no acompañan trabajo real."),
    "VIS059": ("Un color no se lee sobre el fondo", "Usá un tono con contraste de 3:1 o más sobre el fondo claro y el oscuro."),
    "VIS060": ("El encabezado aparece más de una vez", "Reutilizá el encabezado del menú al entrar a un subcomando."),
    "VIS061": ("La presentación no corresponde a la corrida", "Un informe lleva un renglón con nombre, versión y descripción. --version, --json, --quiet y un agente no llevan ninguno."),
    "VIS063": ("El estilo elegido no se guarda bien", "Guardá con Enter, descartá con Esc y arrancá la corrida siguiente con lo guardado."),
    "VIS064": ("La presentación no se adapta a poco espacio", "Con pocas filas no animes y a 40 columnas escribí nombre, versión y descripción como texto."),
    "VIS068": ("La terminal dibuja un carácter con otro ancho", "Cambiá ese emoji, CJK o bandera por uno que mida lo calculado, o medí las columnas con width-data.json."),
    "VIS069": ("El texto común lleva color", "Dejalo en el color predeterminado de la terminal y reservá el acento para títulos, foco y estados."),
    "VIS071": ("Regla de sección demasiado larga", "Limitala a 44 columnas."),
    "VIS072": ("El cierre del lote no se puede revisar", "Agrupá por resultado con título y contador, errores primero, sin secciones vacías ni motivos repetidos."),
    "VIS073": ("Un emoji no corresponde al valor", "Usá el del catálogo de vivid-visual-output."),
    "VIS074": ("Producción no tiene su cartel", "Mostrá arriba de la pregunta un cartel rojo de hasta 80 columnas con el nombre del entorno."),
    "VIS075": ("Los números no están a la derecha", "Alineá a la derecha las columnas de números y duraciones."),
    "VIS076": ("Un estado se reconoce solo por el glifo o el color", "Escribí la palabra junto al glifo y dale a cada estado su color."),
    "CLI067": ("El esquema de la ayuda está incompleto", "Devolvé name, version y flags, cada uno con flag y type, en --help --json."),
}

BOX = re.compile(r"^\s*(?:[❯>›→]\s*)?(\[[ xX✓]\]|[☑☐☒□■●○◉◯])\s+")
FOCUS = re.compile(r"^\s*❯\s+([◯◉])\s+(.+)$")
COUNT = re.compile(r"\b(\d+)\s+marcadas?\b", re.I)
INDIVISIBLE = re.compile(r"://|@|^[^\W_]*\d[\w-]{15,}$|^/\S+/")
BEGIN, END = "\x1b[?2026h", "\x1b[?2026l"


class Report:
    def __init__(self, profile):
        self.profile = profile
        self.checked = set()
        self.findings = []

    def check(self, code, passed, step, row=None, actual=None):
        self.checked.add(code)
        if not passed:
            message, fix = RULES[code]
            self.findings.append(dict(rule=code, severity="error", step=step, row=row, actual=actual, message=message, fix=fix))

    def result(self):
        failed = {item["rule"] for item in self.findings}
        return dict(schemaVersion=1, profile=self.profile, passed=sorted(self.checked - failed),
                    unchecked=sorted(RULES.keys() - self.checked), findings=self.findings)


def checklist(report, current):
    """Revisa la pantalla vigente y excluye las filas borradas del historial."""
    screen = current.viewport()
    boxes = []
    for row, line in enumerate(screen.splitlines(), 1):
        match = BOX.match(line)
        if match:
            boxes.append(match[1])
            report.check("CLI001", match[1] in ("◯", "◉"), "lista", row, match[1])
    if not boxes:
        report.check("CLI001", False, "lista", actual="sin indicadores reconocibles")
    report.check("CLI002", len(focused(screen)) == 1, "lista")
    report.check("CLI003", all(key in screen for key in ("↑", "↓", "Espacio", "Enter")), "lista")
    counter = COUNT.search(screen)
    report.check("CLI004", counter is not None, "lista")
    # Con una ventana o un filtro hay marcas que no se ven. Un `›` más arriba es una respuesta anterior.
    heading = next((line for line in screen.splitlines() if COUNT.search(line)), "")
    if counter and boxes and not re.search(r"[↑↓] \d+ más", screen) and "›" not in heading:
        report.check("CLI015", int(counter[1]) == boxes.count("◉"), "lista", actual=int(counter[1]))
    for row, line in enumerate(screen.splitlines()):
        match = FOCUS.match(line)
        if match:
            columns = [line.index("❯"), match.start(2)]
            report.check("VIS010", any(current.colored(row, column) for column in columns), "lista", row + 1)


def preserved_marks(before, after):
    """Las opciones fuera de la ventana siguen contando aunque el scroll oculte su marca."""
    def marks(snapshot):
        return {line[match.end():]: match[1] for line in snapshot.splitlines() if (match := BOX.match(line))}

    previous, current = COUNT.search(before), COUNT.search(after)
    if previous and (not current or previous[1] != current[1]):
        return False
    old, new = marks(before), marks(after)
    return all(old[label] == new[label] for label in old.keys() & new.keys())


def focused(screen):
    return [match.groups() for line in screen.splitlines() if (match := FOCUS.match(line))]


def toggled(report, before, after, step):
    old, new = focused(before), focused(after)
    changed = len(old) == len(new) == 1 and old[0][1] == new[0][1] and old[0][0] != new[0][0]
    report.check("CLI005", changed, step)
    other_rows = lambda text: [line.strip() for line in text.splitlines() if BOX.match(line) and not FOCUS.match(line)]
    report.check("CLI013", other_rows(before) == other_rows(after), step)
    previous, current = COUNT.search(before), COUNT.search(after)
    if previous and old:
        delta = 1 if old[0][0] == "◯" else -1
        report.check("CLI007", current and int(current[1]) == int(previous[1]) + delta, step)


# Mouse, foco y pegado marcado.
LEFT_ON_MODES = ("1000", "1002", "1003", "1004", "1006", "2004")
SCROLL_REGION = re.compile(r"\x1b\[(\d*(?:;\d*)?)r")


def is_full_region(parameters, rows):
    """`\\x1b[r`, o los límites escritos a mano: del primer renglón al último o más allá."""
    top, _, bottom = parameters.partition(";")
    return int(top or 1) <= 1 and (int(bottom or 0) == 0 or int(bottom) >= rows)


def terminal(report, raw, rows):
    for code, mode, start, end in (("VIS003", "25", "l", "h"), ("VIS004", "1049", "h", "l")):
        prefix = "\x1b[?" + mode
        if prefix + start in raw:
            report.check(code, raw.rfind(prefix + end) > raw.rfind(prefix + start), "salida")
    for mode in LEFT_ON_MODES:
        if f"\x1b[?{mode}h" in raw:
            report.check("VIS048", raw.rfind(f"\x1b[?{mode}l") > raw.rfind(f"\x1b[?{mode}h"), "salida", actual=f"?{mode}")
    regions = SCROLL_REGION.findall(raw)
    if any(regions):
        report.check("VIS048", is_full_region(regions[-1], rows), "salida", actual="región de desplazamiento")
    if BEGIN in raw or END in raw:
        controls = re.findall(r"\x1b\[\?2026[hl]", raw)
        report.check("VIS005", controls == [BEGIN, END] * (len(controls) // 2), "salida")


TERMINAL_UI = Path(__file__).resolve().parents[1] / "terminal-ui"
HEADER_CONTROLS = json.loads((TERMINAL_UI / "header-controls.json").read_text(encoding="utf-8"))
CONTROL_KEYS = json.loads((TERMINAL_UI / "control-keys.json").read_text(encoding="utf-8"))
SAME_BYTE_KEY = re.compile("(?<![\\w+])(?:" + "|".join(re.escape(key) + "|⌃" + re.escape(key[-1]) for key in CONTROL_KEYS["sameByte"]) + ")(?!\\w)", re.IGNORECASE)
HEADER_KEYS = tuple(action["key"] for action in HEADER_CONTROLS["actions"])
PROMPT_KEY = re.compile(r"(?<!\S)(?:↑/↓|↑↓|↑|↓|Espacio|Enter|escribí|Esc|Backspace|s|n)(?=\s+(?:mover|marcar|confirmar|elegir|filtrar|limpiar|volver|borrar|vaciar|sí|no)\b)", re.I)
METADATA = re.compile(r"^\s*v\d[\w.+-]*\s+·\s+\S")


def key_styles(report, current, positions):
    """Compara las celdas visibles de cada tecla, incluido el margen interior."""
    reference = None
    for row, start, end in positions:
        cells = current.screen[row]
        style = getattr(cells[start], "style", None)
        if reference is None:
            reference = style
        valid = (style and style == reference and style[1] and style[2]
                 and start > 0 and end < len(cells) and cells[start - 1] == cells[end] == " "
                 and all(getattr(cell, "style", None) == style for cell in cells[start - 1:end + 1]))
        report.check("VIS015", valid, "teclas", row + 1)


def available_keys(report, lines, step):
    """Ningún atajo a la vista puede ser el mismo byte que Enter, Tab, Backspace o Esc."""
    for row, line in enumerate(lines):
        match = SAME_BYTE_KEY.search(line)
        report.check("CLI069", match is None, step, row + 1, match and match[0])


def custom_keys(report, current, keys):
    """Busca etiquetas literales sin suponer idioma, acciones ni secuencias de teclado."""
    lines = current.viewport().splitlines()
    available_keys(report, lines, "teclas")
    positions = []
    for key in keys:
        pattern = re.compile(r"(?<![\w+])" + re.escape(key) + r"(?![\w+])")
        found = [(row, *match.span()) for row, line in enumerate(lines) for match in pattern.finditer(line)]
        report.check("VIS017", bool(found), "teclas")
        positions.extend(found)
    key_styles(report, current, positions)


def header_layout(report, current, settled=None):
    lines = current.viewport().splitlines()
    stable = settled.viewport().splitlines() if settled else lines
    metadata = next((index for index, line in enumerate(lines) if METADATA.match(line)), len(lines))
    matches = [(row, match) for row, line in enumerate(lines[:metadata])
               for match in re.finditer(r"(?<!\S)(?:(?:(?:Shift|Ctrl)\+)?F[2-5]|Ctrl\+[A-Z]|⌃[A-Z])(?=\s|$)", line)]
    names = [match[0] for _, match in matches]
    report.check("VIS007", all(key in names for key in HEADER_KEYS), "encabezado")
    report.check("VIS019", names == list(HEADER_KEYS), "leyenda")
    if not matches:
        report.check("VIS014", False, "encabezado")
        return
    row = matches[0][0]
    end = matches[-1][0]
    wide = current.columns >= HEADER_CONTROLS["sideColumns"]
    if wide:
        expected = [list(HEADER_KEYS)]
        left = matches[0][1].start()
        edge = max((len(line[:max(0, left - 1)].rstrip()) for line in stable[row:max(row, metadata - 2)]), default=0)
        report.check("VIS035", edge > 0 and 1 <= left - edge <= 6, "leyenda", row + 1)
        location = row == 1 and end < metadata - 1
    else:
        expected = [list(HEADER_KEYS)] if current.columns >= HEADER_CONTROLS["horizontalColumns"] else [[key] for key in HEADER_KEYS]
        location = row >= 2 and stable[row - 2].strip() and not lines[row - 1].strip() and metadata == end + 2
    actual = [[name for (index, _), name in zip(matches, names) if index == number] for number in range(row, end + 1)]
    ordered = (metadata < len(lines) and metadata >= 2 and location and actual == expected
               and (not lines[metadata - 1].strip() or re.match(r"^\s*[✦⚠]\s+\S", lines[metadata - 1])))
    report.check("VIS014", ordered, "encabezado", row + 1)
    positions = [(index, *match.span()) for index, match in matches]
    positions.extend((index, *match.span()) for index, line in enumerate(lines) if index > row + 1
                     for match in PROMPT_KEY.finditer(line))
    key_styles(report, current, positions)


def launcher(report, raw, current, settled=None):
    header_layout(report, current, settled)
    frames = [part.split(END)[0] for part in raw.split(BEGIN)[1:] if "\x1b7" in part.split(END)[0]]
    report.check("VIS008", len(set(frames)) > 1, "animación")
    report.check("VIS006", not re.search(r"\x1b\[2J|\x1b\[\d+;1H\x1b\[2K", raw), "animación")


def has_unbreakable_overflow(line, columns):
    """Una URL, un mail o un ID que no entra se deja entero: partido no se puede copiar."""
    indent = len(line) - len(line.lstrip())
    return any(INDIVISIBLE.search(word) and indent + visible_width(word) > columns for word in line.split())


# La ConPTY redibuja lo que se desplazó y ubica el cursor por su cuenta, aunque el programa escriba texto plano.
HOST_CURSOR = re.compile(r"\x1b\[\d+;1H")


def plain(report, output, columns, step):
    """`columns=None` no controla el ancho."""
    if sys.platform == "win32":
        output = HOST_CURSOR.sub("", output)
    report.check("VIS001", "\x1b" not in output and "\r" not in output.replace("\r\n", ""), step)
    for row, line in enumerate(strip_ansi(output).splitlines(), 1):
        line = line.expandtabs(8)
        width = visible_width(line)
        if columns:
            report.check("VIS002", width <= columns or has_unbreakable_overflow(line, columns), step, row, width)


def machine(report, output):
    try:
        json.loads(output, parse_constant=lambda token: int(token))
    except ValueError:
        report.check("CLI009", False, "stdout")
    else:
        report.check("CLI009", True, "stdout")
