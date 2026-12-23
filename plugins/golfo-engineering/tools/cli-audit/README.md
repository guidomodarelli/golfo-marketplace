# Linter de CLIs existentes

Se ejecuta desde la raíz del plugin con Python 3.9 o superior. En Windows, la pseudoconsola requiere `pywinpty`. El mismo comando sirve para una implementación en cualquier lenguaje.

| Momento | Herramienta | Qué hace |
|---|---|---|
| Al escribir, en el editor o antes de commitear | `lint.py` | Lee el código de Node, Python, bash, zsh o PowerShell sin ejecutarlo |
| Con el CLI andando | `audit.py --all` | Genera las pruebas desde el esquema de `--help --json` |
| Por cada pantalla | `audit.py --profile` | Prueba foco, teclado, cursor y redibujo |
| Si el proyecto lleva una copia del kit | `kit.py` | Dice si quedó vieja y la pone al día |

## Qué corre en cada CLI

Ningún CLI necesita todas las reglas. Elegí las filas que lo describen y, en el reporte, separá lo que no corresponde de lo que falta probar: `unchecked` junta los dos.

| Si el CLI… | Corré |
|---|---|
| Es cualquiera | `lint.py`, `--all`, `help`, `pipe`, `agent`, `speed` |
| Da datos a otro programa | `json`, `empty` |
| Imprime un informe, una tabla o el cierre de un lote | `report`, `appearance`, `table`, `batch` y, si usa emojis, CJK o banderas, `width` |
| Pregunta algo | `launcher`, `keys`, `session`, `style`, `contrast`, `redirected`, `accessible`, `no-color`, `cancel`, `equivalent` |
| Tiene una lista | `choices` o `menu`, `search`, `answer`, `short`, `numbered`, `mouse`. Según el caso, `multiselect`, `other`, `recent`, `detail`, `back`, `loop` y `search-all` |
| Tiene un campo | El perfil de su dato (`placeholder`, `validation`, `secret`, `digits`, `integer`, `time`) y `parity` |
| Confirma algo | `confirm` y `mouse`. Si es grave, `phrase` o `production` |
| Espera o tarda | `waiting`, `progress` y, si tiene `--timeout`, `deadline` |
| Llama a una API | `remote` y, según lo que haga, los de «Un CLI que llama a una API» |

## Antes de ejecutar: `lint.py`

```bash
python3 tools/cli-audit/lint.py src/cli.mjs src/run.mjs   # los archivos de un mismo CLI, juntos
python3 tools/cli-audit/lint.py --json src/cli
```

`--rules` lista las reglas. Devuelve 0, 1 o 2 con el mismo significado que `audit.py`. Es un análisis de texto y sintaxis: `unchecked` nombra los archivos que no sabe leer, como los de Go, Rust o `.tsx`. Reconoce un script sin extensión por su primera línea. `LINT012` solo se comprueba en Python, y en shell y PowerShell corren `LINT003` a `LINT006`, `LINT008`, `LINT009` y `LINT013` a `LINT015`.

### La copia del kit

Los módulos del kit que hay en un proyecto no se revisan como código propio. `LINT016` avisa cuando quedaron viejos o falta alguno, y se corrige con:

```bash
python3 tools/cli-audit/kit.py update src/prompts      # --dry-run muestra los cambios
python3 tools/cli-audit/kit.py install prompts node src/prompts
```

**Corré `update` vos, sin pedírselo al usuario.** Después repetí las pruebas del proyecto. Reemplaza los módulos publicados antes y suma los que falten. Si alguien modificó uno, no escribe nada y lo nombra en `conflicts`: pasá ese cambio a una opción del kit o al código del proyecto, y repetí con `--replace módulo`. Un módulo modificado sobre una copia al día no es un hallazgo: queda en `unchecked`.

Si una regla no corresponde, dejá la excepción con su motivo en la línea anterior: `// cli-lint: permitir LINT003 el aviso es el resultado`. Sin motivo no vale. Para correrlo antes de cada commit, llamalo desde el hook con las carpetas del CLI.

## Desde el esquema: `audit.py --all`

```bash
python3 tools/cli-audit/audit.py --all -- mi-cli
```

Lee `--help --json` y prueba, por cada subcomando, la ayuda, la versión, un flag desconocido, los faltantes, un valor inválido por flag, el modo agente, la primera pregunta con Ctrl+C y el armador de comandos. También prueba el uso desde agentes y scripts:

