# Linter de CLIs existentes

Se ejecuta desde la raíz del plugin con Python 3.9 o superior. En Windows, la pseudoconsola requiere `pywinpty`. El mismo comando sirve para una implementación en cualquier lenguaje. No lee su código.

## Protocolo para agentes

1. Inventariar las pantallas y los comandos seguros. Ejecutar antes y después de editar con los mismos argumentos y dimensiones. Para un programa que pueda publicar, borrar o cobrar, usar fixtures aisladas, un modo de simulación o una captura. Una PTY ejecuta de verdad el comando. El linter no añade flags ni conoce los efectos de cada tecla.
2. Elegir los perfiles aplicables y agregar `--json`. Cada invocación prueba una sola ruta. Usar `--step "texto de la pregunta" enter` por cada paso previo, en orden. El linter espera `--at` antes de probar la pantalla. No usar secretos como argumentos ni como marcadores. En las pruebas interactivas de una herramienta que detecta agentes, usar el override propio de esa herramienta solo sobre el proceso de prueba.
3. Agrupar `findings` por `rule` y corregir el componente que genera la salida. Cada hallazgo entrega `step`, `row` (desde 1 cuando corresponde), `actual` si el dato es seguro, `message` y `fix`. Listar las reglas con `python3 tools/cli-audit/audit.py --rules`.
4. Repetir. 0 indica que pasaron las reglas evaluadas, 1 que hubo hallazgos y 2 que no se pudo hacer la prueba. Reportar los perfiles corridos y los límites. `unchecked` no acredita conformidad. La captura de una pantalla estática no prueba el comportamiento del teclado. La visibilidad, el color y el ancho son aproximaciones basadas en VT y Unicode, no una medición del contraste del monitor ni de la fuente.

## Contrato del encabezado fijo

