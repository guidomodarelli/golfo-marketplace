---
name: claude-autofix-loop
description: "Asegura que el loop de auto-fix del PR atienda a Claude (claude[bot], el workflow Claude Code Review de anthropics/claude-code-action con el plugin code-review): un solo loop por PR atiende a Claude y a Codex juntos. Si no hay loop, lanza el de codex-autofix-loop con Claude (y Codex si el repo lo usa); si ya hay uno vivo, suma a Claude en vez de armar otro. Fix en clone efímero, push, closeout del hilo, nueva ronda con el propio push, timeout y reintento del run, y merge sin preguntar tras la review limpia de cada revisor y el gate de CI. Usar cuando pidan /claude-autofix-loop, «fixeá los comentarios de Claude en el PR», «loop de Claude para el PR N», un link a un comentario de claude[bot] con `## Code review`, o al abrir un PR en un repo cuyo revisor es ese workflow (con `~/.work`, solo a pedido). Para cerrar un solo comentario, codex-comment-closeout. Use when the user asks to auto-fix or loop over claude[bot] code review comments on a pull request."
license: MIT
metadata:
  version: "1.1.0"
  author: "Guido Modarelli"
  category: "code-review"
  tags: "code-review, claude, pull-request, autofix, convergence"
  command: "/claude-autofix-loop"
---

# Claude auto-fix loop

Punto de entrada que asegura que el loop de auto-fix del PR atienda los hallazgos de **Claude**
(`claude[bot]`). El loop no vive acá: es el de [`codex-autofix-loop`](../codex-autofix-loop/SKILL.md),
que atiende en **un solo loop por PR** a todos los revisores activos, con el **perfil de revisor
`claude`** para los de Claude. Así triage, fan-out, closeout, topes de rondas, gate de CI y merge tienen
una sola fuente, un cambio al flujo llega a los dos revisores a la vez y, en un repo con Codex y Claude,
los dos se atienden juntos y el merge espera la review limpia de ambos.

## Gate de máquina de trabajo (`~/.work`)

Primer paso, antes de leer cualquier referencia: aplicar el gate de [`references/work-machine-gate.md`](../../references/work-machine-gate.md). Con `~/.work` esta skill corre solo a pedido. Es el mismo gate de `codex-autofix-loop`: con `~/.work` el loop se lanza solo a pedido («fixeá los comentarios de Claude en el PR 12») y no mergea si el usuario no pidió el merge. Esa autorización la fija el paso 0-quater de «Cómo relanzarlo» de `codex-autofix-loop` en cada lanzamiento, aunque el pedido sea explícito.

## Flujo

1. **Identificá el PR.** Del pedido (número, URL del PR o de un comentario como
   `…/pull/211#issuecomment-…`) o, si no hay, del PR abierto de la rama actual
   (`gh pr view --json number,headRefName,baseRefName,isDraft,url`). Un link a un comentario solo
   identifica el PR: el loop procesa todos los hallazgos pendientes de Claude, no solo ese.
2. **Confirmá que Claude es el revisor.** Buscá en `.github/workflows/` del head el workflow que
   corre `anthropics/claude-code-action` con un `prompt` que invoca `code-review`, y tomá su `name:`
   como `{{CLAUDE_REVIEW_WORKFLOW}}`. Si no existe, decilo en una línea y no lances el loop: sin ese
   workflow no hay reviews que esperar ni rondas que pedir.
3. **Leé el loop y el perfil**, en este orden y enteros: `SKILL.md` de `codex-autofix-loop` y su
   `references/reviewers/claude.md`. El perfil reemplaza los puntos de variación (pedido de review,
   ack, review terminada, fallida y limpia, fuentes de hallazgos, severidad, modos de fix) para los
   hallazgos de Claude y gana sobre el texto de Codex en esos puntos; todo lo demás se sigue como dice
   el loop.
4. **Armá el conjunto de revisores** (paso 0-ter de «Cómo relanzarlo» de `codex-autofix-loop`):
   `claude` siempre, más `codex` si Codex también revisa el repo (PRs recientes con comentarios de
   `chatgpt-codex-connector[bot]`) o el usuario lo pide. Si el usuario pidió «solo Claude», el conjunto
   es solo `claude`.
5. **Unite o lanzá**, sin preguntar el tope, el método ni la autorización de merge (pasos 0, 0-bis y
   0-quater):
   - **Ya hay un loop vivo para el PR** (cron, `Monitor` o watcher con su número, por ejemplo el de
     Codex): no armes otro. Sumá `claude` a `reviewers` del estado `.codex-autofix/processed-<PR>.json`
     con su `reviewerState` inicial (paso 2 de «Cómo relanzarlo») y el loop vivo lo atiende desde su
     próxima vuelta.
   - **No hay loop vivo**: lanzalo con «Cómo relanzarlo» y el conjunto del paso 4. Un solo estado
     (`.codex-autofix/processed-<PR>.json`, con la migración de un `processed-claude-<PR>.json` viejo)
     y un solo monitor (`Monitor codex-autofix PR #<PR>`) para todos los revisores.
   - En los dos casos, los hallazgos de Claude se fixean con `local` (aunque `{{FIX_MODE}}` sea otro
     para los de Codex) y se cierran con `closeout.sh … --reviewer claude` (skill
     `codex-comment-closeout`).
6. **Reportá** en una línea: «Loop de Codex y Claude lanzado para el PR #N (tope R rondas, workflow
   `<nombre>`)» (o «Loop de Claude…» si es el único revisor), o, si te uniste a uno vivo, «Claude se
   sumó al loop vivo del PR #N».

## Notas

- Desde la segunda ronda, el plugin `code-review` suele cortar sin publicar nada porque Claude ya
  comentó en el PR. El perfil trata ese run `success` sin comentarios nuevos como «review limpia
  silenciosa» y lo dice en el aviso del merge; ver «Review limpia» en `reviewers/claude.md`.
- No edites el workflow del repo ni respondas con menciones `@claude` para delegar fixes: el perfil
  `claude` solo admite fixes locales.
