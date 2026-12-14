---
name: android-flow-automation
description: "Crea, reutiliza, ejecuta y valida flujos de Android con Maestro. Usar al pedir pruebas automáticas de interfaz, regresión, reproducción de un recorrido o el script de una demo Android, incluidos caminos felices y de error."
license: MIT
metadata:
  version: "1.0.0"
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
4. Ejecutá el YAML directamente, también en CI con dispositivo preparado.
   Ejemplo para la plantilla en Ajustes de Android en inglés, desde esta skill:

   ```sh
   maestro --device "$SERIAL" test -e APP_ID=com.android.settings -e TARGET=Apps -e EXPECTED="Default apps" assets/scenario.yaml
   ```

   Para el flujo ya adaptado usá `maestro --device "$SERIAL" test "$FLOW"`.
   Conservá el código de salida. Reportá escenario, archivo, build, resultado
   y primer paso fallido. Ante fallos distinguí entorno, selector obsoleto y
   regresión antes de tocar el script. Nunca aflojes una aserción para pasar.
5. Si se pidió video, coordiná con [edit-android-demo-recording](../edit-android-demo-recording/SKILL.md)
   **antes** del paso 4. Esa skill envuelve la misma ejecución y recibe el
   resultado. No vuelvas a invocarla si ya está grabando.
