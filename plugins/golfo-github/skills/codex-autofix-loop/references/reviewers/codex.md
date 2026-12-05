# Perfil de revisor `codex` (default)

Es el perfil con el que está escrito `prompt-template.md`: con `codex` en el conjunto de revisores (`reviewers`), sus pasos se siguen tal cual para los hallazgos y el reloj de Codex. Este archivo solo junta los valores de los **puntos de variación** de la tabla «Perfiles de revisor» de `SKILL.md`, para compararlos con otros perfiles. El estado (`.codex-autofix/processed-{{PR}}.json`) y el monitor (`Monitor codex-autofix PR #{{PR}}`) son del loop y los comparte con los demás perfiles; el reloj de ronda de Codex vive en `reviewerState.codex`.

| Punto | Con `codex` |
|---|---|
| Bot (uno de `{{REVIEWER_BOTS}}`) | `chatgpt-codex-connector[bot]` |
| Pedido de review de ronda | Comentario general `@codex review`, sin texto extra (paso 6) |
| Ack del pedido | Reacción 👀 del bot sobre el pedido (paso 2-bis) |
| Review terminada del head | Último estado `codex-review-state:v1` con `code_review.commit_sha` = head y `status == "completed"`; sin ese marcador, una review o un receipt con `**Reviewed commit:**` del head (paso 6, «Fin de la última ronda») |
| Review fallida | `code_review.status == "failed"` posterior al pedido (paso 2-quater) |
| Review limpia | Estado JSON sin hallazgos o, en el formato viejo, «Codex Review: Didn't find any major issues» del head (paso 5-bis) |
| Severidad | Badges `P0`–`P3` en el body (paso 3-pre) |
| Hallazgo único menor | Ver «Hallazgo único menor» abajo |
| Modos de fix | `local`, `codex` y `auto` ([fix-modes.md](../fix-modes.md)); `codex` y `auto` solo para los hallazgos de Codex |
| Cierre | `closeout.sh --reviewer codex` (o sin `--reviewer`) |

Fuentes de hallazgos y lo que se descarta (resumen `codex-pull-request-review-summary`, receipts `codex-review-receipt:v1`, respuestas a `@codex fix`): paso (2) del prompt.

## Hallazgo único menor

Es la condición de la «Última ronda por hallazgo menor» de `SKILL.md`. Una review de Codex la cumple cuando es una **review terminada** de `reviewerState.codex.lastReviewedSha` (la evidencia de la tabla) y trae **exactamente un hallazgo**, con severidad `P2` o `P3`:

- **Review**: la review del bot (`pulls/{{PR}}/reviews`) cuyo body trae `**Reviewed commit:**` con un prefijo de `lastReviewedSha`. Si hay varias del mismo commit, vale la más nueva.
- **Hallazgos de esa review**: los comentarios inline del bot con `pull_request_review_id` igual al `id` de esa review e `in_reply_to_id` nulo (los mismos que el paso 2 trata como hallazgos). Se cuentan todos, también los que el loop ya cerró. El body de la review no suma: es el receipt. Si el último estado `codex-review-state:v1` de ese commit trae `security_review` con `has_any_findings: true`, no aplica: esos hallazgos no se cuentan en esta lista y no se puede afirmar que sea uno solo.
- **Severidad**: el badge del inicio del body, `![P2 Badge](https://img.shields.io/badge/P2-yellow?style=flat)` o `![P3 Badge](…/badge/P3-blue…)`. Un hallazgo `P0`/`P1`, o uno sin badge reconocible, no la cumple.
- **Sin certeza, no aplica**: si no se puede identificar la review del commit o la lista de sus inline (un listado falla, la review no tiene `**Reviewed commit:**`), la ronda sigue el flujo normal. Una review limpia (cero hallazgos) tampoco es este caso: la resuelve el paso 5-bis.
