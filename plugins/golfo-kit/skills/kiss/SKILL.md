---
name: kiss
description: 'KISS (keep it simple, stupid): encuentra la versión más simple que todavía resuelve lo que hace falta, en cualquier cosa: una idea, un plan, un alcance, una lógica o regla de negocio, una arquitectura, un proceso, un documento. Saca lo que nadie necesita hoy, usa lo que ya existe y dice qué se pierde. Usar con /kiss o cuando pidan «hacelo simple», «KISS», «simplificá esta idea», «esta lógica está muy enredada», «¿no es demasiado?», «me parece sobreingeniería», «¿cuál es la forma más simple?», «¿qué le sacarías?» o «dejá lo mínimo que sirva». Si lo que hay que simplificar es una pantalla o interacción, la skill es ui-simplification. No usar para limpiar código sin cambiar su lógica (simplify-code), replantear el objetivo desde cero (repensar) ni explicar un tema en palabras simples (explain-in-layers).'
license: MIT
metadata:
  version: "1.0.0"
  author: "Guido Modarelli"
  category: "strategy"
  tags: "kiss, simplicity, yagni, scope, decisions, logic, process"
  command: "/kiss"
  plugin-dependencies: "golfo-engineering, golfo-frontend"
---

# KISS: lo más simple que resuelve lo que hace falta

Cada parte de una idea, una regla o un proceso cuesta: alguien la tiene que entender, mantener y explicar. Simple no es corto ni pobre. Es que no sobre nada, que no haya cosas distintas mezcladas y que lo que queda se entienda sin ayuda. Contar partes no alcanza: separar dos cosas enredadas puede dejar más partes y ser más simple.

Si el pedido es sobre una pantalla, un formulario o cómo se usa una interfaz, seguir con `ui-simplification` (plugin `golfo-frontend`). Si no está instalada, aplicar esta misma escalera a los controles.

## La escalera

Pasar cada parte por estas preguntas y parar en la primera que alcance:

1. **¿Hace falta?** Si nadie lo necesita hoy, no va. «Por las dudas» y «a futuro» no son necesidades.
2. **¿Ya existe?** Usar lo que hay (una herramienta, una regla, una costumbre) antes que crear algo.
3. **¿Se puede unir o fijar?** Dos casos que se tratan igual son uno. Una opción que casi siempre vale lo mismo es un valor fijo.
4. **¿Se puede hacer directo?** Sin intermediarios, pasos previos ni capas que solo pasan datos.
5. **Recién entonces, agregar**, en la forma más chica que funcione y que se pueda cambiar después.

## Dónde suele estar lo que sobra

| En | Señal | Versión simple |
|---|---|---|
| Una idea o un producto | No entra en una frase; la frase lleva «y además» | Un problema, un usuario, una cosa que hace bien |
| Un plan o un alcance | La primera entrega útil está al final | Algo que sirva solo, primero; el resto, cuando se pida |
| Una lógica o regla | Excepciones de excepciones, banderas que se combinan | Cambiar los datos o la regla general para que la excepción no exista; una tabla en lugar de condiciones anidadas |
| Una arquitectura | Piezas para una escala o un cambio que no llegó | Un proceso, una base, una llamada directa |
| Un proceso | Aprobaciones y reuniones que nunca cambian el resultado | Hacerlo y avisar; aprobar solo lo que no se puede deshacer |
| Un documento | Hay que leerlo entero para saber qué dice | La conclusión primero y lo necesario para actuar |

## Lo que no se saca

- **Lo que cuida de un daño real:** seguridad, permisos, plata, datos que se pierden, obligaciones legales, errores que alguien tiene que ver.
- **La complejidad del problema.** Si el caso raro existe, sacarlo de la regla lo pasa a una persona. Decir quién lo absorbe.
- **Lo que no se sabe por qué está.** Averiguarlo primero (historial, quién lo pidió); si no se puede, marcarlo como duda y no borrarlo.
- **Lo que ya es simple.** Decirlo y parar. Cambiar por cambiar también complica.

## Flujo

1. Decir en una frase qué tiene que resolver y para quién. Si no se puede inferir, preguntar solo eso.
2. Pasar cada parte por la escalera.
3. **Hacer una segunda pasada solo para sacar.** Lo primero que se ocurre suele ser agregar, también a un agente. Mirar la versión propia y preguntar qué se le puede quitar todavía; si la solución suma algo, comparar con la que no suma nada.
4. **Probar la versión simple con un caso real y con el caso más difícil que exista de verdad.** Si no resuelve alguno, devolverle solo lo que le falta. Si son reglas con condiciones combinadas, escribir la tabla de antes y la nueva en JSON y correr `node scripts/check-decision-table.mjs <antes.json> <después.json>`: marca combinaciones sin regla (DT001), con más de una (DT002) y decisiones que cambiaron (DT003), y lista las reglas que se pueden unir. Una decisión que cambia a propósito se dice en la respuesta. El formato está al principio del script.
5. **Parar cuando quien lo va a usar pueda explicarlo** (cómo funciona y por qué está cada parte) y sacar algo más haría fallar un caso real.
6. Si pidieron hacerlo, aplicarlo y borrar lo reemplazado: con las dos versiones conviviendo hay más, no menos. Si pidieron opinión, no tocar nada. Quitar algo que otros usan se propone, no se decide.

## Respuesta

La respuesta también es simple. Empezar por la versión simple, lista para usar. Después, qué salió y por qué, qué se pierde y qué señal concreta haría volver a agregarlo. Una sola recomendación, sin menú de opciones ni mención a esta escalera.

De dónde sale cada consejo, qué está medido y qué es opinión: [evidence.md](references/evidence.md). Leerlo solo si piden fuentes o antes de citar un principio o una frase célebre.

## Límites con otras skills

- `ui-simplification` (plugin `golfo-frontend`): todo lo que es interfaz.
- `simplify-code` (plugin `golfo-engineering`): limpiar un cambio de código sin modificar qué hace. Acá se cuestiona la lógica en sí.
- `repensar`: cuando la duda es el enfoque u objetivo; esta skill conserva el objetivo y saca lo que sobra.
- `explain-in-layers`: explicar algo de forma simple, sin cambiarlo.
