---
name: demo-ux-product
description: "Prepara, ensaya y conduce demos en vivo de UX y producto con resultados observables: plan verificable con build y ambiente comprobados, cuenta de prueba sintética, estado de cada recorrido (verificado, fixture aislado, evidencia previa o pendiente), contingencias y guion breve. Usá esta skill cuando pidan preparar, ensayar o mostrar a UX, Producto o stakeholders un recorrido, una pantalla o un cambio de producto, o pregunten si una demo ya está lista, aunque no digan «demo». No para diapositivas técnicas de un PR o una API (demo-tech-deck) ni para grabar o editar el video de una demo Android (edit-android-demo-recording, plugin golfo-android)."
license: MIT
metadata:
  version: "1.0.0"
  author: "Guido Modarelli"
  category: "product"
  tags: "demo, ux, product, rehearsal, test account, environment, evidence, fixture, contingency, script"
---

# Demo de UX y producto

## Preparar y ensayar

1. Confirmá audiencia, objetivo, quién maneja la demo y desde dónde empieza. Elegí los recorridos mínimos que expliquen el cambio. Usá la [ficha y el guion](references/demo-guide.md) para decidir qué registrar.
2. Identificá el build realmente desplegado y adónde se conecta. Confirmá ambiente no productivo, región o configuración relevante, permisos y estado inicial de una cuenta sintética autorizada. Si el recorrido pide sesión o depende de un rol, comprobá la autenticación y los permisos con esa cuenta sintética en el ambiente de prueba: iniciá sesión y hacé la acción de la demo con el rol que se va a mostrar, y anotá la fecha o versión en «Permisos». Si el ambiente o la cuenta faltan, dejá el vivo como pendiente. Un build disponible o una cuenta creada no prueban el recorrido.
3. Usá servicios de prueba cuando estén disponibles. Si una dependencia impide mostrar el cambio, podés simular solo esa dependencia en un entorno aislado y con alcance comprobado para el caso o la cuenta de prueba. Registrá en la evidencia qué dependencia se simuló, qué cuenta o caso cubre y cómo verificaste el aislamiento en el ensayo (por ejemplo, que otra cuenta siguió usando el servicio de prueba), y mantené el resto del recorrido en prueba. Esa nota es la declaración, no la prueba: el aislamiento lo confirma el ensayo. Si no podés comprobarlo, usá una contingencia.
4. Ensayá una pasada corta desde el punto de inicio. Verificá que el build alcance el ambiente elegido, que la cuenta esté en el estado esperado y que la pantalla muestre el resultado. Si el ensayo consume o modifica el estado, definí cómo reiniciar o qué cuenta alternativa usar antes de ejecutarlo.
5. Anotá qué quedó **verificado en prueba**, qué depende de un **fixture aislado**, qué tiene **evidencia previa** y qué sigue **pendiente**. Toda captura debe corresponder al caso y excluir información privada. Prepará una contingencia para el paso más frágil.
6. Dejá el plan por escrito copiando [`assets/demo-plan-template.md`](assets/demo-plan-template.md) y verificalo con `python3 -B -I scripts/check_demo_plan.py <plan.md>`: sale con 1 y lista cada campo vacío, permisos sin comprobar, estado inválido, evidencia sin fecha o versión, fixture sin `Simula`, `Cubre` o `Aislamiento`, contingencia faltante o apertura fuera de 30–60 segundos. Un fixture incompleto queda fuera de «En vivo». Corregí lo que informe antes de anunciar el vivo, y mostrá en vivo solo lo que el resumen lista como «En vivo». Si no hay Python, revisá esos mismos puntos a mano y decí que la verificación quedó pendiente.

## Mostrar y cerrar

Abrí en 30–60 segundos. Explicá el problema, el resultado que verá la persona y qué opciones tiene si el recorrido se desvía. Indicá el ambiente y cualquier simulación o diferencia respecto de la evidencia previa.

Mostrá los recorridos confirmados por el ensayo. Explicá cada resultado antes de seguir. Si falla el vivo, usá el reintento o salida disponible; como alternativa, mostrá evidencia previa identificada o explicá el comportamiento esperado y dejalo pendiente. Para mostrar errores técnicos, usá un caso aislado o evidencia previa. Evitá provocar fallas en servicios compartidos.

Cerrá con lo observado, lo pendiente y la decisión de UX o producto que necesite seguimiento.
