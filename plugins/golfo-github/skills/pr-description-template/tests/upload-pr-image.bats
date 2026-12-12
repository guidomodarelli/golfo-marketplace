#!/usr/bin/env bats

setup() {
  helper="$BATS_TEST_DIRNAME/../scripts/upload-pr-image.sh"
  export ASSET_TEST_DIR="$BATS_TEST_TMPDIR"
  export PATH="$ASSET_TEST_DIR:$PATH"
  image="$ASSET_TEST_DIR/portada.png"
  printf 'imagen' > "$image"
  cat > "$ASSET_TEST_DIR/gh" <<'FAKE_GH'
#!/usr/bin/env bash
set -eu
case "$*" in
  "api repos/owner/repo/branches/pr-assets --silent") exit 0 ;;
  "api repos/owner/repo/contents/vercel.json?ref=pr-assets --silent")
    [[ "$SCENARIO" != creating ]]; exit ;;
  "api repos/owner/repo/contents/"*"?ref=pr-assets --silent") exit 0 ;;
  "api repos/owner/repo/contents/tema/portada.png?ref=pr-assets --jq .sha")
    if [[ "$SCENARIO" == creating ]]; then echo '{"message":"Not Found"}'; exit 1; fi
    if [[ -f "$ASSET_TEST_DIR/writes" ]]; then echo modified; else echo original; fi
    exit 0 ;;
  "api -X PUT repos/owner/repo/contents/"*" --input "*)
    printf '%s\n' "$4" >> "$ASSET_TEST_DIR/writes"
    count=$(grep -c '^repos/' "$ASSET_TEST_DIR/writes")
    cp "$6" "$ASSET_TEST_DIR/request-$count"
    case "$SCENARIO" in
      moved) if (( count > 1 )); then exit 0; fi ;;
      creating) if (( count == 2 || count == 4 )); then exit 0; fi ;;
      busy) ;;
      edited)
        if (( count > 1 )); then
          echo 'gh: portada.png does not match the expected SHA (HTTP 409)' >&2
          exit 1
        fi ;;
      denied) echo 'gh: Forbidden (HTTP 403)' >&2; exit 1 ;;
    esac
    echo 'gh: is at aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa but expected bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb (HTTP 409)' >&2
    exit 1 ;;
  *) echo "gh inesperado: $*" >&2; exit 2 ;;
esac
FAKE_GH
  chmod +x "$ASSET_TEST_DIR/gh"
}

@test "si otro PR mueve pr-assets, conserva la misma solicitud y devuelve una sola URL" {
  run env SCENARIO=moved bash "$helper" owner/repo tema "$image"
  [ "$status" -eq 0 ]
  [ "$output" = 'https://github.com/owner/repo/blob/pr-assets/tema/portada.png?raw=true' ]
  [ "$(wc -l < "$ASSET_TEST_DIR/writes")" -eq 2 ]
  cmp "$ASSET_TEST_DIR/request-1" "$ASSET_TEST_DIR/request-2"
  jq -e '.sha == "original" and .branch == "pr-assets" and (.content | @base64d) == "imagen"' "$ASSET_TEST_DIR/request-2"
}

@test "al crear archivos conserva la protección de despliegue y reintenta sin agregar un SHA" {
  run env SCENARIO=creating bash "$helper" owner/repo tema "$image"
  [ "$status" -eq 0 ]
  [ "$output" = 'https://github.com/owner/repo/blob/pr-assets/tema/portada.png?raw=true' ]
  [ "$(grep -c '/vercel.json$' "$ASSET_TEST_DIR/writes")" -eq 2 ]
  [ "$(grep -c '/tema/portada.png$' "$ASSET_TEST_DIR/writes")" -eq 2 ]
  cmp "$ASSET_TEST_DIR/request-1" "$ASSET_TEST_DIR/request-2"
  cmp "$ASSET_TEST_DIR/request-3" "$ASSET_TEST_DIR/request-4"
  jq -e '(.content | @base64d | fromjson | .git.deploymentEnabled) == false' "$ASSET_TEST_DIR/request-2"
  jq -e '(has("sha") | not) and (.content | @base64d) == "imagen"' "$ASSET_TEST_DIR/request-4"
}

@test "si la misma imagen cambia durante el reintento, respeta su versión y comunica el conflicto" {
  run env SCENARIO=edited bash "$helper" owner/repo tema "$image"
  [ "$status" -eq 1 ]
  [[ "$output" == *"does not match the expected SHA (HTTP 409)"* ]]
  [ "$(wc -l < "$ASSET_TEST_DIR/writes")" -eq 2 ]
  jq -e '.sha == "original"' "$ASSET_TEST_DIR/request-2"
}

@test "limita los reintentos de una rama ocupada y no devuelve una URL falsa" {
  run env SCENARIO=busy bash "$helper" owner/repo tema "$image"
  [ "$status" -eq 1 ]
  [ "$(wc -l < "$ASSET_TEST_DIR/writes")" -eq 3 ]
  [[ "$output" == *"but expected"*"HTTP 409"* ]]
  [[ "$output" != *"https://"* ]]
}

@test "los errores de permisos se informan en el primer intento" {
  run env SCENARIO=denied bash "$helper" owner/repo tema "$image"
  [ "$status" -eq 1 ]
  [ "$output" = 'gh: Forbidden (HTTP 403)' ]
  [ "$(wc -l < "$ASSET_TEST_DIR/writes")" -eq 1 ]
}
