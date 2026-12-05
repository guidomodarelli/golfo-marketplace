#!/usr/bin/env bash
# Verificador de emojis en etiquetas de salida para bash: la versión de verify.mjs, con las mismas reglas
# (references/terminal.md, «Emojis»):
#
# - all-or-none: en un grupo, todas las etiquetas llevan emoji o ninguna.
# - variation-selector: sin U+FE0F.
# - single-grapheme: el emoji es un solo grapheme.
# - wide-presentation: se dibuja como emoji (ancho 2) sin U+FE0F: Emoji_Presentation o una bandera.
# - emoji-alone: el emoji va junto a una palabra, con letras o dígitos.
# - inconsistent-emoji: el mismo valor lleva el mismo emoji en todos los grupos.
#
# Como CLI: bash verify.sh grupos.json (o por stdin), con el JSON de verify.mjs. Sale con 0 sin hallazgos, 1 con
# hallazgos y 2 si la entrada no es válida.
# Como funciones: source verify.sh; emoji_add_group entornos '🧪 test' '🚨 prod'; emoji_verify_groups; los hallazgos
# quedan en EMOJI_FINDING_RULES, EMOJI_FINDING_GROUPS, EMOJI_FINDING_LABELS y EMOJI_FINDING_DETAILS.
# Bash 3.2 (el de macOS) o más nuevo, sin jq ni otras dependencias.
#
# Paridad: escribe los mismos bytes que verify.mjs. Un cambio de comportamiento acá va también en las otras versiones
# y en tests/emoji-parity.test.mjs (references/terminal.md, «Paridad entre lenguajes»).

# shellcheck source=catalog.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/catalog.sh"

EMOJI_VERIFY_EXIT_OK=0
EMOJI_VERIFY_EXIT_FINDINGS=1
EMOJI_VERIFY_EXIT_USAGE=2
EMOJI_VARIATION_SELECTOR_16=65039
EMOJI_ZERO_WIDTH_JOINER=8205
EMOJI_GROUPS_SHAPE_ERROR='emoji/verify: se espera { "groups": [{ "name": "...", "labels": ["🧪 test", ...] }] } o el array de grupos.'

# Grupos a verificar: un nombre por grupo y sus etiquetas, todas seguidas en EMOJI_GROUP_LABELS.
emoji_reset_groups() {
  EMOJI_GROUP_NAMES=()
  EMOJI_GROUP_FIRST=()
  EMOJI_GROUP_COUNT=()
  EMOJI_GROUP_LABELS=()
}
emoji_reset_groups

