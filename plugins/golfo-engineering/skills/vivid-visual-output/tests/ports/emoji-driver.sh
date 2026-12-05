#!/usr/bin/env bash
# Driver de paridad de la versión de bash (tests/emoji-parity.test.mjs). Lee un caso por línea, con los campos
# separados por U+001F y un último campo «.» que marca el final, y escribe una línea por caso con el resultado:
#
#   emojiFor␟valor␟categoría␟.          -> ok␟emoji, none o error
#   flagForCountryCode␟código␟.         -> ok␟bandera o none
#   decorateGroup␟categoría␟1|0␟v1…␟.   -> decorated|plain␟etiqueta1…
#   splitLabel␟etiqueta␟.               -> ok␟emoji␟texto o none␟texto
#   verifyGroups␟json␟.                 -> findings␟rule␞group␞label␞detail… (␞ = U+001E)
#   codePoints␟texto␟.                  -> sus code points en hexadecimal, separados por espacios
#   encode␟code point hexadecimal␟.     -> el carácter
#
# Bash 3.2 o más nuevo: lo corre la CI de macOS con /bin/bash.

# shellcheck source=../../scripts/emoji/verify.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../scripts/emoji" && pwd)/verify.sh"

FIELD=$'\037'
RECORD=$'\036'

while IFS="$FIELD" read -r -a fields; do
  case ${fields[0]} in
    emojiFor)
      emoji_for "${fields[1]}" "${fields[2]}" 2>/dev/null
      case $? in 0) printf 'ok%s%s\n' "$FIELD" "$REPLY" ;; 1) printf 'none\n' ;; *) printf 'error\n' ;; esac
      ;;
    flagForCountryCode)
      if emoji_flag_for_country_code "${fields[1]}"; then printf 'ok%s%s\n' "$FIELD" "$REPLY"; else printf 'none\n'; fi
      ;;
    decorateGroup)
      options=()
      [ -n "${fields[1]}" ] && options+=(--category "${fields[1]}")
      [ "${fields[2]}" = 0 ] && options+=(--no-color)
      count=$(( ${#fields[@]} - 4 ))
      emoji_decorate_group "${options[@]}" -- "${fields[@]:3:count}"
      line=plain
      [ "$EMOJI_DECORATED" = true ] && line=decorated
      for label in "${EMOJI_LABELS[@]}"; do line+=$FIELD$label; done
      printf '%s\n' "$line"
      ;;
    splitLabel)
      if emoji_split_label "${fields[1]}"; then printf 'ok%s%s%s%s\n' "$FIELD" "$EMOJI_SPLIT_EMOJI" "$FIELD" "$EMOJI_SPLIT_TEXT"
      else printf 'none%s%s\n' "$FIELD" "$EMOJI_SPLIT_TEXT"
      fi
      ;;
    verifyGroups)
      emoji_parse_groups_json "${fields[1]}"
      emoji_reset_findings
      emoji_verify_groups
      line=findings
      for (( index = 0; index < ${#EMOJI_FINDING_RULES[@]}; index += 1 )); do
        line+=$FIELD${EMOJI_FINDING_RULES[index]}$RECORD${EMOJI_FINDING_GROUPS[index]}$RECORD${EMOJI_FINDING_LABELS[index]}$RECORD${EMOJI_FINDING_DETAILS[index]}
      done
      printf '%s\n' "$line"
      ;;
    codePoints)
      _emoji_decode "${fields[1]}"
      line=''
      for cp in "${_EMOJI_CPS[@]}"; do
        printf -v hex '%X' "$cp"
        line+="${line:+ }$hex"
      done
      printf '%s\n' "$line"
      ;;
    encode)
      _emoji_encode $(( 16#${fields[1]} ))
      printf '%s\n' "$REPLY"
      ;;
    *) printf 'unknown\n' ;;
  esac
done
