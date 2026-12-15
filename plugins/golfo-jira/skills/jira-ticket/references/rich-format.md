# Formato enriquecido de las descripciones

Leer antes de escribir o editar cualquier descripción en Jira. Define en qué formato se escribe, qué elemento de Jira se usa para cada papel y cómo se edita una descripción existente sin romper lo ajeno. Qué secciones lleva cada nivel vive en [`ticket-templates.md`](ticket-templates.md).

El objetivo es que el ticket se entienda de un vistazo: un ✅ o un 🚫 se ve antes de leer una palabra, un lozenge de color dice el estado sin leer la fila, y el detalle largo queda plegado para que no tape lo importante.

## Fuente única: Markdown enriquecido

Toda descripción nueva se redacta una sola vez, en Markdown con estas extensiones. El helper la convierte al formato que acepte Jira.

| Elemento de Jira | Cómo se escribe |
|---|---|
| Heading, negrita, cursiva, código, link | Markdown común |
| Lista y lista anidada | `- item` y sub-items con 2 espacios; `1.` para numeradas |
| Tabla | Tabla GFM |
| Divisor | `---` |
| Cita | `> texto` |
| Panel | `> [!INFO]`, `> [!NOTE]`, `> [!SUCCESS]`, `> [!WARNING]` o `> [!ERROR]`, con título opcional en la misma línea y el contenido en las líneas `>` siguientes |
| Decisión | `> [!DECISION]` y una línea `> - <decisión>` por cada una |
| Expand | `<details><summary>Título</summary>`, línea en blanco, contenido, línea en blanco y `</details>`. Para el segundo nivel, incluir un bloque dentro del otro |
| Status (lozenge) | `{status:<color>:<texto>}`; colores `neutral`, `blue`, `green`, `yellow`, `red`, `purple` |
| Fecha | `{date:YYYY-MM-DD}` |

## Modo de escritura

Jira guarda las descripciones en ADF (Atlassian Document Format). Paneles, lozenges, expand, decisiones y fechas solo existen ahí: el Markdown que convierte la integración no los genera. Por eso el modo se decide una vez por ejecución, mirando el schema real de las herramientas de escritura de Jira (`createJiraIssue`, `editJiraIssue`):

| Modo | Cuándo | Cómo se escribe |
|---|---|---|
| **Enriquecido** (preferido) | El parámetro de formato de la descripción (`contentFormat`) admite `adf` y el helper se puede ejecutar | `jira-ticket.py adf` (Markdown enriquecido por stdin) devuelve el documento ADF; enviarlo como `description` con `contentFormat: "adf"` |
| **Markdown** (respaldo) | La herramienta no admite `adf`, o el helper no se puede ejecutar | `jira-ticket.py plain` (mismo Markdown enriquecido por stdin) devuelve Markdown sin elementos exclusivos de ADF; enviarlo con `contentFormat: "markdown"` |

- Leer en el mismo formato en que se escribe: en modo enriquecido, pedir la descripción en ADF (el parámetro de formato de respuesta de `getJiraIssue`, si existe) y pasar ese documento tal cual al helper. Leer en Markdown y reescribir ese texto borra paneles, lozenges y expands que ya estaban.
- Si Jira rechaza el documento ADF por un nodo, quitar ese elemento según la columna `Respaldo` de la tabla siguiente y reintentar una sola vez. Si vuelve a fallar, pasar a modo Markdown para esa ejecución e informarlo.
- En modo Markdown, releer después de escribir: si la tabla de pasos de una subtarea quedó aplanada como texto, reescribir la sección como lista anidada con `tracking --list` (ver `ticket-templates.md`), pasando todos sus pasos con su `state` y su `note`.
- Informar el modo usado en la respuesta final solo cuando fue el de respaldo, con el motivo en una línea.

## Un elemento por papel

Cada elemento tiene un único uso. Mezclarlos o usarlos de adorno le quita valor a la señal.

