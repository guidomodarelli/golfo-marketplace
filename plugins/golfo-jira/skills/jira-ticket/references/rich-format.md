# Formato enriquecido de descripciones y comentarios

Leer antes de escribir o editar cualquier descripción o comentario en Jira. Define en qué formato se escribe, qué elemento de Jira se usa para cada papel y cómo se edita una descripción existente sin romper lo ajeno. Qué secciones lleva cada nivel vive en [`ticket-templates.md`](ticket-templates.md).

El objetivo es que el ticket se entienda de un vistazo: un ✅ o un 🚫 se ve antes de leer una palabra, un lozenge de color dice el estado sin leer la fila, y el detalle largo queda plegado para que no tape lo importante.

## Fuente única: Markdown enriquecido

Cada cuerpo nuevo se redacta una sola vez, en Markdown con estas extensiones. El helper la convierte al formato que acepte Jira.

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

Elegir por operación según el schema real de cada herramienta (`createJiraIssue`, `editJiraIssue` o la de comentarios). Usar la primera fila compatible y enviar el resultado en el campo de descripción o cuerpo que declare.

| Modo | Cuándo | Cómo se escribe |
|---|---|---|
| **ADF** | Admite `adf` | `jira-ticket.py adf` y `contentFormat: "adf"` |
| **HTML** | Admite `html` pero no `adf` | `jira-ticket.py html` y `contentFormat: "html"`. Jira convierte el HTML en ADF |
| **Markdown** (respaldo) | Solo admite Markdown | `jira-ticket.py plain` y `contentFormat: "markdown"` |

- Leer en el mismo formato antes de editar y después de escribir. En HTML pedir `responseContentFormat: "html"`, en ADF pedir `responseContentFormat: "adf"` si existe. Verificar los elementos y el contenido preservado. Si la lectura pierde información, detener la edición.
- Si falta el helper o falla la validación, informar el motivo y corregir antes de escribir. Si Jira rechaza un elemento nuevo, usar su respaldo y reintentar una vez en el mismo formato. Si falla, informar el error sin degradar el cuerpo a Markdown.
- En modo Markdown, releer después de escribir: si la tabla de pasos de una subtarea quedó aplanada como texto, reescribir la sección como lista anidada con `tracking --list` (ver `ticket-templates.md`), pasando todos sus pasos con su `state` y su `note`.
- Informar el modo usado en la respuesta final solo cuando fue el de respaldo, con el motivo en una línea.

## Comentarios

- Publicar o editar solo si el pedido lo indica expresamente. Elegir el modo con la herramienta de comentarios (`addCommentToJiraIssue` o `addOrEditJiraIssueComment` según el conector), independientemente del formato de la descripción. Confirmar que admite la operación solicitada.
- El autor es la cuenta que escribe. Editar solo comentarios propios, por ID. Si la autoría no coincide o no hay edición disponible, avisar y detenerse sin publicar otro comentario.
- La edición reemplaza el cuerpo entero. Releer el comentario en el formato elegido justo antes de escribir. Compilar solo el fragmento pedido, integrarlo en el cuerpo original y conservar media, menciones, atributos como `data-local-id` y demás nodos ajenos. Ante cambios concurrentes, reaplicar sobre la última lectura si es inequívoco. Si hay conflicto, detenerse.
- Para editar texto simple de un párrafo, ejecutar `jira-ticket.py comment` (ADF) o `jira-ticket.py comment --html` (HTML) con `{"body": <cuerpo original>, "target": <texto único>, "markdown": <reemplazo enriquecido en un párrafo>}` por stdin. El helper compila e integra los hijos del párrafo y valida el resultado. Enviar el `body` devuelto solo si `changed` es verdadero. Si el texto es ambiguo o tiene marcas, detenerse y precisar el fragmento. Para otros cuerpos completos, verificar antes del envío con `validate-body` (ADF) o `validate-body --html` (HTML).
- Verificar en el cuerpo final el mismo máximo de dos paneles por comentario y los enlaces fuera de ambos niveles de expand. Releer por ID y comprobar el resultado.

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
- **Links fuera del expand.** Jira no vuelve clickeable un link dentro de un expand: ningún link (PR, issue, doc, URL suelta) va dentro de `<details>`, incluido su título, en ninguno de los dos niveles. Si el detalle necesita un link, el link va fuera del bloque, en el párrafo de la sección, y el expand nombra el recurso como texto (`acme/api#88`, `ACME-30`). Tanto `adf` como `html` rechazan un expand con links y nombra el expand y el link. Una URL escrita como código (`` `https://…` `` o dentro de un bloque de código) es un literal, no un link, y puede quedar dentro del expand.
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
- **En el segundo nivel, solo párrafos y títulos.** Dejá listas, bloques de código y tablas en el primer nivel. Tanto `adf` como `html` rechazan esos bloques en el segundo nivel y cualquier tercer nivel, e indican el título del expand afectado.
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

En HTML, agregar `--html` a `section` y `tracking` y pasar la descripción HTML releída sin modificar. El helper conserva el HTML externo a la sección o a las celdas y progreso editados. Ante HTML incompleto o una estructura no reconocida, detenerse.

| Cambio | Comando |
|---|---|
| Pasos de una subtarea | `jira-ticket.py tracking [--create] [--list]`, con `{"description": <releída>, "steps": [...]}` por stdin |
| Reescribir, crear o quitar una sección | `jira-ticket.py section --heading "<texto del heading>" [--before "<heading>"]`, con `{"description": <releída>, "markdown": "<contenido en Markdown enriquecido, sin el heading>"}` por stdin; `markdown` vacío quita la sección |

- `description` es el documento ADF o el texto en modo HTML o Markdown; el helper devuelve el mismo tipo en `description` y `changed: false` cuando no hay nada que escribir.
- Una sección va de su heading de nivel 2 hasta el siguiente heading de nivel 1 o 2. Todo lo que está fuera queda idéntico.
- En modo Markdown, pasar por `plain` el contenido de `markdown` antes de enviarlo a `section`.
- Contenido sin headings, o un cambio dentro de un párrafo ajeno: editar a mano el nodo o la línea mínima y dejar el resto igual.
- La concurrencia de la escritura (relectura, `version` y único retry) sigue `Concurrencia de descripción padre` en [`pr-traceability.md`](pr-traceability.md).
