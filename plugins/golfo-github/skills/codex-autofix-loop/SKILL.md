---
name: codex-autofix-loop
description: "Lanza y opera UN loop por PR que auto-fixea a la vez los comentarios de Codex (chatgpt-codex-connector[bot]) y Claude (claude[bot], workflow Claude Code Review): clone efímero → fix → push → closeout del hilo, o `@codex fix` (modos `codex`/`auto`, solo Codex), con un estado por PR, tope de rondas, timeout por revisor, guard de auto-cancelación y merge sin preguntar tras la review limpia de cada revisor y el gate de CI, también al terminar la última ronda. Si el PR ya tiene loop vivo, se suma a él. Lanzarlo solo (con `~/.work`, solo a pedido) apenas el agente abre un PR con `gh pr create`. Adapta la espera a cada agente (Monitor, watcher o una ronda por invocación). Para un solo comentario, `codex-comment-closeout`. Use when the user asks to start the Codex or Claude auto-fix loop for a PR, right after the agent opens a pull request (gh pr create) even if nobody asked, set up reviewer comment auto-fixing, mentions docs/codex-autofix-loop.md, processed-PR.json, or the codex-autofix workflow."
license: MIT
metadata:
  version: "1.15.0"
  author: "Guido Modarelli"
  category: "code-review"
  tags: "code-review, codex, claude, pull-request, autofix, convergence"
  command: "/codex-autofix-loop"
  plugin-dependencies: "golfo-git"
---

# Auto-fix loop de revisores bot (Codex y Claude)

## Decisión prioritaria al invocar o relanzar la skill por pedido del usuario

En un PR abierto con Codex activo, una vez resueltos todos los comentarios, aplicá
`scripts/explicit-review.jq` (paso 5-a) antes de cualquier cierre. Incluso con 1/1 rondas,
cero fixes en esta vuelta o un loop vivo, decidí en este orden:

1. Pedido vigente o revisión en curso del head actual → esperar sin duplicar.
2. Revisión limpia del head actual → verificar los demás revisores, CI y autorización de merge.
3. Cualquier otro caso con hallazgos ya cerrados → **publicar `@codex review` ahora**.
   Incluye tanto una revisión de un commit anterior como una del mismo head con
   `has_any_findings: true`, aunque todos los hilos estén resueltos. En ambos casos queda
   prohibido mergear o cancelar por tope hasta recibir la nueva revisión.

Esta excepción se consume una vez por invocación. El tope rige las vueltas automáticas.

> Un solo loop por PR atiende a **todos los revisores activos** del conjunto `{{REVIEWERS}}`
> (por ejemplo Codex y Claude a la vez). El texto nombra a Codex porque es el perfil default: para
> cada hallazgo o paso que depende del revisor (pedido de review, ack, review terminada, fallida o
> limpia, severidad, modos de fix, cierre), usá lo que define el perfil de ese revisor en
> «Perfiles de revisor».

Loop local que escucha comentarios de **Codex** (`chatgpt-codex-connector[bot]`) y de los demás
revisores activos (por ejemplo **Claude**, `claude[bot]`) en un PR. Por defecto resuelve los grupos
en la **sesión principal**, en serie, con `fix-in-ephemeral-clone` (plugin `golfo-git`).
Solo delegá grupos complejos e independientes si el beneficio justifica el contexto extra,
el agente lo permite y queda presupuesto de delegación del pedido. Tener recursos libres
no basta para delegar. Aplicá el mismo criterio a fallas de CI y al volver de `auto` a local.
Cada grupo usa un clone aislado. Ante non-fast-forward, reintegrá los cambios remotos,
resolvé conflictos y revalidá el conjunto antes de volver a pushear
hasta el límite de `fix-in-ephemeral-clone` (máximo 3 ciclos non-fast-forward;
al agotarlo reporta `CONCURRENT_PUSH_RETRY_EXHAUSTED`).
Después el loop principal hace el closeout en el hilo (reacción 👍 + respuesta con link
al commit dentro del mismo comentario + resolver el hilo inline).

