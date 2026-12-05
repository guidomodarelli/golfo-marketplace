---
name: cross-language-parity
description: "Mantiene idénticas las versiones de un mismo componente escritas en varios lenguajes (por ejemplo catalog.mjs, catalog.sh, catalog.py y catalog.ps1, o un SDK en Node y en Python): todo cambio, agregado o eliminación se hace en todas en el mismo cambio, con un caso en una suite de conformidad que compara bytes (drivers por lenguaje, fuzz con semilla, matriz de runtimes en CI), y lo verifica con check-parity-diff.mjs antes de cerrar. Usar siempre, sin pedido explícito (con `~/.work`, solo a pedido), al tocar un archivo que tiene hermanos con el mismo nombre en otro lenguaje o que figura en un parity.json, al portar un script o una librería a otro lenguaje, o cuando pidan «que dé lo mismo en bash y en Python», «paridad byte a byte» o «portalo a PowerShell», aunque el pedido nombre un solo lenguaje. No para traducir un snippet suelto que no va a convivir con el original."
license: MIT
metadata:
  version: "1.1.0"
  author: "Guido Modarelli"
  category: "engineering"
  tags: "parity, ports, multi-language, conformance, byte-for-byte, testing"
  command: "/cross-language-parity"
---

# Paridad entre lenguajes

Un componente con versiones en varios lenguajes es **un solo componente**: si una versión cambia y las otras no, el
repo queda con dos comportamientos y el que usa la versión vieja no se entera. Esta skill hace que cada cambio llegue a
todas las versiones y que una suite lo pruebe comparando bytes, no impresiones.

## Gate de máquina de trabajo (`~/.work`)

Primer paso, antes de leer cualquier referencia: aplicar el gate de [`references/work-machine-gate.md`](../../references/work-machine-gate.md). Con `~/.work` esta skill corre solo a pedido. Cuenta como pedido explícito, por ejemplo, «portá este script a Python con la misma salida» o «revisá la paridad entre la versión de bash y la de Node»; tocar uno de esos archivos por otro motivo, no.

## La regla

Todo cambio, agregado o eliminación de comportamiento se hace **en todas las versiones, en el mismo cambio** (el mismo
commit o PR), y suma a la suite de conformidad el caso que lo prueba. Vale aunque el pedido nombre un solo lenguaje:
«arreglá esto en el script de bash» incluye revisar la versión de Node y la de Python.

**La corrección es siempre la correcta y completa.** Correcta es la que da la versión de referencia (o la
especificación, si la referencia también falla), no la que menos cuesta en el lenguaje que estás tocando. Completa
quiere decir:

- Se arregla en **cada** versión donde falla, no solo en la que nombró el pedido.
- Toda divergencia o bug que aparezca en el camino (en la suite, en una review, leyendo el código de otra versión,
  probando un borde) se arregla en el mismo cambio, con su caso en la suite. También los errores que el propio fix
  haga aparecer.
- Si el mismo error está en otras versiones, se arregla ahí también.
- No se deja como follow-up, nota en el PR ni «límite conocido» algo que se puede corregir: un comportamiento
  distinto que nadie arregla es justo la divergencia que esta skill existe para evitar. Si el arreglo es grande, va
  igual en este cambio o en el PR siguiente, encadenado y arrancado ya, nunca «para más adelante».

Una sola excepción a tocar todas: un bug que existe en **una** versión. Se arregla ahí y se suma el caso que falla en esa versión sin
el fix y ya pasa en las otras. Ese caso es la prueba de que las otras no necesitaban cambios.

Si una versión no puede dar exactamente lo mismo porque el runtime lo impide (no porque cueste), no se deja en silencio: se documenta como
límite conocido en el encabezado de esa versión y en la suite, con el caso que lo muestra.

## Flujo

1. **Inventario.** Corré el verificador para ver qué grupos toca el cambio:

   ```bash
   node <skill-dir>/scripts/check-parity-diff.mjs            # base: la de origin/HEAD (o --base <ref>)
   node <skill-dir>/scripts/check-parity-diff.mjs --json     # para leerlo desde otro programa
   ```

   Arma los grupos solos con archivos de la misma carpeta, el mismo nombre base y lenguajes distintos. Cuando los
   nombres difieren (`client.mjs` y `http_client.py`), declarálos en un `parity.json`
   (`{"groups":[{"name","files","tests"}]}`, rutas relativas al manifiesto). Leé **cada** versión de la función que vas
   a tocar antes de editar: suelen divergir en detalles que el pedido no menciona.
2. **Contrato observable.** Antes de escribir código, fijá qué tiene que coincidir byte a byte: stdout y stderr,
   exit codes, mensajes de error, codificación (UTF-8 sin BOM, fin de línea LF), reglas de color (`NO_COLOR`,
   `FORCE_COLOR`, TTY, `TERM=dumb`) y qué pasa con la entrada inválida (UTF-8 roto, NUL, JSON mal formado). Un mensaje
   que incluye el detalle del parser de un lenguaje nunca coincide: dejá ese detalle en el `cause` o en el log.
3. **Cambio en todas las versiones**, con el mismo diseño en cada una aunque el idioma de cada lenguaje empuje a otro.
   Los datos compartidos (tablas, catálogos, rangos Unicode) salen de **una** fuente (un JSON) con un generador por
   lenguaje y un `--check` que falla si un archivo generado quedó viejo; nunca se copian a mano.
4. **Caso en la suite de conformidad.** Cada cambio suma su caso; un port nuevo se registra en la suite antes de darlo
   por hecho. Cómo armarla si no existe (drivers, protocolo, fuzz, guardas, CI):
   [`references/conformance-suite.md`](references/conformance-suite.md).
5. **Verificación.** Corré la suite con todos los runtimes que tengas instalados y el verificador del diff, que tiene
   que salir con 0. Un `⚠` es aceptable solo si el caso nuevo de la suite prueba que las versiones sin cambios ya se
   comportan así; un `✖` es trabajo pendiente.
6. **Regla visible para el próximo.** Si el componente todavía no la tiene, dejá la nota de paridad en el encabezado de
   cada versión y en la documentación del componente: «todo cambio se hace en todas las versiones, con su caso en
   `<suite>`».

## Trampas por lenguaje

Antes de tocar una versión en bash, zsh, PowerShell 5.1/7, Python o Node, leé la sección de ese lenguaje en
[`references/conformance-suite.md` → «Trampas por lenguaje»](references/conformance-suite.md#trampas-por-lenguaje): son
las diferencias que rompen la paridad sin que ningún test unitario de una sola versión lo note.

## Cierre

Informá en el reporte (y en el PR):

- Qué versiones cambiaron y, si alguna no, el caso de la suite que prueba que no hacía falta.
- Los casos que sumaste a la suite y con qué runtimes corrió (y cuáles no había en la máquina, para que los cubra la CI).
- La salida de `check-parity-diff.mjs`.
- Las divergencias que aparecieron en el camino y cómo quedaron arregladas en cada versión.
- Los límites conocidos que quedaron documentados (solo los que el runtime impide corregir).
