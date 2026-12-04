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
| Modos de fix | `local`, `codex` y `auto` ([fix-modes.md](../fix-modes.md)); `codex` y `auto` solo para los hallazgos de Codex |
| Cierre | `closeout.sh --reviewer codex` (o sin `--reviewer`) |

Fuentes de hallazgos y lo que se descarta (resumen `codex-pull-request-review-summary`, receipts `codex-review-receipt:v1`, respuestas a `@codex fix`): paso (2) del prompt.
