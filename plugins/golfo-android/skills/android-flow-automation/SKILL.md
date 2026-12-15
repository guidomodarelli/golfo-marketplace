---
name: android-flow-automation
description: "Planifica y orquesta suites o casos individuales con progreso por flujo. Crea, reutiliza, ejecuta y valida flujos de Android con Maestro. Usar al pedir pruebas automáticas de interfaz, regresión, reproducción de un recorrido o el script de una demo Android, incluidos caminos felices y de error, demos de una sola pasada y carga de adjuntos."
license: MIT
metadata:
  version: "1.4.0"
  author: "Guido Modarelli"
  category: "testing"
  tags: "android, maestro, regression, e2e"
---

# Automatizar un escenario Android

## Ejecución obligatoria con Maestro

Antes de tocar el dispositivo, elegí la modalidad. Para grabar un recorrido
nuevo, incierto o con una cuenta de un solo uso, seguí [Toma única](#toma-única)
aunque exista un YAML para esa cuenta. Para pruebas sin video y demos repetibles con
flujo conocido, ejecutá el script de Maestro aunque el usuario no lo pida
por nombre. Buscá primero el YAML en la app. Si existe, reutilizalo. Si
falta, crealo y validalo al ejecutarlo con sus aserciones. Reservá los
toques y la escritura directa del agente para explorar la app, desarrollar
el script, diagnosticar fallos o resolver una limitación técnica concreta.
En ese último caso documentá el bloqueo y el paso manual, retomá el script
en cuanto sea posible y no reportes una prueba manual como automatizada.

## Toma única

1. Conservá la sesión inicial. Omití el reset del paso 3 y la ejecución del
   paso 4. Sin ensayos ni exploración previa en esa cuenta, identificá
   precondiciones, límites de captura y resultado esperado. Prepará los
   [adjuntos](#adjuntos) antes de avanzar. Creá el YAML según el paso 2
   o un borrador separado si ya existe. Partí de una sesión equivalente
   con otra cuenta de prueba, sin relanzar la app si eso pierde el estado.
2. Coordiná con [grabación](../edit-android-demo-recording/SKILL.md#grabar-una-toma).
   Confirmá que `record_demo.py start` tuvo éxito antes del primer toque.
   Inspeccioná la pantalla y actuá por ADB en el mismo dispositivo
   (`adb -s "$SERIAL" shell input tap X Y` para un toque). En cada paso guardá
   en el YAML la acción equivalente de Maestro y la comprobación observada
   antes de continuar. Preferí IDs y texto estable a coordenadas. Registrá
   tiempo y posición para el cursor aparte. Usá variables para datos de
   cuenta, sin credenciales, rutas privadas ni pausas de edición.
3. Ante un resultado incierto, frená sin reenviar. Cerrá con `stop` incluso
   ante error y conservá video y YAML parcial. Si falta material, informá
   el tramo perdido sin repetir acciones consumidas. Editá la toma lograda.
4. Comprobá `maestro check-syntax "$FLOW"` si está disponible. Informá por
   separado el resultado observado, la sintaxis y **reproducción pendiente**.
   Dejá el caso como `pending` en el plan nuevo hasta disponer de otra cuenta
   autorizada en el mismo estado. Entonces prepará sus datos y adjuntos,
   vinculá el YAML como `file` y validá solo ese `--case` con sus aserciones.
   No sustituyas un caso vigente por un borrador sin validar.

## Adjuntos

Guardá cada escenario con adjunto en su propia carpeta. Por ejemplo,
`.maestro/alta/flujo.yaml` y `.maestro/alta/adjunto.pdf` juntos. En
`.maestro/plan.json` usá `"file": "alta/flujo.yaml"` cuando corresponda.
Si ya hay una carpeta exclusiva del escenario, reutilizala. Para un YAML
suelto conservá el original y adaptá el borrador en la carpeta nueva,
incluidas las rutas relativas de `runFlow` y demás recursos.

Antes de la primera toma resolvé la ruta indicada o el archivo del chat.
Verificá formato y tamaño admitidos y usá un dispositivo de prueba autorizado
para almacenamiento compartido. Desde la raíz de la app ejecutá:

```sh
SCENARIO_DIR=".maestro/alta"
FLOW="$SCENARIO_DIR/flujo.yaml"
python3 "$ANDROID_FLOW_HOME/scripts/stage_attachment.py" --device "$SERIAL" --scenario-dir "$SCENARIO_DIR" -- "$FILE"
```

El preparador crea la carpeta y guarda una copia local con nombre neutro.
Escribí el YAML en `$FLOW`. Conservá la copia al terminar, incluso si falla
la toma. Dejá la regla local de exclusión de Git y comprobá que el adjunto
no esté versionado. No publiques el documento sin autorización.

Para repetir con otra cuenta, antes de ejecutar el caso corré el mismo
comando **sin** `-- "$FILE"`. Usa la copia junto al YAML sin depender del chat
ni de la ruta original. El orquestador por sí solo no transfiere archivos.
Si falta la copia y el original, pedilo antes de consumir la cuenta.
El preparador reserva una carpeta en Descargas y verifica la transferencia
por SHA-256. Ante errores frená sin borrar ni sobrescribir archivos previos.

Adaptá [el ejemplo PDF](assets/attachment.yaml) al selector real, idioma y
tipo de archivo. Reemplazá los parámetros y usá el `selector` devuelto en
ambas coincidencias. Agregá un `assertVisible` de un elemento exclusivo de la app tras volver. Navegá a Descargas y elegí por nombre exacto, nunca
por orden de recientes. Confirmá la vuelta a la app, el adjunto y el éxito
o error esperado de la carga. Guardá esos pasos en el YAML. Si el selector
no expone el archivo, frená y documentá el bloqueo. Tras finalizar la carga,
retirá solo la copia del dispositivo con `adb -s "$SERIAL" shell rm "$DEVICE_PATH"`
usando el `device_path` verificado y luego `rmdir` sobre su carpeta vacía.
Mantené el original y los datos privados fuera del repo y del video publicado.

## Cobertura y selección

Primero respetá el alcance pedido. Para un caso o su video usá un solo
`--case`. Para toda la regresión ejecutá el plan completo. Si el nombre es
ambiguo consultá `--list` y pedí precisión si hace falta. Nunca amplíes una
selección fallida a la suite completa.

Al validar un cambio, seguí el diff hasta los estados y usuarios afectados.
Elegí el conjunto mínimo que cubra los riesgos observables. Reutilizá el
plan de la app sin recortarlo para la corrida. Justificá brevemente el
alcance, los riesgos y las exclusiones. Por ejemplo:

- Texto local sin cambios de lógica: verificá la pantalla afectada y su
  legibilidad. Ampliá si cambian selectores, accesibilidad o traducciones.
- Validación de un campo: éxito, valores vacíos, duplicados y límites justo
  debajo, en el límite y encima cuando apliquen. Sumá recuperación del error.
- Pagos, permisos, persistencia o lógica compartida: revisá también los flujos
  vecinos, cancelación, reintentos, interrupciones y efectos duplicados.
  Ampliá a toda la suite si el impacto no puede acotarse.

Para cada caso definí datos, resultado observable y aserciones. Creá los
YAML alcanzables y dejá los impedimentos reales como pendientes con motivo.

## Orquestador compartido

Ejecutá [run_flows.py](scripts/run_flows.py) desde la instalación activa
de esta skill. Resolvé `ANDROID_FLOW_HOME` al directorio que contiene este
SKILL.md en cada sesión. Al actualizar el plugin se actualizan juntos el
orquestador y [su salida](scripts/flow_output.py). En la app versioná el
plan y los YAML. No copies los scripts ni fijes rutas de caché en la app.

En CI sin plugin, prepará un checkout separado de
[golfo-marketplace](https://github.com/guidomodarelli/golfo-marketplace)
fijado a un SHA revisado. Actualizá ese SHA para adoptar otra versión.
Con la ruta absoluta del checkout en `MARKETPLACE_DIR`, asigná la variable
en una instrucción separada antes de expandirla en el mismo shell:

```sh
ANDROID_FLOW_HOME="${MARKETPLACE_DIR:?}/plugins/golfo-android/skills/android-flow-automation"
python3 "$ANDROID_FLOW_HOME/scripts/run_flows.py" .maestro/plan.json --list
```

Si faltan los scripts, informá cómo preparar el
checkout. Para migrar copias locales, compará personalizaciones, adaptá
invocaciones y verificá con `--list` antes de ejecutar. Conservá los archivos
existentes y avisá si hay personalizaciones incompatibles.

## Procedimiento

1. Identificá la app, build, dispositivo con `adb devices`, estado inicial, datos
   sintéticos y resultado observable. Antes de ejecutar, verificá `maestro --version`. Si falta, falla o el
   usuario pide instalarlo, ejecutá el [instalador](scripts/install_maestro.py)
   con `python3 "$ANDROID_FLOW_HOME/scripts/install_maestro.py"` (Windows:
   `py -3 "$env:ANDROID_FLOW_HOME/scripts/install_maestro.py"`). No instales
   nada para listar escenarios o planificar. Seguí la [guía oficial](https://docs.maestro.dev/maestro-cli/how-to-install-maestro-cli/):
   en Linux y macOS usá Homebrew. El instalador ejecuta `brew tap mobile-dev-inc/tap`, autoriza
   la fórmula y ejecuta `brew install mobile-dev-inc/tap/maestro`.
   `brew install maestro` instala otra aplicación. Si falta
   Homebrew, instalalo desde [brew.sh](https://brew.sh/) y repetí el comando.
   En Windows nativo usá Java 17+ con JAVA_HOME y el ZIP oficial verificado.
   El orquestador detecta el lanzador sin reabrir la terminal. Si la verificación
   falla, corregí la dependencia antes de correr los escenarios.
   No ejecutes efectos reales fuera del entorno de prueba autorizado.
2. Si el caso requiere un archivo y vas a ejecutarlo, seguí [Adjuntos](#adjuntos). Mantené el YAML de cada escenario en
   su directorio de pruebas (sin adjunto, por defecto `.maestro/<escenario>.yaml`), para
   versionarlo con la app. Compartí preparaciones repetidas con `runFlow`.
   Para un flujo nuevo partí de [esta plantilla](assets/scenario.yaml). Reemplazá los parámetros
   fijos por valores de la app, preferí IDs estables, escapá textos que
   Maestro interpreta como regex y mantené credenciales fuera del archivo.
3. Hacé repetible el inicio con fixtures aislados. Antes de cada caso,
   con la app detenida, restablecé solo el estado persistido del flujo
   (preferencias compartidas o base local) en el entorno de prueba autorizado.
   Por ejemplo, en debug, si identificaste el archivo exclusivo de ese flujo,
   usá `adb shell run-as <paquete> rm -f shared_prefs/<sesión>.xml`.
   Verificá el inicio esperado. Una pantalla restaurada puede ocultar un error.
   Verificá transiciones y
   resultado con aserciones. Ante un error esperado comprobá el mensaje y
   el estado posterior. Una caída o un timeout no prueban el caso negativo.
   Usá esperas funcionales acotadas como `extendedWaitUntil` para cargas,
   sin pausas de lectura, grabación ni cursor en pruebas normales.
4. Adaptá el [plan](assets/plan.json) por funcionalidad. Cada caso tiene
   `id` único, `name` y `file` relativo al plan o `pending` con el motivo.
   Por defecto los casos son independientes. Usá `runFlow` para preparar
   cada YAML. Nunca uses `needs` para ordenar casos o heredar datos de otro.
   Solo si falla una comprobación que invalida el resultado de otro caso
   incluí el ID anterior y el motivo, por ejemplo
   `"needs": {"servicio-disponible": "Sin el servicio no se puede medir la sincronización"}`.
   Migrá listas antiguas revisando cada bloqueo. Eliminá los innecesarios.
   El bloqueo solo aplica si ambos casos fueron seleccionados. Cada YAML
   verifica sus propias precondiciones cuando se ejecuta solo.

   Desde la raíz de la app elegí el comando según el alcance:

   ```sh
   python3 "$ANDROID_FLOW_HOME/scripts/run_flows.py" .maestro/plan.json --list
   python3 "$ANDROID_FLOW_HOME/scripts/run_flows.py" .maestro/plan.json --device "$SERIAL" --case correo-duplicado
   python3 "$ANDROID_FLOW_HOME/scripts/run_flows.py" .maestro/plan.json --device "$SERIAL" --case limite --case exceso
   python3 "$ANDROID_FLOW_HOME/scripts/run_flows.py" .maestro/plan.json --device "$SERIAL" --json
   ```

   El orquestador invoca `maestro --device "$SERIAL" test "$FLOW"` por caso.
   Repetí `--case` para seleccionar varios IDs en orden del plan, sin ejecutar
   otros casos. Para la demo usá uno solo entre inicio y cierre. El informe
   muestra el plan, avance y pendientes por stderr. `--json` agrega resultados
   por stdout para CI. Un grupo parcial combina aprobados y casos sin aprobar.
   Solo el éxito total devuelve 0 en ejecución. Consultá el log local del
   fallo sin publicar datos privados. Ajustá `--timeout` en segundos por caso.
   Conservá el código de salida. Reportá escenario, archivo, build, resultado
   y primer paso fallido. Ante fallos distinguí entorno, selector obsoleto y
   regresión antes de tocar el script. Nunca aflojes una aserción para pasar.
5. Si se pidió video, coordiná con [edit-android-demo-recording](../edit-android-demo-recording/SKILL.md)
   **antes** del paso 4. Esa skill envuelve la misma ejecución y recibe el
   resultado. No vuelvas a invocarla si ya está grabando.
