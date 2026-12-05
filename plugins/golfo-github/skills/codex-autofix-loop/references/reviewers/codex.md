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

Es la condición de la «Última ronda por hallazgo menor» de `SKILL.md`: la **review terminada** de Codex de un commit trae **exactamente un hallazgo**, con severidad `P2` o `P3`. No la reconstruyas a mano: decidila con [`scripts/minor-finding-cutoff.sh`](../../scripts/minor-finding-cutoff.sh), que lee el PR con `gh api` y devuelve una línea:

```bash
bash <skill-dir>/scripts/minor-finding-cutoff.sh --repo {{OWNER}}/{{REPO}} --pr {{PR}} [--sha <lastReviewedSha>]
```

- **`--sha`**: el `reviewerState.codex.lastReviewedSha`. Si está en `null` (el loop arrancó cuando la review automática inicial de Codex ya había terminado), omitilo: el script toma el commit de la última review terminada del estado `codex-review-state:v1`, el mismo respaldo de REVISADO en «Head avanzado sin review».
- **`APPLIES <comment-id> <P2|P3> <commit>`** (exit 0): se cumple.
- **`NOT_APPLIES <motivo>`** (exit 1) o **`UNKNOWN <motivo>`** (exit 3): no se cumple; la ronda sigue el flujo normal. `UNKNOWN` cubre lo que no se puede afirmar: la review sigue corriendo, el estado es de otro commit, no hay review con `**Reviewed commit:**` de ese commit o GitHub no respondió.

Qué cuenta (y cubren sus tests, `tests/minor-finding-cutoff.bats`): la review del bot cuyo `**Reviewed commit:**` es de ese commit (la más nueva si hay varias); sus hallazgos son los inline del bot con ese `pull_request_review_id` e `in_reply_to_id` nulo, también los ya cerrados; la severidad es el badge `![P2 Badge]`/`![P3 Badge]` del body. Las otras fuentes que el loop procesa también cuentan: un badge en el body de la review o en un comentario general del bot posterior a esa review es otro hallazgo. Un `P0`/`P1`, un hallazgo sin badge, dos o más hallazgos (en cualquier fuente) o una `security_review` con hallazgos dan `NOT_APPLIES`.
