# Ficha y guion de demo

## Ficha de preparación

Cada campo es una fila de la ficha de [`assets/demo-plan-template.md`](../assets/demo-plan-template.md); `scripts/check_demo_plan.py` comprueba que ninguno quede vacío.

| Campo | Qué registrar |
|---|---|
| Objetivo | Audiencia, decisión esperada y resultado visible que explica el cambio. |
| Operación | Quién maneja la demo, punto de inicio y tiempo disponible. |
| Build y ambiente | Versión que abrió el operador, destino que alcanzó y configuración relevante. |
| Cuenta de prueba | Identificador sintético, permisos, estado previo y forma de reiniciarlo. |
| Permisos | Si el recorrido pide sesión o un rol: qué se comprobó con la cuenta sintética en prueba y cuándo. Si no los usa, «No aplica» con el motivo. |
| Evidencia | Caso, resultado observado, versión o fecha y origen. Identificá simulaciones y diferencias. |
| Contingencia | Evidencia alternativa o salida para el paso más frágil. |

## Casos de la demo

Antes de ensayar, listá los casos que va a ver la audiencia, los de éxito y los de error, y ponelos en la sección «Casos» del plan. Cada caso nombra su recorrido, y el estado de ese recorrido dice cómo se muestra: en vivo, con evidencia previa o pendiente. Mostrá esa lista en la apertura: la audiencia sabe qué esperar, qué se simula y qué queda sin ver. Un error que no se puede provocar sin dañar un servicio compartido se cuenta con evidencia previa, con un caso aislado o con la explicación del comportamiento esperado, y se dice así.

## Deck para UX y Producto

En un documento separado del deck técnico, mostrá qué cambia para la persona, el recorrido con capturas reales del build ensayado (con su origen), los casos de éxito y de error, y las decisiones que se piden. Ubicá los números en el margen de la captura, al costado del control, y nunca sobre su texto, icono o valor. Si el control ocupa todo el ancho, usá el borde izquierdo y revisá el render antes de publicar. La audiencia no es técnica: nunca muestres código, pruebas automáticas, endpoints, nombres de clases ni códigos de error. Los endpoints, los pedidos y las respuestas HTTP pertenecen al deck técnico de `demo-tech-deck`, que es otro documento con otra audiencia.

## Guion breve

| Momento | Qué mostrar |
|---|---|
| Apertura | En 30–60 segundos, planteá el problema, los casos de éxito y de error, cómo se muestra cada uno y el resultado que se verá. |
| Recorrido principal | Mostrá acción, respuesta y estado final. |
| Salida alternativa | Cuando sea relevante, mostrá cómo se recupera la persona o a qué flujo llega. |
| Falla técnica | Usá evidencia previa o un caso aislado. Indicá el reintento o la salida disponible. |
| Cierre | Resumí resultados observados y decisiones pendientes. |

## Ejemplo sintético

En una demo de reservas, el objetivo es que la audiencia vea cómo elegir y confirmar un horario. El operador abre el build de prueba con una cuenta sintética que tiene un turno disponible. La confirmación muestra el estado «Reservado». Si el turno se consume durante el ensayo, se repone el dato de prueba o se usa otra cuenta preparada.

Para mostrar un aviso de notificación, el equipo puede usar un fixture aislado de ese servicio mientras conserva el recorrido de reserva en prueba. Declará esa diferencia antes de mostrarla. En el plan, su evidencia dice `Simula: servicio de notificaciones; Cubre: demo-reservas-01, reserva confirmada; Aislamiento: ensayo 2026-12-10, demo-reservas-02 siguió recibiendo el servicio real`. Un fixture anotado solo como «Fixture preparado» no dice qué se simuló ni si quedó aislado, así que no entra en el vivo. Si el fixture no se puede aislar, mostrale a la audiencia una grabación anterior identificada por fecha y versión, o contá el comportamiento esperado y dejalo pendiente.
