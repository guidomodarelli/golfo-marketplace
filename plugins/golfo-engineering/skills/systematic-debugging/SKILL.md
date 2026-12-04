---
name: systematic-debugging
description: "Depura en cuatro fases hasta encontrar la causa raíz antes de tocar código: lazo de feedback que reproduce el síntoma exacto, evidencia por capa, hipótesis rankeadas y falsables, un fix por vez con test de regresión y la regla de tres intentos antes de cuestionar el diseño. Usar siempre ante un bug, un test o un build que falla, un comportamiento inesperado, un problema de performance o de integración, o cuando un fix anterior no funcionó, aunque el pedido solo diga «arreglalo», «fijate por qué falla» o «parece fácil». También para explicar por qué pasa algo sin afirmar una causa sin evidencia. No para escribir features nuevas ni para revisar un diff sin un síntoma concreto."
license: MIT
metadata:
  version: "1.0.0"
  author: "Guido Modarelli (adaptada de obra/superpowers vía Hermes Agent, MIT)"
  category: "debugging"
  tags: "debugging, root-cause, troubleshooting, investigation, hypothesis, regression-test"
  command: "/systematic-debugging"
  plugin-dependencies: "golfo-web, golfo-testing, golfo-node-backend"
---

# Depuración sistemática

Los fixes al azar gastan tiempo y crean bugs nuevos, y un parche rápido tapa el problema de fondo. Esta skill obliga a entender **por qué** pasa algo antes de cambiar nada.

**Principio:** primero la causa raíz, después el fix. Corregir el síntoma no cuenta como arreglo.

```
NINGÚN FIX SIN INVESTIGAR ANTES LA CAUSA RAÍZ
```

Mientras la fase 1 no esté completa, no se proponen fixes. Tampoco se afirma una causa en la respuesta: lo no comprobado se presenta como hipótesis, junto con lo que falta para confirmarla.

## Cuándo aplica con más razón

- Bajo presión de tiempo: la urgencia es cuando más tienta adivinar, y adivinar es más lento.
- Cuando el fix «obvio» parece de una línea: los bugs simples también tienen causa raíz.
- Cuando ya se probó un fix y no anduvo, o se probaron varios.
- Cuando no se entiende del todo el problema.

## Fase 1: investigar la causa raíz

### 1. Leer el error completo

Leer el mensaje, el stack trace entero, los warnings previos, los números de línea, los paths y los códigos de error. Muchas veces la respuesta está ahí. Buscar el texto literal del error en el código para encontrar dónde se lanza.

### 2. Armar un lazo de feedback ajustado

El lazo es el trabajo de depuración. Antes de leer código para armar una teoría, conseguir un comando que **se ponga en rojo con el síntoma exacto del usuario** y en verde solo cuando el bug esté arreglado. Tiene que ser rápido, determinista, ejecutable por el agente y específico: «no explota» no alcanza.

Formas de construirlo, más o menos en este orden:

1. Un test que falla en la costura que llega al bug (unit, integración o end-to-end).
2. Un script HTTP o `curl` contra el servidor de desarrollo.
3. Una invocación del CLI con un input fijo, comparando stdout y stderr con lo esperado.
4. Un script de navegador headless (Playwright) que verifica DOM, consola o red.
5. Reproducir una traza capturada: HAR, payload, log de eventos, mensaje de cola o webhook.
6. Un harness descartable que levanta la porción mínima del sistema y llama al camino que falla.
7. Un lazo de propiedades o fuzzing, si la salida mala es intermitente sobre muchos inputs.
8. Un harness para `git bisect run`, si el bug apareció entre dos estados conocidos.
9. Un lazo diferencial: versión vieja contra nueva, dos configs, dos proveedores o dos datasets.
10. Como último recurso, un guion para que una persona haga los pasos y registre el resultado.

Una vez que existe, ajustarlo: más rápido (cachear el setup, acotar el alcance), con una señal más precisa (verificar el síntoma exacto) y más determinista (fijar el tiempo, la semilla, el filesystem y la red). En un bug intermitente, el objetivo inmediato es subir la tasa de reproducción: correrlo cien veces, en paralelo, con estrés o con pausas en la ventana sospechosa. Un 50 % de reproducción se puede depurar; un 1 % casi nunca.

Si no se logra reproducir, juntar más datos en vez de adivinar.

### 3. Revisar los cambios recientes

`git log --oneline -10`, `git diff`, `git log -p --follow <archivo>`, dependencias o configs nuevas. Una correlación («empezó después de X») es una pista, no una causa, hasta que el lazo lo demuestre.

### 4. Juntar evidencia en sistemas de varias piezas

Si el flujo cruza componentes (API → servicio → base, CI → build → deploy), instrumentar cada frontera antes de proponer nada: qué entra, qué sale, qué config y qué entorno llega a cada capa. Correrlo una vez para ver **dónde** se rompe y recién ahí investigar esa pieza.

### 5. Seguir el dato hacia atrás

Si el error aparece en lo profundo del stack, buscar de dónde viene el valor malo: quién llamó con ese valor, y quién a ese, hasta llegar al origen. El fix va en el origen, no donde explota.

### Antes de pasar a la fase 2

