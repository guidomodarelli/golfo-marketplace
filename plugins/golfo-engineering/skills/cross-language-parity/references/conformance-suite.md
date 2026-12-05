# Suite de conformidad entre lenguajes

Cómo armar la suite que prueba que todas las versiones de un componente dan los mismos bytes, y las trampas de cada
lenguaje que la rompen. Un ejemplo completo en este marketplace: el catálogo de emojis de `vivid-visual-output`
(plugin `golfo-engineering`), con `tests/emoji-parity.test.mjs` y los drivers de `tests/ports/`.

## Índice

- [Forma de la suite](#forma-de-la-suite)
- [Protocolo de los drivers](#protocolo-de-los-drivers)
- [Qué casos lleva](#qué-casos-lleva)
- [Guardas](#guardas)
- [CI](#ci)
- [Trampas por lenguaje](#trampas-por-lenguaje)

## Forma de la suite

- **Una versión de referencia.** Elegí una (la más usada o la más fácil de razonar) y compará todas contra ella. Así
  una diferencia dice qué versión se desvió, en vez de un «no coinciden» sin culpable.
- **Un driver por lenguaje.** Un script chico (`tests/ports/<componente>-driver.<ext>`) que carga la versión de ese
  lenguaje, lee casos por stdin y escribe un resultado por caso en stdout. El runner (en el lenguaje de la suite,
  normalmente el de la referencia) lanza **un** proceso por driver con todos los casos: lanzar uno por caso hace la
  suite lenta y empuja a recortar casos.
- **Registro de versiones.** Una tabla en la suite (`PORTS`) con cada versión: intérprete (sobreescribible por variable
  de entorno, por ejemplo `EMOJI_BASH=/bin/bash`), driver y comando del CLI. Una versión cuyo intérprete no está se
  saltea con un aviso, salvo que figure en una variable tipo `PORTS_REQUIRED`, que la CI usa para que el salto sea un
  fallo.
- **Comparación de bytes.** Compará `Buffer`s (o su hexadecimal), no strings ya decodificados: un BOM, un `\r` o un
  U+FFFD de diferencia desaparecen al decodificar.

## Protocolo de los drivers

Un protocolo de **líneas**, no JSON: cada lenguaje serializa JSON distinto (escapes, orden de claves, números) y esa
diferencia tapa las reales.

- Una línea por caso: `operación<US>arg1<US>arg2…<US>.`, con U+001F (US) entre campos y un último campo `.` que prueba
  que la línea llegó entera (un campo final vacío se pierde con algunos `split`).
- Listas dentro de un campo, separadas con U+001E (RS).
- El resultado, con el mismo formato. Los valores que no son texto se normalizan antes de escribir: números en decimal
  o hexadecimal fijo, booleanos como `0`/`1`.
- Operaciones de bajo nivel además de las públicas (por ejemplo `codePoints` y `encode`), para aislar dónde nace una
  diferencia de codificación.
- Entrada y salida en UTF-8, LF, sin BOM, forzado desde el driver (ver [Trampas por lenguaje](#trampas-por-lenguaje)).

## Qué casos lleva

1. **Fijos**: cada valor de cada tabla de datos (cada alias, cada código), los bordes conocidos y un caso por bug
   arreglado.
2. **Fuzz con semilla fija** (por ejemplo mulberry32 con `PARITY_FUZZ_SEED`): cientos de entradas armadas con piezas
   difíciles (multibyte, combinantes, ZWJ, banderas, espacios raros, controles, NUL, BOM, UTF-8 inválido). La semilla
   se imprime al fallar para reproducir.
3. **Bordes de codificación**: cada frontera de UTF-8 (U+007F/U+0080, U+07FF/U+0800, U+FFFF/U+10000, U+10FFFF),
   surrogates, overlongs y secuencias truncadas. Fijá una regla de reemplazo (la de WHATWG: un U+FFFD por cada
   subparte máxima) y aplicala en todas las versiones.
4. **CLI completo**: el mismo stdin (string y `Buffer` crudo) contra cada CLI en una matriz de entornos de color
   (`NO_COLOR`, `FORCE_COLOR=1`, `FORCE_COLOR=0`, `TERM=dumb`, sin variables), comparando stdout, stderr y exit code.
   También archivo inexistente, archivo como argumento y `--help`.
5. **Tablas exhaustivas** cuando hay datos generados (rangos Unicode, mapas de mayúsculas): recorrer todo el dominio
   (por ejemplo los 1.112.064 code points) contra un oráculo, una vez por tabla generada.

## Guardas

- **Archivo sin versión registrada.** Un test que lista los archivos de la carpeta del componente y falla si aparece
  una extensión de un lenguaje que no está en `PORTS`: así nadie suma un port sin la suite.
- **Datos generados al día.** `generador --check` en la CI.
- **El diff.** `scripts/check-parity-diff.mjs` de esta skill antes de cerrar el cambio.

## CI

- Un job por runtime que importa, no solo el más nuevo: Bash 3.2 de macOS (`/bin/bash`), Windows PowerShell 5.1 y
  PowerShell 7, la versión mínima de Python que el componente soporta.
- El job marca como requeridas las versiones que corre (`PORTS_REQUIRED`), para que un intérprete faltante falle en vez
  de saltearse.

## Trampas por lenguaje

### bash

- Fijá `local LC_ALL=C` dentro de cada función que recorre bytes: con un locale UTF-8, `${#s}` y `${s:i:1}` cuentan
  caracteres y el resultado depende de la máquina. Nunca lo exportes: le cambiaría el locale a quien hace `source`.
- `printf -v code '%d' "'$char"` da el byte; con bytes ≥ 0x80 puede salir negativo según la versión: normalizá con
  `(( code < 0 )) && (( code += 256 ))`.
- Las variables no guardan NUL. Si la entrada puede traerlo, pasá stdin a un archivo temporal y compará su largo en
  bytes (`wc -c`) con lo leído.
- Bash 3.2 (macOS) no tiene arrays asociativos, `${var,,}`, `mapfile` ni `declare -n`: usá funciones `case` y arrays
  indexados.
- `read` sin `-r` se come las barras invertidas y `$(…)` borra los saltos de línea finales.

### zsh

- Un script de zsh puede ejecutar el de bash (`bash script.sh`); una versión propia de zsh solo vale si hace falta
  cargarla con `source`. Los arrays empiezan en 1 y `setopt KSH_ARRAYS` cambia eso.

### PowerShell (5.1 y 7)

- La salida de un comando nativo y `Write-Output` pasan por `[Console]::OutputEncoding`, que en Windows suele ser la
  página de códigos OEM. Fijá `[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)` y `$OutputEncoding` igual,
  sin BOM.
- 5.1 lee los `.ps1` sin BOM como ANSI: un archivo con caracteres no ASCII necesita BOM UTF-8 o escapes
  (`[char]0x2714`).
- Un `return , $array` o un pipeline desenrolla los arrays de un elemento (y `@(func)` sobre lo devuelto vuelve a
  envolverlos): guardá el resultado en una variable antes de pasarlo a `Where-Object` o indexarlo.
- Los strings de .NET son UTF-16: contá code points con `[char]::IsSurrogatePair`, no con `.Length`.
- `-eq`, `-match` y `-like` no distinguen mayúsculas; usá `-ceq`, `-cmatch`, `-clike`.
- 5.1 no tiene `??`, `?.`, ternario ni `ProcessStartInfo.ArgumentList`.

### Python

- En Windows, `print` y `open(..., 'w')` escriben CRLF y usan la página de códigos: abrí con `newline='\n'` y
  `encoding='utf-8'`, y reconfigurá `sys.stdout`/`sys.stderr` con `reconfigure(encoding='utf-8', newline='\n')`.
- Para leer bytes crudos usá `sys.stdin.buffer`, y decodificá con `errors='replace'` solo si la regla de reemplazo
  coincide con la de la referencia (Python reemplaza por subparte máxima, como WHATWG; revisalo con los casos de borde).
- `str.lower()` aplica el plegado completo de Unicode (`'İ'.lower()` da dos code points); si la referencia pliega solo
  ASCII o un rango, usá una tabla propia.
- `\w` y `\d` en `re` son Unicode por defecto; con `re.ASCII` no.

### Node

- `String.prototype.length` cuenta unidades UTF-16; recorré code points con `for…of` o `codePointAt`.
- `TextDecoder` sin `fatal` reemplaza con la regla WHATWG; es la referencia natural para las demás versiones.
- `process.stdout.write` es asíncrono con pipes: terminá con `process.exitCode`, no con `process.exit()`, o se pierde
  salida.
- `JSON.parse` acepta números que otros parsers rechazan (o los formatea distinto al imprimirlos): no imprimas números
  parseados sin normalizarlos.

### Todos

- Ordená con una comparación por code point, nunca con la colación del locale (`localeCompare`, `sort` de coreutils,
  `Sort-Object`).
- Los heredocs de bash y de Python se comen las barras invertidas cuando generás código o tests: escribí esos archivos
  con un editor, no con `cat <<EOF`.