# Agrega un grupo: emoji_add_group NOMBRE ETIQUETA...
emoji_add_group() {
  local group=${#EMOJI_GROUP_NAMES[@]} label
  EMOJI_GROUP_NAMES[group]=$1
  shift
  EMOJI_GROUP_FIRST[group]=${#EMOJI_GROUP_LABELS[@]}
  EMOJI_GROUP_COUNT[group]=$#
  for label in "$@"; do EMOJI_GROUP_LABELS[${#EMOJI_GROUP_LABELS[@]}]=$label; done
}

# Corta los _EMOJI_CPS decodificados en graphemes, como Intl.Segmenter: deja en _EMOJI_GRAPHEME_STARTS el índice de
# inicio de cada uno. Corta antes y después de un control (salvo CR LF); junta las marcas y modificadores (Extend), el
# ZWJ, las SpacingMark con lo anterior y los Prepend con lo que sigue; el ZWJ con el pictográfico que sigue solo si antes
# del ZWJ hubo un pictográfico (con Extend en el medio, la regla GB11), y las banderas de a pares. No aplica las reglas
# de Hangul (GB6-GB8) ni la de conjuntos índicos (GB9c): nunca juntan un pictográfico, así que no cambian el prefijo de
# emoji ni sus hallazgos.
_emoji_graphemes() {
  local count=${#_EMOJI_CPS[@]} index cp previous regional_run=0 joins pictographic_sequence=0 is_pictographic
  _EMOJI_GRAPHEME_STARTS=()
  for (( index = 0; index < count; index += 1 )); do
    cp=${_EMOJI_CPS[index]}
    joins=false
    is_pictographic=false
    if (( cp >= 128 )) && ! _emoji_is_regional_indicator "$cp" && _emoji_in_ranges PICTOGRAPHIC "$cp"; then is_pictographic=true; fi
    if (( index > 0 )); then
      previous=${_EMOJI_CPS[index - 1]}
      if (( previous == 13 && cp == 10 )); then joins=true
      elif _emoji_is_grapheme_control "$previous" || _emoji_is_grapheme_control "$cp"; then joins=false
      elif (( cp == EMOJI_ZERO_WIDTH_JOINER )); then joins=true
      elif (( cp >= 128 )) && _emoji_in_ranges EXTEND "$cp"; then joins=true
      elif (( cp >= 128 )) && _emoji_in_ranges SPACING_MARK "$cp"; then joins=true
      elif (( previous >= 128 )) && _emoji_in_ranges PREPEND "$previous"; then joins=true
      elif (( previous == EMOJI_ZERO_WIDTH_JOINER && pictographic_sequence == 2 )) && [ "$is_pictographic" = true ]; then joins=true
      elif _emoji_is_regional_indicator "$cp" && _emoji_is_regional_indicator "$previous" && (( regional_run % 2 == 1 )); then joins=true
      fi
    fi
    if _emoji_is_regional_indicator "$cp"; then regional_run=$(( regional_run + 1 )); else regional_run=0; fi
    # 1: pictográfico seguido de Extend; 2: además un ZWJ al final. Solo el 2 junta el pictográfico que sigue.
    if [ "$is_pictographic" = true ]; then pictographic_sequence=1
    elif (( cp == EMOJI_ZERO_WIDTH_JOINER && pictographic_sequence == 1 )); then pictographic_sequence=2
    elif (( pictographic_sequence == 1 && cp >= 128 )) && _emoji_in_ranges EXTEND "$cp"; then pictographic_sequence=1
    else pictographic_sequence=0
    fi
    if [ "$joins" = false ]; then _EMOJI_GRAPHEME_STARTS[${#_EMOJI_GRAPHEME_STARTS[@]}]=$index; fi
  done
  return 0
}

# Sale con 0 si CP es un control para los graphemes (Grapheme_Cluster_Break Control, CR o LF).
_emoji_is_grapheme_control() {
  (( $1 < 32 || $1 == 127 )) && return 0
  (( $1 >= 128 )) && _emoji_in_ranges CONTROL "$1"
}

# Sale con 0 si los _EMOJI_CPS de FROM a TO (sin incluir) tienen un pictográfico o un indicador regional.
_emoji_has_pictographic() {
  local index
  for (( index = $1; index < $2; index += 1 )); do
    (( _EMOJI_CPS[index] >= 128 )) && _emoji_in_ranges PICTOGRAPHIC "${_EMOJI_CPS[index]}" && return 0
  done
  return 1
}

# Sale con 0 si los _EMOJI_CPS de FROM a TO (sin incluir) son todos espacio en blanco.
_emoji_all_whitespace() {
  local index
  for (( index = $1; index < $2; index += 1 )); do _emoji_is_whitespace "${_EMOJI_CPS[index]}" || return 1; done
  return 0
}

# Separa una etiqueta en EMOJI_SPLIT_EMOJI y EMOJI_SPLIT_TEXT; sale con 1 si no empieza con un emoji. El emoji es todo
# el prefijo pictográfico, con los espacios entre emojis, para que single-grapheme vea el segundo emoji.
emoji_split_label() {
  _emoji_decode "$1"
  _emoji_graphemes
  local count=${#_EMOJI_CPS[@]} graphemes=${#_EMOJI_GRAPHEME_STARTS[@]} index start end prefix=0
  for (( index = 0; index < graphemes; index += 1 )); do
    start=${_EMOJI_GRAPHEME_STARTS[index]}
    if (( index + 1 < graphemes )); then end=${_EMOJI_GRAPHEME_STARTS[index + 1]}; else end=$count; fi
    _emoji_has_pictographic "$start" "$end" || _emoji_all_whitespace "$start" "$end" || break
    prefix=$end
  done
  _emoji_join_trimmed 0 "$prefix"
  EMOJI_SPLIT_EMOJI=$REPLY
  if [ -z "$EMOJI_SPLIT_EMOJI" ]; then
    _emoji_join_trimmed 0 "$count"
    EMOJI_SPLIT_TEXT=$REPLY
    return 1
  fi
  _emoji_join_trimmed "$prefix" "$count"
  EMOJI_SPLIT_TEXT=$REPLY
  return 0
}

# Hallazgos del emoji suelto (sin contexto de grupo): FE0F, un solo grapheme y presentación ancha. Deja cada regla y
# su detalle en _EMOJI_ISSUE_RULES y _EMOJI_ISSUE_DETAILS.
_emoji_issues() {
  _emoji_decode "$1"
  _emoji_graphemes
  _EMOJI_ISSUE_RULES=()
  _EMOJI_ISSUE_DETAILS=()
  local count=${#_EMOJI_CPS[@]} graphemes=${#_EMOJI_GRAPHEME_STARTS[@]} index start end visible=0 cp has_selector=false
  local -a bare
  bare=()
  for cp in ${_EMOJI_CPS[@]+"${_EMOJI_CPS[@]}"}; do
    if (( cp == EMOJI_VARIATION_SELECTOR_16 )); then has_selector=true; else bare[${#bare[@]}]=$cp; fi
  done
  if [ "$has_selector" = true ]; then _EMOJI_ISSUE_RULES+=(variation-selector); _EMOJI_ISSUE_DETAILS+=('lleva U+FE0F'); fi
  for (( index = 0; index < graphemes; index += 1 )); do
    start=${_EMOJI_GRAPHEME_STARTS[index]}
    if (( index + 1 < graphemes )); then end=${_EMOJI_GRAPHEME_STARTS[index + 1]}; else end=$count; fi
    _emoji_all_whitespace "$start" "$end" || visible=$(( visible + 1 ))
  done
  if (( visible != 1 )); then _EMOJI_ISSUE_RULES+=(single-grapheme); _EMOJI_ISSUE_DETAILS+=("$visible graphemes"); fi
  local is_flag=false is_wide=false
  if (( ${#bare[@]} == 2 )) && _emoji_is_regional_indicator "${bare[0]}" && _emoji_is_regional_indicator "${bare[1]}"; then is_flag=true; fi
  if (( ${#bare[@]} > 0 )) && _emoji_in_ranges PRESENTATION "${bare[0]}"; then is_wide=true; fi
  if [ "$is_flag" = false ] && [ "$is_wide" = false ]; then
    _EMOJI_ISSUE_RULES+=(wide-presentation)
    _EMOJI_ISSUE_DETAILS+=('sin U+FE0F se dibuja como texto, de ancho 1')
  fi
}

# Sale con 0 si TEXTO tiene una letra o un dígito (\p{L} o \p{N}).
_emoji_has_word_character() {
  _emoji_decode "$1"
  local cp
  for cp in ${_EMOJI_CPS[@]+"${_EMOJI_CPS[@]}"}; do
    if (( cp < 128 )); then
      (( (cp >= 48 && cp <= 57) || (cp >= 65 && cp <= 90) || (cp >= 97 && cp <= 122) )) && return 0
    elif _emoji_in_ranges WORD "$cp"; then return 0
    fi
  done
  return 1
}

# TEXTO en minúsculas en REPLY, como toLowerCase(): code point por code point, salvo la «Σ» final, que pasa a «ς».
_emoji_lower_text() {
  _emoji_decode "$1"
  local count=${#_EMOJI_CPS[@]} index lowered=''
  _EMOJI_CASE_CPS=(${_EMOJI_CPS[@]+"${_EMOJI_CPS[@]}"})
  for (( index = 0; index < count; index += 1 )); do
    if (( _EMOJI_CPS[index] >= 65 && _EMOJI_CPS[index] <= 90 )); then lowered+=${EMOJI_ASCII_LOWERCASE_LETTERS:_EMOJI_CPS[index]-65:1}
    elif (( _EMOJI_CPS[index] == EMOJI_CAPITAL_SIGMA )) && _emoji_is_final_sigma "$index"; then lowered+=$EMOJI_FINAL_SIGMA_BYTES
    elif (( _EMOJI_CPS[index] >= 128 )) && _emoji_lower_code_point "${_EMOJI_CPS[index]}"; then lowered+=$REPLY
    else lowered+=${_EMOJI_CHARS[index]}
    fi
  done
  REPLY=$lowered
}

_emoji_add_finding() {
  EMOJI_FINDING_RULES[${#EMOJI_FINDING_RULES[@]}]=$1
  EMOJI_FINDING_GROUPS[${#EMOJI_FINDING_GROUPS[@]}]=$2
  EMOJI_FINDING_LABELS[${#EMOJI_FINDING_LABELS[@]}]=$3
  EMOJI_FINDING_DETAILS[${#EMOJI_FINDING_DETAILS[@]}]=$4
}

emoji_reset_findings() {
  EMOJI_FINDING_RULES=()
  EMOJI_FINDING_GROUPS=()
  EMOJI_FINDING_LABELS=()
  EMOJI_FINDING_DETAILS=()
}
emoji_reset_findings

# Verifica los grupos cargados con emoji_add_group (o emoji_parse_groups_json) y agrega los hallazgos a
# EMOJI_FINDING_*. Sale con 1 si encontró alguno.
emoji_verify_groups() {
  local before=${#EMOJI_FINDING_RULES[@]} group groups=${#EMOJI_GROUP_NAMES[@]} index label name first count
  local -a seen_keys seen_emojis seen_groups part_labels part_emojis part_texts
  seen_keys=() seen_emojis=() seen_groups=() part_labels=() part_emojis=() part_texts=()
  local with_emoji missing seen issue key found
  for (( group = 0; group < groups; group += 1 )); do
    name=${EMOJI_GROUP_NAMES[group]}
    first=${EMOJI_GROUP_FIRST[group]}
    count=${EMOJI_GROUP_COUNT[group]}
    part_labels=() part_emojis=() part_texts=()
    with_emoji=0
    missing=''
    for (( index = 0; index < count; index += 1 )); do
      label=${EMOJI_GROUP_LABELS[first + index]}
      part_labels[index]=$label
      if emoji_split_label "$label"; then
        with_emoji=$(( with_emoji + 1 ))
        part_emojis[index]=$EMOJI_SPLIT_EMOJI
      else
        part_emojis[index]=''
        if [ -n "$missing" ]; then missing+=", $label"; else missing=$label; fi
      fi
      part_texts[index]=$EMOJI_SPLIT_TEXT
    done
    if (( with_emoji > 0 && with_emoji < count )); then
      _emoji_add_finding all-or-none "$name" "$missing" "$with_emoji de $count llevan emoji"
    fi
    for (( index = 0; index < count; index += 1 )); do
      [ -z "${part_emojis[index]}" ] && continue
      _emoji_issues "${part_emojis[index]}"
      for (( issue = 0; issue < ${#_EMOJI_ISSUE_RULES[@]}; issue += 1 )); do
        _emoji_add_finding "${_EMOJI_ISSUE_RULES[issue]}" "$name" "${part_labels[index]}" "${_EMOJI_ISSUE_DETAILS[issue]}"
      done
      # Sin letras ni dígitos tampoco hay palabra: «🧪 ✓» o un emoji seguido de puntuación.
      if ! _emoji_has_word_character "${part_texts[index]}"; then
        _emoji_add_finding emoji-alone "$name" "${part_labels[index]}" 'el emoji va sin palabra'
      fi
      [ -z "${part_texts[index]}" ] && continue
      _emoji_lower_text "${part_texts[index]}"
      key=$REPLY
      found=-1
      for (( seen = 0; seen < ${#seen_keys[@]}; seen += 1 )); do
        if [ "${seen_keys[seen]}" = "$key" ]; then found=$seen; break; fi
      done
      if (( found < 0 )); then
        seen_keys[${#seen_keys[@]}]=$key
        seen_emojis[${#seen_emojis[@]}]=${part_emojis[index]}
        seen_groups[${#seen_groups[@]}]=$name
      elif [ "${seen_emojis[found]}" != "${part_emojis[index]}" ]; then
        _emoji_add_finding inconsistent-emoji "$name" "${part_labels[index]}" "en «${seen_groups[found]}» es ${seen_emojis[found]}"
      fi
    done
  done
  (( ${#EMOJI_FINDING_RULES[@]} == before ))
}

# Aplica las reglas del emoji suelto a cada emoji del catálogo y agrega los hallazgos a EMOJI_FINDING_*.
emoji_verify_catalog() {
  local before=${#EMOJI_FINDING_RULES[@]} index issue
  for (( index = 0; index < ${#EMOJI_CATALOG_ENTRIES[@]}; index += 2 )); do
    _emoji_issues "${EMOJI_CATALOG_ENTRIES[index + 1]}"
    for (( issue = 0; issue < ${#_EMOJI_ISSUE_RULES[@]}; issue += 1 )); do
      _emoji_add_finding "${_EMOJI_ISSUE_RULES[issue]}" "catálogo:${EMOJI_CATALOG_ENTRIES[index]}" \
        "${EMOJI_CATALOG_ENTRIES[index + 1]}" "${_EMOJI_ISSUE_DETAILS[issue]}"
    done
  done
  (( ${#EMOJI_FINDING_RULES[@]} == before ))
}

# --- Lectura del JSON de entrada, sin jq: un parser recursivo que valida la sintaxis completa y arma los grupos. ---

_emoji_json_whitespace() {
  while :; do
    case ${_EMOJI_JSON:_EMOJI_JSON_POS:1} in
      ' ' | $'\t' | $'\n' | $'\r') _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 )) ;;
      *) return 0 ;;
    esac
  done
}

# Lee 4 dígitos hexadecimales en REPLY (decimal); sale con 1 si no lo son.
_emoji_json_hex4() {
  local digits=${_EMOJI_JSON:_EMOJI_JSON_POS:4}
  case $digits in
    [0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f][0-9A-Fa-f]) ;;
    *) return 1 ;;
  esac
  REPLY=$(( 16#$digits ))
  _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 4 ))
}

# Lee un string en REPLY, con los escapes resueltos. Un surrogate suelto queda como U+FFFD.
_emoji_json_string() {
  local value='' character high low
  _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 ))
  while :; do
    character=${_EMOJI_JSON:_EMOJI_JSON_POS:1}
    _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 ))
    case $character in
      '') return 1 ;;
      '"') REPLY=$value; return 0 ;;
      \\)
        character=${_EMOJI_JSON:_EMOJI_JSON_POS:1}
        _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 ))
        case $character in
          '"' | \\ | /) value+=$character ;;
          b) value+=$'\b' ;;
          f) value+=$'\f' ;;
          n) value+=$'\n' ;;
          r) value+=$'\r' ;;
          t) value+=$'\t' ;;
          u)
            _emoji_json_hex4 || return 1
            high=$REPLY
            # Un high surrogate seguido de otro \u que no es low: el primero queda como U+FFFD y el segundo se procesa
            # como un escape nuevo (puede ser otro high que sí forme par con el que sigue).
            while (( high >= 55296 && high <= 56319 )) && [ "${_EMOJI_JSON:_EMOJI_JSON_POS:2}" = '\u' ]; do
              _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 2 ))
              _emoji_json_hex4 || return 1
              low=$REPLY
              if (( low >= 56320 && low <= 57343 )); then
                _emoji_encode $(( 65536 + ((high - 55296) << 10) + (low - 56320) ))
                value+=$REPLY
                high=-1
                break
              fi
              _emoji_encode "$EMOJI_REPLACEMENT_CHARACTER"
              value+=$REPLY
              high=$low
            done
            if (( high < 0 )); then continue; fi
            if (( high >= 55296 && high <= 57343 )); then high=$EMOJI_REPLACEMENT_CHARACTER; fi
            # El cero no entra en un string de bash: queda como U+FFFD.
            (( high == 0 )) && high=$EMOJI_REPLACEMENT_CHARACTER
            _emoji_encode "$high"
            value+=$REPLY
            ;;
          *) return 1 ;;
        esac
        ;;
      [$'\001'-$'\037']) return 1 ;;
      *) value+=$character ;;
    esac
  done
}

_EMOJI_JSON_NUMBER_PATTERN='^-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?$'

# Lee un número en REPLY (el texto tal cual); sale con 1 si no es un número JSON.
_emoji_json_number() {
  local start=$_EMOJI_JSON_POS
  while :; do
    case ${_EMOJI_JSON:_EMOJI_JSON_POS:1} in
      [0-9] | - | + | . | e | E) _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 )) ;;
      *) break ;;
    esac
  done
  REPLY=${_EMOJI_JSON:start:_EMOJI_JSON_POS-start}
  [[ $REPLY =~ $_EMOJI_JSON_NUMBER_PATTERN ]]
}

# Deja en REPLY el número de JavaScript que forman SIGNO, DÍGITOS (sin ceros a los costados) y POINT (el número es
# 0.DÍGITOS x 10^POINT), escrito como String(número): decimal si 10^-7 <= |número| < 10^21 y exponencial si no.
_emoji_js_number_format() {
  local sign=$1 digits=$2 point=$3 length=${#2} exponent zeros=''
  if (( point >= length && point <= 21 )); then
    while (( ${#zeros} < point - length )); do zeros+=0; done
    REPLY=$sign$digits$zeros
  elif (( point > 0 && point <= 21 )); then
    REPLY=$sign${digits:0:point}.${digits:point}
  elif (( point > -6 && point <= 0 )); then
    while (( ${#zeros} < -point )); do zeros+=0; done
    REPLY=${sign}0.$zeros$digits
  else
    exponent=$(( point - 1 ))
    if (( exponent >= 0 )); then exponent=+$exponent; fi
    if (( length == 1 )); then REPLY=$sign${digits}e$exponent; else REPLY=$sign${digits:0:1}.${digits:1}e$exponent; fi
  fi
}

# Deja en REPLY el número JSON TEXTO como lo escribe String() de JavaScript: «1e5» -> «100000», «5.0» -> «5»,
# «-0» -> «0», «1e21» -> «1e+21», «1e400» -> «Infinity». Con hasta 15 dígitos significativos dentro del rango normal de
# un double, el texto ya es el número más corto que vuelve al mismo double y alcanza con reescribirlo. Si no, awk lo
# pasa a double y, con sus dígitos exactos, busca como Number::toString el menor largo con un decimal que vuelve al
# mismo double, probando el de abajo y el de arriba (el redondeo de %e solo no alcanza: 5.960464477539063e-8).
_emoji_js_number() {
  local text=$1 sign='' integer fraction='' exponent=0 digits point
  [[ $text =~ ^(-?)([0-9]+)(\.([0-9]+))?([eE]([+-]?)([0-9]+))?$ ]] || { REPLY=$text; return 1; }
  sign=${BASH_REMATCH[1]}
  integer=${BASH_REMATCH[2]}
  fraction=${BASH_REMATCH[4]}
  local exponent_sign=${BASH_REMATCH[6]} exponent_digits=${BASH_REMATCH[7]}
  digits=$integer$fraction
  while [ "${digits:0:1}" = 0 ]; do digits=${digits:1}; done
  if [ -z "$digits" ]; then REPLY=0; return 0; fi # -0 también es «0»
  exponent_digits=${exponent_digits:-0}
  while (( ${#exponent_digits} > 1 )) && [ "${exponent_digits:0:1}" = 0 ]; do exponent_digits=${exponent_digits:1}; done
  local trailing=0
  while [ "${digits: -1}" = 0 ]; do digits=${digits%0}; trailing=$(( trailing + 1 )); done
  # Un exponente de más de 9 cifras no entra en la aritmética de bash: queda para awk, que da Infinity o 0.
  if (( ${#exponent_digits} <= 9 )); then
    exponent=$(( 10#$exponent_digits ))
    [ "$exponent_sign" = - ] && exponent=$(( -exponent ))
    # El número es INTEGER.FRACTION x 10^EXPONENT: con los dígitos significativos, 0.DÍGITOS x 10^POINT.
    local leading=$(( ${#integer} + ${#fraction} - ${#digits} - trailing ))
    point=$(( ${#integer} - leading + exponent ))
    if (( ${#digits} <= 15 && point >= -306 && point <= 308 )); then
      _emoji_js_number_format "$sign" "$digits" "$point"
      return 0
    fi
  fi
  local shortest
  shortest=$(awk -v value="$text" 'BEGIN {
    number = value + 0
    if (number != 0 && number == number * 2) { print (number > 0 ? "Infinity" : "-Infinity"); exit }
    if (number == 0) { print "0"; exit }
    # Los dígitos exactos del double (un double tiene a lo sumo 767 cifras significativas).
    exact = sprintf("%.770e", number)
    sign = ""
    if (substr(exact, 1, 1) == "-") { sign = "-"; exact = substr(exact, 2) }
    split(exact, parts, "e")
    all = substr(parts[1], 1, 1) substr(parts[1], 3)
    sub(/0+$/, "", all)
    power = parts[2] + 1 # el número es 0.ALL x 10^POWER
    for (length_digits = 1; length_digits <= 17; length_digits++) {
      down = substr(all, 1, length_digits)
      rest = substr(all, length_digits + 1)
      if (rest == "") { print sign " " down " " power; exit }
      # UP es DOWN más uno en la última cifra; si se pasa a una cifra más (99 -> 100), sube la potencia.
      up = ""; carry = 1
      for (i = length_digits; i >= 1; i--) {
        digit = substr(down, i, 1) + carry
        carry = digit == 10 ? 1 : 0
        up = (digit % 10) up
      }
      up_power = power
      if (carry) { up = "1" up; up_power++ }
      down_ok = ((sign "0." down "e" power) + 0 == number)
      up_ok = ((sign "0." up "e" up_power) + 0 == number)
      if (!down_ok && !up_ok) continue
      # Si vuelven los dos, gana el más cercano al valor exacto; en un empate (REST es «5» justo), el de última cifra
      # par, como pide Number::toString.
      if (down_ok && up_ok) {
        if (rest == "5") { if (substr(down, length_digits, 1) % 2) down_ok = 0; else up_ok = 0 }
        else if (substr(rest, 1, 1) < 5) up_ok = 0
        else down_ok = 0
      }
      print (down_ok ? sign " " down " " power : sign " " up " " up_power)
      exit
    }
    print value
  }') || { REPLY=$text; return 1; }
  case $shortest in
    Infinity | -Infinity | 0) REPLY=$shortest; return 0 ;;
  esac
  # SHORTEST es «SIGNO DÍGITOS POINT» (0.DÍGITOS x 10^POINT): se vuelve a escribir con la regla de JavaScript.
  [[ $shortest =~ ^(-?)\ ([0-9]+)\ (-?[0-9]+)$ ]] || { REPLY=$text; return 1; }
  digits=${BASH_REMATCH[2]}
  while [ "${digits: -1}" = 0 ]; do digits=${digits%0}; done
  _emoji_js_number_format "${BASH_REMATCH[1]}" "$digits" "${BASH_REMATCH[3]}"
}

# Lee un valor. ROLE dice qué es en la forma esperada: top, groups, group, labels, name o skip. Deja el tipo en
# _EMOJI_JSON_TYPE y, si es string o número, su texto en REPLY.
_emoji_json_value() {
  local role=$1
  _emoji_json_whitespace
  case ${_EMOJI_JSON:_EMOJI_JSON_POS:1} in
    '{') _emoji_json_object "$role" ;;
    '[') _emoji_json_array "$role" ;;
    '"') _emoji_json_string || return 1; _EMOJI_JSON_TYPE=string ;;
    t) [ "${_EMOJI_JSON:_EMOJI_JSON_POS:4}" = true ] || return 1; _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 4 )); _EMOJI_JSON_TYPE=true ;;
    f) [ "${_EMOJI_JSON:_EMOJI_JSON_POS:5}" = false ] || return 1; _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 5 )); _EMOJI_JSON_TYPE=false ;;
    n) [ "${_EMOJI_JSON:_EMOJI_JSON_POS:4}" = null ] || return 1; _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 4 )); _EMOJI_JSON_TYPE=null ;;
    - | [0-9]) _emoji_json_number || return 1; _EMOJI_JSON_TYPE=number ;;
    *) return 1 ;;
  esac
}

# Empieza un grupo nuevo de la forma esperada; queda inválido hasta que llegue un "labels" que sea un array de strings.
_emoji_json_begin_group() {
  _EMOJI_JSON_GROUP=${#EMOJI_GROUP_NAMES[@]}
  EMOJI_GROUP_NAMES[_EMOJI_JSON_GROUP]="grupo $(( _EMOJI_JSON_GROUP + 1 ))"
  EMOJI_GROUP_FIRST[_EMOJI_JSON_GROUP]=${#EMOJI_GROUP_LABELS[@]}
  EMOJI_GROUP_COUNT[_EMOJI_JSON_GROUP]=0
  _EMOJI_JSON_LABELS_OK=false
}

_emoji_json_array() {
  local role=$1 element_role=skip group
  _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 ))
  case $role in
    top | groups) emoji_reset_groups; _EMOJI_JSON_SHAPE_OK=true; element_role=group ;;
    group) _EMOJI_JSON_SHAPE_OK=false ;;
    labels)
      EMOJI_GROUP_FIRST[_EMOJI_JSON_GROUP]=${#EMOJI_GROUP_LABELS[@]}
      EMOJI_GROUP_COUNT[_EMOJI_JSON_GROUP]=0
      _EMOJI_JSON_LABELS_OK=true
      element_role=label
      ;;
  esac
  _emoji_json_whitespace
  if [ "${_EMOJI_JSON:_EMOJI_JSON_POS:1}" = ']' ]; then _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 )); _EMOJI_JSON_TYPE=array; return 0; fi
  while :; do
    if [ "$element_role" = group ]; then
      _emoji_json_begin_group
      group=$_EMOJI_JSON_GROUP
      _emoji_json_value group || return 1
      # El grupo vale si es un objeto con labels, un array de strings (Array.isArray(group?.labels)).
      if [ "$_EMOJI_JSON_TYPE" != object ] || [ "$_EMOJI_JSON_LABELS_OK" != true ]; then _EMOJI_JSON_SHAPE_OK=false; fi
      _EMOJI_JSON_GROUP=$group
    elif [ "$element_role" = label ]; then
      _emoji_json_value skip || return 1
      if [ "$_EMOJI_JSON_TYPE" = string ]; then
        EMOJI_GROUP_LABELS[${#EMOJI_GROUP_LABELS[@]}]=$REPLY
        EMOJI_GROUP_COUNT[_EMOJI_JSON_GROUP]=$(( EMOJI_GROUP_COUNT[_EMOJI_JSON_GROUP] + 1 ))
      else
        _EMOJI_JSON_LABELS_OK=false
      fi
    else
      _emoji_json_value skip || return 1
    fi
    _emoji_json_whitespace
    case ${_EMOJI_JSON:_EMOJI_JSON_POS:1} in
      ,) _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 )) ;;
      ']') _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 )); _EMOJI_JSON_TYPE=array; return 0 ;;
      *) return 1 ;;
    esac
  done
}

_emoji_json_object() {
  local role=$1 key value_role group=$_EMOJI_JSON_GROUP
  _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 ))
  _emoji_json_whitespace
  if [ "${_EMOJI_JSON:_EMOJI_JSON_POS:1}" = '}' ]; then _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 )); _EMOJI_JSON_TYPE=object; return 0; fi
  while :; do
    _emoji_json_whitespace
    [ "${_EMOJI_JSON:_EMOJI_JSON_POS:1}" = '"' ] || return 1
    _emoji_json_string || return 1
    key=$REPLY
    _emoji_json_whitespace
    [ "${_EMOJI_JSON:_EMOJI_JSON_POS:1}" = : ] || return 1
    _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 ))
    value_role=skip
    case "$role:$key" in
      top:groups) value_role=groups ;;
      group:labels) value_role=labels ;;
      group:name) value_role=name ;;
    esac
    _emoji_json_value "$value_role" || return 1
    _EMOJI_JSON_GROUP=$group
    case $value_role in
      groups) [ "$_EMOJI_JSON_TYPE" = array ] || { emoji_reset_groups; _EMOJI_JSON_SHAPE_OK=false; } ;;
      labels) [ "$_EMOJI_JSON_TYPE" = array ] || _EMOJI_JSON_LABELS_OK=false ;;
      name)
        # group.name ?? `grupo N`: null deja el nombre por defecto; lo demás se muestra como String(valor).
        case $_EMOJI_JSON_TYPE in
          string) EMOJI_GROUP_NAMES[group]=$REPLY ;;
          number) _emoji_js_number "$REPLY"; EMOJI_GROUP_NAMES[group]=$REPLY ;;
          true | false) EMOJI_GROUP_NAMES[group]=$_EMOJI_JSON_TYPE ;;
          null) EMOJI_GROUP_NAMES[group]="grupo $(( group + 1 ))" ;;
          *) EMOJI_GROUP_NAMES[group]='[object Object]' ;;
        esac
        ;;
    esac
    _emoji_json_whitespace
    case ${_EMOJI_JSON:_EMOJI_JSON_POS:1} in
      ,) _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 )) ;;
      '}') _EMOJI_JSON_POS=$(( _EMOJI_JSON_POS + 1 )); _EMOJI_JSON_TYPE=object; return 0 ;;
      *) return 1 ;;
    esac
  done
}