Además del trabajo local, el loop puede **delegar el fix al propio Codex**
([Act on review findings](https://learn.chatgpt.com/docs/third-party/github#act-on-review-findings)):
deja un comentario `@codex fix …` en el propio hilo del hallazgo (o en el PR cuando
no hay hilo), Codex abre una tarea cloud con el PR como contexto y pushea el fix a la
rama si tiene permiso. Qué camino se usa lo decide `{{FIX_MODE}}` (ver «Modo de fix» y `references/fix-modes.md`).

Cubre **tres fuentes** de comentarios de cada revisor (descritas con Codex; cada perfil dice cuáles cuentan como hallazgo):
1. **Inline** (`pulls/{pr}/comments`): atados a un `path` + `line`; closeout = 👍 + respuesta en el mismo comentario + resolver el hilo.
2. **Generales** (`issues/{pr}/comments`): comentarios sueltos del PR; closeout = 👍 + respuesta en el mismo comentario.
3. **Review-body de primer nivel** (`pulls/{pr}/reviews`, anchor `#pullrequestreview-…`): el resumen que Codex postea al enviar una review. Se procesa **solo cuando el body trae una sugerencia accionable real** (no un mero resumen). Closeout = 👍 + respuesta dentro de la misma review. Cuando el review-body **y todos sus comments inline** quedan resueltos, se **minimiza la review con estado `RESOLVED`** (queda oculta/colapsada). `PullRequestReview` implementa `Reactable` y `Minimizable`, así que reacción y minimize van por GraphQL sobre su `node_id`.

## Gate de máquina de trabajo (`~/.work`)

Primer paso, antes de leer cualquier referencia: aplicar el gate de [`references/work-machine-gate.md`](../../references/work-machine-gate.md). Con `~/.work` esta skill corre solo a pedido. Cubre el arranque automático al abrir un PR. Con `~/.work` el loop se lanza solo a pedido («lanzá el loop de Codex en el PR 12», «fixeá los comentarios de Codex»), y aun así no mergea si el usuario no pidió el merge. Ese límite no sale de este gate, que ante un pedido explícito no comprueba `~/.work`: lo fija el paso 0-quater de «Cómo relanzarlo» en cada lanzamiento, como `{{MERGE_ALLOWED}}`, y lo persiste en el estado del PR para que llegue a cada vuelta del loop. Todo merge de esta skill (review limpia, corte por convergencia, tope de rondas, última ronda por hallazgo menor y tope de solo tests) lo necesita; sin él, el loop avisa que el PR quedó listo para mergear y se auto-cancela.

## Perfiles de revisor

El flujo de este loop es uno solo para cualquier revisor bot: triage, fan-out, closeout, topes,
gate de CI y merge viven en este `SKILL.md` y en `references/prompt-template.md`. Lo que cambia de
un revisor a otro son estos **puntos de variación**, y cada perfil los define en
`references/reviewers/<perfil>.md`:

| Punto de variación | Qué define el perfil |
|---|---|
| Bot | El login cuyos comentarios se procesan (`{{REVIEWER_BOTS}}` junta los de todos los perfiles activos) |
| Fuentes de hallazgos | Qué comentarios son hallazgos y cuáles se descartan (resúmenes, receipts, respuestas) |
| Pedido de review y ack | Cómo se pide la review de una ronda y qué prueba que el revisor la tomó |
| Review terminada, fallida y limpia | La evidencia que usan el timeout de ronda, el fin de la última ronda y la terminación por review limpia |
| Severidad | Cómo leer la severidad para el triage |
| Hallazgo único menor | Cuándo una review del revisor trae un único hallazgo de severidad baja (dispara la «Última ronda por hallazgo menor»; hoy solo lo define Codex) |
| Modos de fix | Qué valores de `{{FIX_MODE}}` admite |
| Cierre | `closeout.sh --reviewer <perfil>` |

Perfiles:

- **`codex`** (default): [references/reviewers/codex.md](references/reviewers/codex.md). Es el
  perfil con el que está escrito el prompt.
- **`claude`**: [references/reviewers/claude.md](references/reviewers/claude.md). Procesa los
  hallazgos de `claude[bot]` que publica el workflow de `anthropics/claude-code-action` con el
  plugin `code-review --comment`. La skill [`claude-autofix-loop`](../claude-autofix-loop/SKILL.md)
  asegura que esté en el conjunto. Leé su perfil antes de la primera vuelta en que esté activo.

Un perfil nuevo es otro archivo en `references/reviewers/` que completa la tabla; el flujo no se
copia.

### Varios revisores en un loop

Un PR tiene **un solo loop vivo**, con un solo estado (`.codex-autofix/processed-<PR>.json`) y un
solo `Monitor`/cron, que atiende a todos los perfiles de `reviewers` del estado. Dos loops
mergeando el mismo PR compiten, y un loop por revisor mergearía con la review limpia de uno sin
esperar al otro.

- **Conjunto activo**: `reviewers` del JSON (lo fija el paso 0-ter de «Cómo relanzarlo»). Manda
  sobre el `{{REVIEWERS}}` con el que se completó el prompt: si un perfil se unió después, la vuelta
  siguiente ya lo atiende.
- **Unirse en vez de rechazar**: si se lanza el loop (o `claude-autofix-loop`) para un PR que ya
  tiene un loop vivo, no armes otro: sumá los perfiles que falten a `reviewers`, inicializá su
  `reviewerState` y avisá en una línea («Claude se sumó al loop vivo del PR #N»). Ver paso 2 de
  «Cómo relanzarlo».
- **Hallazgos juntos**: los de todos los revisores se triagean y se agrupan por archivo en la misma
  vuelta, aunque vengan de bots distintos (un grupo por archivo). Cada comentario se cierra con
  `closeout.sh --reviewer <perfil de ese comentario>`. Un hallazgo que los dos revisores repiten
  sobre lo mismo se fixea una vez y se cierran los dos hilos con el mismo sha.
- **Rondas**: una ronda es una vez que el loop pide review después de pushear; en esa ronda se pide
  la review a cada revisor activo según su perfil (Codex: `@codex review`; Claude: el push mismo).
  `reviewRounds` cuenta rondas del loop, no por revisor, y los topes (`{{MAX_REVIEW_ROUNDS}}`,
  `{{MAX_TEST_ONLY_ROUNDS}}`) son uno solo.
- **Reloj por revisor**: `reviewerState.<perfil>` guarda `lastReviewedSha`, `reviewRequestedAt`,
  `reviewTimeoutRetries`, `reviewTimedOut` y `dropped`. Ver «Timeout de ronda».
- **Merge**: la review limpia exige una review limpia del head actual de **cada** revisor activo no
  `dropped`, sin ítems pendientes de ninguno. Un revisor `dropped` no bloquea el merge, pero la
  PushNotification del merge lo menciona.
- **Modos de fix**: `{{FIX_MODE}}` `codex`/`auto` solo aplica a hallazgos de Codex; los de los demás
  perfiles van siempre `local`.

## Cierre de cada comentario

Toda respuesta, reacción o resolución de un comentario de Codex o de Claude sigue la skill
[`codex-comment-closeout`](../codex-comment-closeout/SKILL.md): plantilla, checklist,
reacción y verificación del body publicado. Leela antes del primer closeout de la corrida.
Este loop solo decide **cuándo** cerrar y con qué variante.

## Regla de alcance y convergencia

El loop tiene que **converger y terminar**. Aplicá la
[política de convergencia](../../references/review-convergence.md)
compartida con `review-fix-loop`: tope de rondas, registro de findings, fix por clase de
bug y qué bloquea. Si el link relativo no resuelve porque la skill está instalada
por symlink, resolvé antes el path real del directorio de la skill. Cada fix de un caso muy rebuscado agrega complejidad y dispara más
comentarios de borde en la siguiente `@codex review`, y el loop no termina nunca. Por eso
el LOOP PRINCIPAL clasifica cada comentario antes de agrupar o spawnear (paso 3-pre del
prompt):

- **Realista** (puede pasar en el uso normal, o es un bug, un riesgo de seguridad o una
  pérdida de datos plausible): se fixea.
- **Borde razonable** (poco frecuente pero creíble, con un fix acotado y testeable):
  se fixea, con el diff mínimo.
- **Borde rebuscado** (exige combinaciones improbables o entornos exóticos, por ejemplo
  una ruta de checkout con `%VAR%` pasando por un shim `.cmd`, o rediseñar un subsistema
  para cubrir algo hipotético): NO se fixea. Se cierra con «ℹ️ Sin cambios» y un
  `**Motivo:**` de una línea que explica por qué no aplica, se resuelve el hilo y se
  marca como procesado.
- **Preexistente** (las líneas señaladas ya existían en el merge base del PR: comprobalo
  con `git blame <merge-base> -- <path>` o `git show <merge-base>:<path>`): NO se fixea,
  salvo que sea seguridad o pérdida de datos, o una línea que el PR ya modifica y el fix
  sea trivial. Se cierra con «ℹ️ Sin cambios» y el motivo «defecto preexistente: …»,
  se resuelve el hilo y se registra como `pre-existing`. No abre otra ronda.
- **Nit** (badge `P3` de Codex o sugerencia sin impacto funcional): se fixea solo si en la
  misma vuelta hay otro fix realista y el nit es barato y local. Si la vuelta solo tiene
  nits, se cierran con «ℹ️ Sin cambios» y el motivo «nit no bloqueante», así no abren una
  ronda nueva. Codex en GitHub suele reportar solo `P0`/`P1`, así que esto es raro.

**Clase de bug.** Al fixear un hallazgo realista, quien aplica el fix corrige todas las
apariciones del mismo patrón **dentro del diff del PR** (no solo la línea señalada), sin
tocar código fuera del PR ni sumar casos de borde vecinos. Así Codex no vuelve a marcar el
mismo patrón, una línea por ronda.

**Verificación del hallazgo.** Cada fix vuelve con la verificación automatizada que falla
sin él y cubre ese tipo de error (un test de regresión, una regla de lint, un chequeo de
pre-push o de CI, o un spec e2e), o con `no aplica: <motivo>` cuando el hallazgo no admite
una. Quien aplica el fix la agrega en el mismo commit del fix cuando el tipo de error es nuevo y
el proyecto tiene la rule `review-feedback-promotion.md` (que también dice dónde se
registra); si ya existe una que lo cubre, la nombra. El cierre la publica en la línea
«Verificación» de `codex-comment-closeout` (`closeout.sh --verification`) y `outcomes`
la guarda en `verification`.

Ante la duda entre «borde razonable» y «rebuscado», mirá el costo: si el fix es chico,
local y testeable, hacelo; si exige rediseño, dependencias nuevas o tocar varios
módulos por un caso hipotético, es rebuscado. En un riesgo de seguridad sin solución
simple, aplicá la mitigación razonable, documentá el riesgo residual y cerrá con
«✅ Resuelto» aclarando en «Qué cambió» que quedó resuelto en parte, sin sobre-diseñar.
Si Codex repite en una review posterior un hallazgo ya cerrado como «Sin cambios», volvé
a cerrarlo igual, con el mismo motivo, sin spawnear subagente.

**Corte por convergencia:** si en una vuelta todos los hallazgos de las últimas reviews de
todos los revisores activos (no `dropped`) se cerraron como «Sin cambios» (rebuscados,
preexistentes, nits o repetidos) y no hubo ningún commit nuevo, el head no cambió y esos
revisores no van a publicar una review limpia. En ese caso NO pidas otra review a ninguno y mergeá, igual que en la terminación por review
limpia (paso 5-bis), siempre después del GATE DE CI. Mergeá con
`scripts/merge-pull-request.sh --repo {{OWNER}}/{{REPO}} --pr {{PR}} {{MERGE_FLAG}} --delete-branch --match-head-commit <head que pasó el gate>` (ver «Comando de merge»). Si el merge tiene
éxito, auto-cancelá el loop y mandá una PushNotification de una línea («PR #N mergeado:
solo quedaban hallazgos cerrados como Sin cambios»). Si el merge falla (checks pendientes,
conflicto, branch protection), dejá el loop vivo para reintentar en la próxima vuelta y
avisá el motivo una sola vez.

**Tope de rondas automáticas (solo sin pedido explícito pendiente):** una ronda es cada vez que el loop
pide review tras pushear (a cada revisor activo, según su perfil: `@codex review` para Codex,
el push mismo para Claude); la review inicial del PR es la ronda 0. La última ronda son las
reviews que llegan después del pedido número `{{MAX_REVIEW_ROUNDS}}`: el loop espera la review
terminada de cada revisor activo (o su vencimiento, que lo deja `dropped`). La termina como
cualquier otra: triagea sus hallazgos, fixea los realistas, cierra los hilos y
espera a que se vacíe `inFlight`. Después NO postea otro `@codex review` y **mergea sin
preguntar**: no usa `AskUserQuestion`, no pide confirmación en el chat y no espera
aprobación humana. El merge final se rige por estas reglas:

- **Persistencia**: el loop marca `finalMergePending: true` en el JSON. Desde ahí, cada
  vuelta reintenta el merge (paso 6, «Merge final pendiente») y ya no pide reviews.
- **GATE DE CI**: es el único requisito, el mismo del paso 5-bis (el workflow de review de un
  revisor `dropped` no cuenta, salvo que sea un check requerido por la rama base). Con checks pendientes
  o un merge fallido (conflicto, branch protection), el loop sigue vivo y reintenta. Con
  checks en rojo, aplica el manejo de CI fallida (fix con diff mínimo), sin postear
  `@codex review`, y vuelve a pasar el gate.
- **Comando**: `scripts/merge-pull-request.sh --repo {{OWNER}}/{{REPO}} --pr {{PR}} {{MERGE_FLAG}} --delete-branch
  --match-head-commit <head>` (ver «Comando de merge»), con el head que pasó el gate. Así un push concurrente hace
  fallar el merge en vez de mergear un commit que no pasó CI.
- **Hallazgos sin fix**: en la última ronda cada hallazgo tiene un solo intento. Si falla,
  queda `failed` con `terminal: true` y no se reintenta (paso 5). Esos hallazgos no
  bloquean el merge. Van listados
  con su link en la PushNotification de cierre («PR #N mergeado al terminar la última
  ronda (R/R): …»), para que una persona los retome en un PR nuevo.
- **Commits ajenos**: sin pedido explícito pendiente, si el head trae commits que no son fixes del loop (por ejemplo, un
  merge de la rama base) y ya no quedan rondas, el loop no pide review ni mergea: avisa y
  se auto-cancela (paso 6, «Head avanzado sin review»). Los commits solo re-firmados no son
  ajenos (paso 1-ter).

Los fixes de la última ronda no pasan por otra review de ningún revisor: es el costo de cortar en
el tope, y la CI verde sigue siendo obligatoria. Con `{{MAX_REVIEW_ROUNDS}}` =
`sin límite`, este tope nunca se agota (`reviewRounds >= {{MAX_REVIEW_ROUNDS}}` es
siempre falso): el loop sigue hasta la review limpia, el corte por convergencia, la última
ronda por hallazgo menor, el tope de solo tests o el cierre del PR.

**Última ronda por hallazgo menor:** si una review terminada de Codex, de cualquier ronda (también
la review inicial), trae **un único hallazgo y es `P2` o menor** (`P2`/`P3`, según «Hallazgo único
menor» de [references/reviewers/codex.md](references/reviewers/codex.md), que lo decide con
`scripts/minor-finding-cutoff.sh`), esa review es la última
ronda aunque queden rondas del tope. Codex ya revisa en profundidad: si en una pasada completa
solo encontró un detalle de prioridad media o baja, otra `@codex review` gasta tokens sin
cambiar el resultado. Se trata igual que el «Tope de rondas»: el loop triagea ese hallazgo como
siempre (fix si corresponde, o «Sin cambios»), con un solo intento (si falla, queda `failed`
con `terminal: true`), lo cierra, espera a que se vacíe `inFlight`, NO pide otra review y pasa
al merge final (`finalMergePending: true`, GATE DE CI y `--match-head-commit`; con
`{{MERGE_ALLOWED}}` = `false`, avisa en vez de mergear). La PushNotification de cierre lo dice
(«PR #N mergeado: la review de Codex solo trajo un hallazgo P2/P3»).

- **Varios revisores**: con otro revisor activo no `dropped` (por ejemplo Claude), el corte
  aplica solo si ese revisor ya terminó la review de su `lastReviewedSha` y **no dejó ítems
  para fixear**: su review fue limpia o todos sus hallazgos se cerraron como «Sin cambios».
  Si trajo un hallazgo que se fixea, o su review sigue corriendo, la ronda sigue el flujo
  normal: esos fixes merecen otra review de los dos. Un revisor `dropped` no frena el corte.
- **Qué no lo dispara**: dos o más hallazgos (aunque todos sean `P2`/`P3`), un `P0`/`P1`, un
  hallazgo sin badge reconocible, una review que no es del `lastReviewedSha` de Codex o una
  review fallida o vencida. En esos casos sigue el flujo normal.
- **Commits ajenos**: un commit que no es fix del loop no se mergea sin review (paso 6,
  «Commits ajenos con el tope agotado»). Como todavía quedan rondas, el loop no se cancela:
  pide la review del head y esa review decide si hay otra ronda.

**Tope de rondas de solo tests:** una ronda es «de solo tests» cuando todos los commits que
entraron al PR desde la última clasificación (los fixes de esa ronda y cualquier commit
ajeno al loop) tocan únicamente archivos de tests o evals (los que matchean
`{{TEST_PATH_PATTERNS}}`); si la lista completa de archivos no se puede obtener, la ronda
no cuenta como de solo tests. En esas rondas Codex suele seguir encontrando variantes de las
mismas aserciones (por ejemplo, regex de evals evaluadas línea por línea) y el loop no
converge aunque el código del producto ya esté resuelto. Por eso el loop cuenta en
`testOnlyRounds` las rondas de solo tests **consecutivas**; una ronda que corrige algo
fuera de los tests vuelve el contador a `0`. Si `testOnlyRounds` llega a
`{{MAX_TEST_ONLY_ROUNDS}}`, NO postees otro `@codex review`: mergeá el PR como en el
«Corte por convergencia» (siempre después del GATE DE CI del paso 5-bis) y auto-cancelá
el loop con una PushNotification de una línea («PR #N mergeado: {{MAX_TEST_ONLY_ROUNDS}}
rondas seguidas solo corregían tests»). Este tope aplica aunque el usuario haya subido o
levantado `{{MAX_REVIEW_ROUNDS}}`, y gana el que se alcance primero. El tope alcanzado
queda persistido: el loop lo reevalúa en cada vuelta (aunque esa vuelta no fixee nada)
hasta que el merge salga o el PR se cierre, y mientras siga alcanzado no pide más reviews.

**Timeout de ronda:** cada ronda (cada pedido de review del loop, incluida la
review inicial pedida en el paso 2-ter) tiene un reloj **por revisor**, en
`reviewerState.<perfil>`. Así el loop no queda vivo para siempre si un revisor nunca publica la
review: en el PR #29 la review de Codex de la ronda 1 quedó `running` 9,5 h y el loop esperó sin
hacer nada. Lo que sigue describe a Codex; cada perfil define su pedido, su reintento y su
evidencia de review terminada o fallida, y todos los campos (`lastReviewedSha`,
`reviewRequestedAt`, `reviewTimeoutRetries`, `reviewTimedOut`, `dropped`) son los de ese revisor.

- **Reloj**: `reviewRequestedAt` guarda el momento en que el loop posteó el `@codex review`
  de la ronda. El repost de un trigger sin 👀 (paso 2-bis) no lo reinicia, así que un
  trigger que Codex nunca leyó también termina en este timeout.
- **Vencimiento**: la ronda vence para ese revisor cuando pasaron `{{REVIEW_ROUND_TIMEOUT_MIN}}` min desde
  su `reviewRequestedAt` y no publicó una review **terminada** de su `lastReviewedSha`. La
  evidencia es la misma que en el «Fin de la última ronda» del paso 6. La 👀 y un estado
  `running` no frenan el reloj: muestran que Codex tomó el pedido, no que la review vaya a
  llegar, y el PR #29 quedó colgado justo en `running`.
- **Primer vencimiento**: reintentá una sola vez. Si `reviewTimeoutRetries` es menor que
  `{{REVIEW_ROUND_TIMEOUT_RETRIES}}`, reposteá `@codex review`. En la misma unidad, sumá 1
  a `reviewTimeoutRetries`, poné `reviewRequestedAt` en ahora, guardá el head actual en
  `lastReviewedSha` y persistí el JSON. **No sumes a `reviewRounds`**: una review que nunca
  llegó no consume el tope de rondas.
- **Segundo vencimiento**: el revisor queda **afuera**: poné `dropped: true` y
  `reviewTimedOut: true` en su `reviewerState`. Si quedan otros revisores activos no `dropped`,
  mandá una PushNotification de una línea («PR #N: Claude no publicó la review en X min; sigo
  solo con Codex», con X = `{{REVIEW_ROUND_TIMEOUT_MIN}}` × (`{{REVIEW_ROUND_TIMEOUT_RETRIES}}` + 1))
  y el loop sigue con ellos: un revisor `dropped` ya no bloquea el merge ni el fin de la última
  ronda, y la PushNotification del merge lo menciona. Tampoco bloquea el GATE DE CI: su workflow
  de review (por ejemplo `{{CLAUDE_REVIEW_WORKFLOW}}`) deja de ser esperado y su check en rojo o
  pendiente no cuenta, salvo que la rama base lo exija como check requerido (branch protection o
  ruleset): ahí el merge fallaría y aplica «Esperando al usuario». Si con él quedan **todos** `dropped`, la
  PushNotification es «PR #N: Codex no publicó la review en X min» (con los nombres de los que
  vencieron) y **auto-cancelá el loop** sin mergear. Si quedan ids en `inFlight`, esperá a que
  vuelvan sus subagentes y cancelá en la primera vuelta sin `inFlight`. Se auto-cancela, en vez
  de quedar vivo con un aviso, porque sin ninguna review no hay nada que procesar: cada vuelta
  del cron o del watcher gasta un turno del agente (unas 190 vueltas en las 9,5 h del PR #29) y
  el aviso queda perdido entre ellas. El JSON se conserva, así que relanzar retoma la misma ronda.
- **Review fallida**: si el último estado `codex-review-state:v1` del head actual trae
  `code_review.status == "failed"` («We couldn't complete this review»), Codex terminó sin
  revisar y no va a publicar nada más: cuenta como una review que no llegó, sin esperar al
  reloj. En el PR #52 no había regla para este estado y el loop se quedó esperando sin
  reloj, hasta que alguien reposteó a mano. La primera falla se trata como el primer
  vencimiento (un repost, sin sumar a `reviewRounds`). Si vuelve a fallar con los reintentos
  agotados, se trata como el segundo vencimiento (aviso, `dropped` y `reviewTimedOut: true`, y
  auto-cancelación sin mergear solo si ya no queda ningún revisor activo).
  - **Solo cuenta una falla posterior al pedido**: el resumen sigue en `failed` hasta que
    Codex arranca la review pedida. Por eso se compara el `updated_at` de ese comentario con
    `reviewRequestedAt`. Sin esa comparación, la vuelta siguiente al repost tomaría la misma
    falla como la segunda y cancelaría el loop antes de que Codex reintente.
  - **Sin hallazgos**: `has_any_findings: true` y `has_unresolved_findings: true` junto a
    `failed` no son hallazgos: Codex no publicó comentarios ni review, así que no hay nada que triagear.
- **Nunca mergea por sí sola**: una ronda vencida o una review `failed` no es una review limpia
  de ese revisor. Mientras el revisor no esté `dropped`, tampoco cuenta para el corte por
  convergencia, el tope de solo tests, el fin de la última ronda ni la última ronda por hallazgo menor, aunque la CI esté verde y no
  queden hallazgos abiertos. Ya `dropped`, el merge se decide con los demás revisores.
- **Relanzar tras el timeout**: el paso 2 de «Cómo relanzarlo» vuelve a activar a cada revisor
  con `dropped` o `reviewTimedOut` en `true`: pone los dos en `false` y su `reviewTimeoutRetries`
  en `0`. Como el reloj ya venció o la falla sigue siendo posterior al último pedido, la primera
  vuelta le repide la review y arranca un reloj nuevo. Relanzar no toca los campos de un revisor
  que no venció, así que no regala reintentos.

**Esperando al usuario:** cuando el loop queda frenado por algo que solo el usuario puede
resolver, por ejemplo un merge que el repo rechaza por su configuración, ninguna vuelta del
cron puede avanzar. Seguir corriéndolo cada `{{INTERVAL}}` solo gasta turnos y repite el mismo
aviso. Por eso, en ese caso:

- **Entrar**: poné `awaitingUser: {reason, since}` en el JSON (motivo en una línea, ISO-8601 UTC),
  mandá una PushNotification de una línea con el motivo y qué decisión hace falta, y borrá el
  cron del loop con `CronDelete`. El `Monitor` del PR sigue vivo (rearmalo al vencer): un head
  nuevo, un comentario o review de un revisor activo, o el PR cerrado disparan una vuelta como siempre.
- **En cada vuelta con `awaitingUser`**: primero rearmá el `Monitor` si no está vivo (también
  cuando la vuelta es el aviso de que venció), porque sin cron es lo único que despierta al
  loop. Después reevaluá solo lo que lo frenó (por ejemplo, volvé a
  intentar el merge con el método que corresponda hoy). Si sigue igual, terminá la vuelta en
  silencio, sin otra notificación. Si se destrabó o el monitor trajo un evento con trabajo
  nuevo, borrá `awaitingUser`, recreá el cron (paso 3 de «Cómo relanzarlo») y seguí normal.
- **Respuesta del usuario**: si el usuario contesta (cambió la configuración, eligió una
  opción o pidió seguir), borrá `awaitingUser` y relanzá el loop con «Cómo relanzarlo».
- No cambies la configuración del repo para salir de este estado salvo que el usuario lo pida.

**Sin espera de revisión humana:** el loop no frena el merge para que una persona
apruebe, sin importar qué archivos toque el PR ni el tamaño del diff. Los únicos
requisitos para mergear son la review limpia de cada revisor activo (o el corte por convergencia, el
tope de solo tests, el fin de la última ronda o la última ronda por hallazgo menor), el GATE DE CI y el merge autorizado
(`{{MERGE_ALLOWED}}` = `true`, paso 0-quater de «Cómo relanzarlo»). Ningún merge del loop
se consulta con el usuario: sin autorización, el loop avisa que el PR quedó listo para
mergear y se auto-cancela. Si el repo tiene branch protection que exige una aprobación, el merge
falla y el loop lo trata como cualquier merge fallido: avisa el motivo una vez y reintenta.

**Comando de merge.** Todo merge del loop pasa por `scripts/merge-pull-request.sh`, nunca por `gh pr merge` a mano.
Primero prueba `gh pr merge`; si GitHub lo rechaza porque el PR es parte de un stack («must be merged using the
asynchronous merge REST API», también con `PUT pulls/N/merge`), mergea con `PUT pulls/N/merge-async` y el head que
pasó el gate (siempre con `--match-head-commit`: sin él, merge-async usaría el head actual aunque no haya pasado el gate), y espera a que el PR quede `MERGED`. Imprime una línea: `MERGED gh|stack <commit>` (sale con 0) o
`FAILED <motivo>` (sale con 1, y el loop lo trata como un merge fallido). Tras un merge `stack`, GitHub retargetea
la capa siguiente a la rama base y rebasa él mismo las de arriba: sus ramas remotas cambian de SHA, así que hacé
`git fetch` antes de tocarlas. En ese caso el script no borra la rama mergeada, porque la capa siguiente todavía
puede usarla de base.

## Modo de fix: ejecución local o `@codex fix`

`{{FIX_MODE}}` decide quién aplica cada fix: `local` (por defecto, sesión principal con
`fix-in-ephemeral-clone`), `codex` (`@codex fix` en el hilo) o `auto` (Codex primero y local si falla).
El triage, la agrupación y el cierre son iguales en los tres. `codex` y `auto` solo aplican a los
hallazgos de Codex: los de otros revisores (por ejemplo Claude) van siempre `local`. Las reglas de `codex` y `auto` (dónde
se comenta, texto del pedido, respuestas y fallas) viven en
[references/fix-modes.md](references/fix-modes.md): leelo antes de usar uno de esos modos.

## Compatibilidad entre agentes

El prompt del loop (`references/prompt-template.md`) usa herramientas de Claude Code (`Monitor`, `CronCreate`/`CronList`/
`CronDelete`, `TaskStop`, `Agent`, `PushNotification`). Antes de lanzarlo, leé
[`references/agent-modes.md`](references/agent-modes.md) y elegí el modo según las
herramientas **realmente presentes en la sesión**, no según el nombre del agente
(protocolo común en [`agent-capabilities.md`](../../references/agent-capabilities.md)):

- **A. Monitor + cron** (Claude Code): el prompt de `references/prompt-template.md` tal cual.
- **B. Watcher en background** (Hermes): `scripts/wait-for-pr-event.sh` acotado en background
  con aviso al terminar, rearmado tras cada vuelta hasta `{{MAX_WATCH_CYCLES}}` ciclos.
- **C. Watcher en foreground dentro del turno** (Codex y otros agentes con terminal): el mismo
  script esperado en primer plano, ciclo por ciclo, hasta `{{MAX_INTURN_CYCLES}}` ciclos; cubre la
  escucha del PR, el respaldo por timeout y el relanzado tras `@codex review`.
- **D. Una ronda por invocación** (sin shell para comandos largos, o si el usuario lo pide): una
  vuelta del prompt, sin monitor, cron ni esperas, y cierre con instrucciones para relanzar.

En todos los modos se mantienen el dedup de `processed-<PR>.json`, los topes de rondas, el
timeout de ronda, el guard de auto-cancelación y los gates de merge (review limpia del head + CI verde). Lo que el
modo desactiva se reporta al cierre en `Limitaciones del agente`.

## Arranque automático al abrir un PR

Con `~/.work` este arranque no corre (ver «Gate de máquina de trabajo» arriba). Sin `~/.work`, cada vez que el agente abre un PR con `gh pr create`, lanzá este loop para ese PR **en el
mismo turno, sin preguntar ni esperar a que alguien lo pida**. Vale para cualquier flujo:
`feature-branch-pr`, `stacked-pr`, un release o un fix en otro repo. Así ningún PR queda
esperando las reviews de Codex o de Claude sin nadie que procese sus comentarios.

1. Leé el PR recién creado con `gh pr view <url-devuelta> --json number,headRefName,baseRefName,isDraft`
   y tomá de ahí `{{OWNER}}/{{REPO}}`, `{{PR}}` y `{{BRANCH}}`.
2. Seguí «Cómo relanzarlo» con el tope del paso 0 (por defecto
   `{{DEFAULT_MAX_REVIEW_ROUNDS}}`), **todos** los revisores que detecte el paso 0-ter (un solo
   loop para todos) y el modo de «Compatibilidad entre agentes». Si un revisor no hace la review
   automática, el paso (2-ter) del prompt la pide o arranca su reloj.
3. En el cierre del flujo que abrió el PR, reportá una línea con los revisores del loop: «Loop de
   Codex y Claude lanzado para el PR #N (tope R rondas)» (o «Loop de Codex…» si es uno solo).

No lo lances, y decí en una línea por qué, cuando:

- La base del PR es otra rama de feature (una capa intermedia de un stack). Mergearla
  antes que su parent rompe el stack. El loop se lanza cuando esa capa pasa a apuntar a
  la rama de integración (`develop`, `main`, `master` o la default del repo).
- El PR es la capa base de un stack que `stacked-pr` todavía está armando. El merge borra
  la rama que las capas siguientes usan de base. El loop se lanza cuando todas las capas
  están publicadas y el golden diff está validado.
- El PR es draft: GitHub no deja mergearlo.
- El usuario pidió explícitamente no lanzarlo.
- Ya hay un loop vivo para ese PR (cron, `Monitor` o watcher con su número): reutilizalo
  en vez de armar otro y sumale los revisores que le falten (paso 2 de «Cómo relanzarlo»).

## Cómo relanzarlo (cualquier PR)

0. Definí `{{MAX_REVIEW_ROUNDS}}` **sin preguntarle al usuario**: decide cuánto puede
   iterar el loop sin supervisión.
   - Si el pedido ya lo indica, usalo: un entero positivo («tope 5») o `sin límite` (el
     loop solo corta por review limpia, convergencia, hallazgo menor, tope de solo tests o cierre del PR).
   - Si no lo indica (o el valor no es un entero positivo ni «sin límite»), usá
     `{{DEFAULT_MAX_REVIEW_ROUNDS}}` rondas y seguí con el setup.

   No uses `AskUserQuestion` ni hagas una pregunta en el chat por el tope: el loop arranca
   directo. El tope elegido no cambia `{{MAX_TEST_ONLY_ROUNDS}}`, que sigue aplicando igual.
0-bis. Definí `{{MERGE_FLAG}}` (`--squash`, `--merge` o `--rebase`) según lo que el repo
   permite de verdad, también **sin preguntar**. Un flag fijo rompe el merge final en repos que
   desactivan ese método, y el loop se entera recién al final.
   - Métodos del repo: `gh api repos/{{OWNER}}/{{REPO}} --jq '[(select(.allow_squash_merge) | "squash"), (select(.allow_merge_commit) | "merge"), (select(.allow_rebase_merge) | "rebase")] | join(" ")'`.
   - Reglas de la rama base: `scripts/branch-rules.sh --repo {{OWNER}}/{{REPO}} --base <base> --jq '[.[] | select(.type=="pull_request") | .parameters.allowed_merge_methods // empty] as $sets | {restricted: ($sets | length > 0), methods: (if ($sets | length) == 0 then [] else reduce $sets[1:][] as $set ($sets[0]; map(select(. as $method | $set | index($method)))) end), linear: any(.[]; .type=="required_linear_history")}'` (el filtro va en `--jq` y no en un pipe a `jq`: sin `pipefail`, un pipe taparía el exit != 0 del helper). El helper imprime `[]` (sin rulesets: valen los métodos del repo y `linear` queda en `false`) solo ante el 403 «Upgrade to GitHub Pro» de un repo privado sin Pro; cualquier otro error sale con código distinto de 0: reportalo y no asumas que no hay reglas. GitHub aplica todas las reglas que caen sobre la rama, así que los métodos permitidos son la **intersección** de cada `allowed_merge_methods` (no la unión). Con `restricted: true`, el método tiene que estar en `methods` (si queda vacía, ninguno vale). Con `linear: true`, `merge` no vale.
   - Elegí el primero válido en este orden: el que pida el usuario, las instrucciones del repo o
     una memoria de ese repo; si no, `squash`, `merge`, `rebase`.
   - Si ninguno vale, lanzá el loop igual y avisá en una línea que el PR no se va a poder mergear
     (con los métodos del repo y de las reglas). Al llegar al merge se trata como un merge
     fallido: aviso una vez y loop vivo. No cambies la configuración del repo sin que el usuario
     lo pida.
0-ter. Definí el conjunto `{{REVIEWERS}}`, también **sin preguntar**, en este orden:
   - Los que pida el usuario o la skill que lanzó el loop (`claude-autofix-loop` asegura que
     esté `claude` y suma `codex` si el repo también lo tiene).
   - Si no, **todos** los revisores activos en el repo: `claude` si `.github/workflows/` del head
     tiene el workflow de `anthropics/claude-code-action` con `code-review` (perfil `claude`);
     `codex` si Codex revisa el repo (PRs recientes con comentarios de
     `chatgpt-codex-connector[bot]`) o si no se detectó ningún otro revisor.
   - Con el conjunto, completá los valores derivados: `{{REVIEWER_NAMES}}` (por ejemplo `Codex y
     Claude`), `{{REVIEWER_BOTS}}` (los bots de cada perfil, separados por comas) y, con `claude`,
     `{{CLAUDE_REVIEW_WORKFLOW}}`. Leé el archivo de cada perfil que no sea `codex`.
0-quater. Definí `{{MERGE_ALLOWED}}` (`true` o `false`), también **sin preguntar**. Comprobá
   `~/.work` con un solo comando de lectura (`test -e ~/.work` en bash o zsh, `Test-Path ~/.work`
   en PowerShell) en cada lanzamiento, también cuando el loop se pidió de forma explícita: el
   gate de máquina de trabajo no lo comprueba ante un pedido explícito, y sin este dato el loop
   programado mergearía en una máquina de trabajo aunque nadie lo haya pedido.
   - Sin `~/.work` (el comando corrió y confirmó que no está): `true`.
   - Con `~/.work`, o si no se puede comprobar: `true` solo si el usuario pidió mergear este PR de
     forma explícita (en el pedido que lanza o relanza el loop, o antes en la misma conversación;
     por ejemplo «fixeá los comentarios de Codex y mergeá el PR 12»); si no, `false`. Lanzar el
     loop o pedir que fixee no es pedir el merge.
0-quinquies. Comprobá si las firmas van a trabar el merge, al lanzar y en cada relanzamiento:
   `bash <skill-dir>/scripts/check-commit-signatures.sh --repo {{OWNER}}/{{REPO}} --pr {{PR}}`.
   Sin este chequeo, un commit sin firmar en una rama base que exige firmas recién aparece cuando
   GitHub rechaza el merge, con las reviews y la CI ya gastadas. Con cualquier resultado el loop
   arranca igual, porque los hallazgos se pueden fixear mientras tanto:
   - `OK …` (exit 0): seguí sin mencionarlo.
   - `UNSIGNED <sha>:<motivo> …` (exit 1): avisá en el mensaje de lanzamiento, con una
     PushNotification de una línea, qué commits traban el merge, y ofrecé re-firmarlos. Eso reescribe
     la rama con un force push, así que solo si el usuario lo autoriza para este PR corré
     `bash <skill-dir>/scripts/resign-commits.sh --repo {{OWNER}}/{{REPO}} --pr {{PR}} --expected-head <sha completo del head autorizado>`,
     sin rehacer sus pasos a mano. Pushea solo si el contenido no cambió y la rama no avanzó: ante
     `FAILED <motivo>`, contale el motivo y no fuerces el push. Hacelo con
     `inFlight` vacío. Tras `RESIGNED <viejo> <nuevo>`, el paso (1-ter) del prompt comprueba que el
     head nuevo equivale al anterior: si es así, la review hecha sigue valiendo y solo falta que
     pase la CI de los commits nuevos.
   - `UNKNOWN <motivo>` (exit 3): decí en una línea que no se pudo comprobar y por qué; no lo
     informes como que está todo firmado.
1. Reemplazá los placeholders del prompt de `references/prompt-template.md` (`{{OWNER}}`, `{{REPO}}`,
   `{{PR}}`, `{{BRANCH}}`, `{{MERGE_FLAG}}`, `{{MERGE_ALLOWED}}` y los del conjunto de revisores) por
   los del PR objetivo.
   Al invocar el usuario directamente esta skill con Codex activo, guardá
   `explicitCodexReview: true` en el estado del PR tras inicializarlo o migrarlo, también al
   unirte a un loop vivo. Ejecutá la vuelta de inmediato en ese único loop con el paso (5-a)
   actualizado. Solo un nuevo pedido del usuario activa la marca. El arranque automático,
   un evento, un cron o retomar la sesión conservan el valor existente (ausente equivale a
   `false`).
2. **Si ya hay un loop vivo para el PR** (cron, `Monitor` o watcher con su número), no armes otro:
   unite a él. Sumá a `reviewers` del JSON los perfiles de `{{REVIEWERS}}` que falten, inicializá su
   `reviewerState` (`{"lastReviewedSha":null,"reviewRequestedAt":null,"reviewTimeoutRetries":0,"reviewTimedOut":false,"dropped":false}`),
   persistí el JSON y avisá en una línea («Claude se sumó al loop vivo del PR #N»). Si sumaste
   algún perfil, poné además `finalMergePending: false` y `testOnlyRounds: 0` en la misma unidad:
   esos atajos persistidos del paso 6 mergean sin pedir reviews, así que, si quedaran en pie,
   mergearían sin esperar la review inicial del perfil nuevo. Desde ahí el merge vuelve a exigir
   su review terminada (review limpia, «Fin de la última ronda» o vencimiento que lo deja
   `dropped`). No toques el
   resto del estado (tampoco `mergeAllowed`, salvo que este pedido autorice el merge y el JSON traiga
   `false`: ahí ponelo en `true`). No hace falta reescribir el prompt del loop vivo, que conserva el
   `{{MERGE_ALLOWED}}` del lanzamiento: cada vuelta decide el merge con `mergeAllowed` del JSON
   (regla «MERGE AUTORIZADO» del prompt). El loop vivo atiende al perfil nuevo desde su próxima vuelta: rearma el `Monitor` con
   los bots nuevos y le pide la review inicial (paso 2-ter). Si el loop vivo es de una versión
   anterior de un solo revisor (monitor `Monitor claude-autofix PR #N`, o un loop que usa
   `processed-claude-<PR>.json`), no sabe atender varios: cancelalo (`CronDelete` + `TaskStop`) y
   seguí con este paso como un relanzamiento, con la migración de abajo.

   Si no hay loop vivo, inicializá el estado de dedup del PR en `{{STATE_FILE}}` (vacío procesa todo el
   backlog; con ids ya cargados procesa solo los nuevos), con un `reviewerState` por perfil de
   `{{REVIEWERS}}` (acá, `codex` y `claude`):
   ```
   {{STATE_FILE}}  ->  {"pr":{{PR}},"reviewers":["codex","claude"],"processedCommentIds":[],"inFlight":{},"codexAttempts":{},"delegationReplyIds":[],"reviewRounds":0,"testOnlyRounds":0,"testOnlyHeadSha":null,"finalMergePending":false,"awaitingUser":null,"mergeAllowed":{{MERGE_ALLOWED}},"outcomes":{},"resigned":{},"reviewerState":{"codex":{"lastReviewedSha":null,"reviewRequestedAt":null,"reviewTimeoutRetries":0,"reviewTimedOut":false,"dropped":false},"claude":{"lastReviewedSha":null,"reviewRequestedAt":null,"reviewTimeoutRetries":0,"reviewTimedOut":false,"dropped":false}}}
   ```
   (`reviewers` es el conjunto activo y manda sobre `{{REVIEWERS}}` del prompt; `reviewerState`
   guarda por perfil los campos del reloj de ronda que se describen abajo, más `dropped`, que queda
   en `true` cuando ese revisor venció o falló por segunda vez y el loop siguió sin él (ver «Timeout
   de ronda»); `inFlight` registra los comentarios que tienen un fix local o un pedido
   `@codex fix` trabajando; `codexAttempts` cuenta los pedidos a Codex por comment id;
   `delegationReplyIds` guarda los ids de los pedidos `@codex fix` y de las respuestas
   de Codex a esos pedidos; `reviewRounds` cuenta las rondas de review que pidió el loop (una por ronda, sin importar cuántos revisores);
   `testOnlyRounds` cuenta las rondas consecutivas cuyos commits solo tocaron tests o evals
   (ver «Tope de rondas de solo tests») y `testOnlyHeadSha` es el head de la última
   clasificación (o, antes de la primera, el head previo a los primeros fixes del loop);
   en `reviewerState.<perfil>`, `lastReviewedSha` es el head al pedirle la última review a ese
   revisor; `reviewRequestedAt` (ISO-8601 UTC) es el momento del pedido de la ronda en curso;
   `reviewTimeoutRetries` cuenta los reposts de esa ronda por vencimiento o por una review
   `failed` y `reviewTimedOut` queda en `true` cuando su ronda volvió a vencer o su review volvió
   a fallar (ver «Timeout de ronda»); `finalMergePending` queda en `true`
   cuando terminó la última ronda permitida y solo falta el merge final (ver «Tope de
   rondas»); `awaitingUser` es `{reason, since}` mientras el loop espera una decisión del
   usuario y `null` el resto del tiempo (ver «Esperando al usuario»); `mergeAllowed` es el
   `{{MERGE_ALLOWED}}` del último lanzamiento (paso 0-quater), o `true` si después un pedido unido
   al loop vivo autorizó el merge (paso 2); manda sobre el valor interpolado en el prompt y, en
   `false`, ninguna vuelta mergea
   (regla «MERGE NO AUTORIZADO» del prompt); `outcomes` es el registro de
   findings de la política de convergencia: `id -> {result, severity, round, path, reviewer, sha?, verification?, reason?}`,
   con `result` en `fixed`, `rejected`, `pre-existing`, `nit-skipped`, `edge-case` o
   `failed` y `reviewer` en el perfil del comentario. `resigned` es
   `sha re-firmado -> sha original` (paso 1-ter del prompt). Si falta alguna clave,
   el loop la trata como vacía o `0`.)
   Si el archivo ya existe (relanzar), conservalo y migralo si es de un solo revisor:
   - **Campos planos viejos** (`lastReviewedSha`, `reviewRequestedAt`, `reviewTimeoutRetries`,
     `reviewTimedOut` en la raíz): pasalos a `reviewerState.<perfil que tenían>` (`codex` en
     `processed-<PR>.json`) y borralos de la raíz. Sin `reviewers`, el conjunto es ese perfil más
     los de `{{REVIEWERS}}`.
   - **`processed-claude-<PR>.json` viejo**: fusioná sus `processedCommentIds`, `outcomes` y
     `delegationReplyIds` en el estado del PR (unión, sin duplicar), pasá sus campos de ronda a
     `reviewerState.claude`, sumá `claude` a `reviewers` y conservá el `reviewRounds` y el
     `testOnlyRounds` mayores. Después borrá el archivo viejo para que nadie lo vuelva a leer.
   - Perfiles de `{{REVIEWERS}}` que falten: sumalos a `reviewers` con un `reviewerState` vacío.
   - Si cualquiera de estos caminos sumó un perfil a `reviewers`, poné `finalMergePending: false`
     y `testOnlyRounds: 0`, como al unirse a un loop vivo: el perfil nuevo tiene que terminar su
     review inicial antes de que vuelva a valer un atajo de merge persistido.
   Después, por cada revisor con `reviewTimedOut` o `dropped` en `true`, ponelos en `false` y su
   `reviewTimeoutRetries` en `0`: el loop lo había dejado afuera (o se había auto-cancelado) por
   el «Timeout de ronda» y relanzarlo es pedir un reintento más. Si trae `awaitingUser`, ponelo en
   `null`: relanzar es la respuesta del usuario. Escribí siempre `mergeAllowed` con el
   `{{MERGE_ALLOWED}}` de este lanzamiento, aunque el archivo ya traiga otro valor.
   (`.codex-autofix/` está gitignored: es estado de runtime, no se commitea.)
3. Lanzá el loop pegando el prompt con el intervalo `{{INTERVAL}}`:
   ```
   /loop {{INTERVAL}} <pegá acá el prompt ya completado>
   ```
   O, más simple, decile a Claude: «relanzá el loop de revisores para el PR {{PR}}
   usando el skill codex-autofix-loop» y completa la plantilla por vos (con el tope de
   rondas del paso 0 y los revisores del paso 0-ter).

> **Variables globales del loop** (única fuente de verdad — cambiá SOLO estos
> números y se propagan a todo el documento):
> - `{{REVIEWERS}}` = lista de perfiles separados por comas, por ejemplo `codex,claude` (paso 0-ter
>   de «Cómo relanzarlo» y «Perfiles de revisor»). De ella salen `{{REVIEWER_NAMES}}` y
>   `{{REVIEWER_BOTS}}`, que no se editan a mano. En cada vuelta manda `reviewers` del JSON.
> - `{{STATE_FILE}}` = `.codex-autofix/processed-{{PR}}.json` — un solo estado por PR, para todos
>   los revisores.
> - `{{MONITOR_LABEL}}` = `Monitor codex-autofix PR #{{PR}}` — un solo monitor por PR.
> - `{{CLAUDE_REVIEW_WORKFLOW}}` = `Claude Code Review` — `name:` del workflow que revisa con
>   Claude; solo lo usa el perfil `claude`, que lo detecta en el repo al lanzar.
> - `{{INTERVAL_MIN}}` = `3` — minutos entre corridas del cron de respaldo (el disparador principal es el Monitor del PR).
> - Costo estimado de UN subagente (clone efímero + install + tests), usado para
>   calcular cuántos caben en paralelo según recursos libres:
>   - `{{CPU_PER_AGENT}}` = `1` — cores lógicos libres por subagente.
>   - `{{RAM_PER_AGENT_GB}}` = `2` — GB de RAM disponible por subagente.
>   - `{{DISK_PER_AGENT_GB}}` = `3` — GB de disco libre (en el tempdir) por subagente.
> - Reserva que nunca se reparte entre subagentes (queda para el sistema y la sesión):
>   - `{{RAM_RESERVE_GB}}` = `2`.
>   - `{{DISK_RESERVE_GB}}` = `5`.
> - `{{INFLIGHT_TTL_MIN}}` = `60` — minutos tras los cuales una entrada de
>   `inFlight` sin subagente vivo se considera huérfana y se libera.
> - `{{FIX_MODE}}` = `local` — `local`, `codex` o `auto` (ver «Modo de fix» y `references/fix-modes.md`). Usá
>   `codex` o `auto` solo si Codex tiene permiso de escritura en la rama del PR.
> - `{{CODEX_FIX_TTL_MIN}}` = `30` — minutos que se espera el commit de un pedido
>   `@codex fix` antes de darlo por fallido.
> - `{{CODEX_ACK_TIMEOUT_MIN}}` = `10` — minutos que se espera la reacción 👀 de Codex
>   sobre el pedido antes de darlo por no tomado.
> - `{{CODEX_FIX_MAX_ATTEMPTS}}` = `2` — pedidos `@codex fix` por comentario en modo
>   `codex` (en `auto` es siempre 1 antes de caer a local).
> - `{{CODEX_MAX_PARALLEL}}` = `2` — pedidos `@codex fix` simultáneos (no consumen
>   recursos locales, pero sí pushes concurrentes a la rama).
> - `{{MONITOR_POLL_SEC}}` = `30` — segundos entre consultas del `Monitor` que vigila
>   el PR mientras está abierto (30 s o más por rate limit).
> - `{{DEFAULT_MAX_REVIEW_ROUNDS}}` = `1` — una ronda después de la revisión inicial (ronda 0)
>   cuando el pedido no indica otro tope.
> - `{{MERGE_FLAG}}` = `--squash`, `--merge` o `--rebase`, el que permiten el repo y las reglas
>   de la rama base (paso 0-bis de «Cómo relanzarlo»).
> - `{{MERGE_ALLOWED}}` = `true` o `false` — si el loop puede mergear (paso 0-quater de «Cómo
>   relanzarlo»): `true` sin `~/.work`; con `~/.work`, solo si el usuario pidió el merge. Queda
>   persistido en `mergeAllowed` del JSON, que manda en cada vuelta sobre este valor; en `false`, cada camino de merge del prompt avisa que
>   el PR quedó listo y se auto-cancela en vez de mergear.
> - `{{MAX_REVIEW_ROUNDS}}` = el que indica el pedido o, si no indica ninguno,
>   `{{DEFAULT_MAX_REVIEW_ROUNDS}}` (paso 0 de «Cómo relanzarlo»): un entero positivo o
>   `sin límite` — `@codex review` que el loop puede postear tras corregir antes de cortar por falta de
>   convergencia (ver «Tope de rondas»).
> - `{{INITIAL_REVIEW_GRACE_MIN}}` = `5` — minutos desde que se abrió el PR que el loop
>   espera la review automática de Codex antes de pedirla con `@codex review` (paso 2-ter).
> - `{{REVIEW_ROUND_TIMEOUT_MIN}}` = `45` — minutos que el loop espera, desde el
>   pedido de review de una ronda, a que cada revisor publique la review terminada de su
>   `lastReviewedSha` (ver «Timeout de ronda»). Codex suele tardar entre 5 y 15 min. Los 45
>   dan margen para un PR grande o una cola lenta, y el timeout se evalúa en varias vueltas
>   del cron o del watcher antes de vencer.
> - `{{REVIEW_ROUND_TIMEOUT_RETRIES}}` = `1` — reposts de `@codex review` que el loop hace por
>   una ronda vencida antes de dejar a ese revisor `dropped` (o auto-cancelarse si era el último).
> - `{{MAX_TEST_ONLY_ROUNDS}}` = `3` — rondas consecutivas en las que los fixes solo tocan
>   tests o evals antes de dejar de pedir reviews y mergear (ver «Tope de rondas de solo
>   tests»). Aplica aunque se suba o se levante `{{MAX_REVIEW_ROUNDS}}`.
> - `{{TEST_PATH_PATTERNS}}` = `(^|/)(tests?|__tests__|evals?|e2e)/|\.(test|spec)\.[^/]+$|_test\.[^/]+$|\.bats$`
>   — regex extendida (`grep -E`) que identifica un archivo de tests o evals por su path.
>   Solo incluye convenciones inequívocas (`spec/` o `fixtures/` pueden ser contratos o datos
>   del producto); un repo puede ampliarla si sus convenciones lo justifican.
>
> Derivados (no los edites a mano; salen de `{{INTERVAL_MIN}}`):
> - `{{INTERVAL}}` = `{{INTERVAL_MIN}}m` (= `3m`) — intervalo de `/loop`.
> - `{{CRON}}` = `*/{{INTERVAL_MIN}} * * * *` (= `*/3 * * * *`) — cron equivalente
>   para identificar el job en `CronList`.

El disparador principal es un `Monitor` del PR (paso 0 del prompt): consulta GitHub cada
`{{MONITOR_POLL_SEC}}` s y corre una vuelta apenas hay un head nuevo, un comentario o review
de cualquier revisor activo o un cambio en los checks. El cron de `{{INTERVAL}}` queda como respaldo para los
timeouts y para rearmar el monitor si murió. Monitor y cron son session-only: si cerrás
Claude, hay que relanzarlo. El loop se
**auto-cancela** en estos casos: (a) cuando el PR deja de estar `OPEN`
(mergeado/cerrado/borrado); (b) cuando **cada** revisor activo no `dropped` publicó una
**review limpia** para el head actual, no quedan ítems pendientes de ninguno y pasa el gate de CI (o se da el corte
por convergencia): ahí el loop **mergea el PR** sin esperar revisión humana y se corta
solo; (c) cuando termina la última ronda permitida (`{{MAX_REVIEW_ROUNDS}}`) o una review de
Codex trae un único hallazgo `P2` o menor («Última ronda por hallazgo menor»): ahí también
mergea sin preguntar tras el gate de CI; (d) cuando se alcanzan
`{{MAX_TEST_ONLY_ROUNDS}}` rondas seguidas que solo corrigen tests y el PR se mergea tras el
gate de CI; (e) cuando todos los revisores quedaron `dropped` porque su review venció por
segunda vez o volvió a terminar `failed` (ver «Timeout de ronda»): ahí avisa y corta **sin
mergear**; si queda alguno activo, el loop sigue con él. Con `{{MERGE_ALLOWED}}` =
`false`, en (b), (c) y (d) tampoco mergea: avisa que el PR quedó listo para mergear y corta igual. La review limpia de Codex se reconoce por el estado JSON de su resumen
(`<!-- codex-review-state:v1 {...} -->` sin hallazgos) o, en el formato viejo, por el
texto "Codex Review: Didn't find any major issues" (ver paso 5-bis); la de cada otro revisor, por
la regla de su perfil.

## Prompt (plantilla parametrizable)

La vuelta del loop, paso por paso (guard de auto-cancelación, monitor, triage, fan-out,
cierre, gate de CI, merge y pedido de review), vive en
[references/prompt-template.md](references/prompt-template.md). Leela entera antes de la primera
vuelta; el prompt del cron le pide al agente seguirla con los placeholders ya completados.

## Plantilla de comentario de cierre

Vive en [`codex-comment-closeout`](../codex-comment-closeout/SKILL.md), junto con su
regla de paridad con el step «Cerrar comentario» del Action
`.github/workflows/codex-autofix.yml`.

## Notas

Por qué el loop agrupa por archivo, reintegra antes de pushear, separa las tres fuentes de
comentarios o pide reviews sin texto extra: [references/design-notes.md](references/design-notes.md).
