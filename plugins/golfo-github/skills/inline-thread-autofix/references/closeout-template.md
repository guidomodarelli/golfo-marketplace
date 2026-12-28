# Template de cierre

Usar después de fix validado y commit pusheado/verificado en head de PR. Elegir variante según destino recibido.

## Dónde va la respuesta: dentro del comentario original

La respuesta a un comentario inline, a un comentario general o a una review se agrega **en ese mismo comentario**, debajo del texto de su autor. No se publica un comentario nuevo ni se dejan links cruzados: quien lee ve el pedido y su resolución juntos.

Completar la variante de este archivo, guardarla en un archivo y publicarla con el script del plugin (`tools/answer-in-comment/answer-in-comment.sh`, dos niveles arriba de la carpeta de la skill):

```bash
bash ../../tools/answer-in-comment/answer-in-comment.sh --repo <owner>/<repo> --pr <n> \
  --comment <id> --kind inline|general|review --body-file <ruta>
```

El script relee el comentario, conserva el texto del autor, agrega la línea divisoria, el encabezado `### 📝 Respuesta` y la variante entre los marcadores `golfo-closeout:start` y `golfo-closeout:end`, edita (`PATCH`; `PUT` en una review) y relee para verificar. No agregar a mano el divisor, el encabezado ni los marcadores. Así queda publicado:

```text
<texto original del autor, sin cambios>

---

### 📝 Respuesta

✅ **Fix aplicado** en `abcdef1`, a pedido de @octocat.

#### 📋 Pedidos
…
```

- **Una sola respuesta, la vigente.** Volver a correrlo reemplaza el bloque: rehacer antes el análisis contra el head actual y no conservar la respuesta anterior como historial, porque quien lee necesita el estado de hoy. Para un pedido ya implementado, reutilizar su commit solo si sigue en el head.
- **Salida.** Imprime `mode=edited` o `mode=reply` y la URL. `mode=reply` es el fallback: GitHub no dejó editar (`403`, `404` o `422`) y el script publicó la misma respuesta aparte, en el thread si es inline o como comentario nuevo con link al original en los demás casos. Reportarlo; no publicar otra.
- **Falla (exit 1).** La edición no se pudo verificar: `CLOSEOUT_INCOMPLETE`. No resolver el thread, no ocultar el comentario y no cerrar la issue que dependa de esa respuesta. Correrlo otra vez es seguro.
- **Formato anterior.** El script quita solo el back-link `↪️ Respondido en…` del original. Si una corrida vieja dejó una respuesta propia aparte (marker `issuecomment:`, `answer:` o `declined:`, sin `golfo-closeout:reply-to:`, que identifica al fallback vigente), publicar la vigente en el original y ocultar esa respuesta vieja con `minimizeComment` y `classifier: OUTDATED`, sin borrarla.
- **Aviso al autor.** GitHub no notifica una edición como notifica una respuesta nueva. Por eso las variantes mencionan a la persona: `{{mencion_autor}}` es `@{{autor_login}}` (por ejemplo `@octocat`). Si el autor es un bot (`user.type == "Bot"` o login terminado en `[bot]`), va su login como texto, sin `@`, porque la mención puede disparar otra corrida suya. Si el comentario es del usuario autenticado, omitir la mención.

## Formato de las variantes

Todas comparten la misma estructura, para que se reconozcan de un vistazo:

1. Primera línea con emoji y estado en negrita.
2. Subencabezados `####` con emoji, uno por tema. Cuelgan del `### 📝 Respuesta` que pone el script.
3. Una línea si alcanza; una lista si son varios cambios, y sublistas para el detalle de cada uno.
4. `<details>` para lo que solo algunos van a abrir (evidencia larga, archivos tocados, comandos y resultados). Dejar una línea en blanco después de `<summary>` y antes de `</details>`, o GitHub no renderiza el Markdown de adentro. Lo que hace falta para entender la respuesta, incluido un pedido pendiente, queda siempre a la vista.
5. Marker al final. Sin firma, pie `<sub>` ni emoji de robot.

Omitir entera la sección que no tenga contenido.

## Comentario inline

```markdown
✅ **Resuelto** en [`{{sha_corto}}`]({{commit_url}}), a pedido de {{mencion_autor}}.

#### 🔧 Qué cambió

- {{cambio_y_efecto_observable}}
  - {{detalle_si_aporta}}

<details>
<summary>🧪 Validación y archivos</summary>

- {{comando_o_test}}: {{resultado}}
- `{{path}}`

</details>

<!-- inline-thread-autofix: comment:{{comment_id}} -->
```

Usar `Resuelto` solo si después `resolveReviewThread` confirma `isResolved: true`. El marker `comment:{{comment_id}}` va siempre, haya o no issue: es la señal que el fast path usa para reconocer el closeout en una invocación posterior. Usar el SHA de `implementation_pr`, aunque `source_pr` sea otro PR. Si existe issue asociada, agregar `Issue asociada: [{{owner}}/{{repo}}#{{issue_number}}]({{issue_url}})` antes del marker; con `issue: none`, omitir esa línea: respuesta y resolución del thread completan el closeout.