| Papel | Elemento | Respaldo en modo Markdown |
|---|---|---|
| Pasos de una subtarea (solo en la subtarea; épicas y Stories no llevan tabla de estados) | Tabla `## Pasos` con emoji y lozenge de estado, y la leyenda `Progreso` | Tabla GFM; si no renderiza, lista anidada con emoji |
| Estado de un paso | Emoji más lozenge con el nombre del estado: ⬜ Pendiente `neutral`, 🔄 En curso `blue`, ✅ Hecho `green`, 🚫 Bloqueado `red` | Emoji y nombre del estado como texto |
| El ticket está frenado | Panel `ERROR` arriba de todo, en su sección `## Bloqueo` | Cita `> 🚫 **Bloqueado**` |
| Algo que el lector debe saber antes de actuar (dependencia, ventana de despliegue, riesgo) | Panel `WARNING` dentro de la sección que afecta | Cita `> ⚠️ **<título>**` |
| Contexto útil que no cambia la acción | Panel `INFO` | Cita `> ℹ️ **<título>**` |
| Decisión tomada y su motivo | Decisión (`[!DECISION]`) | Cita `> 🧭 **Decisiones**` con una viñeta por decisión |
| Detalle de un punto (áreas de código, cobertura) | Expand propio del punto: su título es la versión simple del punto y su contenido el detalle, sin links (ver `Resumen y detalle`) | Título en negrita y el contenido debajo |
| Cita textual del pedido o de una persona | Cita | Cita |
| Fecha comprometida dentro del texto | Fecha (`{date:}`) | Fecha `YYYY-MM-DD` como texto |
| Lo que entra y lo que no | Lista con ✅ y ❌ al inicio de cada línea | Igual |
| Separar el relato de los pasos | Divisor; lo agrega `tracking --create`, no se escribe a mano | Sin divisor |

Reglas de uso:

- **Emoji primero.** En cualquier lista o celda que exprese un estado o un sí/no, el emoji va al inicio: ✅ hecho o incluido, ❌ no o fuera de alcance, ⬜ pendiente, 🔄 en curso, 🚫 bloqueado, ⚠️ atención, ➖ no aplica. El emoji es texto y se ve igual en web, mobile y notificaciones; el lozenge suma color donde se renderiza.
- **Tabla o lista anidada.** Para seguir varios ítems con tres o más datos cada uno, tabla. Si la tabla no es posible, lista anidada: una línea con emoji y nombre del ítem, y un sub-item `Campo: valor` por dato. No comprimir varios datos en una sola línea separada por símbolos.
- **Como máximo dos paneles por ticket.** Si todo está resaltado, nada lo está. Un panel lleva 1–3 líneas.
- **El expand no esconde lo necesario.** Problema, solución, criterios y pasos quedan a la vista; se pliega lo que solo consulta quien implementa o revisa.
- **Enlazá cada recurso donde lo nombrás.** Si mencionás un PR, ticket o archivo en un panel, en el resumen o en el título de una sección, poné el link ahí mismo. Por ejemplo, en un panel escribí `Fix en el [PR #358](https://github.com/acme/api/pull/358)`.
- **Links fuera del expand.** Jira no vuelve clickeable un link dentro de un expand: ningún link (PR, issue, doc, URL suelta) va dentro de `<details>`, incluido su título, en ninguno de los dos niveles. Si el detalle necesita un link, el link va fuera del bloque, en el párrafo de la sección, y el expand nombra el recurso como texto (`acme/api#88`, `ACME-30`). `jira-ticket.py adf` rechaza un expand con links y nombra el expand y el link. Una URL escrita como código (`` `https://…` `` o dentro de un bloque de código) es un literal, no un link, y puede quedar dentro del expand.
- **Las fechas de los campos no se repiten.** Fecha de inicio, Due date y sprint viven en sus campos; `{date:}` es para fechas que solo existen en el texto (hasta cuándo dura un bloqueo, un hito intermedio).
- **Solo con evidencia.** Un panel de bloqueo, una decisión o una fecha se escriben cuando el pedido, el diff o Jira los aportan. No se inventan para completar el template.

