---
name: android-flow-automation
description: "Planifica y orquesta suites o casos individuales con progreso por flujo. Crea, reutiliza, ejecuta y valida flujos de Android con Maestro. Usar al pedir pruebas automáticas de interfaz, regresión, reproducción de un recorrido o el script de una demo Android, incluidos caminos felices y de error."
license: MIT
metadata:
  version: "1.1.0"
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

Al probar un cambio, recorré las ramas del código, los estados y las pantallas
afectadas. Relevá qué cubren los YAML existentes. Armá un plan agrupado por
funcionalidad antes de ejecutar. Incluí el camino feliz, los flujos vecinos,
valores vacíos y duplicados, límites justo por debajo, en el límite y por
encima, permisos, errores, cancelación, reintentos y persistencia cuando
apliquen. Para cada caso definí datos, resultado observable y aserciones.
Creá los YAML alcanzables. Dejá los impedimentos reales como pendientes con
motivo. Indicá qué quedó fuera de alcance y por qué.

Si el usuario pide solo un caso o su video, seleccioná exclusivamente ese
ID aunque el plan tenga más casos. Resolvé el nombre con `--list`. Si es
ambiguo, pedí precisión. Nunca amplíes una selección fallida a toda la suite.
Para una validación general ejecutá el plan completo.

## Procedimiento

1. Identificá la app, build, dispositivo con `adb devices`, estado inicial, datos
   sintéticos y resultado observable. Verificá `maestro --version`. Si falta,
   usá la [instalación oficial](https://docs.maestro.dev/getting-started/installing-maestro).
   No ejecutes efectos reales fuera del entorno de prueba autorizado.
2. Mantené el YAML de cada escenario en
   su directorio de pruebas (por defecto `.maestro/<escenario>.yaml`), para
   versionarlo con la app. Compartí preparaciones repetidas con `runFlow`.
   Para un flujo nuevo partí de [esta plantilla](assets/scenario.yaml). Reemplazá los parámetros
   fijos por valores de la app, preferí IDs estables, escapá textos que
   Maestro interpreta como regex y mantené credenciales fuera del archivo.
3. Hacé repetible el inicio con fixtures aislados. Verificá transiciones y
   resultado con aserciones. Ante un error esperado comprobá el mensaje y
   el estado posterior. Una caída o un timeout no prueban el caso negativo.
   Usá esperas funcionales acotadas como `extendedWaitUntil` para cargas,
   sin pausas de lectura, grabación ni cursor en pruebas normales.
4. Versioná junto a los YAML el [plan](assets/plan.json) adaptado a la app
   y los dos archivos reutilizables [run_flows.py](scripts/run_flows.py) y
   [flow_output.py](scripts/flow_output.py). Copialos juntos a `.maestro/`
   si faltan, respetando personalizaciones. Cada grupo contiene casos con
   `id` único, `name` y `file` relativo al plan o `pending` con el motivo.
   Cada caso debe poder ejecutarse solo. Usá `runFlow` para la preparación
   interna. Para seguir un subflujo por separado dale su propio caso con
   aserciones. `needs` es una lista opcional de IDs anteriores que bloquean
   ese caso en la suite si no pasan. Nunca dependas de su estado residual.
   Ejecutá desde la raíz de la app según el alcance:

   ```sh
   python3 .maestro/run_flows.py .maestro/plan.json --list
   python3 .maestro/run_flows.py .maestro/plan.json --device "$SERIAL" --case correo-duplicado
   python3 .maestro/run_flows.py .maestro/plan.json --device "$SERIAL" --json
   ```

   El orquestador invoca `maestro --device "$SERIAL" test "$FLOW"` por caso.
   `--case` omite cualquier otro ID, incluidos los de `needs`. Para la demo
   usá siempre esa variante entre inicio y cierre de cada toma. El informe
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