## Comentario inline eliminado

Usar esta variante cuando el comentario original devuelve `404` o no aparece tras refrescar comentarios y threads, y el fix/head remoto están verificados:

```markdown
ℹ️ **Closeout realizado sin reply**

El comentario inline original fue eliminado o ya no está disponible.

### 🔧 Qué cambió
> {{resumen_de_una_linea}}

- Commit: [`{{sha_corto}}`]({{commit_url}})
- Reply `Resuelto`: omitido
- Thread: `{{resuelto|not_resolvable}}`
```

No publicar comentarios adicionales ni asumir identidad de otro thread. Si la issue asociada debe cerrarse sin comentario, exigir solicitud explícita del usuario y validación previa de la asociación.

## Issue asociada a inline comment

Solo con issue validada; con `issue: none` omitir esta sección y el cierre. Publicar en `repos/{{owner}}/{{repo}}/issues/{{issue_number}}/comments`, después de verificar la respuesta y la resolución del thread:

```markdown
✅ **Resuelto** en [PR #{{implementation_pr}}]({{implementation_pr_url}}), commit [`{{sha_corto}}`]({{commit_url}}).

Issue atendida a partir de este [comentario inline]({{source_comment_url}}).

### 🔧 Qué cambió
> {{resumen_de_una_linea}}

<!-- inline-thread-autofix: issue:{{owner}}/{{repo}}#{{issue_number}}:comment:{{comment_id}} -->
```

Reglas:

- Verificar que issue pertenece a `{{owner}}/{{repo}}`, es issue y no pull request.
- No editar body ni reabrir issue; cerrar con `PATCH .../issues/{{issue_number}} -f state=closed` y releer `state == closed`.
- Si marker ya existe, reutilizar comentario verificado y no publicar otro.
- No afirmar issue cerrada si comentario, PATCH o releer estado falló.

## PR de implementación alternativo

Publicar como comentario general en `repos/{{owner}}/{{repo}}/issues/{{implementation_pr}}/comments`, sin `in_reply_to`, solo cuando `implementation_pr != source_pr`. Con issue validada:

```markdown
✅ **Issue resuelta**: [{{owner}}/{{repo}}#{{issue_number}}]({{issue_url}}).

El fix quedó aplicado en este [PR #{{implementation_pr}}]({{implementation_pr_url}}), commit [`{{sha_corto}}`]({{commit_url}}).

Origen: [comentario inline original]({{source_comment_url}}).

<!-- inline-thread-autofix: pr:{{implementation_pr}}:issue:{{issue_number}}:comment:{{comment_id}} -->
```

Con `issue: none`:

```markdown
✅ **Feedback resuelto** a partir del [comentario inline original]({{source_comment_url}}).

El fix quedó aplicado en este [PR #{{implementation_pr}}]({{implementation_pr_url}}), commit [`{{sha_corto}}`]({{commit_url}}).

<!-- inline-thread-autofix: pr:{{implementation_pr}}:comment:{{comment_id}} -->
```

Verificar que `html_url` pertenece al PR de implementación y contiene link al comment original y a la issue si existe. Este comentario completa la dirección `PR destino → issue → comment` (o `PR destino → comment` sin issue); no reemplaza la respuesta ni la resolución del thread ni comentario/cierre de issue.

## Review body

```markdown
✅ **Fix aplicado** en [`{{sha_corto}}`]({{commit_url}}), a pedido de {{mencion_autor}}.

#### 🔧 Qué cambió

- {{cambio_y_efecto_observable}}
  - {{detalle_si_aporta}}

<details>
<summary>🧪 Validación y archivos</summary>

- {{comando_o_test}}: {{resultado}}
- `{{path}}`

</details>

<!-- inline-thread-autofix: review:{{review_id}} -->
```

## Comentario general del PR

Una fila por pedido del comentario, en el mismo orden en que aparecen:

```markdown
✅ **Fix aplicado** en [`{{sha_corto}}`]({{commit_url}}), a pedido de {{mencion_autor}}.

#### 📋 Pedidos

| # | Pedido | Estado |
|---|---|---|
| 1 | {{pedido_resumido}} | ✅ Aplicado |
| 2 | {{pedido_resumido}} | ℹ️ Sin cambios: {{motivo_breve}} |
| 3 | {{pedido_resumido}} | ⏸️ Pendiente: {{motivo_breve}} |

#### 🔧 Qué cambió

- {{cambio_y_efecto_observable}}
  - {{detalle_si_aporta}}

<details>
<summary>🧪 Validación y archivos</summary>

- {{comando_o_test}}: {{resultado}}
- `{{path}}`

</details>

<!-- inline-thread-autofix: issuecomment:{{comment_id}} -->
```

Si ningún pedido llevó commit, la primera línea es `ℹ️ **Sin cambios** de código para {{mencion_autor}}.`, se quita `#### 🔧 Qué cambió` y se conservan tabla y marker. `⏸️ Pendiente` se usa para pedidos que necesitan confirmación del usuario (labels, merge, otro PR) o que quedaron `FINDING_ANCHOR_AMBIGUOUS`. No usar la palabra `Resuelto`: no hay thread.

