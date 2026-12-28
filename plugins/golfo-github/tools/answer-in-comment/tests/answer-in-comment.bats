#!/usr/bin/env bats

# answer-in-comment.sh only talks to GitHub through `gh`. The fake `gh` keeps the comment body in a file,
# so the tests check the body GitHub would end up with.

setup() {
  ANSWER_SCRIPT="${BATS_TEST_DIRNAME}/../answer-in-comment.sh"
  FAKE_DIR="${BATS_TEST_TMPDIR}/gh"
  mkdir -p "${FAKE_DIR}/bin"
  export FAKE_DIR
  : > "${FAKE_DIR}/calls"
  printf 'Agregá un test.\n\nY actualizá el README.' > "${FAKE_DIR}/body"
  printf '✅ **Fix aplicado** en `abcdef1`.\n\nDetalle de la respuesta.\n' > "${FAKE_DIR}/answer.md"
  cat > "${FAKE_DIR}/bin/gh" <<'FAKE_GH'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$FAKE_DIR/calls"
save() { for argument in "$@"; do case "$argument" in body=*) printf '%s' "${argument#body=}" > "$FAKE_DIR/$target" ;; esac; done; }
case "$*" in
  "api -X PATCH repos/acme/docs/"*"/comments/901"*) target=reply; save "$@"; echo https://github.test/reply ;;
  "api -X PATCH"*|"api -X PUT"*)
    if [ -f "$FAKE_DIR/edit-error" ]; then cat "$FAKE_DIR/edit-error" >&2; exit 1; fi
    target=body; save "$@"
    # The author edits the comment right after the first update.
    if [ -f "$FAKE_DIR/author-edit" ]; then
      { cat "$FAKE_DIR/author-edit"; printf '\n\n'; cat "$FAKE_DIR/body"; } > "$FAKE_DIR/merged"
      mv "$FAKE_DIR/merged" "$FAKE_DIR/body"; rm "$FAKE_DIR/author-edit"
    fi ;;
  "api -X POST"*) target=reply; save "$@"; echo https://github.test/reply ;;
  "api --paginate"*) if [ -f "$FAKE_DIR/previous-reply" ]; then cat "$FAKE_DIR/previous-reply"; fi ;;
  *"--jq .html_url") [ ! -f "$FAKE_DIR/deleted" ] || { echo 'gh: Not Found (HTTP 404)' >&2; exit 1; }; echo https://github.test/original ;;
  *"--jq .body") cat "$FAKE_DIR/body" ;;
  *) echo "fake gh: unexpected call: $*" >&2; exit 64 ;;
esac
FAKE_GH
  chmod +x "${FAKE_DIR}/bin/gh"
  export PATH="${FAKE_DIR}/bin:${PATH}"
}

answer() { bash "$ANSWER_SCRIPT" --repo acme/docs --pr 7 --comment 66 --kind "$1" --body-file "${2:-$FAKE_DIR/answer.md}"; }

