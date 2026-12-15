---
name: android-flow-automation
description: "Planifica y orquesta suites o casos individuales con progreso por flujo. Crea, reutiliza, ejecuta y valida flujos de Android con Maestro. Usar al pedir pruebas automáticas de interfaz, regresión, reproducción de un recorrido o el script de una demo Android, incluidos caminos felices y de error."
license: MIT
metadata:
  version: "1.3.0"
  author: "Guido Modarelli"
  category: "testing"
  tags: "android, maestro, regression, e2e"
---

# Automatizar un escenario Android

## Ejecución obligatoria con Maestro

Siempre que el agente reproduzca un flujo Android, incluso por primera vez
o para una demo, ejecutá el script de Maestro aunque el usuario no lo pida
por nombre. Buscá primero el YAML en la app. Si existe, reutilizalo. Si
falta, crealo y validalo al ejecutarlo con sus aserciones. Reservá los
toques y la escritura directa del agente para explorar la app, desarrollar
el script, diagnosticar fallos o resolver una limitación técnica concreta.
En ese último caso documentá el bloqueo y el paso manual, retomá el script
en cuanto sea posible y no reportes una prueba manual como automatizada.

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
2. Mantené el YAML de cada escenario en
   su directorio de pruebas (por defecto `.maestro/<escenario>.yaml`), para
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