# Lee el JSON de verify.mjs ({ "groups": [...] } o el array de grupos) y carga los grupos. Sale con 2 y el motivo en
# EMOJI_PARSE_ERROR si no es JSON válido o no tiene esa forma.
emoji_parse_groups_json() {
  local LC_ALL=C
  _EMOJI_JSON=$1
  _EMOJI_JSON_POS=0
  _EMOJI_JSON_GROUP=0
  _EMOJI_JSON_SHAPE_OK=false
  _EMOJI_JSON_LABELS_OK=false
  EMOJI_PARSE_ERROR=''
  emoji_reset_groups
  if ! _emoji_json_value top || { _emoji_json_whitespace; (( _EMOJI_JSON_POS != ${#_EMOJI_JSON} )); }; then
    emoji_reset_groups
    # Sin el detalle del parser: el mensaje es el mismo byte a byte en todas las versiones. El byte del error queda en
    # EMOJI_PARSE_ERROR_BYTE.
    EMOJI_PARSE_ERROR_BYTE=$(( _EMOJI_JSON_POS + 1 ))
    EMOJI_PARSE_ERROR='emoji/verify: la entrada no es JSON válido.'
    return 2
  fi
  if [ "$_EMOJI_JSON_SHAPE_OK" != true ] || { [ "$_EMOJI_JSON_TYPE" != array ] && [ "$_EMOJI_JSON_TYPE" != object ]; }; then
    emoji_reset_groups
    EMOJI_PARSE_ERROR=$EMOJI_GROUPS_SHAPE_ERROR
    return 2
  fi
  return 0
}

# --- CLI ---

# Color con TTY o con FORCE_COLOR (distinto de 0), salvo NO_COLOR o TERM=dumb: la misma regla en cada versión.
_emoji_paint() {
  local stream=$1 code=$2 text=$3 forced=false
  if [ -n "${FORCE_COLOR:-}" ] && [ "${FORCE_COLOR}" != 0 ]; then forced=true; fi
  if { [ -t "$stream" ] || [ "$forced" = true ]; } && [ -z "${NO_COLOR:-}" ] && [ "${TERM:-}" != dumb ]; then
    REPLY=$'\033['"${code}m${text}"$'\033[0m'
  else
    REPLY=$text
  fi
}

emoji_verify_main() {
  local file=${1:-} input index
  if [ "$file" = --help ] || [ "$file" = -h ]; then
    printf 'Uso: bash verify.sh [grupos.json]   (sin archivo, lee stdin)\n'
    printf 'Sale con 0 sin hallazgos, 1 con hallazgos y 2 si la entrada no es válida.\n'
    return "$EMOJI_VERIFY_EXIT_OK"
  fi
  local input_file=$file temporary='' size
  if [ -n "$file" ] && { [ -d "$file" ] || [ ! -r "$file" ]; }; then
    _emoji_paint 2 31 ✖
    printf '%s emoji/verify: no se puede leer «%s».\n' "$REPLY" "$file" >&2
    return "$EMOJI_VERIFY_EXIT_USAGE"
  fi
  if [ -z "$file" ] || [ ! -f "$file" ]; then
    # stdin, o un archivo que no se puede releer (un pipe de <(...), /dev/stdin), pasa una sola vez por un archivo
    # temporal para poder contar sus bytes: bash descarta los NUL al leer.
    temporary=$(mktemp "${TMPDIR:-/tmp}/emoji-verify.XXXXXX") || return "$EMOJI_VERIFY_EXIT_USAGE"
    if [ -n "$file" ]; then cat -- "$file" > "$temporary"; else cat > "$temporary"; fi
    input_file=$temporary
  fi
  size=$(wc -c < "$input_file")
  { input=$(cat -- "$input_file"; printf x); } 2>/dev/null
  [ -n "$temporary" ] && rm -f -- "$temporary"
  input=${input%x}
  _emoji_byte_length "$input"
  # Un NUL nunca es JSON válido: ni fuera de un string ni dentro, donde los caracteres de control van escapados.
  if (( REPLY != size )); then input=$'\001'; fi
  # Los bytes UTF-8 inválidos pasan a U+FFFD, como cuando Node lee el archivo con readFileSync(..., 'utf8').
  _emoji_decode "$input"
  printf -v input '%s' ${_EMOJI_CHARS[@]+"${_EMOJI_CHARS[@]}"}
  if ! emoji_parse_groups_json "$input"; then
    _emoji_paint 2 31 ✖
    printf '%s %s\n' "$REPLY" "$EMOJI_PARSE_ERROR" >&2
    return "$EMOJI_VERIFY_EXIT_USAGE"
  fi
  emoji_reset_findings
  emoji_verify_catalog
  emoji_verify_groups
  if (( ${#EMOJI_FINDING_RULES[@]} == 0 )); then
    _emoji_paint 1 32 ✔
    printf '%s %s grupo(s) sin hallazgos de emojis\n' "$REPLY" "${#EMOJI_GROUP_NAMES[@]}"
    return "$EMOJI_VERIFY_EXIT_OK"
  fi
  for (( index = 0; index < ${#EMOJI_FINDING_RULES[@]}; index += 1 )); do
    _emoji_paint 1 31 ✖
    printf '%s %s · %s · «%s»: %s\n' "$REPLY" "${EMOJI_FINDING_RULES[index]}" "${EMOJI_FINDING_GROUPS[index]}" \
      "${EMOJI_FINDING_LABELS[index]}" "${EMOJI_FINDING_DETAILS[index]}"
  done
  _emoji_paint 1 31 "${#EMOJI_FINDING_RULES[@]} hallazgo(s)"
  printf '%s\n' "$REPLY"
  return "$EMOJI_VERIFY_EXIT_FINDINGS"
}

# Corre como CLI solo si se ejecuta, no si se carga con source.
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  emoji_verify_main "$@"
  exit $?
fi
