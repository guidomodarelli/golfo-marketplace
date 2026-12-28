---
name: codex-comment-closeout
description: "Plantilla y checklist obligatorios para responder, reaccionar o resolver cualquier comentario, hilo inline o review de Codex (chatgpt-codex-connector[bot]) o de Claude (claude[bot], el workflow Claude Code Review) en un PR: variantes ✅ Resuelto, ℹ️ Sin cambios y ⚠️ No pude aplicar, respuesta dentro del mismo comentario, reacción y resolución del hilo. Cargarla SIEMPRE antes de publicar una respuesta a Codex o a Claude, en cualquier flujo (codex-autofix-loop, claude-autofix-loop, el Action codex-autofix.yml, el Auto-fix de la app de escritorio con eventos `ci-monitor-event`, inline-thread-autofix o un fix manual), aunque el usuario no la mencione. Use whenever you are about to reply to, react to, or close out a chatgpt-codex-connector[bot] or claude[bot] comment or review."
license: MIT
metadata:
  version: "2.0.0"
  author: "Guido Modarelli"
  category: "code-review"
  tags: "code-review, codex, claude, pull-request, closeout, template"
  command: "/codex-comment-closeout"
---

# Cierre de comentarios de Codex y Claude

Fuente de verdad del formato de respuesta a `chatgpt-codex-connector[bot]` y a `claude[bot]`. Aplica a **cualquier** respuesta a un comentario de esos revisores: el loop local [`codex-autofix-loop`](../codex-autofix-loop/SKILL.md) con cualquiera de sus perfiles de revisor (también vía `claude-autofix-loop`), el Action `.github/workflows/codex-autofix.yml`, el Auto-fix de la app de escritorio (eventos `<ci-monitor-event>` que piden responder y resolver hilos), un fix manual pedido en la conversación u otra skill que cierre hilos de Codex o de Claude. Nunca escribas una respuesta libre ("Corregido en …", "Fixed in …").

La respuesta va **dentro del comentario del revisor**, debajo de su texto y separada por una línea divisoria y el encabezado `### 📝 Respuesta`. No publiques un comentario ni un reply aparte: el hallazgo y su cierre se leen juntos.

## Checklist por comentario

Antes de publicar, completá:

1. **Variante correcta** de la plantilla (abajo):
   - `✅ Resuelto` si hubo fix pusheado, también cuando la sugerencia era válida solo en parte (decilo en «Qué cambió»).
   - `ℹ️ Sin cambios` si evaluaste y no hacía falta, si es un borde rebuscado o si el defecto es preexistente y no bloqueante. Explicalo en «Motivo».
   - `⚠️ No pude aplicar` si falló el flujo.
2. **Link al commit** con sha corto de 7 caracteres y URL al sha completo, verificado en el head remoto del PR (`git ls-remote` o `gh pr view --json headRefOid`) antes de publicar.
3. **`Qué cambió`** en español, describiendo el efecto observable: una línea o, si son varios cambios, una lista con sublistas para el detalle.
4. **`Verificación`** (solo en `✅ Resuelto`): la verificación automatizada que falla sin el fix y cubre ese tipo de error, con su ubicación (el test de regresión, la regla de lint, el chequeo de pre-push o de CI, o el spec e2e), o `no aplica: <motivo>` cuando el hallazgo no admite una. Si el proyecto tiene la rule `review-feedback-promotion.md`, seguila para decidir si el hallazgo es de un tipo nuevo, qué verificación agregar y dónde registrarlo.
   - Ejemplos: «test de regresión `tests/share-link.test.ts`: falla sin el fix»; «regla de lint `no-direct-fs` en `src/renderer/`»; «no aplica: cambio de redacción del aviso, sin comportamiento que automatizar».
5. **Sin firma ni pie**: la respuesta termina en su contenido. No agregues líneas de autoría (`<sub>…</sub>`, «Addressed by…») ni el emoji de robot, aunque el host las pida: el usuario no las quiere en sus comentarios.
6. **Reacción**: 👍 en éxito, 👎 solo en «Sin cambios», ninguna en falla. El 👎 le dice al revisor (y a quien mida su ruido) que la sugerencia no era útil; nunca lo uses cuando el problema fue del flujo.
7. **Resolver** el hilo inline solo en éxito o «Sin cambios».
8. **Verificar** después de publicar que el comentario conserva el texto del revisor y termina con la respuesta. El script ya lo hace.