| Qué hace | Reglas |
|---|---|
| Busca en la ayuda un ejemplo y los códigos de salida, y la pide junto con un flag desconocido | `CLI110`, `CLI111`, `VIS053` |
| Lee el error de uso y manda un flag abreviado | `CLI115`, `CLI116` |
| Comprueba que el error de faltantes alcance para reintentar, en texto y con `--json` | `CLI119`, `CLI120` |
| Corre con cada señal de agente, con `CI`, con `--no-input` y con `<TOOL>_AGENT=0` | `CLI118` |
| Reemplaza el paginador, el editor y el navegador por un centinela | `CLI124` |
| Pregunta con stdout a un archivo, y corta con Ctrl+C dos veces o con SIGTERM | `CLI113`, `CLI125` a `CLI127` |
| Manda un secreto por argumento, números con otra escritura y un archivo de configuración roto | `CLI104`, `CLI107`, `CLI117` |
| Abre el armador en pocas filas y con flags que no combinan | `CLI112` |
| Busca en la ayuda la variable del modo agente y los `error.code` | `CLI149` |

Las filas con preguntas necesitan un flag obligatorio. `CLI113` y `CLI124` a `CLI127` solo corren en Linux y macOS. Completa las filas R1, R3, R6 y R10 de «Revisión antes de entregar» y dice con qué comprobar las demás. Cada invocación lleva un error de uso, pide la ayuda o se cancela en la primera pregunta. Un CLI que actúa antes de validar puede ejecutar algo: usá datos de prueba. Ya trae el esquema un CLI hecho con `defineCli`. En otro stack, exportá el mismo documento: los campos que lee están en «Esquema de `--help --json`» de `interactive-cli-design` (`references/definition.md`). Un CLI con `argparse` lo genera con `argparse_schema`.

## Protocolo para agentes

1. Inventariar las pantallas y los comandos seguros. Ejecutar antes y después de editar con los mismos argumentos y dimensiones. Para un programa que pueda publicar, borrar o cobrar, usar fixtures aisladas, un modo de simulación o una captura. Una PTY ejecuta de verdad el comando. El linter no añade flags ni conoce los efectos de cada tecla.
2. Elegir los perfiles aplicables y agregar `--json`. Cada invocación prueba una sola ruta. Usar `--step "texto de la pregunta" enter` por cada paso previo, en orden. El linter espera `--at` antes de probar la pantalla. No usar secretos como argumentos ni como marcadores. Los perfiles interactivos quitan del proceso de prueba las señales de agente (`CLAUDECODE`, `AI_AGENT` y similares), para que el CLI pregunte. Si la herramienta detecta agentes de otra forma, usar su override solo sobre ese proceso.
3. Agrupar `findings` por `rule` y corregir el componente que genera la salida. Cada hallazgo entrega `step`, `row` (desde 1 cuando corresponde), `actual` si el dato es seguro, `message` y `fix`. Listar las reglas con `python3 tools/cli-audit/audit.py --rules`.
4. Repetir. 0 indica que pasaron las reglas evaluadas, 1 que hubo hallazgos y 2 que no se pudo hacer la prueba. Reportar los perfiles corridos y los límites. `unchecked` no acredita conformidad. La captura de una pantalla estática no prueba el comportamiento del teclado. La visibilidad, el color y el ancho son aproximaciones basadas en VT y Unicode, no una medición del contraste del monitor ni de la fuente.

## Contrato del encabezado fijo

**Fijalo cuando el comando pregunta, abre un menú o muestra su ayuda**, aunque sea una sola pregunta. Un informe o un comando que ya tiene todo resuelto por flags lleva **un solo renglón** con nombre, versión y descripción: tomar la pantalla para una salida que termina al instante la tapa y la mueve. En los dos casos la presentación va antes del primer paso, también en un cambio puntual. Un solo encabezado por corrida, también al entrar a un subcomando. Usá el de la sesión existente.

- En el kit de prompts, `createPromptSession` y `PromptSession` lo gestionan. Para la ayuda usá `showHelp` o `show_help`. En el lanzador usá `createLauncher` o `create_launcher`, `pin()` y `unpin()` en `finally`. Para un informe usá `printPage` o `print_page`, que escriben el renglón. Con `fixedHeader: true` o `fixed_header=True` fijan el encabezado, solo para una ayuda propia. `runCli` y `run_cli` eligen según falten datos por preguntar. En una sesión armada a mano que no va a preguntar, pasá `fixedHeader: false` o `fixed_header=False`. Si el CLI ya se presentó con su propio lanzador o renglón, pasá `presentation: false` o `presentation=False`: la sesión no fija otro encabezado ni repite el renglón.
- Fijalo en el stream de la interfaz. La salida de datos permanece limpia. En una TTY con 24 bits, `pin()` reserva el espacio del contenido y vuelve a medir al redimensionar. Si no entra o el stream carece de las capacidades necesarias, usá la versión estática. Con `NO_COLOR`, `TERM=dumb`, CI o un pipe, texto plano sin escapes. Omitilo en modo agente, `--version`, `--json` y `--quiet`.
- Conservá el teclado, el foco y el borrador al cambiar tamaño o abrir un selector del encabezado. Al salir o cancelar restaurá la región de desplazamiento, el cursor y el modo de teclado.

