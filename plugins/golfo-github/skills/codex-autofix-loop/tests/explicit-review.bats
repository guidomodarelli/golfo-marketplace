#!/usr/bin/env bats

setup() {
  helper="$BATS_TEST_DIRNAME/../scripts/explicit-review.jq"
  input='{"state":{"explicitCodexReview":true,"reviewRounds":1,"finalMergePending":true,"testOnlyRounds":3},"head":"abc","hadFindings":true,"clean":false,"pendingAt":null,"blocked":false}'
}

decide() { jq -e -f "$helper" <<< "$1"; }

@test "pide una sola revisión aunque se agotaron los topes" {
  decide "$input" | jq -e '.action=="publish" and .state.reviewRounds==1'
  posted=$(decide "$(jq '.postedAt="2026-12-26T20:00:00Z"' <<< "$input")")
  jq -e '.action=="wait" and .state.reviewRounds==2 and .state.finalMergePending==false and .state.testOnlyRounds==0' <<< "$posted"
  decide "$(jq --argjson posted "$posted" '.state=$posted.state' <<< "$input")" | jq -e '.action=="wait" and .state.reviewRounds==2'
}

@test "adopta un pedido registrado sin contar la ronda dos veces" {
  decide "$(jq '.pendingAt="2026-12-26T20:00:00Z" | .state.reviewerState.codex={lastReviewedSha:.head,reviewRequestedAt:.pendingAt,reviewTimeoutRetries:1}' <<< "$input")" |
    jq -e '.action=="wait" and .state.reviewRounds==1 and .state.reviewerState.codex.reviewTimeoutRetries==1'
}

@test "solo el recibo posterior al pedido y del mismo commit habilita el cierre" {
  pending=$(jq '.state.awaitingExplicitReview={head:.head,since:"2026-12-26T20:00:00Z"} | .receipt={commit:.head,at:"2026-12-26T19:59:00Z"}' <<< "$input")
  decide "$pending" | jq -e '.action=="wait"'
  fresh=$(jq '.receipt.at="2026-12-26T20:00:01Z"' <<< "$pending")
  decide "$(jq '.receipt.commit="otro"' <<< "$fresh")" | jq -e '.action=="wait"'
  decide "$(jq '.head="0123456789abcdef" | .state.awaitingExplicitReview.head=.head | .receipt.commit="0123456789"' <<< "$fresh")" | jq -e '.action=="normal"'
  decide "$(jq '.state.reviewerState.codex={lastReviewedSha:.head,reviewRequestedAt:"2026-12-26T20:00:03Z"}' <<< "$fresh")" | jq -e '.action=="wait"'
  decide "$fresh" | jq -e '.action=="normal" and (.state.awaitingExplicitReview==null) and (.state.explicitCodexReview==null)'
}

@test "espera fixes, respeta la revisión limpia y conserva el flujo automático" {
  decide "$(jq '.state.inFlight={"42":{}}' <<< "$input")" | jq -e '.action=="resolve"'
  decide "$(jq '.clean=true' <<< "$input")" | jq -e '.action=="normal" and .state.explicitCodexReview==null'
  decide "$(jq 'del(.state.explicitCodexReview)' <<< "$input")" | jq -e '.action=="normal"'
}

@test "los fixes de la revisión pedida no habilitan otra excepción" {
  advanced=$(jq 'del(.state.explicitCodexReview) | .state.reviewRounds=2 | .state.awaitingExplicitReview={head:.head,since:"2026-12-26T20:00:00Z"} | .head="nuevo"' <<< "$input")
  decide "$advanced" | jq -e '.action=="wait"'
  decide "$(jq '.receipt={commit:"abc",at:"2026-12-26T20:01:00Z"}' <<< "$advanced")" |
    jq -e '.action=="normal" and .state.reviewRounds==2 and .state.awaitingExplicitReview==null'
}

@test "adopta el pedido manual aunque el resumen anterior esté limpio" {
  decide "$(jq '.clean=true | .hadFindings=false | .pendingAt="2026-12-26T20:00:00Z"' <<< "$input")" |
    jq -e '.action=="wait" and .state.awaitingExplicitReview.head=="abc" and .state.finalMergePending==false'
}

@test "el reintento reemplaza el commit esperado sin sumar rondas" {
  retry=$(jq 'del(.state.explicitCodexReview) | .state.awaitingExplicitReview={head:"anterior",since:"2026-12-26T20:00:00Z"} | .state.reviewerState.codex={lastReviewedSha:.head,reviewRequestedAt:"2026-12-26T20:05:00Z",reviewTimeoutRetries:1} | .receipt={commit:"anterior",at:"2026-12-26T20:05:01Z"}' <<< "$input")
  decide "$retry" | jq -e '.action=="wait" and .state.awaitingExplicitReview=={head:"abc",since:"2026-12-26T20:05:00Z"} and .state.reviewRounds==1'
  decide "$(jq '.receipt.commit=.head' <<< "$retry")" | jq -e '.action=="normal" and .state.awaitingExplicitReview==null and .state.reviewRounds==1'
}
