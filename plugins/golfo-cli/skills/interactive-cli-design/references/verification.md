# Verificación

Correr el CLI real, no una versión escrita para el chequeo. La herramienta de shell de un agente no tiene terminal: desde ahí solo se prueba el camino sin TTY. Los casos con terminal necesitan una pseudoconsola.

## Índice

1. [Matriz](#matriz)
2. [Sin terminal](#sin-terminal)
3. [Con terminal](#con-terminal)
4. [Python, sin node-pty](#python-sin-node-pty) · [Ctrl+S en una pty](#ctrls-en-una-pty)
5. [Windows: ConPTY con pywinpty](#windows-conpty-con-pywinpty)
6. [Servidor de prueba](#servidor-de-prueba)
7. [Trampas al automatizar](#trampas-al-automatizar)

## Matriz

Los perfiles de [filtros, respuestas y menús](../../../tools/cli-audit/README.md#filtros-respuestas-y-menús) mandan las teclas de estos casos y completan parte de la fila: `aaa`, `eee` y `lll` (`search`, `answer`), `iii` (`answer`, `short`), `nav` (`back`), `todo` (`search-all`), `otro` (`loop`), `grupos` (`menu`) y los de casillas (`multiselect`). `audit.py --all` cubre `h`, `hhh` y parte de los casos `ag`, y [los perfiles de cierre](../../../tools/cli-audit/README.md#cómo-termina-una-corrida), `ddd` (`empty`) y el comando de `b`, `l` y `qqq` (`equivalent`). [`session` y `appearance`](../../../tools/cli-audit/README.md#la-sesión-y-el-aspecto) cubren parte de `jj`, `lll`, `rrr` y el cambio de tamaño y de color. Si el CLI llama a una API, [`remote`](../../../tools/cli-audit/README.md#un-cli-que-llama-a-una-api) lo prueba contra un servidor local. Corré el perfil primero y a mano solo lo que `unchecked` deje afuera.

| # | Caso | Dónde | Pasa si |
|---|---|---|---|
| a | `--help`, `-h`, `--version` | Sin y con terminal | Exit 0, salida en stdout, sin preguntas. La ayuda lista todas las flags en dos columnas alineadas. Con terminal, comandos y flags con estilos distintos (acento, negrita o atenuación), sin teñir la descripción; a pipe, a 40 columnas o con `NO_COLOR=1`, sin escapes, las mismas columnas y ninguna descripción cortada |
| b | Sin argumentos | Con terminal | Aparecen los prompts. Con teclas reales, el resultado es idéntico al de la llamada con flags, y el comando impreso lo reproduce |
| c | Sin argumentos | Sin terminal | No se cuelga, exit 2, stderr nombra los flags faltantes, nada escrito |
| d | Todo por flags | Con terminal | Cero prompts, exit 0 |
| e | Falta un solo dato | Con terminal | Pregunta solo ese |
| f | Ctrl+C en el primer prompt y en el último | Con terminal | Exit 130, cursor visible, ningún archivo |
| g | Flag desconocido y valor inválido | Sin y con terminal | Exit 2, error en stderr con los valores válidos, stdout vacío, sin caer a preguntar |
| h | stdout a pipe o archivo, y `NO_COLOR=1` | Ambos | Sin secuencias de escape en la salida. Con `tool > archivo` en una terminal, los prompts se ven y el archivo solo tiene datos |
| i | Sin argumentos, si puede correr sin flags | Ambos | Corre directo, sin prompts |
| j | `--no-input` y `CI=1` con datos faltantes | Con terminal | Como c |
| k | Acción peligrosa sin el flag | Sin terminal | Falla y no cambia nada |
| l | Multiselect vacío, si vale | Con terminal | El comando impreso lo reproduce sin preguntar |
| m | Flag abreviado (`--tok`) | Sin terminal | Exit 2, como un flag desconocido |
| n | Secreto pasado como `--x v`, `--x=v`, `-xv` y por variable | Ambos | El valor no aparece en la salida, en el comando equivalente ni en lo que se guarda |
| o | Lista con filtro: escribir parte de una opción y Enter | Con terminal | Elige esa opción. Sin color, el menú es numerado |
| p | Segunda corrida, si recuerda respuestas | Con terminal | La anterior aparece primero y Enter la elige. Con el archivo ilegible, avisa y pregunta igual |
| q | Ctrl+C dos veces seguidas | Con terminal | Un solo aviso, exit 130, sin traceback |
| r | Ctrl+C o falla después del primer efecto | Con terminal | Lista lo que quedó hecho y el comando para seguir |

Si el CLI resuelve secretos en un wrapper, chequea permisos, crea recursos por API o los guarda ([remote-actions.md](remote-actions.md), [preflight.md](preflight.md)):

| # | Caso | Dónde | Pasa si |
|---|---|---|---|
| s | Wrapper con broker: un comando sin secreto (`--help`, `--list`, `--history`) y uno con secreto | Ambos | El primero no llama al CLI de login ni al llavero (log del binario falso vacío). El segundo lo pide una sola vez por corrida. `ps` durante la corrida no muestra el valor en ningún argv. El directorio de las FIFOs no existe al terminar, también con Ctrl+C |
| t | Secreto cacheado rechazado por el servicio | Ambos | Se borra del llavero, se pide uno nuevo una sola vez y el flujo sigue. Con `--token-file` explícito rechazado: error claro, sin pedir otro |
| u | `--check-access` con un permiso faltante y otro sin respuesta | Sin terminal | Lista el faltante con su link y el «sin verificar» aparte. Exit distinto de 0. Ningún request de escritura en prod |
| v | Primera alta en un entorno sin un permiso opcional | Con terminal | Chequea solo, pregunta si seguir y, si se sigue, crea con un aviso. La segunda alta en el mismo entorno no vuelve a chequear (salvo en prod) |
| w | Primera alta sin un permiso obligatorio | Sin terminal | No crea nada, muestra el reporte, exit distinto de 0 |
| x | Alta completa y alta cortada después del primer efecto | Ambos | Las dos quedan en el índice. La incompleta, con `▲ incompleto`, los IDs reales y el comando para seguir con el mismo recurso. Archivos con `600` |
| y | Dos corridas que guardan a la vez | Sin terminal | El índice tiene las dos filas, sin Markdown roto. `--history` las muestra, la más nueva primero, sin pedir el secreto |
| z | Un paso opcional responde 403 | Ambos | Aviso con el permiso que falta. El flujo sigue, el resumen lo marca pendiente, exit 0. Un 500 en ese paso antes del recurso principal no se tolera |
| aa | El cambio de estado responde 500 pero se aplicó; otro responde 200 pero quedó en otro estado | Ambos | El primero sigue con aviso. El segundo se detiene diciendo qué se pidió y en qué quedó |
| bb | Valor con buena forma que no existe en la fuente | Sin terminal | Exit 2, sugiere los parecidos y el comando `--list`. Nada creado |
| cc | Producción sin `--confirm-prod`, y con terminal respondiendo Enter | Ambos | Sin terminal: exit 2 antes de cualquier request (el servidor falso no recibe ninguno). Con terminal: cartel rojo, Enter no crea nada; solo al ingresar la confirmación exacta del perfil `production` puede continuar. El resumen muestra `🚨 PROD` |
| dd | La fuente devuelve un dato distinto al enviado | Ambos | El resumen muestra el de la fuente |
| ee | Respuesta 2xx con forma inesperada que trae una contraseña | Ambos | El error no incluye el cuerpo ni la contraseña |
| ff | Menú con etiquetas de color: escribir `m` y después algo que no coincide con nada | Con terminal | Con `m` solo quedan las opciones con «m» en el texto visible. Sin coincidencias se ve «nada coincide…» y Enter no elige. Al cambiar el filtro, el resaltado va a la primera. La leyenda de teclas, debajo de la lista, omite «Filtrar» |
| gg | `--dry-run` cuando el valor inicial lo decide el servidor | Sin terminal | Una rama por cada valor inicial posible, sin efectos |
| hh | Registro con un `\|` y un salto de línea en un dato, y después `--history` | Sin terminal | La fila del índice queda alineada y `--history` la muestra con el `\|` original |
| jj | Menú nativo: tipear una tecla mientras se redibuja, o pegar texto | Con terminal | No se pierde ninguna tecla, y lo tipeado no aparece como eco ni corre el menú una fila |
| mm | 500, 429, 400 y 2xx inesperado en un GET; 500 en un POST; 503 de API que levanta en un POST | Sin terminal | Se reintentan solo el 500 y el 429 del GET y el 503 del POST, con esperas 1, 2 y 4 (verificadas con `sleep` inyectado). El error dice cuántos intentos |
| nn | Token con un `\n` al final (por ejemplo, pegado) | Ambos | El error no muestra el token |
| oo | `-ssx` cuando existen `-s` y un corto de dos letras | Sin terminal | No se definen cortos de varias letras; si existieran, el test documenta que `-ssx` es `-s sx` |
| pp | `--user-id 5 --user 5`, `--user-id 5 --user 6`, y `-c` con `user: 6` más `--user-id 5` | Sin terminal | Vale, exit 2, y vale con 5 |
| qq | `--history` sin ningún otro flag; `--list` sin los datos de crear | Sin terminal | Corren sin pedir lo de crear |
| rr | Archivo de configuración con JSON roto, una lista en vez de objeto, `null`, un tipo incorrecto y la clave del token | Sin terminal | Error con línea y columna; error de objeto; `null` = ausente; error con el tipo; error que nombra la alternativa al token |
| ss | Wizard que crea | Con terminal | Muestra el plan y confirma; «no» deja exit 0 sin efectos. Con todo por flag no confirma |
| tt | El recurso ya existe | Ambos | Corta con sus IDs, sin crear nada |
| uu | Lo pedido no se puede (recurso nuevo sin tipo disponible) | Ambos | Con terminal pregunta con default «no»; sin terminal corta antes del primer efecto y nombra el flag de la alternativa |
| vv | Archivo de respuestas editado a mano con un valor inválido, en formato viejo y con una clave ajena | Con terminal | Descarta el inválido con aviso, lee el formato viejo, guarda en el nuevo y conserva la clave ajena |
| ww | Dato generado por default con semilla fija | Sin terminal | Pasa la validación, no es degenerado y es el mismo en cada corrida del test |
| aaa | En el menú: Supr, Inicio, un pegado con `\t`; confirm con «x» y con Enter | Con terminal | El filtro no cambia con las teclas especiales; «x» repite la pregunta; Enter toma el default |
| bbb | `CI=False` y `CI=FALSE` con terminal | Con terminal | Pregunta: no cuenta como CI |
| ccc | Servidor de prueba que responde 503 dos veces y después 200; otra espera sin tope ni máximo | Ambos | Con terminal, la nota del spinner dice `reintentando, 2/N` y `3/N`, con N de la constante de esperas (otra constante en el test, otro N), y el tope si lo hay; sin terminal, una línea por cambio. La espera sin tope no muestra `/N` ni un tope. Ctrl+C sigue cortando con 130 |
| ddd | Consulta sin resultados | Sin terminal | Exit 0, stdout vacío (con `--json`, la lista vacía) y stderr dice qué se buscó y cómo ampliarlo |
| eee | Menú de subcomandos: escribir la primera letra de uno cuyo nombre empieza así, cuando otra opción la tiene en la descripción | Con terminal | Resalta el que empieza así, no el primero de la lista |
| fff | Sin subcomando (con y sin un flag global), elegir uno en el menú, y repetir | Con terminal | Un solo lanzador. Corre con los mismos defaults que escrito a mano, conserva el flag global que ya vino y al final imprime el comando equivalente con él. En la segunda corrida, el elegido aparece primero con su marca entera aunque la fila se corte |
| ggg | Menú en Windows: ↓, ↑, Enter y Ctrl+C en una ConPTY | Con terminal | Las flechas mueven el resaltado, Enter elige y Ctrl+C sale con 130 y el cursor visible |
| hhh | `--help` después de un flag desconocido o de un valor inválido (`--json=x --help`) | Sin terminal | Exit 0 con la ayuda del subcomando, como en a |
| iii | Selector corto (menú de acciones o radio): ↓, ↑, ↓ y Enter, sin escribir números | Con terminal | El foco se mueve con cada flecha y Enter elige la acción enfocada. El menú numerado aparece solo con `TERM=dumb` o sin poder redibujar. En 6 filas siguen las flechas, sin leyenda |
| jjj | Input opcional respondido con Enter vacío y otro con un valor (`300`) | Con terminal | El renglón queda reemplazado por `✓ Tiempo máximo › sin límite` y `✓ Tiempo máximo › 300 s`: nombre, valor y unidad en una línea, sin un `+ 300` suelto debajo. Sin terminal, la misma información en líneas planas |
| kkk | Lote con errores, omitidos repetidos por el mismo motivo y hechos | Ambos | Secciones con título y contador, solo las que tienen datos, errores primero. El motivo de la omisión aparece una vez con los elementos debajo, y cada error lleva su identificador y su detalle |
| lll | Select y multiselect con filtro: abrir, escribir `b`, Esc y responder; repetir a 40 columnas y con `NO_COLOR` | Con terminal | La leyenda va en su renglón debajo de la lista, con un renglón en blanco antes. En el select no aparece `Espacio marcar`; `Esc limpiar` y `Backspace borrar` aparecen solo con filtro escrito. A 40 columnas se parte entre pares, nunca dentro de uno. Con `NO_COLOR`, las teclas entre corchetes (`[Enter] confirmar`). Al responder queda solo `✓ pregunta › respuesta` |
| mmm | POST que responde 503 y la relectura lo muestra aplicado; POST 503 con la relectura sin una parte; POST 503 con la relectura en 500; relectura en 404 | Sin terminal | El primero es paso hecho con `confirmed_by_readback: true` y exit 0. El segundo reintenta mandando solo lo que faltaba (el servidor de prueba registra el cuerpo). El tercero no repite el POST (un solo POST en el servidor) y propaga el 503 original. El 404 cuenta como «no aplicado»: reintenta y, si se agota, `HTTP 503 tras N intentos` con N de la constante. Un POST que vence y queda aplicado durante la espera (el `sleep` inyectado lo aplica en el servidor de prueba) no se reenvía: la relectura después de la espera lo encuentra y el servidor registra un solo POST |
| nnn | Espera de propagación que no termina dentro del tope (el servidor responde 424 siempre) | Ambos | La suma de las esperas sale de la constante comentada con lo medido y entra en el default de `--timeout`; al agotarse, el error nombra el recurso ya creado y el flag para seguir con él (`--create-flotillator <ID>`), y el registro guarda el alta incompleta |
| fijo | Abrir preguntas y ayuda | PTY | Por defecto, un renglón sin selectores ni pantalla alternativa. Solo si se pidió el [encabezado fijo](../../../tools/cli-audit/README.md#contrato-del-encabezado-fijo), probar redimensionado y cancelación con `launcher` y `keys`. Con `NO_COLOR` y en modo agente la salida sigue plana. |
| tiempo | Probar hora y pausa con el [perfil `time`](../../../tools/cli-audit/README.md#controles-interactivos) | Ambos | Las flechas recorren las unidades, `E` edita y se rechazan valores fuera de rango. Probar también Enter final y flags equivalentes. |
| ppp | 15 opciones con etiquetas multilínea, encabezado y ancho variable | PTY | Más de ocho si caben, paginar solo al desbordar y usar números si el alto no alcanza. Mantener foco y ambas teclas de página |
| nav | Ctrl+A desde un campo anidado, Ctrl+S desde el plan, repetir con :atras y :menu | Ambos | Solo respuestas vigentes, sin duplicar al redibujar. Historial plano intacto. Sin regresos tras escribir |
| plan | Abrir plan y contrato filtrados, redimensionar, paginar y cerrar por Esc y Enter | PTY | En cada panel queda visible el menú de fondo a los lados. Sin restos ni envíos. Bordes y etiquetas 🛡️ y 🗑️ alineados. Conservar selección, texto y foco |
| atajos | `lint.py` sobre el código y [`choices` y `keys`](../../../tools/cli-audit/README.md#controles-interactivos) sobre cada pantalla con atajos. Ctrl+S durante un paso y durante una pregunta | Ambos | Sin `LINT007` ni `CLI069`. La salida no se congela y al salir IXON queda como estaba |
| campo | Texto con pista y valor por defecto, secreto, «Otro…» y confirmación escribiendo: abrir, escribir, error y borrar; repetir con `NO_COLOR` | Con terminal | En el renglón de la pregunta va solo lo escrito. Debajo, la pista y «Enter usa …», que el error reemplaza, y la leyenda tras un renglón en blanco. En plano la pista va en el renglón anterior. `VIS041` pasa |
| todo | Ctrl+R en el menú y en la primera pregunta: filtrar, un error de tipeo, Esc y elegir; después con texto escrito | PTY | Lista todas las acciones por sección y tarea. Con texto escrito no hace nada y la leyenda no la nombra |
| grupos | Menú de seis o más acciones con títulos: ↓ por todo el menú, filtrar, limpiar y repetir con pocas filas | PTY | El foco saltea los títulos, que siguen a la ventana y al filtro. `VIS039` y `CLI068` pasan. Máximo dos menús antes del formulario |
| mouse | Clic en una opción, en una casilla y en Sí de un borrado; rueda; repetir con `PROMPT_MOUSE=0` | PTY | Elige y marca lo clickeado, también después de desplazar la pantalla. El borrado pide un segundo clic. Al responder, con Ctrl+C y en un campo de texto el modo de mouse está apagado. Con la variable no se prende |
| otro | Contestar «sí» en un loop de lista y cargar el segundo elemento | PTY | La pregunta dice «otra invitación» u «otro vehículo», la respuesta queda en el historial y el elemento abre con su encabezado («Invitación 2») |
| lote | Un elemento inválido en el medio de un lote sin catálogo, y un 503 con el elemento aplicado | Sin terminal | Un request por elemento. El error nombra el rechazado y `done` trae los anteriores. El aplicado no se manda dos veces |
| local | Escribir un código incompleto y corregir sin Enter, alternar confirmación con flechas y S/N | PTY | Error local, formato y cursor visibles. Sí inicial, también al reemplazar datos, No para borrado, sin residuos de preguntas auxiliares |
| api | Formulario, flags y JSON ante API local, 204 y 403 sin cuerpo | Ambos | Comparar método, URL, autorización, encabezados y body. Cero envíos al navegar, sin reintento incierto. Diagnóstico filtrado y exit code |
| datos | Reusar, editar, agregar, quitar, descartar y reemplazar predeterminados | Ambos | Revisar valores, revalidar adjuntos, preservar guardados al descartar, tolerar almacenamiento fallido y excluir secretos |
| qqq | Select con `✎ Otro…`: elegirla, escribir un valor inválido, corregirlo y Enter; repetir con `--tag` | Ambos | El input muestra el error sin cerrarse; la respuesta queda `✓ ¿Con qué etiqueta? › <valor escrito>`, no «Otro…»; el flag acepta y rechaza los mismos valores; el comando equivalente lleva el valor |
| rrr | Solo con encabezado fijo solicitado, Ctrl+E, Ctrl+P y Ctrl+F en lista y texto, leyenda en una y tres filas | PTY | Solo tres atajos, una fila libre antes de versión, selector correcto, foco, cursor y borrador intactos |
| ooo | Multiselect de 10 o más opciones: `bil` + Espacio, Esc, `loc`, ↓ + Espacio, Enter | Con terminal | Espacio no entra al filtro, el encabezado dice `· 2 marcadas` aunque una esté oculta y la respuesta queda `✓ ¿Qué restricciones? › geolocation, billing` con valores, sin descripciones. Sin nada marcado al abrir, ninguna opción viene marcada |

Modo agente ([agent-mode.md](agent-mode.md)):

| # | Caso | Dónde | Pasa si |
|---|---|---|---|
| ag1 | Faltan datos, con `CLAUDECODE=1` (o `AI_AGENT=x`) y **con** pseudoconsola | Con terminal | No pregunta. Exit 2, todos los faltantes con sus valores y un comando listo para completar. Con un archivo de respuestas recordadas, no usa esos valores |
| ag2 | Lo mismo con `<TOOL>_AGENT=0` | Con terminal | Pregunta como siempre |
| ag3 | Sin agente y `<TOOL>_AGENT=1`, con terminal | Con terminal | Como ag1 |
| ag4 | Modo agente con pseudoconsola y `FORCE_COLOR=1` | Con terminal | Sin escapes, sin lanzador, sin spinner ni emojis. Una línea por paso |
| ag5 | `--json` en éxito, error de uso, falla después del primer efecto, `--dry-run` y `--list` | Sin terminal | stdout es un solo JSON válido (`python3 -m json.tool`) en los cinco, con `ok`, `error.code`, `done` y `resume_command` donde corresponde. El exit code es el mismo que sin `--json` |
| ag6 | Modo agente sin secreto disponible y con un login interactivo configurado | Sin terminal | No corre el login. Exit 2 con `--token-file` o la variable |
| ag7 | Acción peligrosa en modo agente sin su flag | Ambos | Exit 2 con el flag exacto y la sugerencia de `--dry-run`. No pregunta |
| ag9 | `--json` con un flag de más, un valor inválido y una cantidad de valores incorrecta; una acción que muestra su error y sale con 1; una excepción cuyo mensaje trae un token | Sin terminal | `error.message` dice la causa en español y no nombra stderr (`CLI070`). El token no aparece. En un menú, el error de una acción no pasa a la siguiente |
| ag10 | Acción que necesita un secreto, sin pasarlo, contra el [servidor de prueba](#servidor-de-prueba) | Sin terminal | Exit 2, `secret_missing`, el flag en `retry_command` y cero requests en el servidor |
| ag8 | `SIGTERM` después del primer efecto, en modo agente | Sin terminal | Lista lo hecho y el comando para seguir. Exit 143. Cursor y terminal restaurados |

Para ag1 a ag4, lanzar el CLI en la pseudoconsola con el entorno del agente (`env CLAUDECODE=1 tool`) o con `<TOOL>_AGENT=1`. La sesión del propio agente ya trae sus variables: para probar ag2 desde ahí, `<TOOL>_AGENT=0`. Por lo mismo, un test que corre bajo un agente y usa el entorno del proceso (un `Terminal()` sin entorno explícito) entra en modo agente y cambia la salida esperada: sacar las señales al empezar el módulo de tests (`setUpModule` con `mock.patch.dict(os.environ)`) o pasar siempre un entorno explícito. Los tests que lanzan el CLI como subproceso heredan esas señales: su entorno lleva `<TOOL>_AGENT=0`, salvo en los tests del modo agente, que ponen `<TOOL>_AGENT=1`.

Los casos de la salida visual (cortes con color, banderas y ZWJ, tablas con una columna larga, ancho medido en stderr, URLs en un recuadro y emojis sin color) no se repiten acá: están en `vivid-visual-output` (`references/terminal.md`, «Verificar», tabla «Casos que los kits tienen que pasar»).

## Sin terminal

```bash
tool --help; echo "exit=$?"
tool --help | LC_ALL=C grep -c "$(printf '\033')"   # tiene que dar 0: a un pipe, la ayuda va sin color
COLUMNS=40 tool --help                              # las descripciones se parten o se apilan, no se cortan
COLUMNS=120 tool --help | awk 'length > 80' | wc -l  # tiene que dar 0: la tabla no pasa de 80 columnas
tool </dev/null >out.txt 2>err.txt; echo "exit=$?"; cat err.txt
tool --nope </dev/null; echo "exit=$?"
tool --name demo --runtime go </dev/null | LC_ALL=C grep -c "$(printf '\033')"   # tiene que dar 0
```

`tool </dev/null` no impide abrir `/dev/tty`: si el test corre desde la terminal del desarrollador, un wrapper que lee de `/dev/tty` le pregunta a esa terminal y el caso c se cuelga. Lanzarlo en una sesión nueva, sin terminal de control: `setsid tool </dev/null` o, en Python, `subprocess.run(..., stdin=subprocess.DEVNULL, start_new_session=True)`.

## Con terminal

`node-pty` abre una pseudoconsola real en Windows, macOS y Linux. Instalarlo en un directorio temporal, nunca como dependencia del proyecto, salvo que los tests ya lo usen. Desde la 1.1.0 trae binarios para Windows y macOS (la 1.0.0 compila con node-gyp): un aviso de pnpm o npm sobre scripts de install bloqueados no impide usarlo ahí. Para leer la pantalla como la ve una persona, sumar `@xterm/headless`. En Linux se compila al instalarlo: hacen falta `build-essential` y `python3`, y usar `npm install`, porque pnpm no corre el build. Sin compilador, el módulo `pty` de Python o `script -qec` cumplen el mismo papel.

```js
// pty-check.cjs: espera un texto en pantalla y recién entonces manda las teclas.
const pty = require('node-pty');

const ENTER = '\r';
const ARROW_DOWN = '\x1b[B';
const SPACE = ' ';
const CONTROL_C = '\x03';
const KEY_DELAY_MS = 150;
const EXIT_LIMIT_MS = 15000;

const stripEscapes = (text) => text.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07/g, '');
const delay = (milliseconds) => new Promise((done) => setTimeout(done, milliseconds));

async function runInPty(file, args, steps, env = {}) {
  const child = pty.spawn(file, args, { cols: 120, rows: 40, cwd: process.cwd(), env: { ...process.env, ...env } });
  let raw = '';
  let seenUpTo = 0;
  let exitCode = null;
  child.onData((chunk) => {
    raw += chunk;
  });
  const exited = new Promise((done) => {
    child.onExit((event) => {
      exitCode = event.exitCode;
      done();
    });
  });
  for (const { waitFor, send } of steps) {
    const startedAt = Date.now();
    while (exitCode === null && !waitFor.test(stripEscapes(raw.slice(seenUpTo)))) {
      if (Date.now() - startedAt > EXIT_LIMIT_MS) return { exitCode, raw, stuckAt: String(waitFor) };
      await delay(50);
    }
    seenUpTo = raw.length;
    await delay(KEY_DELAY_MS);
    for (const keys of send) {
      if (exitCode === null) child.write(keys);
      await delay(KEY_DELAY_MS);
    }
  }
  await Promise.race([exited, delay(EXIT_LIMIT_MS)]);
  return { exitCode, raw, cursorHidden: raw.lastIndexOf('\x1b[?25l') > raw.lastIndexOf('\x1b[?25h') };
}

(async () => {
  const result = await runInPty(process.execPath, ['tool.js'], [
    { waitFor: /Nombre/, send: [`demo${ENTER}`] },
    { waitFor: /Runtime/, send: [ARROW_DOWN, ENTER] },
    { waitFor: /Features/, send: [SPACE, ARROW_DOWN, SPACE, ENTER] },
  ]);
  console.log(result.exitCode, result.cursorHidden, result.stuckAt ?? '');
  console.log(stripEscapes(result.raw));
  process.exit(0);
})();
```

Para el caso f, mandar `CONTROL_C` en el paso del prompt elegido y comprobar exit 130, `cursorHidden` en `false` y que no quedó ningún archivo.

Para `tool > archivo` en una terminal, lanzar el shell dentro de la pseudoconsola. En Windows, los argumentos van como un solo string para que `node-pty` no escape las comillas: `pty.spawn('cmd.exe', '/d /s /c "node tool.js > out.txt"', options)`.

## Python, sin node-pty

Con `pty` y `termios` de la biblioteca estándar (macOS y Linux; en Windows, WSL).

**Leer teclas sobre `os.openpty()`**, para probar el menú sin lanzar el CLI:

- Apagar `ECHO` en el lado esclavo; si no, el eco llena el maestro, nadie lo lee y `TCSADRAIN` espera para siempre.
- Esperar a que `ICANON` se apague (el prompt entró en cbreak) antes de tipear.
- Leer en un hilo con `join(timeout)`, para detectar una lectura colgada en vez de colgar el test.

**Correr el CLI entero con `pty.fork()`:**

```python
import os, pty, select, signal, time

READ_CHUNK_BYTES = 4096
RUN_LIMIT_SECONDS = 15

def run_in_pty(argv, keys_after=(), limit_seconds=RUN_LIMIT_SECONDS):
    """Corre argv en una pseudoconsola. keys_after: pares (texto en pantalla, teclas a mandar)."""
    process_id, master = pty.fork()
    if process_id == 0:
        os.execvp(argv[0], argv)
    output, pending_keys, deadline = b"", list(keys_after), time.monotonic() + limit_seconds
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            os.kill(process_id, signal.SIGKILL)
            break
        ready, _, _ = select.select([master], [], [], min(remaining, 0.1))
        if ready:
            try:
                chunk = os.read(master, READ_CHUNK_BYTES)
            except OSError:          # en Linux, EIO cuando el hijo ya salió: es fin de la salida
                break
            if not chunk:
                break
            output += chunk
        while pending_keys and pending_keys[0][0].encode() in output:
            os.write(master, pending_keys.pop(0)[1].encode())
    _, status = os.waitpid(process_id, 0)
    os.close(master)
    return os.waitstatus_to_exitcode(status), output.decode(errors="replace")
```

**Con `subprocess` y `pty.openpty()`** (para quedarse con el `Popen` y su exit code), dos cosas que `pty.fork()` hace solo:

- **Terminal de control.** La pty tiene que ser la terminal de control del hijo, o `\x03` no se convierte en `SIGINT` y el test de Ctrl+C mide otra cosa. Lanzar con `start_new_session=True` y `preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0)`: el `preexec_fn` corre después del `setsid`.
- **Tamaño.** Fijarlo con `fcntl.ioctl(lado_esclavo, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))`, porque una pty nueva informa 0 columnas.

Desde Windows, estos tests corren en WSL (`wsl.exe -e sh -c 'cd /tmp/copia && python3 -m unittest …'`), con una copia del proyecto en el disco de Linux.

- Ctrl+C es `"\x03"`. A través de un wrapper, aceptar `130` o `-SIGINT`: el Ctrl+C le llega a todo el grupo y el wrapper puede morir por la señal.
- Si el primer Ctrl+C no canceló, volver a mandarlo una vez: a veces se pierde mientras el prompt cambia el modo de la terminal.
- Lo que no necesita pty (duraciones, reintentos, redibujo, camino con color) se prueba con reloj y `sleep` inyectados, un stream que dice ser TTY y un emulador de pantalla mínimo: `vivid-visual-output` (`references/terminal.md`, «Verificar»). El menú, con un lector de teclas falso que devuelve un guion de teclas (`"down"`, `"enter"`, una excepción para Ctrl+C) y un emulador que también entiende `ESC[nA`: lo que queda en pantalla después de elegir es solo la línea `✔ pregunta › respuesta`.

### Ctrl+S en una pty

Mandar `\x13` antes de que el CLI entre en modo crudo prueba la terminal y no el CLI: la congela el núcleo. Esperar a que IXON se apague, escribir y exigir salida nueva con un plazo:

```python
import os, select, termios, time

STOP_OUTPUT = b"\x13"

def wait_for_flow_control_off(slave, limit_seconds=5):
    deadline = time.monotonic() + limit_seconds
    while termios.tcgetattr(slave)[0] & termios.IXON:
        assert time.monotonic() < deadline, "el CLI no apagó IXON"
        time.sleep(0.01)

def assert_output_continues(master, slave, limit_seconds=5):
    wait_for_flow_control_off(slave)
    os.write(master, STOP_OUTPUT)
    ready, _, _ = select.select([master], [], [], limit_seconds)
    assert ready, "Ctrl+S congeló la salida"
```

Correrlo con un spinner en marcha, que escribe solo. Repetir entre dos preguntas y, al terminar, comprobar que IXON volvió a su valor inicial.

## Windows: ConPTY con pywinpty

En Windows no hay `pty`. `pywinpty` abre una ConPTY real desde Python, con la misma consola que vería una persona. Se instala aparte, nunca como dependencia del proyecto: `uv run --no-project --isolated --with pywinpty python check.py`.

```python
import queue, threading, time
from winpty import PtyProcess

READY_TEXT = "filtrar"            # un texto que aparece cuando el menú ya está dibujado
LIMIT_SECONDS = 20
POLL_SECONDS = 0.1
KEY_DELAY_SECONDS = 0.3
READ_CHUNK = 4096

def run_in_conpty(argv, keys, environment):
    """Corre argv en una ConPTY y manda las teclas cuando aparece READY_TEXT. Nunca espera más que
    LIMIT_SECONDS: `finished` en False quiere decir que se cortó por el plazo."""
    process = PtyProcess.spawn(argv, env=environment, dimensions=(30, 100))
    chunks = queue.Queue()

    def pump():  # process.read() bloquea sin timeout: se lee en un hilo y se espera la cola con plazo
        try:
            while True:
                chunks.put(process.read(READ_CHUNK))
        except EOFError:
            chunks.put(None)

    threading.Thread(target=pump, daemon=True).start()
    output, keys_sent, finished = "", False, False
    deadline = time.monotonic() + LIMIT_SECONDS
    try:
        while not finished and time.monotonic() < deadline:
            try:
                chunk = chunks.get(timeout=POLL_SECONDS)
            except queue.Empty:
                continue
            if chunk is None:
                finished = True
                continue
            output += chunk
            if not keys_sent and READY_TEXT in output:
                for key in keys:          # "\x1b[B", "\x1b[A", "\r", o "\x03" para Ctrl+C
                    process.write(key)
                    time.sleep(KEY_DELAY_SECONDS)
                keys_sent = True
    finally:
        if process.isalive():  # pasado el plazo, el chequeo falla en vez de colgar el job de CI
            process.terminate(force=True)
    cursor_visible = output.rfind("\x1b[?25h") > output.rfind("\x1b[?25l")
    return process.exitstatus, cursor_visible, finished
```

- `process.read()` bloquea hasta que llega algo, y un CLI vivo que dejó de escribir lo deja esperando para siempre. Por eso la lectura va en un hilo y el plazo se mira sobre la cola. Pasado el plazo, `terminate(force=True)` cierra el hijo y el chequeo falla con `finished` en `False`.
- ConPTY traduce las secuencias VT que se escriben en teclas de consola: `\x1b[B` le llega a `msvcrt.getwch()` como `\xe0` seguido de `P`, y `\x03` sale como Ctrl+C (exit 130).
- La salida trae las secuencias propias de ConPTY: para leer el texto, sacar los escapes. Para saber qué quedó en pantalla, mirar el final del flujo, no contar escapes.
- Es un chequeo manual o de CI de Windows. Los tests de unidad del menú usan el lector de teclas falso.

## Servidor de prueba

Si el CLI llama a APIs, los flujos se prueban de punta a punta contra un servidor HTTP local en `127.0.0.1:0` (puerto libre), levantado por el test, que guarda cada request y responde según rutas. Así se prueban el cliente, los reintentos, el parseo de errores y el orden de los pasos sin tocar la red ni mockear la librería HTTP.

- Los binarios externos (CLI de login, `security`) se reemplazan por scripts falsos en el `PATH` del test, que escriben un log y nunca tocan el llavero real.
- El wrapper se prueba en una pseudoconsola con su `main` real, o con uno mínimo que solo pide el secreto y muestra su **origen**, nunca el valor.

```python
import json, re, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NOT_FOUND_STATUS_CODE = 404

class FakeApiServer:
    def __init__(self):
        self.requests, self.routes = [], []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler_class())
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def respond(self, method, path_pattern, status, body):
        """`body` puede ser una función `(request) -> (status, cuerpo)` para respuestas con estado."""
        self.routes.insert(0, (method, re.compile(path_pattern), status, body))

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exception_info):
        self.server.shutdown()
        self.server.server_close()

    def _handler_class(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *arguments):
                pass

            def _handle(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw_body = self.rfile.read(length).decode() if length else ""
                request = {"method": self.command, "path": self.path, "body": json.loads(raw_body) if raw_body else None}
                fake.requests.append(request)
                for method, pattern, status, body in fake.routes:
                    if method == self.command and pattern.search(self.path):
                        if callable(body):
                            status, body = body(request)
                        is_text = isinstance(body, str)
                        payload = (body if is_text else json.dumps(body)).encode()
                        self.send_response(status)
                        self.send_header("Content-Type", "text/plain" if is_text else "application/json")
                        self.send_header("Content-Length", str(len(payload)))
                        self.end_headers()
                        self.wfile.write(payload)
                        return
                self.send_response(NOT_FOUND_STATUS_CODE)
                self.send_header("Content-Length", "0")
                self.end_headers()

            do_GET = do_POST = do_PUT = do_DELETE = _handle

        return Handler
```

Checklist de tests de un wrapper con broker (caso s): sesión activa usa el CLI de login sin pedir nada y lo guarda; sesión vencida corre el login y vuelve a pedir; un `--token-file` explícito saltea broker, login y llavero; un comando que no necesita el secreto nunca llama al login ni al llavero; un token fresco del llavero se usa sin el login; uno por vencer se reemplaza; `refresh` lo olvida y pide otro; se guarda por stdin y nunca como argumento; un login fallido pide el token sin eco; se rinde después de tres tokens inválidos; Ctrl+C en el prompt cancela y restaura la terminal; el directorio del broker no queda al terminar.

## Trampas al automatizar

- **Ctrl+C.** En Windows, `child.kill('SIGINT')` mata el proceso sin correr sus handlers. Mandar `\x03` a la pseudoconsola. Sin pseudoconsola, desde Python, se puede probar el handler con Ctrl+Break:
  - Lanzar el CLI con `creationflags=subprocess.CREATE_NEW_PROCESS_GROUP` y mandarle `process.send_signal(signal.CTRL_BREAK_EVENT)` cuando ya está en la espera (por ejemplo, cuando su archivo de estado dice que está arriba).
  - El CLI tiene que manejar `SIGBREAK`.
  - Si `send_signal` lanza `OSError` porque el test no comparte consola, el test se saltea con ese motivo.
  - `SIGTERM` no le llega a un proceso de Windows con sus handlers (lo termina en el acto): el caso de 143 va con skip fuera de POSIX.
- **Escapes bajo ConPTY.** ConPTY escribe sus propias secuencias, así que bajo pseudoconsola no se cuentan escapes: ese chequeo se hace por pipe. Para saber si hay color en un prompt, reproducir la salida en `@xterm/headless` y mirar las celdas con `isFgDefault()` e `isBgDefault()`.
- **Cursor.** Gana la última secuencia entre `\x1b[?25l` y `\x1b[?25h` del flujo crudo.
- **Teclas antes de tiempo.** Un menú puede pintarse después de la pregunta, y el texto mandado a un menú se pierde o se cuela en el prompt siguiente. Esperar un texto de la opción, no solo de la pregunta, si hace falta.
- **Primer dibujo lento.** `gum` y otras apps de Bubble Tea le preguntan a la terminal su color de fondo, y un PTY sin emulador no contesta: en Linux tardaron unos 5 s en dibujar. No es lentitud del CLI, pero las teclas mandadas antes se pierden.
- **Formularios de `huh`.** Un grupo con varios campos muestra todas las preguntas a la vez: mandar las teclas en el orden de los campos, no según la última pregunta en pantalla. El filtro de una lista se abre con `/`.
- **`TERM` heredado.** Si el proceso padre no tiene terminal, `TERM` puede llegar vacío o como `dumb`, y el CLI no va a preguntar. Definir `TERM=xterm-256color` en el entorno de la pseudoconsola.
- **`bash` en Windows.** Desde `cmd.exe`, `bash` a secas puede ser el lanzador de WSL. Usar la ruta de Git Bash.
- **`node-pty` mantiene vivo al proceso.** Terminar con `process.exit()`. En Windows, llamar a `kill()` sobre un hijo que ya salió imprime `AttachConsole failed`.
- **Comando con un `.cmd` o sin extensión.** `pty.spawn` necesita un ejecutable real. Para `pnpm`, `npm` o un script, pasar por `cmd.exe /d /s /c`.
- **mintty.** Bajo `git-bash.exe`, un programa nativo puede no ver una terminal y comportarse como en el caso c. No es una falla del CLI.
- **Dobles de binarios en Windows.** Un script falso (bash, Python) sin extensión no se ejecuta como programa (`WinError 193`). Si el CLI llama binarios por ruta fija (un SDK, `adb`), compilar el doble (por ejemplo, un solo binario de Go que elige qué imitar por el nombre con que lo llamaron) y copiarlo sin extensión: con una ruta completa, Windows no le agrega `.exe`. Así corren en Windows la pseudoconsola y los flujos que en macOS y Linux usan scripts.
- **Entorno armado a mano en Windows.** Un test que lanza el CLI con un entorno mínimo tiene que copiar `SYSTEMROOT` (sin ella Python 3.9 no arranca: `_Py_HashRandomization_Init`) y `SYSTEMDRIVE` (sin ella Windows escribe sus caches en una carpeta literal `%SystemDrive%` dentro del directorio actual), y solo si existen: un `None` en el entorno rompe `subprocess` en macOS y Linux.

Si algo de esto no se puede correr, decirlo en el reporte.