**Ocultar.** Con todos los pedidos `✅ Aplicado`, ocultar el comentario como resuelto (`minimizeComment`, `classifier: RESOLVED`) después de verificar la respuesta. Si queda alguno `⏸️ Pendiente` o `ℹ️ Sin cambios`, o si era una pregunta, dejarlo visible: la respuesta vive adentro y ocultarlo la escondería de quien tiene que leerla o decidir. Nunca ocultar un comentario del propio usuario autenticado.

## Respuesta a una pregunta

Para un comentario que pregunta algo sin pedir cambios:

```markdown
💬 **Respuesta** para {{mencion_autor}}.

{{respuesta_breve}}

#### 🔎 Evidencia

- {{path_y_linea_o_link_al_codigo}}

<!-- inline-thread-autofix: answer:{{source_kind}}:{{source_id}} -->
```

`{{source_kind}}` es `comment`, `review` o `issuecomment`. Resolver el thread inline solo si la evidencia contesta la pregunta por completo; si la respuesta deja una decisión abierta, dejar el thread abierto y reportarlo.

## Sugerencia no aplicada

Para feedback que, tras revisar el código, no conviene aplicar (incorrecto, ya cubierto o contrario a una regla del repo):

```markdown
ℹ️ **Sin cambios** para {{mencion_autor}}.

#### 💭 Motivo

{{motivo_breve}}

#### 🔎 Evidencia

- {{path_y_linea_test_o_regla}}

<!-- inline-thread-autofix: declined:{{source_kind}}:{{source_id}} -->
```

No resolver el thread de una persona con esta variante: lo decide quien hizo el comentario. En un comentario general, usar la tabla de `Comentario general del PR`. Para comentarios de Codex (`chatgpt-codex-connector[bot]`) o Claude (`claude[bot]`), usar `codex-comment-closeout` en lugar de las variantes de este archivo.

## Hallazgo ya resuelto en otra capa

Usar solo después de confirmar explícitamente closeout del destino indicado por URL. No afirmar `Fix aplicado` ni `Resuelto` en PR que no recibió patch:

```markdown
ℹ️ **Sin cambios en esta capa**

El hallazgo ya está corregido en [PR #{{pull_request_number}}]({{pull_request_url}}), commit [`{{sha_corto}}`]({{commit_url}}).

#### 🔎 Evidencia

- {{resumen_de_la_evidencia}}

<!-- inline-thread-autofix: finding:{{finding_key}} -->
```

Nunca llamar `resolveReviewThread` para un `review_body`.

## Estado local de backups

Las refs `backup/*` son estado local y nunca deben aparecer en comentarios de GitHub. Ejecutar su cleanup solo después de verificar todos los destinos remotos y el estado final:

- `BACKUPS_NOT_APPLICABLE`: no hubo stack ni refs propias; no inventar cleanup.
- `BACKUPS_PENDING_CLOSEOUT`: backend terminó implementación/publicación, pero orchestrator conserva refs fuera clone hasta completar destinos.
- `BACKUPS_CLEANED`: refs creadas por esta ejecución fueron eliminadas con OID esperado y las preexistentes permanecen intactas.
- `BACKUPS_PRESERVED_ON_FAILURE`: una fase anterior falló; conservar refs para rollback e informar etapa y refs retenidas.
- `BACKUP_CLEANUP_FAILED`: una ref cambió, faltó o la transacción no pudo completarse; no borrar otras refs ni publicar comentario compensatorio. Informar URLs remotas ya publicadas, estado pendiente y refs retenidas.

## Reglas

- `{{sha_corto}}` tiene 7 caracteres y apunta a commit completo en mismo repo.
- `{{cambio_y_efecto_observable}}` y `{{resumen_de_una_linea}}` describen el efecto observable, no repiten el diff.
- Las variantes que van como comentario propio (issue asociada, PR alternativo) no llevan el encabezado `### 📝 Respuesta`: ahí `### 🔧 Qué cambió` es el primer nivel.
- Texto visible va en español; conservar en inglés solo identifiers, paths, comandos y nombres técnicos.
- `Resuelto` queda reservado para inline threads; review-body y comentario general usan `Fix aplicado`.
- Toda respuesta publicada usa una variante de este archivo (o de `codex-comment-closeout` para bots revisores): encabezado y subencabezados con emoji, y marker. Nunca escribir una respuesta libre.
- No publicar hasta confirmar push y head remoto.
- No incluir stack, `cause`, tokens, secrets, cookies, headers, payloads, PII ni logs raw.
- El texto original del autor queda siempre completo y sin cambios.
- `finding:{{finding_key}}` es opcional, determinístico y no reemplaza evidencia de código.
- No publicar template de éxito ante tests fallidos, fix no aplicado o closeout ambiguo.

## Falla del flujo

Si fix no pudo aplicarse o validación falló, no responder ni resolver automáticamente. Si hace falta diagnóstico, informarlo en el chat, sin atribuir éxito a sugerencia ni publicar datos sensibles.