En macOS, mostrar ⌃ (Control) y una letra en los ocho lugares de la leyenda. Así se evita Fn y los [atajos de foco de macOS](https://support.apple.com/es-lamr/102650). Las teclas F siguen funcionando si la terminal las entrega. En Windows y Linux conservar la leyenda habitual. En lo que sigue, cada tecla F representa la misma acción en ambas distribuciones.

| Acción | macOS | Windows y Linux |
|---|---|---|
| Efecto siguiente / anterior / lista | ⌃N / ⌃P / ⌃E | F2 / Shift+F2 / Ctrl+F2 |
| Paleta siguiente / anterior / lista | ⌃F / ⌃B / ⌃G | F4 / Shift+F4 / Ctrl+F4 |
| Modo manual o automático | ⌃T | F3 |
| Pausar o reanudar | ⌃R | F5 |

Fuera del encabezado, en macOS mostrar ⌃X en lugar de F1 para salir del índice de ayuda o volver al menú. El lector de prompts reconoce ambas como `f1`. Registrar esa acción solo donde corresponda. Para desplazarse sin Inicio, Fin, PgUp o PgDn, mantener disponibles ↑/↓ y el filtro cuando lo haya.

Al crear o editar un CLI, conservar siempre la versión y la descripción en el lanzador humano. El encabezado fijo se ve así, con dos filas reservadas entre la leyenda y los datos.

```text
<animación del nombre>

 F2  brillo  F3  manual  F4  tokyo-night  F5  pausar
 Shift+F2  anterior  Ctrl+F2  efectos  Shift+F4  anterior  Ctrl+F4  paletas


v2.3.0 · Publica los servicios del monorepo.
```

- `VIS019` comprueba que los ocho atajos estén en la leyenda. F2 y F4 avanzan un efecto y una paleta respectivamente. Shift invierte el recorrido (`VIS020` para Shift+F4). Ctrl+F2 abre el modal de Efectos y Ctrl+F4 el de Paletas. Se superponen a la pregunta, centrados debajo del encabezado, sin reemplazar la lista original. Las flechas previsualizan, escribir filtra, Enter confirma y Esc restaura el estado previo sin perder el foco ni el filtro de la pregunta. Cada cambio explícito guarda efecto, modo y paleta en `launcher.json`. Esc, la vista previa, la pausa y las rotaciones automáticas no escriben. `VIS021` recorre ambos modales sin confirmar y `VIS022` comprueba el marco superpuesto.
- `VIS014` y `VIS035` verifican la adaptación al ancho al abrir y redimensionar. Desde 132 columnas, dos columnas de atajos arriba a la derecha, pegadas al borde del nombre aunque se agrande la terminal. Una columna agrupa efecto, anterior, lista y modo. La otra agrupa paleta, anterior, lista y pausa. Debajo de 132, una fila libre tras el nombre y cuatro columnas de atajos como en el ejemplo (dos si hay menos de 80 y una si hay menos de 44). Tras el bloque completo, dos filas libres. La descripción continúa alineada si hace falta. La segunda de esas dos filas siempre queda vacía. La primera debajo del bloque queda vacía salvo al cambiar el efecto con F2 o Shift+F2. Ahí aparece temporalmente `✦ nombre del efecto` con el detalle si entra. La versión nunca se desplaza. En ventanas angostas se abrevian las acciones antes de quitar datos.
- `VIS015` compara las teclas por celdas visibles, con el mismo texto claro, fondo, negrita y un espacio interior a cada lado. Aplicar el estilo de F2–F5 a todas las teclas de las preguntas, incluidas ↑/↓, Enter, Espacio y escribí. El perfil reconoce las acciones habituales en español. Para otras etiquetas, usar `keys` con los nombres exactos, incluyendo una tecla de referencia.
- `VIS018` y `VIS023` comprueban los valores iniciales del encabezado fijo. Por defecto son brillo, modo manual y paleta Tokyo Night (`tokyo-night`). Para verificar elecciones explícitas, usar `--initial-mode auto`, `--initial-effect nombre` o `--initial-palette nombre` en el linter. `VIS016` prueba en vivo que los segundos restantes junto a F3 bajen en automático y desaparezcan en manual. F5 congela el contador y lo reanuda desde el valor pendiente.
- Aplicar solo perfiles compatibles. Una CLI con otras convenciones puede usar `keys`, `pipe` o `json` sin adoptar los atajos del lanzador. Con `keys`, cada etiqueta solicitada debe aparecer (`VIS017`). Usar una captura si Ctrl+C o las teclas de navegación tienen efectos. Para contratos distintos, agregar un perfil o una prueba local reproducible con un caso válido y uno inválido. Documentar comando, entradas, códigos de salida y corrección en términos que otro modelo pueda usar sin esta conversación.

El linter activa `GOLFO_LAUNCHER_READ_ONLY=1` en el proceso hijo para conservar las preferencias de los lanzadores compatibles. En otras implementaciones, usar una configuración temporal.

## Ayuda y componentes reutilizables

Para personas, `--help` en una terminal interactiva con color abre un índice filtrable de comandos, flags, valores, subopciones y atajos con detalles, ejemplos y retorno que conserva la búsqueda. No ejecuta la operación. F1 sale. Con un pipe, CI, sin color o sin entrada, imprimir ayuda plana y salir. Para agentes, `--help --agent` o `--help --json` devuelve el mismo índice estructurado sin preguntar. No mezclar la interfaz con stdout de máquina.

Si una leyenda de un control tiene seis o más acciones, repartir en dos, tres o cuatro columnas según el ancho, con teclas y acciones alineadas en vertical. La leyenda del encabezado fijo tiene su propio diseño, definido arriba.

### Uso desde otro agente

La galería permanente está en `system-config/scripts/cli-demo/`. Cuando esté instalada, usar `cli-demo --agent` para descubrir todos los controles y sus perfiles, `cli-demo --help --agent --buscar columna` para consultar una parte de la ayuda y `cli-demo tabla --check` para comprobar un control sin teclado. `cli-demo --check` ejecuta las pruebas de comportamiento en configuraciones temporales. El código de salida es 0, 1 o 2 con el mismo significado que en el linter. Podés indicar la ruta del linter con `CLI_AUDIT`.

Copiar los componentes Python reutilizables con `cli-demo --install ./galeria --dry-run` y después `cli-demo --install ./galeria`. La instalación incluye el linter, los prompts y el lanzador, sin datos personales ni preferencias. En el destino, importar `open_session` desde `components` y usar `ui.select`, `ui.calendar`, `ui.integer_text` o `ui.help_browser` dentro de la sesión. Los datos, el nombre de comando y las operaciones del proyecto se definen aparte. En un proyecto sin la galería se pueden usar directamente los módulos de prompts y el linter del plugin.

## Controles interactivos

Son reglas para quien diseña o edita una CLI. Elegí los controles pertinentes al dato. El linter no presupone que toda CLI tenga el mismo menú. Usá `--profile` con el nombre indicado, `--json`, `--at` con un texto exclusivo de la pantalla y después `--` con el comando de prueba. Los perfiles de galería prueban interacciones y rótulos concretos en español. Para otro diseño adaptá la prueba en el proyecto. Los códigos y correcciones se consultan con `--rules`.

**Probar únicamente con datos ficticios y sin efectos reales.** Los perfiles envían teclas, incluso Enter, y algunos reinician, reordenan o cambian la cantidad de filas. Para acciones sensibles, usá un entorno aislado. Nunca pases una credencial como argumento ni registres el contenido de campos sensibles. La galería `cli-demo` vive en `system-config` y sirve como ejemplo opcional. El linter no la necesita.

| Perfil | Contrato observable |
|---|---|
| `choices` | Cada opción interactiva con color lleva emoji y etiqueta. Usá un emoji específico o 🔹 como respaldo. Alineá las descripciones por el ancho visible de la etiqueta más larga del conjunto, incluido el emoji. Sin color conservá texto legible sin emojis. En listas largas, posición/total y PgUp/PgDn junto a la pregunta. La ventana sigue al foco e indica ↑ N más y ↓ N más solo donde hay filas ocultas. Los saltos de página conservan el filtro y las marcas. |
| `menu` | Además de `choices`, F1 visible sale desde el índice con código 0 y restaura el cursor. En subpantallas F1 vuelve al índice. El verde agua `#5EC4B6` es el acento de referencia para el foco y los títulos cuando no hay una paleta propia. Comprobarlo con `--accent '#5EC4B6'`. |
| `checklist` | Casillas independientes. Espacio marca o desmarca, el total de marcadas incluye las ocultas. Separá ese total de la posición 9/10. Usá también `choices` para inspeccionar emojis y ventana. |
| `radio` | Una única marca. Las flechas mueven el foco, Espacio selecciona y Enter confirma. |
| `switches` | Ajustes independientes con Sí/No, posición y color. Espacio alterna solo el interruptor enfocado. |
| `search` | Para catálogos como ciudades, filtrar sin distinguir mayúsculas ni acentos. Ejemplo con `--query cordo --match Córdoba`. Esc limpia. |
| `other` | Si se acepta un valor fuera de la lista, incluir «Otro…» al final. Permitir escribirlo, validarlo y volver con Esc. |
| `placeholder` | Mostrar un ejemplo al estar vacío, ocultarlo al escribir y recuperarlo al borrar. Usar `--hint mi-proyecto`. El ejemplo no cuenta como respuesta ni reemplaza al valor por defecto. |
| `digits`, `integer` | Mostrar la pista «Solo números · 0–9» y, en enteros, «y - al inicio». La leyenda anuncia Backspace borrar (un carácter) y Esc vaciar (todo, incluido el signo). Rechazar letras (incluidas E y N) al escribir y pegar, avisar de inmediato sin alterar el valor válido. Conservar ceros en códigos. `integer` admite además un solo signo menos al principio y nunca confirma el signo solo. |
| `validation` | Error inline, reintento en el mismo campo sin borrar texto válido. El escenario usa un código de cuatro dígitos. |
| `secret` | Enmascarar el valor desde la primera tecla y en la respuesta. No exponerlo en historial, resumen, JSON ni comando equivalente. |
| `confirm` | Una decisión sí/no anuncia s sí, n no y la acción de Enter según [s/N] o [S/n]. Una tecla inválida no avanza. |
| `phrase`, `production` | En acciones delicadas, confirmación exacta. Cada elección interactiva de producción exige **PROD!** en un campo enmascarado, sin recortar espacios ni cambiar mayúsculas. Ante error, vaciar la entrada y permitir reintento. Es una confirmación de intención adicional a la autenticación y los permisos. El linter prueba únicamente el rechazo de una entrada incorrecta. Probar la aceptación exacta en una simulación aislada. |
| `segment` | Pocas alternativas exclusivas en una fila. ←/→ mueven el único segmento resaltado, Enter confirma. |
| `number`, `range`, `rating` | Para cantidades, − y + con límites. Para una escala continua, barra y porcentaje sincronizados. Para puntuar, cinco estrellas llenas o vacías, ←/→ de a una y Enter confirma N/5. Los ejemplos usan 1–99, 0–100 de a cinco y 1–5 respectivamente. |
| `calendar` | Grilla mensual. M abre meses, A abre años. Flechas mueven el foco, Enter baja de año a mes y a día. Inicio va a hoy, PgUp/PgDn cambian de página. Probar fin de mes y años bisiestos. |
| `color` | Paleta variada (18 iniciales en la demo), muestra, nombre y columna #RRGGBB alineada. Mostrar posición/total, PgUp/PgDn y filtro. + agrega un RGB con nombre, vista previa y persistencia. Esc vuelve sin escribir. |
| `order` | Mover una fila conserva el foco sobre el mismo elemento. El movimiento inverso recupera la secuencia previa. |
| `table` | **Tabla fija de otra CLI.** Mostrar columnas alineadas según los datos del comando. El verificador analiza texto de stdout o una captura de la tabla con dos espacios o separadores verticales. No manda teclas ni exige controles, ordenamiento ni paginación. Nunca agregar filas, columnas o páginas ficticias en una CLI real. |
| Tabla interactiva | Cuando corresponda, ordenar el conjunto real por la columna elegida antes de paginar. Mostrar la dirección, permitir quitar el orden, avanzar, volver y saltar a una página. Mostrar posición, intervalo y total. Para listas y casillas preferir desplazamiento continuo. |
| `table-demo` | **Exclusivo de la galería.** Usar la muestra de dos páginas con `cli-demo tabla --filas 6 --por-pagina 3`. Título y totales arriba. Resaltá los valores y el encabezado entre corchetes de la columna activa. Debajo, página/total, intervalo de filas y columna/total. Leyenda visible con ←/→ columna, s ordenar, Shift+S sin orden, PgUp/PgDn página, G ir a página, F y C para agregar filas y columnas, T filas por página, P páginas, Inicio/Fin extremos, Enter listo y F1 menú. |
| `table-layout` | En la muestra de seis filas, comprobar la reorganización directa con Shift+←/→ y el editor V con columnas ocultables. B filtra por columna. Los valores marcados de un estado se combinan con O. Entre columnas se elige Y/O. Filtrar, ordenar y recién entonces paginar. |
| `table-pages` | **Exclusivo de la galería.** Usar `cli-demo tabla` con 100 filas. T abre segmentos de tamaño y «Otro…» acepta un entero personalizado. ↑/↓ desplazan la vista dentro de la página si no caben todas las filas. El tamaño lógico se conserva al redimensionar. |
| `tree` | Plegar la rama enfocada conserva las otras ramas y el estado de sus descendientes. Ocultar los hijos plegados de la navegación. |
| `progress` | [paso/total], spinner y texto por etapa. Si se conoce el total, porcentaje creciente y barra sincronizada. Al terminar, 100 % y etapas completadas con tilde. La demo simula tres etapas, con pausa y reinicio. Usar `--timeout 10`. |
| `states`, `summary` | Estados con ícono, texto y color semántico. El resumen final puede agrupar resultado y métricas en una sola caja con título, emojis, valores alineados y acentos de color. |

La galería se comprueba con los recorridos de `scripts/cli-demo/tests` de `system-config`. En las pruebas de capturas, `choices`, `menu` y `rating` solo analizan la parte estática. Los perfiles que requieren teclas rechazan capturas. Las pruebas de filtrado, modos y persistencia complementan lo que el linter puede observar en una pantalla.

## Ejemplos

Sustituir la orden después de `--` por el punto de entrada real. El texto de ejemplo corresponde a las demos de los plugins.

```bash
PROMPTS_DEMO_AGENT=0 python3 tools/cli-audit/audit.py --json --profile checklist --step '¿A qué entorno' enter --at '¿Qué servicios' -- node skills/interactive-cli-design/scripts/prompts/node/example.mjs
python3 tools/cli-audit/audit.py --json --profile launcher --at '¿En qué entorno' -- python3 skills/vivid-visual-output/scripts/launcher/demo.py --fast
python3 tools/cli-audit/audit.py --json --profile keys --key F2 --key Ctrl+F2 --key Shift+F4 --key '↑/↓' --key Enter --key escribí --capture menu.ansi
python3 tools/cli-audit/audit.py --json --profile checklist --capture lista.ansi
python3 tools/cli-audit/audit.py --json --profile table --capture tabla.txt
python3 tools/cli-audit/audit.py --json --profile pipe --columns 40 -- mi-cli --help
python3 tools/cli-audit/audit.py --json --profile json -- mi-cli --json --list
python3 tools/cli-audit/audit.py --json --profile agent --exit 2 -- mi-cli
```

| Perfil | Qué verifica |
|---|---|
| `checklist` | Indicadores ◯ y ◉, puntero, guía, color, contador y alternancia real con Espacio, restauración y movimiento. Probar también una lista con filtro. |
| `launcher` | Contrato del encabezado fijo, cambio de modo con F3, cambio de paleta con F4, cuadros sincronizados, parpadeo por borrado, pausa con F5 y conservación de la pregunta. Usar al menos 80 columnas. |
| `keys` | Compara todas las apariciones de las etiquetas dadas con `--key` sin enviar F2–F5. |
| `prompt256` | La pregunta sigue visible en terminal de 256 colores. |
| `no-color` | Pregunta visible y sin ANSI con NO_COLOR. |
| `agent`, `ci`, `dumb` | Ejecución con PTY, salida plana, plazo y código de salida esperado. |
| `pipe`, `json` | Sin entrada, streams separados. Texto plano y ancho o documento JSON único en stdout. |

Los perfiles de preguntas terminan con Ctrl+C y revisan el cursor. El perfil menu sale con F1. `--columns`, `--rows`, `--timeout` (segundos por espera) y `--exit` (0 por defecto) ajustan el escenario. Para capturas, guardar la salida original con escapes UTF-8 y sin datos sensibles. `--capture` solo analiza el archivo local. Los informes no reproducen la pantalla.
