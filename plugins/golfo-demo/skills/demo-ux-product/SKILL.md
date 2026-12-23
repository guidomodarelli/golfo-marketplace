---
name: demo-ux-product
description: "Prepara, ensaya y conduce demos en vivo de UX y producto con resultados observables: plan verificable con build y ambiente comprobados, cuenta de prueba sintética, estado de cada recorrido (verificado, fixture aislado, evidencia previa o pendiente), contingencias y guion breve. Usá esta skill cuando pidan preparar, ensayar o mostrar a UX, Producto o stakeholders un recorrido, una demo interactiva HTML sin conexión, una presentación bilingüe ES/PT con capturas, una pantalla o un cambio de producto, o pregunten si una demo ya está lista, aunque no digan «demo». No para diapositivas técnicas de un PR o una API (demo-tech-deck), charlas, pitches o presentaciones de otros temas (spatial-slide-deck) ni para grabar o editar el video de una demo Android (edit-android-demo-recording, plugin golfo-android)."
license: MIT
metadata:
  plugin-dependencies: "golfo-android"
  version: "3.0.0"
  author: "Guido Modarelli"
  category: "product"
  tags: "demo, ux, product, rehearsal, test account, environment, evidence, fixture, contingency, script"
---

# Demo de UX y producto

Al crear o modificar componentes de las diapositivas HTML, aplicá la [regla de composición de la biblioteca](../../AGENTS.md).

## Preparar y ensayar

1. Confirmá audiencia, objetivo, quién maneja la demo y desde dónde empieza. Elegí los recorridos mínimos que expliquen el cambio. Usá la [ficha y el guion](references/demo-guide.md) para decidir qué registrar.
2. Listá los [casos de éxito y de error](references/demo-guide.md#casos-de-la-demo) y vinculá cada uno con su recorrido. Verificá los resultados posibles en el código, los tests y la especificación. Si falta evidencia, marcá el recorrido como pendiente.
3. Identificá el build realmente desplegado y adónde se conecta. Confirmá ambiente no productivo, región o configuración relevante, permisos y estado inicial de una cuenta sintética autorizada. Si el recorrido pide sesión o depende de un rol, comprobá la autenticación y los permisos con esa cuenta sintética en el ambiente de prueba: iniciá sesión y hacé la acción de la demo con el rol que se va a mostrar, y anotá la fecha o versión en «Permisos». Si el ambiente o la cuenta faltan, dejá el vivo como pendiente. Un build disponible o una cuenta creada no prueban el recorrido.
4. Usá servicios de prueba cuando estén disponibles. Si una dependencia impide mostrar el cambio, podés simular solo esa dependencia en un entorno aislado y con alcance comprobado para el caso o la cuenta de prueba. Registrá en la evidencia qué dependencia se simuló, qué cuenta o caso cubre y cómo verificaste el aislamiento en el ensayo (por ejemplo, que otra cuenta siguió usando el servicio de prueba), y mantené el resto del recorrido en prueba. Esa nota es la declaración, no la prueba: el aislamiento lo confirma el ensayo. Si no podés comprobarlo, usá una contingencia.
5. Ensayá una pasada corta desde el punto de inicio. Verificá que el build alcance el ambiente elegido, que la cuenta esté en el estado esperado y que la pantalla muestre el resultado. Si el ensayo consume o modifica el estado, registrá en «Cuenta de prueba» de la ficha cómo reiniciarlo o qué cuenta alternativa usar antes de ejecutarlo.
6. Anotá qué quedó **verificado en prueba**, qué depende de un **fixture aislado**, qué tiene **evidencia previa** y qué sigue **pendiente**. Toda captura debe corresponder al caso y excluir información privada. Prepará una contingencia para el paso más frágil.
7. Dejá el plan por escrito copiando [`assets/demo-plan-template.md`](assets/demo-plan-template.md) y verificalo con `python3 -B -I scripts/check_demo_plan.py <plan.md>`: sale con 1 y lista cada campo vacío, permisos sin comprobar, estado inválido, evidencia sin fecha o versión, fixture sin `Simula`, `Cubre` o `Aislamiento`, contingencia faltante, casos sin un recorrido que exista, sin un caso de éxito o sin uno de error, o apertura fuera de 30–60 segundos. Un fixture incompleto queda fuera de «En vivo». Corregí lo que informe antes de anunciar el vivo, y mostrá en vivo solo lo que el resumen lista como «En vivo». Si no hay Python, revisá esos mismos puntos a mano y decí que la verificación quedó pendiente.

## Mostrar y cerrar

Contá cada caso según lo que ve y puede hacer la persona. Si no podés provocar un caso, rotulalo «Lo contamos». Si preparás una presentación o un artefacto para Grid, generá un [recorrido HTML interactivo de UX y Producto con decisiones, selector ES/PT y evidencia visual por caso](references/demo-guide.md#deck-para-ux-y-producto) separado del técnico. Conservá intacto el de `demo-tech-deck`.

Abrí en 30–60 segundos. En el guion, identificá el problema de la persona bajo «Problema» y mostrá la lista de casos de éxito y de error. En el HTML, esa lista es el [tablero de casos](references/demo-guide.md#tablero-de-casos). Para cada uno, anticipá qué verá la persona, qué podrá hacer y si lo mostrarás en vivo, con una simulación, con evidencia previa o si queda pendiente. Indicá el ambiente y las diferencias con la evidencia previa.

La presentación es la introducción: anticipa a grandes rasgos qué sale bien y qué puede fallar, y termina dando el pase. El flujo completo se muestra en el emulador o el dispositivo, así que no lo repitas paso a paso en las slides. Contá seguidos los casos que salen bien, volvé al tablero, que marca lo ya visto, y contá los que fallan. Si la feature es grande, elegí los casos que cambian una decisión y dejá el resto en el tablero por si preguntan.

En el vivo, mostrá los recorridos confirmados por el ensayo. Explicá cada resultado antes de seguir. Si falla el vivo, usá el reintento o salida disponible; como alternativa, mostrá evidencia previa identificada o explicá el comportamiento esperado y dejalo pendiente. Para mostrar errores técnicos, usá un caso aislado o evidencia previa. Evitá provocar fallas en servicios compartidos.

Cerrá con lo observado, lo pendiente y la decisión de UX o producto que necesite seguimiento.