- [ ] El error se leyó completo y se entiende.
- [ ] Hay un lazo que se corrió al menos una vez y se pone en rojo con el síntoma exacto, no con una falla vecina.
- [ ] El lazo es determinista, o el bug intermitente se reproduce lo suficiente para depurarlo.
- [ ] Los cambios recientes están revisados.
- [ ] Hay evidencia (logs, estado, flujo de datos) que aísla el problema a un componente concreto.

**No seguir hasta entender POR QUÉ pasa.**

## Fase 2: analizar el patrón

1. **Minimizar la reproducción.** Con el lazo en rojo, sacar inputs, llamadas, config, datos y pasos **de a uno**, corriendo el lazo después de cada corte. Termina cuando sacar cualquier elemento lo pone en verde. La reproducción mínima achica el espacio de hipótesis y suele ser el mejor test de regresión.
2. **Buscar un caso que funciona** parecido en el mismo código.
3. **Comparar con la referencia completa.** Si se implementa un patrón, leer la implementación de referencia entera, sin saltear.
4. **Listar todas las diferencias** entre lo que anda y lo que no, por chicas que sean, sin descartar ninguna por «no puede importar».
5. **Entender las dependencias:** qué componentes, configs, entorno y supuestos necesita.

## Fase 3: hipótesis y pruebas

1. **Plantear de 3 a 5 hipótesis** antes de probar ninguna, ordenadas por probabilidad y por lo barato de descartarlas. Cada una hace una predicción falsable: «si la causa es X, al cambiar u observar Y debería pasar Z». La que no predice nada se descarta o se afina. Si el usuario está presente, mostrarle la lista antes de probar: puede reordenarla con lo que sabe del dominio.
2. **Probar con la sonda más chica**, de a una variable por vez. Preferir el debugger o un REPL: un breakpoint vale más que diez logs. Los logs temporales llevan un prefijo único (`[DEBUG-a4f2]`) para limpiarlos con una búsqueda.
3. **Verificar antes de seguir.** Si se confirma, pasar a la fase 4. Si no, plantear una hipótesis nueva, sin apilar más cambios encima.
4. **Si no se entiende algo, decirlo** («no entiendo X»), investigar más o preguntar. No simular certeza.

## Fase 4: implementar el fix

1. **Test que falla primero:** la reproducción mínima como test automatizado, en rojo antes del fix.
2. **Un solo fix**, en la causa raíz. Nada de mejoras «ya que estoy» ni refactors mezclados.
3. **Verificar:** el test de regresión en verde y la suite relevante sin regresiones. El lazo de la fase 1 también tiene que quedar en verde.
4. **Si el fix no funciona, parar** y contar los intentos. Con menos de tres, volver a la fase 1 con la información nueva. Con tres o más, no probar un cuarto: cuestionar el diseño.
5. **Tres fixes fallidos indican un problema de arquitectura** cuando cada fix revela acoplamiento o estado compartido en otro lado, exige un refactor enorme o crea síntomas nuevos en otra parte. Ahí ya no es una hipótesis equivocada: preguntarse si el patrón es sano o se sostiene por inercia, y discutirlo con el usuario antes de seguir.

Antes de cerrar, borrar los logs temporales, los harness descartables y las rutas o archivos de prueba que no sean el test de regresión.

## Señales de alarma

Si aparece alguno de estos pensamientos, volver a la fase 1:

| Pensamiento | Realidad |
| --- | --- |
| «Un fix rápido ahora y después investigo» | El primer fix marca el patrón; hacerlo bien desde el principio. |
| «Pruebo cambiar X a ver si anda» | Sin hipótesis falsable no se aprende nada del resultado. |
| «Hago varios cambios y corro los tests» | No se sabe cuál funcionó y se agregan bugs. |
| «Seguro es X, lo arreglo» | Ver el síntoma no es entender la causa. |
| «No lo entiendo del todo, pero esto podría andar» | Entendimiento parcial garantiza otro bug. |
| «El test lo escribo después de confirmar el fix» | Un fix sin test no se sostiene; el test primero prueba el fix. |
| «Es urgente, no hay tiempo para el proceso» | Depurar sistemáticamente es más rápido que el prueba y error. |
| «Un intento más» (después de dos o más) | Con tres fallidos el problema es el diseño, no el fix. |

## Cómo reportar

Separar en la respuesta:

- **Causa raíz** y la evidencia que la prueba (el lazo, el log, la línea de código).
- **Fix** y cómo se verificó (el test de regresión y la suite).
- **Lo no verificado**: hipótesis descartadas o abiertas, y qué faltaría para cerrarlas.

El lenguaje es proporcional a la evidencia: «es» solo si está comprobado; «probablemente» si no.

## Áreas con skill propia

Esta skill es el método general. Para estos casos, cargar además la skill dueña del área:

- Un control de UI que ignora clics o un input que no hace nada en una app web: [references/web-ui-interaction-bugs.md](references/web-ui-interaction-bugs.md).
- Un bug visual que el usuario ve solo en su teléfono: `device-visual-bug-repro` (plugin `golfo-web`).
- Tests que fallan y hay que decidir si cambiar el test o el código: `fix-tests-intelligently` (plugin `golfo-testing`).
- Un proceso de Node colgado, con memoria que crece o un event loop trabado: `node-runtime-debugging` (plugin `golfo-node-backend`).
