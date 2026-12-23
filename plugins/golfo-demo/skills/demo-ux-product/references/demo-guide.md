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

En un documento separado del deck técnico, mostrá qué cambia para la persona, el recorrido con capturas reales del build ensayado (con su origen), los casos de éxito y de error, y las decisiones que se piden. Si anotás las capturas, seguí la guía para [numerar los controles](../../demo-tech-deck/references/components.md#numerar-los-controles). La audiencia no es técnica: nunca muestres código, pruebas automáticas, endpoints, nombres de clases ni códigos de error. Los endpoints, los pedidos y las respuestas HTTP pertenecen al deck técnico de `demo-tech-deck`, que es otro documento con otra audiencia.

**Es la introducción, no la demo.** La presentación dura un par de minutos y prepara a la audiencia: qué problema hay, qué va a salir bien y qué puede fallar. El flujo completo se muestra después, en el emulador o el dispositivo, y no va en las slides. Por eso cada caso lleva una o dos pantallas, la que lo causa y la que recibe la persona, sin los pasos intermedios. El cierre da el pase al vivo: dice que ahora se ve funcionando y en qué conviene fijarse. Las decisiones pendientes se conversan después del vivo. Si no habrá vivo, el cierre plantea la decisión.

Generá un único HTML sin conexión con [product_slides.py](../scripts/product_slides.py) y su [plantilla](../assets/product-slides.html). El generador incorpora el [sistema visual compartido](../../../assets/) con las otras presentaciones del plugin. Conservá su tipografía, controles al pie, marco de captura y pasos numerados. Todas las diapositivas, incluida la apertura y el cierre, comparten un selector segmentado ES/PT en la esquina superior derecha. Arranca en español y conserva la elección al navegar. Redactá en español y portugués de Brasil cada título, explicación, origen y texto alternativo. Conservá nombres propios, fechas y versiones. Las capturas originales conservan su idioma.

Dedicá una diapositiva a cada caso del plan, tanto de **éxito** como de **error**. Buscá primero una captura autorizada y sin datos privados del resultado exacto. Si falta, tomala en el ensayo autorizado o extraé un fotograma de una grabación válida del mismo caso cuando sea posible. Mostrá la confirmación en el éxito y el aviso y la recuperación en el error. Identificá el origen con fecha o versión y distinguí prueba, simulación y evidencia previa. Si no hay imagen segura y representativa, explicá el motivo en ambos idiomas y mantené el estado del plan. No inventes una captura ni reutilices la de otro resultado.

La transición es una sola y no se configura. Entre dos escenas de la app, el teléfono queda quieto y cambia solo su pantalla, en 600 ms. Entre la apertura, el tablero, los casos y el cierre, la cámara pasa de costado y el teléfono viaja de un lugar al otro: como cambia toda la escena, tarda 1200 ms, para que se pueda seguir con la vista. En una demo con decisiones y sin tablero, el resultado se abre acercándose al punto que se tocó. Avanzar o volver a mitad de camino sigue desde donde está la imagen. No agregues otras animaciones: la variedad se ve improvisada y distrae del producto. Una apertura o un cierre sin imagen ocupa toda la pantalla con una sola frase.

### Tablero de casos

Para que la audiencia sepa qué esperar, poné después de la apertura una slide `"kind": "cases"` con `title` y `body`. Se arma sola con las slides `success` y `error` que siguen: las agrupa en «Sale bien» y «Puede fallar», con la pantalla de cada resultado. Al tocar una, esa miniatura viaja y crece hasta ser el teléfono del caso. El tablero es el centro de la demo. «Siguiente» cuenta seguidos los casos que salen bien, vuelve al tablero, cuenta los que fallan y vuelve antes del cierre. El teléfono viaja solo al entrar y salir de cada grupo: entre dos casos queda quieto y la pantalla nueva sube desde abajo, mientras que dentro de un caso entra de costado. El tablero marca con «Visto» lo contado y con «Sigue» lo que viene. «Anterior» recorre el mismo camino al revés, y `Inicio` y `Fin` van a la primera y a la última escena. También podés tocar los casos en otro orden o volver con «Casos» desde cualquier escena.

Cada caso es su resultado y, antes, los `step` que llevan a él. Usá un `step` con la pantalla inicial y un `point` sobre el control que se toca, así se ve la causa y después el efecto. En el resultado, `mode` anticipa cómo se muestra: `live` (en vivo), `simulated` (simulado), `recorded` (grabado) o `pending` (pendiente). Tiene que coincidir con el estado del recorrido en el plan ensayado.

El tablero exige al menos un caso de éxito y uno de error. Con hasta tres por grupo, cada uno se ve con su pantalla grande. Con más, el tablero pasa solo a una lista compacta con miniaturas, de hasta diez por grupo. En una feature grande, contá en la presentación los casos que cambian una decisión: el tablero muestra que el resto existe y permite abrirlo si preguntan. Con más de diez por grupo, dividí la demo por parte de la feature, con un HTML y un tablero para cada una.

Para ver una app Android con dos casos que salen bien y dos que fallan, corré `python3 -B -I examples/offline_demo.py demo.html` desde el directorio de la skill. Sus capturas son sintéticas.

### Recorrido interactivo sin red

Arrancá con una decisión de la persona que revele qué cambia. Modelá los caminos de éxito y de error con `choices`. Cuando exista una recuperación, dejá que se pruebe desde el error. Cerrá con el pase al vivo o, si no lo hay, con la decisión de producto que se quiere discutir. La vista de cierre permite volver a los casos visitados. Conservá las flechas como alternativa para exponer en orden y «Explorar» para saltar de caso.

Cada opción lleva un destino `target` (posición desde 1 en la lista final) y etiquetas de acción en ambos idiomas. Si el control aparece en la captura, agregá `point` con su centro horizontal y vertical como fracción del ancho y alto desde la esquina superior izquierda. Ubicalo sobre el control, sin tapar su texto. Se ve como la yema de un dedo: al avanzar se hunde, deja una onda y recién ahí cambia la pantalla, así se entiende qué la causó. El punto, el botón de texto y la flecha hacen lo mismo. Con varios puntos en una escena, cada uno lleva el número de su opción. Si no hay control visible, usá solo el botón. No inventes acciones de la app. Diferenciá las opciones para explorar la demo, las simulaciones y los resultados observados. Los clics cambian de escena localmente, nunca operan sobre la cuenta.

El HTML incluye CSS, JavaScript, capturas y navegación. Entregá un archivo `.html` que pueda abrirse solo en Grid. Sin CDN, fuentes remotas, imports de red, analítica ni API. Si en otra presentación hace falta una librería, empaquetala dentro del HTML o de la carpeta completa que entregues. En la versión de archivo único, incrustala. Grid debe permitir JavaScript local. No dependas de almacenamiento, permisos del marco padre ni pantalla completa.

Probá el recorrido con la red bloqueada en un iframe con `sandbox="allow-scripts"`. Verificá cero pedidos externos, éxito, error y recuperación, mapa, vuelta por el historial real y reinicio. Usá también teclado y movimiento reducido. Las transiciones deben orientar sin demorar la interacción. Corré `python3 -B -I ../../tools/check_presentation.py demo.html` y, desde un proyecto con `playwright-core`, `node ../../tools/check_stage.mjs demo.html`: revisan contenido incrustado, desbordes a 1280 × 720, contraste, foco, navegación rápida, viajes interrumpidos y movimiento reducido. Si una prueba no se pudo hacer, dejala identificada en la entrega.

Desde el directorio de la skill, prepará los datos con este patrón de Python 3.9+. Usá rutas locales a PNG o JPEG saneados, sin metadatos privados. El HTML incorpora el archivo completo. Reemplazá el ejemplo por el contenido de la demo.

```python
from pathlib import Path
from scripts.product_slides import render

slides = [
    {
        "kind": "intro", "image": "horarios.png",
        "es": {"title": "Elegí un horario", "body": "Probá ambos caminos.",
               "alt": "Horarios de las 10:30 y las 11:00", "source": "Ensayo · 1.4.2"},
        "pt-BR": {"title": "Escolha um horário", "body": "Teste os dois caminhos.",
                  "alt": "Horários das 10h30 e das 11h", "source": "Ensaio · 1.4.2"},
        "choices": [
            {"target": 2, "es": "Reservar 10:30", "pt-BR": "Reservar 10h30", "point": [0.8, 0.5]},
            {"target": 3, "es": "Reservar 11:00", "pt-BR": "Reservar 11h", "point": [0.8, 0.7]},
        ],
    },
    {
        "kind": "success", "image": "confirmacion.png",
        "es": {"title": "Turno reservado", "body": "El jueves a las 10:30 figura reservado.", "action": "Podés verlo en tu agenda.",
               "alt": "Confirmación del jueves a las 10:30", "source": "Ensayo · 1.4.2"},
        "pt-BR": {"title": "Horário reservado", "body": "Quinta às 10h30 aparece como reservado.", "action": "Confira na sua agenda.",
                  "alt": "Confirmação de quinta às 10h30", "source": "Ensaio · 1.4.2"},
    },
    {
        "kind": "error",
        "choices": [{"target": 1, "es": "Volver a horarios", "pt-BR": "Voltar aos horários"}],
        "es": {"title": "Horario ocupado", "body": "Pendiente de ensayo. Se espera poder elegir otro.",
               "reason": "La única grabación contiene datos personales."},
        "pt-BR": {"title": "Horário indisponível", "body": "Ensaio pendente. Esperamos poder escolher outro.",
                  "reason": "A única gravação contém dados pessoais."},
    },
]
Path("demo.html").write_text(render(slides, brand="Turnos", accent="#0F766E"), encoding="utf-8")
```

El lado del teléfono también informa: a la izquierda en los casos que salen bien y a la derecha en los que fallan. Queda quieto dentro de cada caso y cruza al pasar de un grupo al otro, así que ordená juntos los de cada grupo.

`accent` es el color de la app o de la marca. La apertura y el cierre muestran solos la pantalla del primer resultado y la del último que se vio, sin que agregues una imagen.

Para apertura, pasos y cierre usá `intro`, `step` y `closing` con `title` y `body` en ambos idiomas. En los casos, separá qué ve la persona (`body`) de lo que puede hacer (`action`, si corresponde, en ambos idiomas). Para cualquier slide con imagen agregá `image`, `alt` y `source` como en el éxito. Solo si falta la imagen de un caso, usá `reason` como en el error. Abrí el HTML sin red, alterná los idiomas en cada slide y comprobá legibilidad, correspondencia de las capturas y navegación. Si falta Python, entregá el guion bilingüe con las imágenes disponibles e indicá que el HTML queda pendiente.

## Guion breve

| Momento | Qué mostrar |
|---|---|
| Apertura | En 30–60 segundos, planteá el problema, los casos de éxito y de error, cómo se muestra cada uno y el resultado que se verá. |
| Pase al vivo | Si hay presentación, terminala diciendo en qué fijarse y pasá al emulador o al dispositivo. |
| Recorrido principal | En el emulador o el dispositivo, mostrá acción, respuesta y estado final. |
| Salida alternativa | Cuando sea relevante, mostrá cómo se recupera la persona o a qué flujo llega. |
| Falla técnica | Usá evidencia previa o un caso aislado. Indicá el reintento o la salida disponible. |
| Cierre | Resumí resultados observados y decisiones pendientes. |

## Ejemplo sintético

En una demo de reservas, el objetivo es que la audiencia vea cómo elegir y confirmar un horario. El operador abre el build de prueba con una cuenta sintética que tiene un turno disponible. La confirmación muestra el estado «Reservado». Si el turno se consume durante el ensayo, se repone el dato de prueba o se usa otra cuenta preparada.

Para mostrar un aviso de notificación, el equipo puede usar un fixture aislado de ese servicio mientras conserva el recorrido de reserva en prueba. Declará esa diferencia antes de mostrarla. En el plan, su evidencia dice `Simula: servicio de notificaciones; Cubre: demo-reservas-01, reserva confirmada; Aislamiento: ensayo 2026-12-10, demo-reservas-02 siguió recibiendo el servicio real`. Un fixture anotado solo como «Fixture preparado» no dice qué se simuló ni si quedó aislado, así que no entra en el vivo. Si el fixture no se puede aislar, mostrale a la audiencia una grabación anterior identificada por fecha y versión, o contá el comportamiento esperado y dejalo pendiente.