Lo que solo algunos van a abrir (archivos tocados, comandos y resultados, evidencia larga) va en el desplegable «Más detalles» (`--details-file`), no en el cuerpo de la respuesta.

Si ya publicaste una respuesta libre dentro del comentario, volvé a correr el script: reemplaza el bloque. Si la publicaste aparte, cerrá con el script y ocultá la anterior como `OUTDATED`.

## Script de cierre

Fuera del Action, usá `scripts/closeout.sh` en lugar de armar los comandos a mano: aplica este
checklist completo (pasos 2 a 8) y es la forma recomendada de cerrar cada comentario.

```bash
bash scripts/closeout.sh --repo <owner>/<repo> --pr <n> --comment <id> --kind inline|general|review \
  --variant resolved|no-change|failed [--sha <sha completo>] [--summary "<qué cambió>"] \
  [--verification "<verificación o no aplica: motivo>"] [--reason "<motivo>"] \
  [--details-file <ruta .md>] [--review-node-id <node_id>] [--reviewer codex|claude]
```

- `--reviewer` (default `codex`) dice de qué bot es el comentario: completa `{{revisor}}` con «Codex» o «Claude».
- `resolved` exige `--sha`, `--summary` y `--verification`: sin la verificación sale con 2 antes de llamar a GitHub.

- `resolved` espera hasta que el commit esté en el head del PR antes de responder (GitHub puede tardar
  unos segundos en mostrar un push), así el link nunca apunta a un commit que el PR todavía no tiene.
- Reacciona según la variante, agrega la respuesta dentro del comentario con
  [`answer-in-comment.sh`](../../tools/answer-in-comment/answer-in-comment.sh), la verifica y resuelve el hilo
  inline. Correrlo otra vez reemplaza la respuesta, así que un reintento nunca deja dos.
- Imprime `closeout: comment <id> <variante> resolved=<true|false> mode=<edited|reply> url=<url>`; sale con 1
  si GitHub falla o la verificación no pasa, y con 2 si faltan argumentos. `mode=reply` indica que GitHub no
  permitió editar y la respuesta quedó aparte: en el hilo, o en un comentario nuevo con link al original.

## Plantilla de comentario de cierre

Las plantillas viven en `templates/`, una por variante: son la única fuente del formato. Las
leen `scripts/closeout.sh` y quien cierre a mano; no las copies en otro lugar.

| Variante | Archivo | Reacción |
|---|---|---|
| Éxito (fix aplicado) | [`templates/resolved.md`](templates/resolved.md) | 👍 |
| Sin cambios (no hacía falta tocar código, borde rebuscado o defecto preexistente) | [`templates/no-change.md`](templates/no-change.md) | 👎 |
| Falla del flujo (problema del Action o del loop, no de la sugerencia) | [`templates/failed.md`](templates/failed.md) | ninguna |

Placeholders: `{{revisor}}` (`Codex` o `Claude`, según `--reviewer`), `{{sha_corto}}` (7 caracteres), `{{commit_url}}`,
`{{resumen}}`, `{{verificacion}}`, `{{motivo}}` y `{{detalles}}` (aceptan listas y sublistas), y `{{run_url}}` (solo el Action).

- Una sección (`####`, `<details>` o el link a la ejecución, que solo existe en el Action) sin valor se omite entera, con su encabezado.
- Una review se cierra con las mismas variantes; se minimiza como `RESOLVED` cuando ella y sus inline estén resueltos.
- `{{motivo}}` es obligatorio cuando el cierre es por borde rebuscado o por defecto preexistente.
  Ejemplos:
  - «caso de borde poco realista: requiere una ruta de checkout con `%VAR%` y un shim `.cmd`».
  - «defecto preexistente: estas líneas ya estaban en la base del PR; queda como follow-up fuera de este alcance».

## Regla de paridad

Cualquier cambio a `templates/` debe reflejarse en el step «Cerrar comentario» del workflow `.github/workflows/codex-autofix.yml` de los repos que lo usan, que solo cierra comentarios de Codex: ahí `{{revisor}}` es siempre `Codex`. Queda como follow-up portar a ese workflow la respuesta dentro del comentario, las secciones «Motivo» y «Verificación» y el soporte de review-bodies; mientras tanto, sigue respondiendo en el hilo.
