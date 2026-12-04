# Bugs de interacción en UI web: un control ignora clics o un input no hace nada

Usar cuando un radio no se selecciona, un checkbox o un switch no cambia, un select no abre o un botón no responde.

## Primero el lazo, después las teorías

1. Preguntar una sola vez, con opciones, **qué** control y **qué** pasa: ¿no se selecciona?, ¿se selecciona y vuelve atrás?, ¿está deshabilitado? Un reporte ambiguo («no me deja habilitar X») puede corresponder a varias pantallas.
2. Reproducir contra el **build de producción** (`build` + `start`), no en dev ni en jsdom. Los bundlers pueden cambiar el runtime del cliente solo en el bundle del navegador (runtimes alternativos de React, alias de `react-dom`, transformaciones del compilador), así que los tests unitarios en jsdom pueden quedar en verde con el bug presente.
3. En Playwright, registrar `page.on("pageerror", (error) => log(error.message, error.stack))` y la consola **antes** de leer el código de estado. Hacer clic en el control y verificar su estado (`aria-checked`, `data-state`, `checked`). Un handler que lanza una excepción se ve igual que un estado que se resetea. Probar el camino de navegación del usuario y la carga directa: si fallan los dos, el camino era una pista falsa.
4. Leer el stack: abrir el chunk que nombra, cerca de la columna, para identificar la librería (`composeEventHandlers`, internos del renderer) en lugar de adivinar desde el código de la app.

## Causa raíz conocida: eventos nativos donde se espera un SyntheticEvent

Algunos runtimes alternativos de React en el cliente (por ejemplo TanStack Redact y ciertos setups de Preact compat) pasan el `Event` nativo a los handlers, a veces con solo un alias `nativeEvent` a sí mismo. Las librerías que llaman a `event.isPropagationStopped()`, `isDefaultPrevented()` o `persist()` lanzan una excepción dentro del handler y la actualización de estado nunca corre. Radix RadioGroup, Checkbox, Switch y Select lo hacen en sus handlers de clic y teclado.

Patrón de fix: instalar un shim en `Event.prototype` antes de la hidratación (en Next.js, `instrumentation-client.ts`):

- definir solo los métodos que faltan (`name in proto`), para que gane el runtime si los agrega después;
- implementar `isPropagationStopped` envolviendo `stopPropagation` y `stopImmediatePropagation` para registrar el evento en un `WeakSet` (los linters marcan el `cancelBubble` deprecado);
- `isDefaultPrevented` → `this.defaultPrevented`; `persist` → no-op;
- testearlo sobre el prototipo de una subclase (`class TestEvent extends Event {}`) para no ensuciar el prototipo global;
- documentar el shim junto a la decisión del runtime, incluido sacarlo si se revierte.

Para medir el alcance, buscar en `node_modules` las llamadas a `.isPropagationStopped()`, `.isDefaultPrevented()` y `.persist()`.

### Shim o volver al runtime estándar

El shim corrige el síntoma; la causa es el cambio de runtime. Después del fix, plantearle al usuario la decisión con números: el ahorro de bundle medido del runtime alternativo contra sus costos (fallas solo en producción que jsdom no detecta, versión del framework fijada, funciones del scheduler que faltan). Si el ahorro es de pocos puntos porcentuales, recomendar volver al runtime estándar.

Para revertir: sacar el wrapper de config, la dependencia y sus excepciones del package manager, y el shim con su test; marcar el documento de arquitectura como revertido, con los motivos; sumar una entrada al changelog si la adopción se había publicado (comprobarlo con `git log -S "<texto de la adopción>" -- CHANGELOG.md` antes de afirmar que no). Correr el mismo lazo de build de producción en navegador sin el shim, para probar que los controles andan con el runtime estándar.

## Trampas del harness

- Vitest oculta el stdout de los tests que pasan: escribir los logs de diagnóstico a un archivo (`appendFileSync`) o hacer fallar el test a propósito.
- Al generar TypeScript desde un heredoc de shell o de Python, un `"\n"` dentro de un string puede volverse un salto de línea real y romper el archivo: usar `String.fromCharCode(10)`.
- Borrar el test descartable de reproducción antes de commitear y conservar el test unitario del fix.
