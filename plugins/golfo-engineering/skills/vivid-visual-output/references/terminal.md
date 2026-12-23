# Salida de terminal

Cómo lograr una salida linda y con vida que se degrade bien. Los kits resuelven la mecánica: capacidades, ancho, spinner y limpieza. Su tema no es un default: antes de usar un kit, reemplazar colores, glifos y ritmo por el carácter del proyecto, porque copiarlos haría que todos los proyectos se vean iguales.

## Índice

1. [Capacidades](#1-capacidades)
2. [Anatomía de una corrida](#2-anatomía-de-una-corrida)
3. [Estados, tablas y listas](#3-estados-tablas-y-listas) · [Bloques que se reutilizan](#bloques-que-se-reutilizan)
4. [Ancho](#4-ancho)
5. [Esperas](#5-esperas)
6. [Salida limpia](#6-salida-limpia)
7. [Kit de Node](#7-kit-de-node)
8. [Kit de PowerShell](#8-kit-de-powershell)
9. [Kit de bash y zsh](#9-kit-de-bash-y-zsh)
10. [Kit de Python](#10-kit-de-python)
11. [Antes y después](#11-antes-y-después)
12. [Verificar](#12-verificar)

## 1. Capacidades

Decidir por stream, stdout y stderr por separado, y en este orden. Con `tool | jq`, stdout queda limpio y el spinner sigue vivo en stderr.

| Orden | Señal | Resultado |
|---|---|---|
| 1 | Salida para máquinas (`--json` y similares) | Nunca lleva decoración |
| 2 | Flag explícito de la herramienta (`--color=never`, `--color=always`) | Manda el flag |
| 3 | Modo agente ([abajo](#modo-agente)) | Texto plano, sin animación, sin lanzador ni emojis decorativos, aunque haya TTY y aunque esté `FORCE_COLOR` |
| 4 | `NO_COLOR` no vacía, o `TERM=dumb` | Texto plano, aunque esté `FORCE_COLOR` |
| 5 | `FORCE_COLOR=0` o `false` | Texto plano |
| 6 | Otro `FORCE_COLOR` no vacío | Color aun en CI o sin TTY, pero sin animación si no hay TTY |
| 7 | `CI` definida (distinta de `0` y `false`, sin importar mayúsculas), o stream que no es TTY | Texto plano |
| 8 | Todo lo demás | La mejor profundidad disponible: truecolor, 256, 16 |

Texto plano significa sin ningún escape, sin `\r` suelto y sin animación. El progreso sigue: una línea al empezar cada paso, otra al terminar y un latido cada 20 s en procesos largos.

### Modo agente

Un agente lee la salida como texto y paga cada línea en tokens: lo decorativo no le aporta nada, y algunos corren los comandos en una pseudoconsola, así que el chequeo de TTY dice «persona». Los kits lo detectan por entorno con `isAgentSession`, `Test-AgentSession`, `is_agent_session` (bash) e `is_agent_session` (Python):

- `<TOOL>_AGENT=1` o `true` lo fuerza; `0` o `false` lo apaga, aunque haya señales. Renombrar `TOOL_AGENT` por herramienta (`EMU_AGENT`, `RELEASE_AGENT`).
- Sin override, alcanza con una de estas señales. Cambian entre versiones de cada agente: verificarlas en una sesión real antes de sumar otra.

| Agente | Señal | Verificación |
|---|---|---|
| Convención entre agentes | `AI_AGENT` no vacía | Claude Code la define como `claude-code_<versión>_agent` (visto en una sesión el 2026-11-13). Hermes la definiría como `hermes-agent`: **sin verificar** |
| Claude Code | `CLAUDECODE=1` | Visto en una sesión el 2026-11-13 |
| Codex | `CODEX_SESSION_ID` o `CODEX_THREAD_ID` no vacías | Vistas en `codex exec` el 2026-11-13, junto a `CODEX_CI=1` |
| Hermes | `HERMES_AGENT=true` | **Sin verificar**: tomada del mapa de capacidades entre agentes |

El modo agente es de `interactive-cli-design` (`references/agent-mode.md`): ahí está qué cambia en el CLI (no preguntar, errores autosuficientes, `--json`). Acá solo decide la capacidad: el kit devuelve profundidad 1 y expone `isAgent` para que quien llama saltee el lanzador, los emojis y los íconos.

Trampas de cada plataforma:

- **Node y Bun:** `getColorDepth(env)` detecta CI por la presencia de la variable. Aplicá primero los pasos 1 a 7. Si `CI` está vacía o desactivada, pasale una copia del entorno sin esa clave. Así la terminal conserva sus colores y el entorno original queda intacto. Aplicar la precedencia antes de consultar al detector también evita la advertencia de Node si coinciden `NO_COLOR=1` y `FORCE_COLOR=3`.
- **`FORCE_COLOR=0`:** `Boolean('0')` es `true`, así que un chequeo de veracidad enciende el color. force-color.org dice que cualquier valor no vacío fuerza; la documentación de Node y este contrato tratan `0` como apagado.
- **`NO_COLOR=""`:** no cuenta. El estándar pide que esté presente y no vacía.
- **PowerShell, redirección del proceso:** `$PSStyle.OutputRendering` no aplica a la salida del proceso host, así que `pwsh script.ps1 | cat` no quita los escapes. Hay que decidir antes de escribirlos.
- **PowerShell, captura en la sesión:** con `$datos = ./script.ps1` o `./script.ps1 > archivo`, `IsOutputRedirected` da `false` y `PipelineLength` da 1, y el texto puro llega con sus escapes. Pintar stdout solo cuando la invocación descarta una captura, como hace el kit.
- **bash, `$(...)`:** adentro, el descriptor 1 es un pipe, así que `$(funcion_que_mira_-t_1)` siempre responde que no hay TTY. Guardar `[ -t 1 ]` antes, en el nivel superior.
- **bash, `tput`:** `$(tput cols 2>/dev/null)` deja a `tput` sin ningún descriptor conectado a la terminal y devuelve siempre 80. Leer con `stty size </dev/tty`.
- **Python, ancho:** `shutil.get_terminal_size()` consulta stdout. Con `tool > archivo`, la interfaz en stderr se dibuja a 80 columnas aunque la terminal tenga 40. Medir sobre el stream donde se dibuja: `os.get_terminal_size(stream.fileno())`, con respaldo a `COLUMNS` y a 80 (`terminal_columns` del kit de Python).
- **`CI` y `FORCE_COLOR`:** comparar sin importar mayúsculas. `CI=False` no es CI.

## 2. Anatomía de una corrida

```text
RELEASE-STATUS                                       encabezado fijo de tamaño adaptable

 Ctrl+E  efectos · brillo    Ctrl+P  paletas · tokyo-night    Ctrl+F  fuentes · original

v2.3.0 · Publica los servicios del monorepo.          línea de meta: versión y qué hace

[1/4] Leer manifiestos
  ✔ hecho · 00:02
[2/4] Compilar
⠹ Compilando… 00:14                spinner con tiempo transcurrido

Servicio        Versión  Estado    tabla: es el dato, va a stdout
api-gateway     3.14.2   ✔ hecho

╭ Listo ─────────────────────╮
│ 6 servicios, 1 con error   │   resumen: resultado y próximos comandos
│ Siguiente: pnpm release    │
╰────────────────────────────╯
```

- **Encabezado fijo en sesiones, tareas con pasos y ayudas.** Aplicá el [contrato del encabezado fijo](../../../tools/cli-audit/README.md#contrato-del-encabezado-fijo) también en una sola pregunta. Un informe o una operación inmediata lleva un renglón. Montalo antes del primer paso y liberalo en `finally`. Reutilizá la misma sesión para la navegación, los selectores y el progreso.
- [Integración y modos de presentación](launcher.md). En un informe, `printPage` y `print_page` escriben un renglón de presentación y el contenido. En una ayuda, con `fixedHeader: true` o `fixed_header=True`, fijan el encabezado adaptable y devuelven una copia al historial al salir. Para una sesión usá `createLauncher` o `create_launcher`. Con el kit de prompts la sesión ya lo gestiona. El selector de [horas, minutos y segundos](../../../tools/terminal-ui/README.md#selector-de-tiempo) usa el mismo teclado.
- **Presentación estática cuando no se pueda fijar.** Con color, el nombre puede ocupar dos filas de bloques con degradé, seguido por la versión y la descripción. Si no entra, usá el nombre en una línea. En texto plano conservá nombre, versión y descripción. Respetá las excepciones para datos y agentes del contrato.
- Los adaptadores preexistentes de brillo de arranque (`withLauncherShimmer`, `Wait-WithLauncherShimmer`, `run_with_launcher_shimmer` y `launcher_shimmer`) se reservan para código que ya los use. Nunca superpongas dos animaciones ni agregues una espera decorativa. En bash y PowerShell integrá el [encabezado fijo](launcher.md#7-otros-lenguajes) con el lector del programa.
- El producto de la herramienta (tabla, lista, JSON) va a stdout. Lanzador, pasos, spinner, resumen y errores van a stderr.
- El resumen dice qué pasó y qué hacer ahora. El código de salida dice lo mismo que el resumen.
- **El resumen muestra lo que quedó en el sistema, no lo que se mandó.** Los IDs y datos se leen de vuelta de la fuente después de crear. Si la lectura falla, mostrar lo enviado marcado («según lo enviado») y avisar. Si la fuente devuelve datos enmascarados en algún entorno (PII en producción), mostrarlos con la marca «(enmascarado)», no como si fueran el dato real. Si falta un campo, «sin dato en <fuente>», atenuado. Agrupar el resumen por entidad (usuario, recurso).
- **El entorno y la región van en el encabezado** del resumen y de cada reporte (chequeo de permisos, `--dry-run`), como etiquetas con color: `🧪 RELEASE · pruebas` en verde, `🚨 PROD · producción` en rojo. Sin color: `[RELEASE · pruebas]`.
- **Entorno peligroso.** Al elegir producción, por flag, por archivo de configuración o en el menú, mostrar un cartel con fondo rojo y letras blancas, de hasta 80 columnas o el ancho de la terminal si es menor, con el nombre del entorno en letras grandes (5 filas de bloques `█`, todas del mismo ancho). Si la terminal es más angosta que el arte, sale sin las letras grandes. Sin color, el mismo cartel con bordes `│` y sin fondo. En Node y Python usá `DangerBanner`. Después del cartel aplicar el perfil [production](../../../tools/cli-audit/README.md#controles-interactivos).
- Los errores son una línea clara con color y símbolo, no un stack crudo. El detalle técnico va a un log o detrás de un flag.

## 3. Estados, tablas y listas

Cinco estados, siempre con símbolo y palabra. Pintar juntos el símbolo y el texto del estado (`✔ Hecho` en verde); mostrar duración y otros metadatos de esa línea en un gris secundario (`· 1.9s`), sin extender el color semántico a toda la línea. En modo plano, conservar palabras y duración:

| Estado | Glifo | Alternativa ASCII | Palabra | Color |
|---|---|---|---|---|
| Hecho | `✔` | `+` | hecho | Verde o el «bien» del proyecto |
| Saltado | `↷` | `-` | saltado | Atenuado |
| Cambiado | `~` | `~` | cambiado | Azul o el acento |
| Aviso | `!` | `!` | aviso | Ámbar |
| Error | `✖` | `x` | error | Rojo |

Glifos y colores pueden cambiar por proyecto, siempre que los cinco sigan distinguiéndose por texto.

### Papeles con una paleta chica

Diferenciar marca, texto y estados en vez de teñir todo del color de marca. Elegir un acento y reutilizarlo entre lanzador, selector y resumen; en `[1/42] Aplicación …` pintar solo el contador. Separar título, comando y flags en la ayuda con una combinación de acento, negrita, contraste y alineación. No asignar un matiz por opción del selector: el mismo acento indica foco sin importar la opción.

| Papel | Dónde aparece | Color |
|---|---|---|
| Marca y foco | Wordmark del lanzador y su versión, contador de pasos `[2/4]`, opción enfocada del selector | El acento del carácter del proyecto (o su degradado en el wordmark) |
| Títulos de sección | `Uso:`, `Opciones:`, `Variables de entorno:` | Acento, en negrita |
| Programa, subcomandos y comandos citados | Línea de uso, ejemplos, tabla de subcomandos, `` `tool --stop` `` dentro de una descripción | Primer plano, en negrita |
| Flags y variables de entorno | Línea de uso, tabla de opciones, su tabla y el texto | Acento, sin negrita |
| Texto común | Descripciones, preguntas, etiquetas inactivas, texto de progreso | Primer plano del terminal |
| Datos secundarios | `<valores>`, `[ ]`, `\|`, `(default …)`, duración, versión, bordes | Atenuado |
| Estados | Los cinco de arriba, los códigos de salida (`0`, `1`, `2`) y lo destructivo (`BORRA`) | Los de los estados: lo destructivo y el `1`, con el de error |

- **Excepción para lo que convive en la misma pantalla.** Programa, flags, variables de entorno, comandos y valores aparecen juntos en la ayuda y en los planes: ahí cada papel lleva su propio color (por ejemplo programa violeta en negrita, flags naranja en negrita, variables magenta, comandos verde en negrita, valores atenuados, enlaces en el acento), y eso reemplaza, para esos papeles, la columna «Color» de la tabla. Más matices sí, pero fijos por papel y en una sola tabla de constantes: el color nunca depende de la opción, y marca, foco, títulos y estados siguen como en la tabla.
- **Tonos medios**, que se lean sobre fondo oscuro y claro: el Terminal de macOS arranca con fondo claro, y un amarillo o un cian muy claros ahí desaparecen. Renderizar la salida sobre los dos fondos antes de darla por buena.
- Fuera de esa excepción, los temas de los kits traen pocos colores de ejemplo (`accent`, `muted` y los estados), y alcanzan: combinarlos con negrita y atenuación en vez de sumar un matiz por papel. Agregar un segundo acento solo si dos papeles que aparecen juntos no se distinguen de ninguna otra forma.
- En PTY, verificar que contador, foco y títulos usen el mismo acento, que el texto común siga el primer plano del terminal y que el significado de los estados no dependa solo del color.

- **Tablas:** alinear por ancho visible, con los escapes ya quitados. Números y duraciones a la derecha. Títulos en negrita o atenuados, sin grilla completa.
- **Listas:** la jerarquía va con sangría, no solo con color. Viñetas de una celda.
- **Columnas alineadas:** usar glifos de una celda. Un emoji ocupa dos en casi todas las terminales, pero no en todas.

### Bloques que se reutilizan

Patrones medidos en una CLI real y verificados en una pseudoconsola. Cada uno tiene su versión sin color; los renglones en blanco solo existen con color.

| Bloque | Con color | Sin color / agente |
|---|---|---|
| **Aire** | Un renglón en blanco antes del lanzador, de cada sección, del plan, del resumen, del error y del bloque de comando; nunca dos seguidos | Sin renglones extra |
| **Aire tras la última respuesta** | Un renglón en blanco entre la última respuesta (la confirmación `¿Creo el recurso? [S/n]`, ya resumida) y el primer paso: sin él, el primer spinner queda pegado a la pregunta y parece parte de ella | Sin renglones extra |
| **Lanzador** | [Encabezado fijo](launcher.md) en sesiones, tareas y ayudas, con versión, descripción y los atajos del lanzador. Un renglón en informes | `nombre v2.3.0` y la descripción en texto plano (nada bajo un agente) |
| **Sección** | `── Título ──────` con regla atenuada de 44 columnas como máximo y el título en el acento | Solo el título |
| **Datos de un plan** | Etiqueta atenuada con `:` y valor en el primer plano; el comando, con el color de comando | `Etiqueta: valor` |
| **Paso** | Un renglón por paso: spinner, `[1/3]` atenuado, título, barra de progreso `━━━───` (16 celdas, solo con total conocido) y `7s / 120s`; al terminar, ese renglón se reemplaza por `✔ [1/3] título 1.2s`, o por `✖ [1/3] título` si falló. Un resultado esperado (código «no encontrado») cuenta como hecho | Título, `  + hecho · 2s` y latido cada 20 s; el agente solo ve el título |
| **Pregunta** | Activa: `?` en el acento, etiqueta en negrita, pista `[S/n]` atenuada. Respondida: sube, borra y deja `✔ etiqueta › respuesta` con la respuesta en el acento. Enter acepta el valor por defecto, que va en mayúscula | `etiqueta [S/n]: ` y `+ etiqueta: respuesta` |
| **Menú** | Opción enfocada con `❯` en el acento y negrita; el resto sangrado | Lista numerada |
| **Leyenda de teclas** | Renglón propio debajo de la lista, con uno en blanco antes: cada tecla con el [estilo del encabezado](../../../tools/cli-audit/README.md#contrato-del-encabezado-fijo) en truecolor y en el acento con negrita en 16/256 colores (`↑/↓`, `Espacio`, `Enter`), acciones atenuadas en columnas alineadas según el ancho; solo las teclas que valen en ese momento; partida entre pares, nunca dentro de uno; se borra al responder. Qué teclas y cuándo: `interactive-cli-design` (`references/native-prompts.md`, «Leyenda de teclas») | Sin color, `[Espacio] marcar · [Enter] confirmar`; bajo un agente no hay leyenda, porque no hay prompt |
| **Aviso** | `▲ Título` en ámbar y negrita y, debajo, `│ detalle` con la barra ámbar; el comando de recuperación va resaltado | `! título: detalle` |
| **Error** | Renglón en blanco, etiqueta `✖ error:` en rojo y el mensaje en el primer plano; cada ítem del mensaje con viñeta `•` sangrada y un renglón en blanco entre ítems; el enlace de un ítem va debajo, sangrado el doble y con el color de enlace; las notas finales, cada una en su párrafo con sangría | `x error:` y viñetas `-` |
| **Bloque de comando** | Encabezado con ícono de terminal (o `$`) y etiqueta en negrita; el comando sangrado en verde, partido con ` \` atenuado y sin cortar nunca un argumento | `$ etiqueta` y el comando plano |
| **Datos entre pasos** | Lo que hay que ver aunque un paso posterior falle (el usuario recién creado, un ID): renglón en blanco antes y después, título en el acento con su emoji (`👤 Test user`) y, debajo, una línea `│ Etiqueta  valor` por dato, con la barra y las etiquetas atenuadas y alineadas a la más ancha, y en negrita lo que se copia (ID, mail, contraseña generada) | Sin color, las mismas líneas sin emoji ni renglones extra. Bajo un agente, una sola línea `Test user: ID 123 · Mail a@b.c` |
| **Archivo guardado** | Renglón en blanco antes, un emoji y la etiqueta, y la ruta con el home como `~` (`💾 Resultado JSON en ~/…/archivo.json`). Si no entra en el ancho, la etiqueta queda arriba y la ruta va sola debajo, entera ([«Un dato que se copia nunca se parte»](#4-ancho)) | Sin color, `Resultado JSON en ~/…/archivo.json` sin emoji; bajo un agente igual, en una línea, con la ruta entera |
| **Resumen** | Recuadro verde: título `✔ …` en negrita con el distintivo (versión, sitio, ámbito) a la derecha, secciones `├─ Título ───┤` y etiquetas atenuadas alineadas; si no entra, cada valor debajo de su etiqueta; un dato indivisible (URL, SHA) va entero, sin borde. Toda acción del CLI que crea o cambia algo cierra con este mismo recuadro y las mismas secciones (`SKILL.md`, «Piso de calidad») | Líneas `  Etiqueta · valor` |
| **Ayuda** | Títulos en el acento, una tabla de dos columnas por sección y, dentro de cada descripción, flags, `<valores>`, variables y `` `comandos` `` pintados con su rol (solo variables conocidas, para no teñir siglas como ASCII); apilada a 40 columnas o menos | Mismo texto sin escapes |

Reglas que evitan los fallos más comunes:

- Pintar por partes (glifo, etiqueta, valor) hace que un test que busque `✔ etiqueta › valor` en los bytes crudos no lo encuentre. Probar sobre el texto visible, sin secuencias de color, y usar los bytes crudos solo para verificar el color.
- Un paso que termina con un código de salida esperado no se marca como fallo.
- La línea del spinner se arma priorizando el tiempo (`7s / 120s`) y recorta primero el título.
- El resumen no suma su propio renglón en blanco final si lo que sigue es una sección: dos renglones seguidos rompen el ritmo.

### Preguntas y consultas

- Separar las acciones y la navegación con una fila libre. Mantener «Volver atrás» y «Volver al menú principal» en ese orden también en la leyenda. Sin indicación redundante de filtro. Conservar palabras y foco aun sin color.
- En prompts, conservar la presentación de 🛡️ y 🗑️. Medir el grafema completo, reservar dos celdas y un espacio hasta la etiqueta. Usar el icono de la acción y evitar 🆕 decorativo. La normalización del catálogo de abajo se limita a sus propios iconos.
- Plan en tono neutro, con destino, identificadores y datos enviados ajustados al ancho. Reservar el verde para el resultado confirmado. Dejar altas en tablas con destino y entorno, estados independientes, comandos y errores disponibles para copiar.
- Para todo panel superpuesto (plan, contrato, ayuda, historial, predeterminados, efectos o paletas), conservar la pantalla de fondo y centrar un panel con márgenes visibles a ambos lados. Usar aproximadamente dos tercios del ancho y hasta 56 columnas. Paginar dentro de sus bordes. Separar la leyenda del contenido con una fila en blanco. Para cerrar, usá [CloseLegend con Enter y Esc](../../../tools/terminal-ui/README.md#una-tecla-un-atajo-y-una-leyenda). Las teclas alternativas comparten una barra y una sola acción. Mantenerlas enteras al achicar el panel. Borrar la región inferior antes de reconstruir texto fijo y menú. No fijar consultas, respuestas descartadas ni «¿Agregar elemento?» en ningún resultado. Probar segundas filas, extremos de bordes y cursor al cambiar de tamaño.

### Emojis

En menús interactivos aplicar [las reglas de opciones](../../../tools/cli-audit/README.md#controles-interactivos). En tablas de resultados y resúmenes, usar emojis cuando ayuden a reconocer el dato.

| Sí | No |
|---|---|
| Valores concretos con un emoji que cualquiera asocia: sistemas (🍎 macOS, 🐧 Linux, 🪟 Windows), entornos (🧪 test o release, 🚨 producción), países (🇦🇷 Argentina, 🇧🇷 Brasil), tipos de archivo (📄 documento, 🎨 imagen), dispositivos (📱 Android) | Conceptos abstractos (modo, estrategia, nivel), donde cada lector elegiría otro emoji |
| En menús, todas las opciones con un emoji y las descripciones alineadas | Opciones sin emoji mezcladas con otras que sí lo tienen |
| Junto a la palabra: `🚨 producción` | En lugar de la palabra, o en los estados, que ya tienen su glifo de una celda |

- Para producción, 🚨 y no 🚀: 🚀 se lee como «deploy» o «lanzamiento», no como riesgo.
- Fijarlos en constantes por valor (`producción → 🚨`), así el mismo valor lleva el mismo emoji en el menú, en la tabla y en el resumen.
- **Usar el catálogo y el verificador de la skill** en lugar de escribir el mapa de emojis a mano. Copiarlos a la carpeta de helpers de consola del proyecto sin cambiarles la lógica (la carpeta de la skill puede ser una caché de solo lectura), con sus datos al lado:
  - **Node:** `catalog.mjs` y `verify.mjs`, con `catalog.json`, que es lo que leen. Se importan `emojiFor` y `decorateGroup`.
  - **bash** (también para un script de zsh, que puede llamar a uno de bash): `catalog.sh` y `verify.sh`, con `catalog-data.sh`. Corren en Bash 3.2, el de macOS, o más nuevo, sin `jq` ni Node y sin depender del locale. `source catalog.sh` da `emoji_for VALOR [CATEGORÍA]` (deja el emoji en `REPLY`; sale con 1 si no hay uno y con 2 si la categoría no existe) y `emoji_decorate_group [--category C] [--no-color] [--] VALOR...` (deja `EMOJI_LABELS` y `EMOJI_DECORATED`).
  - **Python:** `catalog.py` y `verify.py`, con `catalog_data.py`. Corren en Python 3.9 o más nuevo, sin dependencias y sin `unicodedata` (sigue la versión de Unicode de cada Python, no la de Node). Con `scripts/emoji` en `sys.path`, `from catalog import emoji_for, decorate_group` da `emoji_for(valor, category=None)` (el emoji o `None`; `ValueError` si la categoría no existe) y `decorate_group(valores, category=None, color=True)` (devuelve `(decorated, labels)`); `from verify import verify_groups` revisa grupos ya armados.
  - **Otro lenguaje** (PowerShell): todavía no tiene versión propia. En el script, fijar como constantes solo los emojis que usa, copiados de `catalog.json` (`prod → 🚨`, `Argentina → 🇦🇷`), con la regla del todo o nada en el código que arma cada grupo. En los tests o la CI del proyecto, pasar las etiquetas ya armadas a `node verify.mjs`; donde no esté Node, correrlo desde el entorno del agente antes de entregar.

  **Paridad entre lenguajes.** Las versiones de cada lenguaje escriben los mismos bytes que la de Node, que es la referencia: el mismo emoji, las mismas etiquetas, los mismos hallazgos, los mismos mensajes y códigos de salida, con color y sin él, también ante UTF-8 inválido. Por eso todo cambio de comportamiento, todo agregado y toda eliminación (una regla, un alias, una categoría, un mensaje, una opción del CLI) se hace en **todas** las versiones en el mismo cambio, y se suma el caso que lo prueba a `tests/emoji-parity.test.mjs`. Los datos se editan solo en `catalog.json` y se regeneran con `node build-catalog.mjs`, que reescribe también `catalog-data.sh` y `catalog_data.py`. Ese test lo exige byte a byte en cada versión, con:
  - los casos fijos (cada alias, cada nombre de país y los 676 códigos de dos letras);
  - fuzz con semilla fija (`EMOJI_FUZZ_SEED` la cambia);
  - los bordes de UTF-8 y cada modo de color;
  - una prueba exhaustiva de las tablas generadas en los 1.112.064 code points de Unicode.
  Si un lenguaje suma archivos en `scripts/emoji/` sin su versión registrada en el test, el test falla.

  Los archivos:
  - `scripts/emoji/catalog.mjs`: `emojiFor(valor, { category })` da el emoji de un entorno, sistema, tipo de archivo o país (la bandera sale del nombre en español o inglés, o del código ISO), o `null` si no hay uno obvio. `decorateGroup(valores, { category, color })` decora todo el grupo o nada, y sin color devuelve las palabras solas.
  - `scripts/emoji/catalog.sh`, `scripts/emoji/verify.sh` y `scripts/emoji/catalog-data.sh`: la versión de bash, con las mismas funciones, las mismas reglas y la misma salida del CLI (`bash verify.sh grupos.json`). `catalog-data.sh` lo genera `build-catalog.mjs` desde `catalog.json`, con las tablas Unicode que bash no trae; no se edita a mano.
  - `scripts/emoji/catalog.py`, `scripts/emoji/verify.py` y `scripts/emoji/catalog_data.py`: la versión de Python, con las mismas reglas y la misma salida del CLI (`python3 verify.py grupos.json`). `catalog_data.py` lo genera `build-catalog.mjs` con las mismas tablas que `catalog-data.sh`; no se edita a mano.
  - `scripts/emoji/catalog.json`: los datos que comparten todos los lenguajes. `categories` mapea cada emoji a sus alias; `countries`, cada código ISO con bandera (las 258 banderas RGI de Unicode) a sus nombres en español e inglés; `extraCountryNames`, nombres de uso común («eeuu», «inglaterra») a su código; y `regionAliases`, códigos viejos (`UK`, `FX`) al vigente. Alias y nombres vienen normalizados: NFD sin diacríticos, sin espacios de más y en minúsculas; el valor que se busca se normaliza igual. `countries`, `regionAliases` y `unicodeRanges` (los rangos Unicode que usan las otras versiones) los regenera `node build-catalog.mjs` a partir de Node, junto con `catalog-data.sh` y `catalog_data.py`; lo demás se edita a mano en el JSON.
  - `scripts/emoji/verify.mjs`: `node verify.mjs grupos.json` (o por stdin, `{"groups": [{"name": "entornos", "labels": ["🧪 test", "🚨 prod"]}]}`) revisa las etiquetas ya armadas: todo o nada por grupo, sin U+FE0F, un solo grapheme de ancho 2, emoji junto a una palabra y el mismo valor con el mismo emoji en todos los grupos. Sale con 1 si encuentra algo. Correrlo antes de entregar cualquier menú, tabla o resumen con emojis.
- Medir el ancho con los helpers de los kits de Node o PowerShell, que cuentan dos celdas por emoji; el kit de bash cuenta caracteres. Sin el selector U+FE0F: algunas terminales lo dibujan con otro ancho. Y solo emojis que sin él ya se dibujan como emoji (`Emoji_Presentation`): `🖼` sin el selector queda de una celda, por eso la imagen es 🎨.
- **Banderas:** `🇧🇷` son dos indicadores regionales (U+1F1E7 U+1F1F7) y ocupan **dos** celdas, no cuatro. Los helpers de los kits de Node, PowerShell y Python las cuentan como un solo emoji; Windows PowerShell 5.1 las separa en dos y el kit las vuelve a juntar.
- **Todo lo que recorre texto carácter por carácter** (degradés, cortes, animaciones de revelado) recorre graphemes: un escape de color entre los dos indicadores de una bandera, o dentro de una secuencia ZWJ (`👨‍👩‍👧`), la rompe.
- **Sin color, sin emojis decorativos.** Con `NO_COLOR`, `TERM=dumb` o salida a un pipe, el emoji que acompaña a una palabra se omite y queda la palabra (`🚨 PROD` → `PROD`), igual que los íconos de Nerd Fonts pasan a su respaldo.
- Nunca en una salida para máquinas (`--json`, datos por pipe que otro programa parsea). Con una regla de proyecto «solo ASCII», no van.

### Íconos de Nerd Fonts

Para roles fijos de la interfaz, no para valores: el comando para repetir la corrida, un archivo, una carpeta, una rama. Cada ícono es una constante con su nombre de Nerd Fonts y su respaldo:

| Rol | Ícono | Nombre | Respaldo |
|---|---|---|---|
| Comando para repetir | `\u{F120}` | `nf-fa-terminal` | `$` |
| Archivo | `\u{F15B}` | `nf-fa-file` | `-` |
| Carpeta | `\u{F07B}` | `nf-fa-folder` | `/` |
| Volver atrás | `\u{F060}` | `nf-fa-arrow_left` | `←` |
| Volver al menú principal | `\u{F015}` | `nf-fa-home` | `⌂` |
| Rama de git | `\u{E725}` | `nf-dev-git_branch` | `*` |

- Una terminal sin Nerd Font muestra un cuadrado vacío, y no hay forma confiable de detectarlo. Usar el ícono solo con TTY, y documentar `NERD_FONT=0` para pasar al respaldo. Sin TTY va siempre el respaldo.
- El ícono va en la línea del título, nunca pegado a algo que se copia: un comando copiado con el ícono adelante no corre.
- Mide una celda: dejar un espacio después.

## 4. Ancho

- **Tablas y recuadros miden como máximo 80 columnas**, o el ancho de la terminal si es menor. También el resumen y la tabla del `--help`. El encabezado fijo es la excepción: crece con la ventana hasta 180 ([launcher.md](launcher.md#3-tamaño-y-ancho)). Sin TTY, el tope es 80. Los kits lo aplican con `layoutWidth`, `Get-LayoutWidth` o `layout_width` (`MAXIMUM_LAYOUT_COLUMNS`).
- Con TTY, leer el ancho real en cada dibujo, porque puede cambiar durante la corrida. Fuera de tablas y recuadros, sin TTY no hay ancho: no truncar ni partir las demás líneas.
- **Si la tabla no entra, primero achicar columnas.** Empezar por la más ancha, de a una, sin bajar del mínimo de cada columna (su parte indivisible más larga: una palabra, un ID), y partir esas celdas en varias líneas. Recién si ni así entra, pasar a formato apilado, como Claude Code: cada fila es un bloque con el nombre y, debajo, una línea por campo (`  Título: valor`), y una línea divisoria atenuada (`─` de lado a lado del ancho de layout) la separa de la siguiente; después de la última fila no va divisoria. Después de partir, cada columna mide lo que ocupa su línea más ancha. Nunca truncar un dato. En Node y Python usá `Table`. Los kits de PowerShell y bash apilan directo. Si el proyecto los usa con una columna larga, portá el ajuste de `fitColumnWidths`.
- **Un dato que se copia nunca se parte.** Una URL, un mail o un ID más ancho que la línea va solo en su renglón, entero y sin sangría, aunque se pase del ancho (dentro de un recuadro, sin borde): partirlo rompe el clic y el copiado. Los tres kits y el de Python lo hacen al partir.
- **Cortar o partir texto con color nunca parte un escape, y cierra el color al cortar.** Los escapes miden 0 celdas y se copian enteros; si se cortó un texto pintado, terminar con `ESC[0m`. `sliceVisible`, `Get-FittingPrefix` y `slice_visible` lo hacen; el kit de bash recibe texto sin pintar y pinta después.
- Lo mismo vale para toda línea propia: pasos, errores, banner y el contenido del resumen, también dentro de un recuadro. Partirlas con el mismo ajuste, porque una sola línea larga rompe el recuadro a 40 columnas.
- Lo decorativo sí se recorta: etiqueta del spinner, reglas y bordes. La línea del spinner tiene que medir menos que el ancho, o la terminal la parte y `\r` ya no la borra.
- Medir graphemes y no bytes. `ñ` ocupa una celda; un ideograma, dos. ZWJ, U+FE0E y U+FE0F, cero. `👨‍👩‍👧` y `1️⃣` miden dos.
- Medir sobre el stream donde se dibuja (stderr para la interfaz), no sobre stdout.

## 5. Esperas

- **Total conocido:** barra o contador con porcentaje. **Total desconocido:** spinner, aunque pidan una barra: una barra sin total avanza por tiempo y miente.
- **Tiempo restante, solo medido.** Si sale de una tasa real (bytes por segundo, ítems por minuto), va marcado como estimación (`~2 min`). Sin medición, no hay tiempo restante ni cuenta regresiva.
- Mostrar el tiempo transcurrido siempre que la espera pueda superar unos segundos. Con tope conocido, el tope va al lado (`00:14 / 02:00`); sin tope, solo el transcurrido.
- Un cuadro cada 80 a 120 ms, solo con TTY. Antes de escribir cualquier otra línea, parar el spinner y limpiar la suya.
- El trabajo síncrono congela los timers: correrlo en async, en un proceso hijo o en un job.
- La pausa entre cuadros existe solo mientras hay trabajo pendiente. Medir: con trabajo de 0 ms, el script no tarda más que su arranque.
- **Notas durante una espera.** Un estado («reintentando, 2/3») va al final de la línea del spinner: `⠹ Esperando la API… 00:14 / 02:00 · reintentando, 2/4`. El intento y el máximo los pasa quien llama, de la constante que ejecuta los reintentos (`interactive-cli-design`, «Contrato de salida»); sin máximo, la nota dice «reintentando» sin `/N`. Sin animación, se escribe como línea propia **solo cuando cambia**: no se repite en cada intento. La línea del spinner se recorta al ancho con `…`, así que la nota va corta (`reintentando, 2/3: reinicio el servidor`): una larga pierde justo su final a 100 columnas.
- **Spinner en un hilo (Python):** esperar con `stop_event.wait(intervalo)` y no con `time.sleep`, para cortar enseguida; hilo `daemon=True`; `stop()` idempotente, con `join()` antes de limpiar la línea y mostrar el cursor; un paso que termina con cualquier excepción (también Ctrl+C) se marca con ✖ y la excepción se relanza. `Spinner` y `run_step` del kit de Python.

## 6. Salida limpia

Restaurar cursor y línea en toda salida: normal, error y Ctrl+C. El estado de salida ante Ctrl+C es 130.

- **Node:** `process.exit()` tira lo que todavía está en cola, también en una terminal de Linux o macOS: corta el final de una ayuda o deja el cursor oculto. En el flujo normal, asignar `process.exitCode`. Si hay que terminar ya (Ctrl+C, una señal, trabajo que sigue vivo), usar `exitAfterOutput(código)` de `live-session.mjs`, que espera a que la terminal reciba todo, con tope de un segundo. En el handler de `exit` usar `fs.writeSync`.
- **PowerShell:** usar `try/finally`. `trap` no corre en Ctrl+C.
- **bash y zsh:** usar `trap` en el nivel superior del script, porque en zsh un `trap ... EXIT` dentro de una función es local a esa función.

Cancelar también corta el trabajo, no solo el dibujo. Si la espera corre en un proceso hijo, terminarlo con todos sus descendientes, para que no sigan teniendo efectos después de cancelar. En un script de shell, además, los jobs en background ignoran SIGINT. El kit de bash lo resuelve con `kill_process_tree`. En Node, usar `spawn` con `detached: true` y `process.kill(-child.pid)`; en Windows, `taskkill /T /F /PID`, igual que en PowerShell.

## 7. Kit de Node

Desde Node 18, sin dependencias externas. Conservá [kit.mjs](../scripts/terminal/kit.mjs) y [width-data.json](../scripts/terminal/width-data.json) juntos. Sumá los módulos de la [biblioteca de componentes](../../../tools/terminal-ui/README.md#qué-copiar). Estos ejemplos se ejecutan desde esa carpeta. Si el proyecto ya usa el lanzador, reutilizá sus módulos. En el proyecto pasá la paleta propia en `createOutput(stream, env, { theme })`.

| Necesidad | API |
|---|---|
| Capacidades del stream | `createOutput`, `outputFor`, `detectColorDepth` e `isAgentSession`. Leé `layoutWidth` de nuevo en cada dibujo. |
| Tema y medidas | `createReportUI(kit, output)` devuelve el renderizador. Inyectá variantes locales en `theme` y la paleta del kit en `palette`. |
| Lanzador y avisos | [Sesión del lanzador](launcher.md#5-usar-los-módulos-en-un-cli-de-node) o `printPage` para salida inmediata. `Notice` y `DangerBanner` para avisos. |
| Informes | `Table`, `Status`, `Summary` y `Definitions`. `read` devuelve texto o un componente. |
| Esperas | `runStep` o `startSpinner` controlan el reloj y presentan `Task`. Con una sesión abierta usá `session.step` o `session.live` con `Step`. |
| Salida limpia | `installTerminalRestore(output)` una vez, en el stream de la interfaz. |

```js
import * as kit from './kit.mjs';
import { printPage } from './live-session.mjs';
import { createReportUI, Summary } from './terminal-reports.mjs';
import { Text } from './terminal-ui.mjs';

const output = kit.createOutput(process.stderr);
kit.installTerminalRestore(output);
const ui = createReportUI(kit, output);
const result = Summary('Plan', [Text('Destino de prueba')], { framed: !output.isAgent });
printPage(result, {
  name: 'deploy', version: '2.4.0', description: 'Revisa la publicación.',
  stream: output.stream, ui, agent: output.isAgent,
});
```

Las funciones de dibujo de bajo nivel se conservan para integraciones existentes. Si una espera de arranque usa `withLauncherShimmer`, su controlador necesita el resultado de `renderLauncher` con las filas del nombre y el alto real. Mantené esa coordinación en el adaptador. En una vista nueva declarás el contenido y el tema. La [demo completa](../scripts/terminal/showcase.mjs) incluye validación, selección, búsqueda, casillas, pasos, un resumen y una tabla. Sin terminal interactiva usa datos de ejemplo.

## 8. Kit de PowerShell

Para PowerShell 7 y Windows PowerShell 5.1. Windows PowerShell lee como ANSI un `.ps1` sin BOM, así que el kit es ASCII puro y arma los glifos con `[char]`. Si el script trae texto no ASCII literal, guardarlo como UTF-8 con BOM.

Los datos van con `Write-Output`, para que sigan funcionando en un pipeline de PowerShell. La decoración va a `[Console]::Error`: `Write-Host` termina en el stdout del proceso cuando la salida se redirige.

Un script con pasos abre con `Write-Launcher`, aunque todo venga por flags y no pregunte nada. El renglón único queda para informes y comandos que terminan al instante.

Copiá [kit.ps1](../scripts/terminal/kit.ps1) junto al script y cargalo al principio. `-Invocation $MyInvocation` le dice cómo se llamó a tu script, y con eso decide si puede pintar stdout. Renombrá `AgentOverrideVariable` y reemplazá `$script:Theme` por el carácter del proyecto **después** de cargarlo, así el kit se actualiza sin perder tus cambios.

```powershell
. "$PSScriptRoot/kit.ps1" -Invocation $MyInvocation
$script:AgentOverrideVariable = 'DEPLOY_AGENT'

Invoke-WithConsole {
  [void](Write-Launcher -Output $script:UiOutput -Name 'deploy' -Version '2.4.0' -Description 'Publica servicios.')
  $services = @(@{ Name = 'api'; Status = 'done' }, @{ Name = 'worker'; Status = 'warning' })
  $columns = @(
    @{ Title = 'Servicio'; Read = { param($row) $row.Name } },
    @{ Title = 'Estado'; Read = { param($row) Get-StatusLabel $row.Status }; ColorOf = { param($row) $row.Status } }
  )
  Get-RenderedTable -Output $script:DataOutput -Columns $columns -Rows $services | Write-Output
}
```

| Necesidad | Función |
|---|---|
| Capacidades | `New-ConsoleOutput`, `Test-AgentSession`, `Get-ColorDepth`, `Get-LayoutWidth` |
| Texto | `Get-VisibleWidth`, `Split-TextToWidth`, `Format-Pad`, `Format-Paint`, `Format-Bold` |
| Informes | `Get-RenderedTable`, `Get-StatusLabel`, `Write-Box` |
| Lanzador y esperas | `Write-Launcher`, `Wait-WithLauncherShimmer`, `Wait-WithSpinner` |
| Entrada y restauración | `Invoke-WithConsole`, `Restore-Console` |

## 9. Kit de bash y zsh

Sin arrays ni separación implícita de palabras, que es donde bash y zsh se diferencian. Las tablas las arma `awk`: `printf '%-10s'` cuenta bytes en bash, así que `ñ` desalinea.

El kit mide caracteres, no celdas: con texto de doble ancho (CJK, emoji) las columnas se desalinean. Si el proyecto muestra ese texto, medirlo en un lenguaje que conozca el ancho, como en los kits de Node o PowerShell.

Un script con pasos abre con `render_launcher`, aunque todo venga por flags y no pregunte nada. El renglón único queda para informes y comandos que terminan al instante.

Copiá [kit.sh](../scripts/terminal/kit.sh) junto al script y cargalo al principio, en el nivel superior y no dentro de una función: instala los `trap` que restauran la terminal. Pasá la variable de agente de tu herramienta en `TOOL_AGENT` antes de cargarlo, y redefiní `color_code` y los colores del proyecto **después**, así el kit se actualiza sin perder tus cambios.

```bash
TOOL_AGENT=${DEPLOY_AGENT:-} # la variable de tu herramienta
. "$(dirname "$0")/kit.sh"

publish() { sleep 1; }

render_launcher "$UI_DEPTH" "$(layout_width "$UI_IS_TTY")" deploy 2.4.0 'Publica servicios.'
run_with_spinner 'Publicar servicios' publish
printf 'Servicio|Estado
api|done
worker|warning
' | render_table "$DATA_DEPTH" "$(layout_width "$DATA_IS_TTY")" 2
```

| Necesidad | Función |
|---|---|
| Capacidades | `is_agent_session`, `color_depth`, `terminal_width`, `layout_width` |
| Texto | `paint`, `status_label`, `wrap_words` |
| Informes | `render_table`, `render_box` (leen de stdin) |
| Lanzador y esperas | `render_launcher`, `run_with_launcher_shimmer`, `run_with_spinner` |
| Restauración | `restore_terminal`, `kill_process_tree` |

## 10. Kit de Python

Desde Python 3.9, sin dependencias externas. Conservá [kit.py](../scripts/terminal/kit.py) y [width-data.json](../scripts/terminal/width-data.json) juntos. Sumá los módulos de la [biblioteca de componentes](../../../tools/terminal-ui/README.md#qué-copiar). El kit mide con la tabla compartida para mantener la paridad de bytes. La [demo completa](../scripts/terminal/showcase.py) combina estos módulos con el lector del lanzador.

```python
import sys
import kit
from live_session import print_page
from terminal_reports import Summary, report_ui
from terminal_ui import Text

output = kit.create_output(sys.stderr)
kit.install_terminal_restore(output)
ui = report_ui(kit, output)
result = Summary("Plan", Text("Destino de prueba"), framed=not output.is_agent)
print_page(result, name="deploy", version="2.4.0", description="Revisa la publicación.",
           stream=sys.stderr, ui=ui, agent=output.is_agent)
```

- `create_output(stream, theme=tema)` configura UTF-8 y activa VT en Windows. Registrá `install_terminal_restore` desde el hilo principal para recuperar el cursor y salir con 130 o 143 en caso de señal.
- `run_step(output, label, work)` llama a `work(spinner)` y muestra el error antes de relanzarlo. El hilo de `start_spinner` espera con `Event.wait` y `stop()` lo detiene antes de limpiar la línea. Si un prompt necesita el teclado, llamá a `spinner.stop()` antes de preguntar. Se puede repetir.
- Para el brillo de arranque, el adaptador preexistente usa `with launcher_shimmer(output, launcher)` con el `Launcher` devuelto por `render_launcher`. Para preguntas y progreso sobre un encabezado fijo, usá [LiveSession](launcher.md#6-usar-los-módulos-en-un-cli-de-python).

## 11. Antes y después

Antes, el ejemplo asignaba colores ANSI a los datos y rellenaba cada columna con espacios. A 40 columnas perdía la alineación. Un error dejaba el cursor oculto y el JSON incluía decoración.

Esta versión se ejecuta desde la carpeta de los módulos. Lee resultados de ejemplo, informa el estado de los servicios y conserva `--json` y `--fail` para comprobar la separación de canales y la recuperación ante errores.

```js
import * as kit from './kit.mjs';
import { printPage } from './live-session.mjs';
import { createReportUI, Status, Summary, Table } from './terminal-reports.mjs';
import { Counter, Feedback, Notice, Progress, Stack, Text } from './terminal-ui.mjs';

const rows = [
  { service: 'api-gateway', version: '3.14.2', status: 'done', duration: '12s' },
  { service: 'billing-worker-eu-central', version: '2.8.0', status: 'changed', duration: '48s' },
  { service: 'notifications', version: '1.9.7', status: 'skipped', duration: '-' },
  { service: 'search-indexer', version: '5.0.0-rc.1', status: 'warning', duration: '1m 03s' },
  { service: 'legacy-importer', version: '0.4.1', status: 'error', duration: '7s' },
];

function main() {
  if (process.argv.includes('--json')) {
    process.stdout.write(JSON.stringify(rows) + '\n');
    return;
  }
  const output = kit.createOutput(process.stderr);
  const data = kit.createOutput(process.stdout);
  kit.installTerminalRestore(output);
  const ui = createReportUI(kit, output);
  const report = createReportUI(kit, data);
  const page = {
    name: 'release-status', version: '2.3.0', description: 'Revisa el resultado de cada despliegue.',
    stream: output.stream, ui, agent: output.isAgent,
  };
  const task = Progress('Revisar servicios', { counter: Counter(1, 1, { brackets: true }) });
  if (process.argv.includes('--fail')) {
    const message = 'El registro de despliegues no respondió.';
    printPage(Stack([task, output.isAgent ? Text(message) : Feedback(message)]), page);
    process.exitCode = 1;
    return;
  }
  const failed = rows.filter(row => row.status === 'error');
  const table = Table([
    { title: 'Servicio', read: row => row.service },
    { title: 'Versión', read: row => row.version },
    { title: 'Estado', read: row => Status(row.status, undefined, { compact: data.isAgent }), colorOf: row => row.status },
    { title: 'Duración', read: row => row.duration, alignRight: true },
  ], rows);
  const summary = Summary('Resultado', [
    Text(rows.length + ' servicios, ' + failed.length + ' con error'),
    Notice('Siguiente paso: pnpm release:notes'),
  ], { framed: !output.isAgent, margin: { top: output.canAnimate ? 1 : 0 } });
  printPage(Stack([task, summary]), page);
  data.stream.write(report.text(table, data.layoutWidth) + '\n');
}

main();
```

`Table` resuelve el ancho de stdout. El lanzador, el progreso y el resumen van a stderr. Bajo un agente queda una línea por paso, las palabras de los estados y los datos del resumen. Consultá la [API de informes y progreso](../../../tools/terminal-ui/README.md#informes-y-progreso) para combinar celdas y variantes.

## 12. Verificar

Correr el script real, no una versión escrita para el chequeo.

**Por pipe y a archivo.** Sin escapes, sin `\r` suelto y con todos los datos. En Windows, `\r\n` es un fin de línea normal.

```bash
tool 2>&1 | LC_ALL=C grep -c "$(printf '\033')"   # tiene que dar 0
NO_COLOR=1 tool 2>&1 | LC_ALL=C grep -c "$(printf '\033')"   # tiene que dar 0
tool --json | node -e "JSON.parse(require('fs').readFileSync(0, 'utf8'))"   # JSON válido
```

**En una terminal real, a 120, 80 y 40 columnas, en color y con `NO_COLOR=1`.** Ninguna fila partida, todos los datos a la vista y el tema correcto. A 120 columnas, tablas y recuadros no pasan de 80. El encabezado se adapta a la ventana según [launcher.md](launcher.md).

**Ctrl+C durante el spinner.** Cursor visible, línea limpia y estado de salida distinto de 0.

**Presentación en una pseudoconsola real.** Cada bloque de «Bloques que se reutilizan» lleva sus pruebas en una PTY real, sin simular la detección de color: color por papel (bytes crudos), texto visible, anchos a 120, 80, 40 y 24 columnas, profundidades truecolor, 256 y 16, aire entre bloques (nunca dos renglones en blanco seguidos), y modo plano, `NO_COLOR` y agente sin escapes. Conviene además una mutación manual (cambiar un color o quitar un renglón en blanco) para confirmar que la prueba falla. Un arnés mínimo en Python (Linux y macOS; en Windows, el equivalente con `pywinpty` o `node-pty`) corre el programa real, fija el ancho y separa los bytes crudos (para el color) de lo que la terminal muestra al final (para contenido, ancho y aire). Quitar los escapes no alcanza: un spinner que se redibuja con `\r` dejaría todos sus cuadros pegados en un renglón, así que el texto visible sale del `ScreenEmulator` de más abajo:

```python
import fcntl, os, pty, struct, subprocess, termios

def run_in_pty(command, environment, columns=80):
    """Corre el comando real en una PTY de `columns` columnas; devuelve (estado, salida cruda)."""
    leader, follower = pty.openpty()
    fcntl.ioctl(follower, termios.TIOCSWINSZ, struct.pack("HHHH", 40, columns, 0, 0))
    process = subprocess.Popen(command, stdin=follower, stdout=follower, stderr=follower, env=environment)
    os.close(follower)
    chunks = []
    while True:
        try:
            chunk = os.read(leader, 4096)
        except OSError:  # EIO en Linux: el hijo cerró la PTY
            break
        if not chunk:
            break
        chunks.append(chunk)
    os.close(leader)
    return process.wait(), b"".join(chunks).decode("utf-8", "replace")

def visible_lines(screen, columns):
    """Lo que queda en pantalla después de cada redibujo (\\r, ESC[nA, ESC[K), sin los escapes de color."""
    emulator = ScreenEmulator(columns)
    emulator.feed(screen)
    return emulator.lines()

# En cada test: el color con los bytes crudos; el contenido, el ancho y el aire con la pantalla final.
status, screen = run_in_pty(["tool", "release"], {**base_environment, "COLORTERM": "truecolor"}, columns=40)
assert "1;38;2;52;131;250mPlan" in screen                       # título en el acento
lines = visible_lines(screen, columns=40)
assert all(lines[i] or lines[i + 1] for i in range(len(lines) - 1))  # nunca dos renglones en blanco seguidos
```

Cada perfil (truecolor, 256, 16, `NO_COLOR=1`, agente) es un entorno explícito que el test arma desde cero, sin heredar el de quien lo corre.

**Un error forzado durante el spinner.** Lo mismo, más una línea de error clara.

**Trabajo de 0 ms.** El encabezado se monta y se libera sin esperar un cuadro de animación.

**Casos que los kits tienen que pasar:**

| Caso | Pasa si |
|---|---|
| `truncateVisible` y `renderBox` con texto ya pintado, a 12 y 40 columnas | Ningún escape cortado, el color cerrado y el ancho visible es el pedido |
| Degradé con `🇧🇷` y `👨‍👩‍👧` | La bandera y el emoji se ven enteros; `🇧🇷 BR` mide 5 |
| Tabla con una columna larga (un camino de 6 tramos) a 60 y a 22 columnas | A 60 se parte la celda larga y la tabla se mantiene; a 22, apilada. Ningún dato truncado |
| Recuadro con una URL más ancha que la terminal | La URL va entera y sola en su renglón |
| `tool > archivo` con stderr en una terminal de 40 columnas | La interfaz se dibuja a 40 |
| `NO_COLOR=1` con opciones con emoji | Solo la palabra |
| Encabezado fijo en una pregunta y una ayuda, un renglón en un informe | El informe no usa la pantalla alternativa. La PTY conserva el contenido en el historial y el cursor al salir. En la pregunta pasa el perfil `launcher`. |
| Adaptador estático a 80, a 40 y sin color, y con un nombre con `ñ` | A 80, wordmark de 2 filas y la línea de meta; a 40 o con `ñ`, el nombre en una línea; sin color, `nombre vX.Y.Z` y la descripción sin escapes |
| Brillo en una terminal de 3 filas (menos que el lanzador) | Ningún cuadro: el wordmark queda como se escribió y la línea de meta sigue ahí |
| Brillo a 40 columnas con una URL de 60 caracteres en la descripción | Ningún cuadro: la línea de meta ocupa dos renglones en pantalla y el redibujo no la pisa |
| Brillo con una espera de 1 s, con TTY y 24 bits forzados y stderr a un archivo | Unos 20 cuadros, cada uno sube tantos renglones como líneas tiene el lanzador y baja hasta el renglón siguiente; cursor oculto al empezar y visible al final; algún color cerca de la franja clara |
| Producción elegida, a 80, a 24 y sin color | Cartel rojo con letras grandes; a 24, sin letras grandes; sin color, con bordes `│`. Ninguna fila más ancha que la terminal |

**Sin pseudoconsola, en Python.** Lo que no depende de la terminal real se prueba en un test común:

- **Reloj y `sleep` inyectados.** Un `FakeClock` vuelve deterministas las duraciones. `sleep=self.fail` prueba que no hay pausas decorativas; `sleep=delays.append` verifica la secuencia exacta de reintentos sin esperar.
- **`TtyStream`:** un `io.StringIO` que dice ser terminal, para ejercitar el camino con color y animación.
- **Emulador de pantalla mínimo:** interpreta `\n`, `\r`, `ESC[nA`, `ESC[2K` y `ESC[K`, con el salto diferido en la última columna. Verifica qué queda en pantalla después de redibujar: la pregunta una sola vez, sin restos y ninguna fila más ancha que la terminal.
- **Override del chequeo de terminal** en `can_prompt` para tests, que nunca anula `--no-input`.

```python
import io, re

class FakeClock:
    def __init__(self, now=0.0):
        self.now = now
    def __call__(self):
        return self.now
    def advance(self, seconds):
        self.now += seconds

class TtyStream(io.StringIO):
    def isatty(self):
        return True

SCREEN_CONTROL = re.compile(r"\x1b\[([?\d;]*)([A-Za-z])")

class ScreenEmulator:
    """Lo que queda en pantalla: \\n, \\r, ESC[nA, ESC[2K y ESC[K, con salto diferido en la última columna."""

    def __init__(self, columns):
        self.columns, self.rows, self.row, self.column, self.wrap_pending = columns, [[]], 0, 0, False

    def feed(self, text):
        position = 0
        while position < len(text):
            control = SCREEN_CONTROL.match(text, position)
            if control:
                parameters, command = control.group(1), control.group(2)
                count = int(parameters) if parameters.isdigit() else 1
                if command == "A":
                    self.row, self.wrap_pending = max(self.row - count, 0), False
                elif command == "K" and parameters == "2":
                    self.rows[self.row] = []
                elif command == "K" and parameters in ("", "0"):
                    del self.rows[self.row][self.column:]   # borra hasta el final del renglón
                position = control.end()          # ESC[...m, ESC[?25h y el resto no mueven el cursor
                continue
            character = text[position]
            position += 1
            if character == "\n":
                self._next_row()
            elif character == "\r":
                self.column, self.wrap_pending = 0, False
            else:
                self._write(character)

    def _next_row(self):
        self.row, self.column, self.wrap_pending = self.row + 1, 0, False
        while len(self.rows) <= self.row:
            self.rows.append([])

    def _write(self, character):
        if self.wrap_pending:
            self._next_row()
        cells = self.rows[self.row]
        cells.extend(" " * (self.column + 1 - len(cells)))
        cells[self.column] = character
        if self.column == self.columns - 1:
            self.wrap_pending = True               # la terminal recién salta con el próximo carácter
        else:
            self.column += 1

    def lines(self):
        return ["".join(cells).rstrip() for cells in self.rows]
```

El emulador cuenta un carácter por celda: para emojis, medir aparte con `visible_width`.


Trampas al automatizar estos chequeos:

- En Windows, `child.kill('SIGINT')` mata el proceso sin correr sus handlers: no equivale a Ctrl+C. Hay que mandar `\x03` a una pseudoconsola real, por ejemplo con `node-pty`.
- ConPTY escribe sus propias secuencias, así que bajo una pseudoconsola no se puede contar escapes. Ese chequeo se hace por pipe. Bajo pseudoconsola, reproducir la salida en un emulador como `@xterm/headless` y leer las celdas.
- Después de Ctrl+C, consultar el cursor en la misma sesión con `[Console]::CursorVisible`.
- Bajo `git-bash.exe` (mintty), un programa nativo ve o no una TTY según la versión de Git for Windows y si usa pseudoconsola. Si no la ve, salir en texto plano es una degradación correcta, no una falla.

Si algo de esto no se puede correr, decirlo en el reporte.