En las tres plataformas registrar únicamente **Ctrl+E** (efectos, `0x05`), **Ctrl+P** (paletas, `0x10`) y **Ctrl+F** (fuentes del título, `0x06`). Registrar las tres secuencias de `header.shortcuts` en el lector existente. Las letras sin Control siguen editando la entrada. Antes de ofrecer Command u Option documentar los bytes observados por terminal.

`header-controls.json` en [terminal-ui](../terminal-ui/header-controls.json) define los atajos y sus anchos. Probar el [estilo del encabezado](../terminal-ui/README.md#estilo-del-encabezado) en los tres menús con búsqueda y vista previa. Cambiar una opción debe conservar las otras dos. Cancelar la sesión descarta la vista previa.

Fuera del encabezado, en macOS mostrar ⌃X en lugar de F1 para salir del índice de ayuda o volver al menú. El lector de prompts reconoce ambas como `f1`. Registrar esa acción solo donde corresponda. Para desplazarse sin Inicio, Fin, PgUp o PgDn, mantener disponibles ↑/↓ y el filtro cuando lo haya.

`VIS007` y `VIS019` verifican las tres teclas, en ese orden. `VIS014` y `VIS035` comprueban tres filas por debajo de 54 columnas, una desde 54 y posición junto al nombre desde 132. Dejar una sola fila libre entre el bloque y la versión. Un aviso breve puede ocuparla sin desplazar el menú.

```text
 Ctrl+E  efectos · brillo    Ctrl+P  paletas · tokyo-night    Ctrl+F  fuentes · original   manual

v2.4.0 · Publica los servicios del monorepo.
```

- `VIS015` compara el color, el fondo, la negrita y el espacio interior a cada lado de las teclas de ambas leyendas.
- `VIS018` y `VIS023` comprueban los valores iniciales cuando se ven (80 a 131 columnas). Usar `--initial-mode auto`, `--initial-effect nombre`, `--initial-palette nombre` o `--initial-font nombre` si el proyecto cambió los del kit (`manual`, `brillo`, `tokyo-night`, `original`), y dejalos en el comando que entregás. `--initial-from launcher.json` los lee del archivo que guarda el lanzador, y sin flags se usa el de `VIVID_LAUNCHER_CONFIG_DIR` si existe y es válido. Si no coinciden, `actual` trae los flags que corresponden a lo que se ve: usalos solo si es el estilo elegido.
- `VIS021` y `VIS022` ejercitan cada selector y exigen márgenes laterales visibles. ↑/↓ previsualizan, Esc vuelve sin guardar, Enter aplica. Conservar pregunta, foco, filtro y borrador. Probar también un campo en edición y el regreso después de redimensionar.
- `VIS038` abre el editor con Ctrl+P y Tab, comprueba la edición de colores y cancela con Esc. Verificar también el guardado y la recuperación de la paleta personalizada en una configuración aislada.
- Aplicar solo perfiles compatibles. Para la salida de datos usá `pipe` o `json` y verificá por separado el encabezado de la interfaz humana. Con `keys`, cada etiqueta solicitada debe aparecer (`VIS017`). Usar una captura si Ctrl+C o las teclas de navegación tienen efectos. Para contratos distintos, agregar un perfil o una prueba local reproducible con un caso válido y uno inválido. Documentar comando, entradas, códigos de salida y corrección en términos que otro modelo pueda usar sin esta conversación.

El linter activa `GOLFO_LAUNCHER_READ_ONLY=1` en el proceso hijo para conservar las preferencias de los lanzadores compatibles. En otras implementaciones, usar una configuración temporal.

## Ayuda y componentes reutilizables

Para personas, `--help` en una terminal interactiva con color abre un índice filtrable de comandos, flags, valores, subopciones y atajos con detalles, ejemplos y retorno que conserva la búsqueda. No ejecuta la operación. F1 sale. Con un pipe, CI, sin color o sin entrada, imprimir ayuda plana y salir. Para agentes, `--help --json` devuelve el mismo índice estructurado sin preguntar. No hace falta un flag `--agent`: el modo agente se detecta solo. No mezclar la interfaz con stdout de máquina.

Si una leyenda de un control tiene seis o más acciones, repartir en dos, tres o cuatro columnas según el ancho, con teclas y acciones alineadas en vertical. La leyenda del encabezado fijo tiene su propio diseño, definido arriba.

### Uso desde otro agente

La galería permanente está en `system-config/scripts/cli-demo/`. Cuando esté instalada, usar `cli-demo --agent` para descubrir todos los controles y sus perfiles, `cli-demo --help --agent --buscar columna` para consultar una parte de la ayuda y `cli-demo tabla --check` para comprobar un control sin teclado. `cli-demo --check` ejecuta las pruebas de comportamiento en configuraciones temporales. El código de salida es 0, 1 o 2 con el mismo significado que en el linter. Podés indicar la ruta del linter con `CLI_AUDIT`.

Copiar los componentes Python reutilizables con `cli-demo --install ./galeria --dry-run` y después `cli-demo --install ./galeria`. La instalación incluye el linter, los prompts y el lanzador, sin datos personales ni preferencias. En el destino, importar `open_session` desde `components` y usar `ui.select`, `ui.calendar`, `ui.integer_text` o `ui.help_browser` dentro de la sesión. Los datos, el nombre de comando y las operaciones del proyecto se definen aparte. En un proyecto sin la galería se pueden usar directamente los módulos de prompts y el linter del plugin.

## Controles interactivos

Son reglas para quien diseña o edita una CLI. Elegí los controles pertinentes al dato. El linter no presupone que toda CLI tenga el mismo menú. Usá `--profile` con el nombre indicado, `--json`, `--at` con un texto exclusivo de la pantalla y después `--` con el comando de prueba. Los perfiles de galería prueban interacciones y rótulos concretos en español. Para otro diseño adaptá la prueba en el proyecto. Los códigos y correcciones se consultan con `--rules`.

**Probar únicamente con datos ficticios y sin efectos reales.** Los perfiles envían teclas, incluso Enter, y algunos reinician, reordenan o cambian la cantidad de filas. Para acciones sensibles, usá un entorno aislado. Nunca pases una credencial como argumento ni registres el contenido de campos sensibles. La galería `cli-demo` vive en `system-config` y sirve como ejemplo opcional. El linter no la necesita.

| Perfil | Contrato observable |
|---|---|
| `choices` | Cada opción interactiva con color lleva emoji y etiqueta. Usá un emoji específico o 🔹 como respaldo. «Volver atrás» y «Volver al menú principal» son la excepción: llevan el ícono de la fuente o su respaldo (`VIS040`). Alineá las descripciones por el ancho visible de la etiqueta más larga del conjunto, incluido el emoji. Sin color conservá texto legible sin emojis. En listas largas, posición/total y PgUp/PgDn junto a la pregunta. La ventana sigue al foco e indica ↑ N más y ↓ N más solo donde hay filas ocultas. Los saltos de página conservan el filtro y las marcas. Los títulos de grupo (`── Crear`) y de subgrupo (con dos espacios de sangría) no cortan la lista: `VIS039` pide dos grupos y seis opciones como mínimo en la lista entera, y opciones debajo de cada título también en una página o al filtrar. Un salto de página avanza a lo sumo una ventana. `CLI068` marca una pregunta cuya única respuesta repite la anterior y `CLI069`, un atajo a la vista que llega como Enter, Tab, Backspace o Esc. |
| `menu` | Además de `choices`, F1 visible sale desde el índice con código 0 y restaura el cursor. En subpantallas F1 vuelve al índice. El verde agua `#5EC4B6` es el acento de referencia para el foco y los títulos cuando no hay una paleta propia. Comprobarlo con `--accent '#5EC4B6'`. |
| `checklist` | Casillas independientes. Espacio marca o desmarca, el total de marcadas incluye las ocultas. Separá ese total de la posición 9/10. Usá también `choices` para inspeccionar emojis y ventana. |
| `radio` | Una única marca. Las flechas mueven el foco, Espacio selecciona y Enter confirma. También vale un `select` sin ◯ ni ◉, donde ↑/↓ mueven un único ❯. |
| `switches` | Ajustes independientes con Sí/No, posición y color. Espacio alterna solo el interruptor enfocado. |
| `search` | Para catálogos como ciudades, filtrar sin distinguir mayúsculas ni acentos. Ejemplo con `--query cordo --match Córdoba`. Esc limpia. Ver «Filtros, respuestas y menús». |
| `other` | Si se acepta un valor fuera de la lista, incluir «Otro…» al final. Permitir escribirlo, validarlo y volver con Esc. |
| `placeholder` | Mostrar la pista debajo de la pregunta y dejarla a la vista al escribir. Usar `--hint mi-proyecto`. El ejemplo no cuenta como respuesta ni reemplaza al valor por defecto, que se anuncia en el mismo renglón («Enter usa 100»). En todos los perfiles de campo (`placeholder`, `validation`, `secret`, `digits`, `integer`, `phrase`, `production` y `other`), `VIS041` falla si hay texto atenuado al lado de la pregunta o si la leyenda no está debajo. |
| `digits`, `integer` | Mostrar la pista «Solo números · 0–9» y, en enteros, «y - al inicio». La leyenda anuncia Backspace borrar (un carácter) y Esc vaciar (todo, incluido el signo). Rechazar letras (incluidas E y N) al escribir y pegar, avisar de inmediato sin alterar el valor válido. Conservar ceros en códigos. `integer` admite además un solo signo menos al principio y nunca confirma el signo solo. |
| `validation` | Error inline, reintento en el mismo campo sin borrar texto válido. El escenario usa un código de cuatro dígitos. |
| `secret` | Enmascarar el valor desde la primera tecla y en la respuesta. No exponerlo en historial, resumen, JSON ni comando equivalente. |
| `confirm` | Una decisión sí/no anuncia s sí, n no y la acción de Enter según el botón enfocado o la marca de texto [s/N] o [S/n]. Una tecla inválida conserva la selección y muestra cómo responder. |
| `phrase`, `production` | En acciones delicadas, confirmación exacta. Cada elección interactiva de producción exige **PROD!** en un campo enmascarado, sin recortar espacios ni cambiar mayúsculas. Ante error, vaciar la entrada y permitir reintento. Es una confirmación de intención adicional a la autenticación y los permisos. El linter prueba únicamente el rechazo de una entrada incorrecta. Probar la aceptación exacta en una simulación aislada. |
| `segment` | Pocas alternativas exclusivas en una fila. ←/→ mueven el único segmento resaltado, Enter confirma. |
| `number`, `range`, `rating` | Para cantidades, − y + con límites. Para una escala continua, barra y porcentaje sincronizados. Para puntuar, cinco estrellas llenas o vacías, ←/→ de a una y Enter confirma N/5. Los ejemplos usan 1–99, 0–100 de a cinco y 1–5 respectivamente. |
| `time` | [Selector de tiempo](../terminal-ui/README.md#selector-de-tiempo). `VIS037` verifica corchetes, unidades y teclas. `CLI054` prueba las flechas. `CLI055` y `CLI056` prueban edición, aplicación, rango y descarte. La prueba se interrumpe con Ctrl+C sin confirmar la pregunta completa. |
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
| `states`, `summary` | Estados con ícono, texto y color semántico. Valen los glifos `✓ – ↻ ! ✗` y los de `vivid-visual-output` (`✔ ↷ ~ ! ✖`). El resumen final puede agrupar resultado y métricas en una sola caja con título, emojis, valores alineados y acentos de color. |

La galería se comprueba con los recorridos de `scripts/cli-demo/tests` de `system-config`. En las pruebas de capturas, `choices`, `menu` y `rating` solo analizan la parte estática. Los perfiles que requieren teclas rechazan capturas. Las pruebas de filtrado, modos y persistencia complementan lo que el linter puede observar en una pantalla.

## Filtros, respuestas y menús

Estos perfiles mandan varias teclas seguidas y comparan la pantalla antes y después. Cada regla se evalúa solo si el escenario puede probarla, y si no queda en `unchecked`: elegí la consulta pensando en qué querés comprobar.

| Perfil | Qué manda | Reglas |
|---|---|---|
| `search` | Escribe `--query`, la borra, prueba cada tecla de edición, operadores y mayúsculas y acentos sobre `--match` | `CLI031`, `CLI071` a `CLI081`, `CLI091`, `VIS042`, `VIS043` |
| `multiselect` | Filtra con `--query`, marca con Espacio, limpia y marca otra. `--minimum N` si la pregunta exige una cantidad | `CLI082` a `CLI084`, `CLI091` |
| `answer` | ↓ ↑ ↓ Enter | `CLI085`, `CLI086` |
| `back` | Ctrl+A y Ctrl+S después de uno o más `--step`. Si Ctrl+A saltea listas intermedias de un menú, indicá a qué pregunta vuelve con `--back-to` | `CLI087` |
| `search-all` | Ctrl+R, y Ctrl+R con texto escrito | `CLI088` |
| `numbered` | Corre con `NO_COLOR` y contesta un número fuera de rango y `²`. Con `--answer`, también Enter vacío | `CLI089` |
| `short` | Abre la misma lista en 6 y en 10 filas | `CLI090` |
| `recent` | Elige la segunda opción, vuelve a abrir y rompe el archivo guardado. Usa una configuración temporal | `CLI093` |
| `loop` | `s` en «¿Agregar otra…?» | `CLI094` |
| `detail` | Enter abre el detalle. Enter y Esc lo cierran | `VIS045` |
| `choices`, `menu` (con el CLI en vivo) | Inicio, Fin y ↓ hasta el medio de la lista. `--tinted OPCIÓN` para un color que es parte del dato | `CLI091`, `CLI092`, `VIS044`, `VIS046` y, en `menu`, `CLI095` |

- **`--answer` es el permiso para confirmar.** `answer`, `loop` y `recent` no corren sin ese flag, porque mandan Enter y el CLI puede actuar. En `multiselect`, `search` y `numbered` suma las reglas que necesitan confirmar. Usalo solo con datos de prueba. `recent` termina la corrida dos veces: la pregunta de `--at` tiene que ser la última.
- **Qué consulta prueba qué.** Un tramo seguido de la etiqueta prueba el filtro. Las iniciales (`vdr` para «Ver documentación del recurso») prueban `CLI073`. Con `--absent` se controla una opción que tiene que ocultarse, con `--first` la que tiene que quedar primera y con `--typo` un error de tipeo que tiene que sugerir `--match`. Para `CLI080` hace falta una lista más larga que la ventana.

```bash
python3 tools/cli-audit/audit.py --json --profile search --at 'Región' --query mex --match México --absent Perú --first México --typo mexcio -- mi-cli
python3 tools/cli-audit/audit.py --json --profile multiselect --at 'Servicios' --query pag --minimum 1 --answer -- mi-cli --dry-run
```

## La sesión y el aspecto

| Perfil | Qué hace | Reglas |
|---|---|---|
| `session` | En la pregunta de `--at`, manda flechas juntas y partidas, escribe `--query`, abre y cierra los efectos, cambia el tamaño, cancela y, en otra corrida, cierra la terminal | `CLI096` a `CLI098`, `CLI100`, `VIS047`, `VIS048`, `VIS062` |
| `appearance` | Corre la orden a 120, 40 y 160 columnas y con otras variables de color | `VIS057`, `VIS058`, `VIS065` a `VIS067`, `VIS070` |
| `width` | Escribe cada texto en la terminal donde corre el auditor y le pregunta dónde quedó el cursor. Ver [El ancho en una terminal real](#el-ancho-en-una-terminal-real) | `VIS068` |
| `style` | Elige otro efecto, lo descarta con Esc, lo guarda con Enter y vuelve a abrir en poco espacio. Usa una configuración temporal | `VIS063`, `VIS064` |
| `contrast` | Abre la pregunta sobre un fondo claro y uno oscuro y mide cada color | `VIS059` |
| `redirected` | Manda stdout a un archivo y dibuja a 40 columnas | `VIS052` |
| `accessible` | Activa el modo sin redibujo con `--accessible-env` (`NO_COLOR=1`) | `CLI132` |
| `mouse` | Rueda, clic y `PROMPT_MOUSE=0`. En una confirmación que borra, el primer clic no ejecuta | `CLI101` |

Al recorrer otras pantallas también se comprueban la leyenda (`CLI099`), el pegado de varios renglones (`CLI147`), un solo encabezado (`VIS060`) y, con `--emoji-catalog`, los emojis de una lista (`VIS073`).

### El ancho en una terminal real

Los demás perfiles calculan el ancho con `width-data.json`. `width` lo mide: necesita una terminal que conteste la posición del cursor, y la pseudoconsola del auditor no sirve porque no dibuja. Corrélo en la terminal que te importa, con el informe a un archivo:

```bash
python3 tools/cli-audit/audit.py --json --profile width -- mi-cli --list > ancho.json
```

Un agente no tiene terminal propia. Puede abrir una con tmux, que mide con sus propias tablas:

```bash
tmux new-session -d -s ancho 'python3 tools/cli-audit/audit.py --json --profile width -- mi-cli --list > ancho.json'
```

`--at` y `--step` llegan a una pregunta, y `--capture` mide un archivo. Cada hallazgo nombra el carácter, lo que ocupó y lo que se calculó. Los textos se miden en tramos que entran en el panel. Sin terminal, sin respuesta, con menos de cuatro columnas o sin caracteres anchos, `VIS068` queda en `unchecked`. El resultado vale para esa terminal y esa versión.

## Campos

`placeholder`, `validation`, `secret`, `phrase`, `confirm`, `other` y `production` comprueban además la pista (`CLI103`), las teclas de la confirmación (`CLI102`), el largo del secreto (`CLI104`), «Otro…» (`CLI105`), el error de la frase (`CLI108`) y el cartel (`VIS074`). `parity` manda el mismo valor inválido por el flag y por la pregunta (`CLI106`):

```bash
python3 tools/cli-audit/audit.py --json --profile parity --answer --flag=--code --value abc --at 'Código' -- mi-cli
```

## Lo que imprime y lo que tarda

| Perfil | Qué hace | Reglas |
|---|---|---|
| `help` | Pide la ayuda a 120, 80 y 40 columnas | `VIS050`, `VIS051`, `VIS069` |
| `report` | Corre un informe breve en una terminal, y con `--version` y bajo un agente | `VIS061`, `VIS069`, `VIS071`, `VIS076` |
| `batch` | Lee el cierre de un lote que tuvo errores y omitidos | `VIS072` |
| `waiting` | Mira el spinner del paso de `--at`, lo repite sin terminal y con `--still-env`. `--heartbeat` son los segundos entre renglones | `VIS054`, `VIS055`, `CLI150` |
| `deadline` | Pasa un tope de un segundo con `--limit-flag=--timeout` a una orden que tarda más | `CLI131` |
| `speed` | Compara la orden con `--version`. `--budget` es lo que puede tardar de más | `VIS056` |

`batch`, `waiting`, `deadline` y `speed` ejecutan la orden: usá datos de prueba.

`session` no contesta la pregunta. Las flechas se prueban con una lista de tres opciones o más. El modo de entrada y el cierre de la terminal solo se comprueban en Linux y macOS. En Windows suma Ctrl+Break, que tiene que cancelar igual que Ctrl+C (`CLI146`). Ahí un mouse apagado no es un hallazgo y `CLI101` queda en `unchecked`. `appearance` ejecuta la orden hasta diez veces: usá una consulta que termine sola. Si la salida tiene una animación, solo se comprueba el color.

```bash
python3 tools/cli-audit/audit.py --json --profile session --query sta --at '¿A qué entorno' -- mi-cli
python3 tools/cli-audit/audit.py --json --profile appearance -- mi-cli --list
```

## Un CLI que llama a una API

`remote` levanta un servidor en 127.0.0.1 y corre la acción tres veces: con `--dry-run`, con un 400 y con un 500 en cada escritura. Comprueba que el ensayo no escriba (`CLI141`), que no repita una escritura a ciegas (`CLI138`, que queda en `unchecked` si antes de repetir leyó otro recurso), que la falla no se dé por buena (`CLI139`) y que el secreto no aparezca en la salida ni en una dirección (`CLI133`).

```bash
python3 tools/cli-audit/audit.py --json --profile remote --answer --server-env MI_API --secret-env MI_TOKEN -- mi-cli --name prueba --yes
```

Los demás perfiles usan el mismo servidor y también exigen `--answer` y `--server-env`:

| Perfil | Qué contesta el servidor | Reglas |
|---|---|---|
| `remote` con `--confirm-flag` | Nada: corre sin ese flag y sin el secreto | `CLI122`, `CLI123` |
| `retry` | 503 a todo, lecturas y escrituras | `CLI130` |
| `access` | 403 y 500 a `--check-access` | `CLI136` |
| `live` | Los valores de `--responses`, sin el que pide la orden. `--match` es el parecido que tiene que sugerir | `CLI135` |
| `existing` | El recurso ya existe, según `--responses`. La orden tiene que consultarlo y salir con 0 | `CLI137` |
| `decline` | Contesta «no» en la confirmación de `--at` | `CLI137` |
| `optional` | 403 en la ruta de `--optional` | `CLI148` |
| `record` | Dos altas a la vez con la carpeta de `--record-flag` (`--output-dir`), y después `--history` | `CLI140` |

En `CLI123`, un secreto guardado en el llavero de la máquina hace que la orden siga: corré la prueba sin él.

Un flag como valor de otra opción va con `=`: `--confirm-flag=--confirm-prod`.

El CLI tiene que leer la dirección de su API de `--server-env`. Comprobalo antes: uno que la ignore llama a la API real. Por eso exige `--answer`. `--secret-env` recibe un secreto al azar, así que no uses uno verdadero. Pasá en la orden los flags que evitan las preguntas.

## Cómo termina una corrida

| Perfil | Qué hace | Reglas |
|---|---|---|
| `empty` | Corre una consulta sin resultados, sin terminal. Con `--json`, la lista tiene que venir vacía | `CLI114` |
| `cancel` | Manda Ctrl+C dos veces mientras se ve el paso de `--at`. En Linux también busca procesos que sigan vivos | `CLI126`, `CLI128` |
| `equivalent` | Contesta con Enter la última pregunta (`--at`) y vuelve a correr, sin terminal, el comando que imprimió | `CLI109`, `VIS049` y, en Windows, `CLI146` |

`equivalent` ejecuta la acción dos veces y por eso exige `--answer`. `cancel` corta un paso que ya empezó. Usá los dos solo con datos de prueba.

En Windows, `equivalent` pega el comando en PowerShell y en `cmd`, así que corre la acción tres veces. Pasá un valor con espacios y comillas para probar las comillas. Si el CLI imprime un comando para cada shell, el de PowerShell se reconoce por `--%`. La salida repetida tiene que traer los mismos caracteres, con sus espacios y acentos: solo puede cambiar dónde se cortan los renglones. Si no es UTF-8 legible, `CLI146` queda en `unchecked`.

```bash
python3 tools/cli-audit/audit.py --json --profile empty -- mi-cli --list --query zzz
python3 tools/cli-audit/audit.py --json --profile cancel --at '1/3' -- mi-cli --environment staging --yes
python3 tools/cli-audit/audit.py --json --profile equivalent --answer --at '¿Publico' -- mi-cli --environment staging
```

## Ejemplos

Sustituir la orden después de `--` por el punto de entrada real. El texto de ejemplo corresponde a las demos de los plugins.

```bash
PROMPTS_DEMO_AGENT=0 python3 tools/cli-audit/audit.py --json --profile checklist --step '¿A qué entorno' enter --at '¿Qué servicios' -- node skills/interactive-cli-design/scripts/prompts/node/example.mjs
RELEASE_STATUS_AGENT=0 python3 tools/cli-audit/audit.py --json --profile launcher --at '¿En qué entorno' -- python3 skills/vivid-visual-output/scripts/launcher/demo.py --fast
RELEASE_STATUS_AGENT=0 python3 tools/cli-audit/audit.py --json --profile time --at 'Hora de inicio' -- python3 skills/vivid-visual-output/scripts/launcher/demo.py --time
TIEMPO_AGENT=0 python3 tools/cli-audit/audit.py --json --profile time --at 'Hora de inicio' -- node skills/interactive-cli-design/scripts/prompts/node/time-demo.mjs
python3 tools/cli-audit/audit.py --json --profile keys --key Ctrl+E --key Ctrl+P --key Ctrl+F --key '↑/↓' --key Enter --capture menu.ansi
python3 tools/cli-audit/audit.py --json --profile checklist --capture lista.ansi
python3 tools/cli-audit/audit.py --json --profile table --capture tabla.txt
python3 tools/cli-audit/audit.py --json --profile pipe --columns 40 -- mi-cli --help
python3 tools/cli-audit/audit.py --json --profile json -- mi-cli --json --list
python3 tools/cli-audit/audit.py --json --profile agent --exit 2 -- mi-cli
```

| Perfil | Qué verifica |
|---|---|
| `checklist` | Indicadores ◯ y ◉, puntero, guía, color, contador y alternancia real con Espacio, restauración y movimiento. Probar también una lista con filtro. |
| `launcher` | Controles, selectores, separación y redibujo del encabezado. |
| `keys` | Compara todas las apariciones de las etiquetas dadas con `--key` sin enviar teclas. |
| `builder` | El armador de `--help`: buscar, sumar un interruptor, deshacer y entregar el comando sin ejecutarlo. Sale solo con Esc. |
| `prompt256` | La pregunta sigue visible en terminal de 256 colores. |
| `no-color` | Pregunta visible y sin ANSI con NO_COLOR. |
| `agent`, `ci`, `dumb` | Ejecución con PTY, salida plana, plazo y código de salida esperado. |
| `pipe`, `json` | Sin entrada, streams separados. Texto plano de hasta 80 columnas o documento JSON único en stdout. Una URL, un mail, una ruta o un ID que no entra puede pasarse: partido no se puede copiar. En `agent` no se controla el ancho. |

Los perfiles de preguntas terminan con Ctrl+C y revisan el cursor. El perfil menu sale con F1. `--columns` (100, u 80 en salida plana), `--rows`, `--timeout` (segundos por espera) y `--exit` (0 por defecto) ajustan el escenario. Para capturas, guardar la salida original con escapes UTF-8 y sin datos sensibles. `--capture` solo analiza el archivo local. Los informes no reproducen la pantalla.
