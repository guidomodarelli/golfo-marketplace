---
name: explain-in-layers
description: >-
  Crea o simplifica guías, manuales, diagramas y comparativas para entender de un vistazo y ampliar por tema.
  Usar con /explain-in-layers o al pedir una explicación de menos a más, un flujo visual con detalle opcional o
  un documento que ayude a decidir qué elegir. Resalta puntajes, precios y estados en toda la pieza.
  Recomienda una acción cuando hay una decisión. No aplica a implementar un acordeón en una app ni a transcribir o traducir literalmente.
license: MIT
metadata:
  version: "1.0.0"
  author: "Guido Modarelli"
  category: "communication"
  tags: "decisiones, comparativas, manuales, diagramas, lectura progresiva"
  command: "/explain-in-layers"
---

# Explicar de menos a más

Entregá la explicación en el formato pedido. Si ya hay un documento, trabajá sobre él y respetá sus componentes y enlaces útiles. Si alcanza una frase, terminá ahí. Para un destinatario externo entregá solo la pieza solicitada. Omití notas internas y comentarios sobre lo que excluiste.

## Qué ve primero el lector

Identificá a quién va dirigido y qué debería poder decidir, hacer o entender al cerrar el documento. Abrí con esa respuesta en lenguaje del lector. Dejá a la vista el motivo determinante, el próximo paso y cualquier condición que cambie la decisión o vuelva riesgosa la acción. Evitá anteponer un índice largo o una lista de herramientas.

- **Elegir.** Tomá posición con el criterio de abajo. Separá la recomendación interna de lo que está autorizado para presentar a terceros.
- **Hacer.** Mostrá el resultado, el recorrido mínimo y cómo se reconoce el éxito. Ubicá las advertencias antes del paso afectado. Reservá las excepciones y la solución de problemas para quien las necesita.
- **Entender.** Mostrá la relación clave. Una secuencia se lee con flechas, una bifurcación con condiciones en cada salida y una comparación de valores en una tabla breve. Conservá el sentido de las flechas y los responsables. Si la consigna pide solo el diagrama, entregá solo eso.

## Si hay que elegir

1. Anclá la elección en el objetivo, el punto de partida, el presupuesto y el plazo conocidos. Compará las opciones con los mismos criterios y restricciones. Considerá aprovechar lo existente o esperar cuando tenga sentido.
2. Recomendá **una** acción y explicá con qué fuerza. Por defecto usá un entero de 1 a 10 para la conveniencia en ese contexto. Explicá qué suma y qué resta, con criterios comparables. Respetá las notas y la escala dadas, o el pedido de omitirlas. Distinguí juicio de medición, evitá porcentajes de éxito inventados y dejá sin puntuar lo que no tenga sustento. Si faltan bases para elegir, precisá la prueba que resolvería la duda.
3. Al primer vistazo sumá como máximo dos alternativas reales, cada una con la condición concreta que la haría preferible. Si varias herramientas se complementan, mostralas como pasos de una ruta. No rellenes un podio. Un procedimiento sin elección no necesita notas.
4. **Qué me haría cambiar de idea.** Junto a la elección poné la condición observable que la invalida y qué harías en ese caso. Separá el **grado de recomendación** del **respaldo**. Por ejemplo, «probado con una muestra» y «documentado, pendiente de prueba» pueden tener la misma nota. No hagas pasar una demo por una integración comprobada.
5. Conservá en el detalle ventajas, límites, cálculos y fuentes de lo que ayuda a decidir. Aplicá los filtros del usuario al documento completo, incluidos anexos, tablas y desplegables. Si pide solo opciones recomendadas, dejá los descartes fuera del archivo y explicá en el chat solo los relevantes. Con un corte de «más de 5/10», el 5 también queda fuera. Si ninguna pasa, recomendá esperar o hacer una prueba, sin subir puntajes para llenar lugares. Si pide un inventario completo, preservalo en una referencia aparte respetando los filtros que haya indicado.

## Dar jerarquía visual a todo el documento

Recorré también tablas, ejemplos, anexos y desplegables. Detectá qué datos se buscan a simple vista y aplicá un estilo coherente a **cada aparición** según su función. Usá una versión compacta en prosa o tablas. Respetá la identidad del documento. En HTML, adaptá los componentes útiles del [ejemplo autónomo](assets/decision.html). Sustituí sus datos ficticios. En texto plano, separá las líneas y usá etiquetas breves.

| Si encontrás | Cómo facilitar la lectura |
| --- | --- |
| Puntajes | Resaltá cifra y escala junto a la opción. Una barra proporcional ayuda a comparar. Separá evidencia y recomendación. |
| Precios | Alineá las cifras con la moneda y la unidad. Identificá abono, pago único o consumo y qué queda afuera. Distinguí importes verificados, supuestos y montos pendientes. Conservá los decimales significativos. |
| Estados y condiciones | Etiqueta textual y señal visual consistente. Mostrá el criterio para avanzar o frenar al lado de la acción. |
| Cantidades, fechas o duración | Uní el dato a su unidad. Usá una línea de tiempo para hitos, una secuencia numerada para pasos o una relación visual para comparar magnitudes equivalentes. |

Dales más peso a los datos que cambian la elección. Evitá depender del color, repetir una tabla como gráfico o decorar cada párrafo con una tarjeta.

## Cómo ampliar

Al segundo vistazo agregá un ejemplo o un diagrama solo cuando ahorre lectura. No dupliques lo mismo en gráfico y párrafo. Dejá el fundamento técnico, las variantes y la evidencia detrás de títulos que anticipen la pregunta que resuelven.

- En HTML, preferí el desplegable accesible existente o `<details>` con `<summary>` descriptivo. Mantené el detalle opcional cerrado al inicio. Evitá anidar aperturas para llegar a un dato necesario.
- En texto, correo o impresión, usá subtítulos y un anexo después de la respuesta. Conservá las fuentes junto al dato que respaldan. Si el formato no admite interacción, el contenido sigue siendo legible.

**Probá el resultado.** Leé solo lo que queda visible al principio. ¿Se entiende qué hacer, por qué y cuándo cambiaría? Abrí el detalle y contrastá datos, matices y exclusiones con el original. En un documento interactivo recorré una decisión con teclado y en pantalla angosta. Contrastá cada cifra con su fuente. Verificá la proporción de las escalas y buscá puntajes o precios que hayan quedado sin formato, moneda o unidad. Revisá la salida impresa cuando se entregue en ese formato.