## Resumen y detalle

Lo que el lector puede necesitar en dos niveles se escribe así:

1. **Resumen visible.** Una o dos líneas de alto nivel, sin plegar, que se leen sin abrir nada. Es lo primero de cada sección.
2. **Detalle plegado, por punto.** Cada punto con detalle tiene su propio expand. El título del expand es la versión simple del punto (qué es, en una línea) y el contenido, el detalle (bullets, áreas, pasos, cobertura).

```markdown
## Solución
El backend calcula las tarifas para las versiones nuevas de la app.

<details><summary>Cálculo de tarifas en el backend</summary>

- Áreas: `pricing/`, `checkout/`
- El endpoint devuelve el total ya calculado.

</details>

<details><summary>Compatibilidad con la app vieja</summary>

- La versión 5.2 y anteriores siguen calculando en el cliente.

</details>
```

Reglas de uso:

- **Un expand por punto.** Si un subpunto tiene detalle propio, usá un segundo nivel de `<details>`. El helper lo convierte en [`nestedExpand`](https://developer.atlassian.com/cloud/jira/platform/apis/document/nodes/nestedExpand/).
- **En el segundo nivel, solo párrafos y títulos.** Dejá listas, bloques de código y tablas en el primer nivel. `jira-ticket.py adf` rechaza esos bloques en el segundo nivel y cualquier tercer nivel, e indica el título del expand afectado.
- **Sin detalle, sin expand.** Un punto que no tiene más que decir queda como línea simple. No se pliega para completar el formato.
- **El título es la versión simple.** Una línea que diga qué es el punto. Nunca un título genérico como «Detalle».
- **Los links van en el texto visible.** Ver `Links fuera del expand`.

## Qué no se usa

| Elemento | Motivo |
|---|---|
| Lista de tareas con casillas (`- [ ]`, action items) | El trabajo son issues hijos reales; una casilla no tiene estado, responsable ni historial |
| Mención (`@persona`) | Notifica a la persona; el responsable vive en el campo del issue |
| Smart link con estado en vivo | El panel de hijos de Jira ya muestra el estado; en notificaciones y exports queda como URL |
| Mermaid | Jira Cloud no lo renderiza sin una app del Marketplace |
| Bloques sincronizados, listas de Confluence, layouts en columnas | Son de Confluence o dependen de contenido que vive fuera del ticket |
| Colores de texto o de fondo de celda | El color con significado lo dan el lozenge y el panel |

## Editar una descripción existente

Nunca se recompila la descripción entera: eso pierde nodos que escribió una persona (imágenes, menciones, texto con otro formato). Se cambia solo la sección pedida, sobre la descripción releída:

| Cambio | Comando |
|---|---|
| Pasos de una subtarea | `jira-ticket.py tracking [--create] [--list]`, con `{"description": <releída>, "steps": [...]}` por stdin |
| Reescribir, crear o quitar una sección | `jira-ticket.py section --heading "<texto del heading>" [--before "<heading>"]`, con `{"description": <releída>, "markdown": "<contenido en Markdown enriquecido, sin el heading>"}` por stdin; `markdown` vacío quita la sección |

- `description` es el documento ADF en modo enriquecido o el texto en modo Markdown; el helper devuelve el mismo tipo en `description` y `changed: false` cuando no hay nada que escribir.
- Una sección va de su heading de nivel 2 hasta el siguiente heading de nivel 1 o 2. Todo lo que está fuera queda idéntico.
- En modo Markdown, pasar por `plain` el contenido de `markdown` antes de enviarlo a `section`.
- Contenido sin headings, o un cambio dentro de un párrafo ajeno: editar a mano el nodo o la línea mínima y dejar el resto igual.
- La concurrencia de la escritura (relectura, `version` y único retry) sigue `Concurrencia de descripción padre` en [`pr-traceability.md`](pr-traceability.md).
