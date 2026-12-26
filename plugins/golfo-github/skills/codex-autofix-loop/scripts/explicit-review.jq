# Transición pura. El dueño del loop publica en GitHub y persiste .state.
def result($action): {action: $action, state: .state};
def clear: del(.state.explicitCodexReview, .state.awaitingExplicitReview);
def timestamp: fromdateiso8601;
# Los comentarios de revisión limpia muestran el SHA abreviado a diez dígitos.
def requested_receipt($requested):
  .receipt.commit as $commit
  | $commit == $requested or (($commit // "" | test("^[0-9a-f]{10,40}$")) and ($requested | startswith($commit)));
def requested($when):
  ($when | timestamp) as $start
  | .state.reviewerState.codex as $agent
  | if $agent.lastReviewedSha == .head and $agent.reviewRequestedAt == $when then .
    else
      .state.reviewRounds = ((.state.reviewRounds // 0) + 1)
      | .state.reviewerState.codex += {lastReviewedSha: .head, reviewRequestedAt: $when, reviewTimeoutRetries: 0}
    end
  | .state.finalMergePending = false
  | .state.testOnlyRounds = 0
  | .state.awaitingExplicitReview = {head: .head, since: $when}
  | del(.state.explicitCodexReview)
  | result("wait");

.state.awaitingExplicitReview as $waiting
| if ($waiting == null and .state.explicitCodexReview != true) then result("normal")
  elif (.head | type) != "string" or .head == "" or (.state | type) != "object" then error("Falta el head o el estado del PR")
  elif .state.reviewerState.codex.dropped then clear | result("normal")
  elif $waiting != null then
    # Un resumen anterior del mismo SHA no acredita el pedido ni su reintento.
    ([ $waiting.since, (.state.reviewerState.codex | select(.lastReviewedSha == $waiting.head) | .reviewRequestedAt) ] | map(select(. != null) | timestamp) | max) as $since
    | if requested_receipt($waiting.head) and .receipt.at != null and (.receipt.at | timestamp) > $since
      then clear | result("normal")
      else result("wait") end
  elif .postedAt != null then requested(.postedAt)
  elif .blocked != false or ((.state.inFlight // {}) | length) > 0 then result("resolve")
  elif .hadFindings == false or .clean == true then clear | result("normal")
  elif .hadFindings != true or .clean != false or (has("pendingAt") | not) then error("Falta comprobar la revisión de Codex")
  elif .pendingAt != null then requested(.pendingAt)
  else result("publish") end