@test "adds the answer below the author's text, behind a divider, without a new comment" {
  run answer general

  [ "$status" -eq 0 ]
  [ "$output" = "answer-in-comment: comment 66 mode=edited url=https://github.test/original" ]
  [ "$(cat "$FAKE_DIR/body")" = 'Agregá un test.

Y actualizá el README.

<!-- golfo-closeout:start -->

---

### 📝 Respuesta

✅ **Fix aplicado** en `abcdef1`.

Detalle de la respuesta.

<!-- golfo-closeout:end -->' ]
  ! grep -q -- '-X POST' "$FAKE_DIR/calls"
}

@test "edits each kind of comment through its own endpoint" {
  run answer inline
  [ "$status" -eq 0 ]
  grep -q 'api -X PATCH repos/acme/docs/pulls/comments/66' "$FAKE_DIR/calls"

  run answer review
  [ "$status" -eq 0 ]
  grep -q 'api -X PUT repos/acme/docs/pulls/7/reviews/66' "$FAKE_DIR/calls"
}

@test "a second answer replaces the first and keeps text the author added after it" {
  answer general
  printf '\n\nAgregado después.' >> "$FAKE_DIR/body"
  printf 'ℹ️ **Sin cambios.**\n\nSegunda respuesta.\n' > "$FAKE_DIR/second.md"

  run answer general "$FAKE_DIR/second.md"

  [ "$status" -eq 0 ]
  [ "$(grep -c 'golfo-closeout:start' "$FAKE_DIR/body")" -eq 1 ]
  grep -q 'Agregado después.' "$FAKE_DIR/body"
  grep -q 'Segunda respuesta' "$FAKE_DIR/body"
  ! grep -q 'Fix aplicado' "$FAKE_DIR/body"
}

@test "drops the back-link of the older format" {
  printf 'Pedido.\r\n\r\n---\n↪️ Respondido en [este comentario](https://github.test/old).\n\n<!-- inline-thread-autofix: issuecomment-backlink:66 -->' > "$FAKE_DIR/body"

  run answer general

  [ "$status" -eq 0 ]
  ! grep -q 'Respondido en' "$FAKE_DIR/body"
  grep -q '^Pedido\.' "$FAKE_DIR/body"
}

@test "keeps the author's own dividers and shell characters untouched" {
  printf '%s' 'Uso `$(rm)` y \n literal.

---

> cita & "comillas"' > "$FAKE_DIR/body"
  cp "$FAKE_DIR/body" "$FAKE_DIR/original"

  run answer general

  [ "$status" -eq 0 ]
  [[ "$(cat "$FAKE_DIR/body")" == "$(cat "$FAKE_DIR/original")"* ]]
}

@test "publishes a separate reply that links the original when GitHub rejects the edit" {
  echo 'gh: Must have write access (HTTP 403)' > "$FAKE_DIR/edit-error"

  run answer general

  [ "$status" -eq 0 ]
  [ "$output" = "answer-in-comment: comment 66 mode=reply url=https://github.test/reply" ]
  grep -q 'api -X POST repos/acme/docs/issues/7/comments' "$FAKE_DIR/calls"
  [ "$(head -n 1 "$FAKE_DIR/reply")" = '↩️ En respuesta a [este comentario](https://github.test/original).' ]
}

@test "falls back to the thread for an inline comment" {
  echo 'gh: Forbidden (HTTP 403)' > "$FAKE_DIR/edit-error"

  run answer inline

  [ "$status" -eq 0 ]
  grep -q 'api -X POST repos/acme/docs/pulls/7/comments/66/replies' "$FAKE_DIR/calls"
  [[ "$(head -n 1 "$FAKE_DIR/reply")" == '✅ **Fix aplicado**'* ]]
}

@test "edits the earlier separate reply instead of posting another" {
  echo 'gh: Forbidden (HTTP 403)' > "$FAKE_DIR/edit-error"
  echo 901 > "$FAKE_DIR/previous-reply"

  run answer general

  [ "$status" -eq 0 ]
  grep -q 'api -X PATCH repos/acme/docs/issues/comments/901' "$FAKE_DIR/calls"
  ! grep -q -- '-X POST' "$FAKE_DIR/calls"
}

@test "keeps what the author adds between the edit and its verification" {
  printf 'Y sumá otro pedido.' > "$FAKE_DIR/author-edit"

  run answer general

  [ "$status" -eq 0 ]
  [[ "$(cat "$FAKE_DIR/body")" == 'Y sumá otro pedido.'*'Agregá un test.'*'### 📝 Respuesta'* ]]
  [ "$(grep -c 'golfo-closeout:start' "$FAKE_DIR/body")" -eq 1 ]
}

@test "a server error fails without posting a reply" {
  echo 'gh: Bad Gateway (HTTP 502)' > "$FAKE_DIR/edit-error"

  run answer general

  [ "$status" -eq 1 ]
  [[ "$output" == *"HTTP 502"* ]]
  ! grep -q -- '-X POST' "$FAKE_DIR/calls"
}

@test "a deleted comment fails before publishing anything" {
  touch "$FAKE_DIR/deleted"

  run answer general

  [ "$status" -eq 1 ]
  [[ "$output" == *"nothing was published"* ]]
  ! grep -q -- '-X ' "$FAKE_DIR/calls"
}

@test "refuses to cut a block that lost its end" {
  printf 'Pedido.\n\n<!-- golfo-closeout:start -->\n\nTexto del autor.' > "$FAKE_DIR/body"

  run answer general

  [ "$status" -eq 1 ]
  [[ "$output" == *"without its end"* ]]
  ! grep -q -- '-X ' "$FAKE_DIR/calls"
}

@test "rejects a free-form answer before calling GitHub" {
  echo 'Listo, corregido.' > "$FAKE_DIR/free.md"

  run answer general "$FAKE_DIR/free.md"

  [ "$status" -eq 2 ]
  [[ "$output" == *"template header"* ]]
  [ ! -s "$FAKE_DIR/calls" ]
}
