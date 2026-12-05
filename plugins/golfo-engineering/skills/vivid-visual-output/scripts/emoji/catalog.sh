# shellcheck shell=bash
# Catálogo de emojis por valor para bash: la versión de catalog.mjs, con los mismos datos (catalog-data.sh, generado
# desde catalog.json) y las mismas reglas (references/terminal.md, «Emojis»):
#
# - emoji_for VALOR [CATEGORÍA] deja en REPLY el emoji de un entorno, sistema, tipo de archivo o país.
# - emoji_decorate_group [--category C] [--no-color] [--label-function F] [--] VALOR... decora todo el grupo o nada.
#
# Uso: source catalog.sh; después, emoji_for prod environment && printf '%s\n' "$REPLY".
# Bash 3.2 (el de macOS) o más nuevo. No depende del locale: decodifica UTF-8 byte a byte y no cambia el locale de quien
# lo carga (LC_ALL=C solo como local de cada función).

EMOJI_SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=catalog-data.sh
. "$EMOJI_SCRIPT_DIR/catalog-data.sh"

EMOJI_REGIONAL_INDICATOR_A=127462
EMOJI_REGIONAL_INDICATOR_Z=127487
EMOJI_REPLACEMENT_CHARACTER=65533
EMOJI_ASCII_LETTERS=ABCDEFGHIJKLMNOPQRSTUVWXYZ
EMOJI_ASCII_LOWERCASE_LETTERS=abcdefghijklmnopqrstuvwxyz

# Decodifica TEXTO en _EMOJI_CPS (code points en decimal) y _EMOJI_CHARS (los bytes de cada uno). Una secuencia
# inválida cuenta como U+FFFD de un byte.
_emoji_decode() {
  local LC_ALL=C
  local text=$1 index=0 lead size cp offset byte
  local length=${#text}
  _EMOJI_CPS=()
  _EMOJI_CHARS=()
  while (( index < length )); do
    printf -v lead '%d' "'${text:index:1}"
    (( lead < 0 )) && lead=$(( lead + 256 ))
    if (( lead < 128 )); then size=1 cp=$lead
    elif (( lead >= 248 )); then size=1 cp=$EMOJI_REPLACEMENT_CHARACTER
    elif (( lead >= 240 )); then size=4 cp=$(( lead & 7 ))
    elif (( lead >= 224 )); then size=3 cp=$(( lead & 15 ))
    elif (( lead >= 192 )); then size=2 cp=$(( lead & 31 ))
    else size=1 cp=$EMOJI_REPLACEMENT_CHARACTER
    fi
    for (( offset = 1; offset < size; offset += 1 )); do
      if (( index + offset >= length )); then size=1 cp=$EMOJI_REPLACEMENT_CHARACTER; break; fi
      printf -v byte '%d' "'${text:index+offset:1}"
      (( byte < 0 )) && byte=$(( byte + 256 ))
      if (( byte < 128 || byte > 191 )); then size=1 cp=$EMOJI_REPLACEMENT_CHARACTER; break; fi
      cp=$(( (cp << 6) | (byte & 63) ))
    done
    _EMOJI_CPS[${#_EMOJI_CPS[@]}]=$cp
    _EMOJI_CHARS[${#_EMOJI_CHARS[@]}]=${text:index:size}
    index=$(( index + size ))
  done
}

# Deja en REPLY los bytes UTF-8 del code point CP (decimal).
_emoji_encode() {
  local cp=$1 escapes
  if (( cp < 128 )); then printf -v escapes '\\0%03o' "$cp"
  elif (( cp < 2048 )); then printf -v escapes '\\0%03o\\0%03o' $(( 192 | cp >> 6 )) $(( 128 | (cp & 63) ))
  elif (( cp < 65536 )); then
    printf -v escapes '\\0%03o\\0%03o\\0%03o' $(( 224 | cp >> 12 )) $(( 128 | (cp >> 6 & 63) )) $(( 128 | (cp & 63) ))
  else
    printf -v escapes '\\0%03o\\0%03o\\0%03o\\0%03o' $(( 240 | cp >> 18 )) $(( 128 | (cp >> 12 & 63) )) \
      $(( 128 | (cp >> 6 & 63) )) $(( 128 | (cp & 63) ))
  fi
  printf -v REPLY '%b' "$escapes"
}

# Sale con 0 si CP está en la tabla NOMBRE de catalog-data.sh (PRESENTATION, PICTOGRAPHIC, EXTEND, WORD, WHITESPACE o
# DIACRITIC). Búsqueda binaria sobre los rangos ordenados.
_emoji_in_ranges() {
  local name=$1 cp=$2 low=0 high middle start end
  eval "high=\$(( \${#EMOJI_${name}_STARTS[@]} - 1 ))"
  while (( low <= high )); do
    middle=$(( (low + high) / 2 ))
    eval "start=\${EMOJI_${name}_STARTS[middle]} end=\${EMOJI_${name}_ENDS[middle]}"
    if (( cp < start )); then high=$(( middle - 1 ))
    elif (( cp > end )); then low=$(( middle + 1 ))
    else return 0
    fi
  done
  return 1
}

# Espacio en blanco de JavaScript (\s, el que quita trim()).
_emoji_is_whitespace() {
  if (( $1 < 128 )); then (( $1 == 32 || ($1 >= 9 && $1 <= 13) )); return; fi
  _emoji_in_ranges WHITESPACE "$1"
}

# Sale con 0 si CP es un indicador regional (cada mitad de una bandera).
_emoji_is_regional_indicator() {
  (( $1 >= EMOJI_REGIONAL_INDICATOR_A && $1 <= EMOJI_REGIONAL_INDICATOR_Z ))
}

# Deja en REPLY los _EMOJI_CHARS de FROM a TO (sin incluir), sin el espacio en blanco de los bordes.
_emoji_join_trimmed() {
  local from=$1 to=$2 index
  while (( from < to )) && _emoji_is_whitespace "${_EMOJI_CPS[from]}"; do from=$(( from + 1 )); done
  while (( to > from )) && _emoji_is_whitespace "${_EMOJI_CPS[to - 1]}"; do to=$(( to - 1 )); done
  local joined=''
  for (( index = from; index < to; index += 1 )); do joined+=${_EMOJI_CHARS[index]}; done
  REPLY=$joined
}

# Largo en unidades UTF-16 de TEXTO, como String.length de JavaScript.
_emoji_utf16_length() {
  _emoji_decode "$1"
  local cp count=0
  for cp in "${_EMOJI_CPS[@]}"; do
    if (( cp > 65535 )); then count=$(( count + 2 )); else count=$(( count + 1 )); fi
  done
  REPLY=$count
}

# Sin acentos, en minúsculas y sin espacios de más: «Producción » -> «produccion». La normalización de catalog.json
# (NFD sin diacríticos): las letras latinas precompuestas salen de una tabla y las demás solo pasan a minúsculas.
emoji_normalize() {
  _emoji_decode "$1"
  local count=${#_EMOJI_CPS[@]} index cp from=0 to
  local -a pieces
  for (( index = 0; index < count; index += 1 )); do
    cp=${_EMOJI_CPS[index]}
    if _emoji_fold_code_point "$cp"; then pieces[index]=$REPLY
    elif _emoji_in_ranges DIACRITIC "$cp"; then pieces[index]=''
    elif _emoji_lower_code_point "$cp"; then pieces[index]=$REPLY
    else pieces[index]=${_EMOJI_CHARS[index]}
    fi
  done
  # trim() va después de quitar los diacríticos: un diacrítico suelto en el borde también se va.
  to=$count
  while (( from < to )) && { [ -z "${pieces[from]}" ] || _emoji_is_whitespace "${_EMOJI_CPS[from]}"; }; do from=$(( from + 1 )); done
  while (( to > from )) && { [ -z "${pieces[to - 1]}" ] || _emoji_is_whitespace "${_EMOJI_CPS[to - 1]}"; }; do to=$(( to - 1 )); done
  local joined=''
  for (( index = from; index < to; index += 1 )); do joined+=${pieces[index]}; done
  REPLY=$joined
}

# Bandera de un código ISO 3166-1 alfa-2 (AR; un alias como UK da la del vigente) en REPLY. Sale con 1 si no es un
# país con bandera.
emoji_flag_for_country_code() {
  _emoji_decode "$1"
  local count=${#_EMOJI_CPS[@]} from=0 to index cp upper='' letter
  to=$count
  while (( from < to )) && _emoji_is_whitespace "${_EMOJI_CPS[from]}"; do from=$(( from + 1 )); done
  while (( to > from )) && _emoji_is_whitespace "${_EMOJI_CPS[to - 1]}"; do to=$(( to - 1 )); done
  # toUpperCase(): las minúsculas ASCII y las pocas letras cuya mayúscula es ASCII (ı -> I, ß -> SS).
  for (( index = from; index < to; index += 1 )); do
    cp=${_EMOJI_CPS[index]}
    if (( cp >= 97 && cp <= 122 )); then upper+=${EMOJI_ASCII_LETTERS:cp-97:1}
    elif (( cp >= 65 && cp <= 90 )); then upper+=${EMOJI_ASCII_LETTERS:cp-65:1}
    elif _emoji_upper_ascii_code_point "$cp"; then upper+=$REPLY
    else REPLY=''; return 1
    fi
  done
  if (( ${#upper} != 2 )); then REPLY=''; return 1; fi
  _emoji_region_alias "$upper" && upper=$REPLY
  if ! _emoji_is_country_code "$upper"; then REPLY=''; return 1; fi
  local flag=''
  for (( index = 0; index < 2; index += 1 )); do
    letter=${upper:index:1}
    letter=${EMOJI_ASCII_LETTERS%%"$letter"*}
    _emoji_encode $(( EMOJI_REGIONAL_INDICATOR_A + ${#letter} ))
    flag+=$REPLY
  done
  REPLY=$flag
}

# Bandera de un país por nombre (en español o inglés) o por código ISO en REPLY: «Brasil», «Argentina», «MX». Sale con
# 1 si no hay una.
emoji_flag_for_country() {
  emoji_normalize "$1"
  local normalized=$REPLY
  if _emoji_country_code_for_name "$normalized"; then emoji_flag_for_country_code "$REPLY"; return; fi
  _emoji_utf16_length "$normalized"
  if (( REPLY == 2 )); then emoji_flag_for_country_code "$normalized"; return; fi
  REPLY=''
  return 1
}

# El emoji de VALOR en REPLY. Con CATEGORÍA busca solo ahí (country o una de EMOJI_CATEGORY_NAMES); sin ella prueba
# todas y no da ninguno si el valor es ambiguo entre categorías. Sale con 0 si hay emoji, 1 si no y 2 si la categoría no
# existe.
emoji_for() {
  local value=$1 category=${2:-} name match='' matches=0
  if [ "$category" = country ]; then emoji_flag_for_country "$value"; return; fi
  emoji_normalize "$value"
  local normalized=$REPLY
  if [ -n "$category" ]; then
    for name in "${EMOJI_CATEGORY_NAMES[@]}"; do
      if [ "$name" = "$category" ]; then
        _emoji_alias "$category:$normalized" && return 0
        REPLY=''
        return 1
      fi
    done
    local IFS=,
    local known="${EMOJI_CATEGORY_NAMES[*]}"
    printf '✖ emoji/catalog.sh:emoji_for: categoría desconocida «%s». Categorías: country, %s.\n' "$category" "${known//,/, }" >&2
    REPLY=''
    return 2
  fi
  for name in "${EMOJI_CATEGORY_NAMES[@]}"; do
    if _emoji_alias "$name:$normalized" && [ "$REPLY" != "$match" ]; then
      match=$REPLY
      matches=$(( matches + 1 ))
    fi
  done
  if (( matches == 1 )); then REPLY=$match; return 0; fi
  REPLY=''
  (( matches > 1 )) && return 1 # ambiguo: el mismo valor significa cosas distintas según la categoría
  _emoji_utf16_length "$normalized"
  if (( REPLY > 2 )); then emoji_flag_for_country "$value"; return; fi # un código de 2 letras suelto no es un país
  REPLY=''
  return 1
}

# Decora un grupo de valores (las opciones de un menú, una columna de tabla): todos con su emoji o ninguno. Deja las
# etiquetas en EMOJI_LABELS («emoji palabra» o la palabra sola) y EMOJI_DECORATED en true o false. --label-function F
# arma la palabra: se llama con el valor y deja el texto en REPLY. Sale con 2 si la categoría no existe.
emoji_decorate_group() {
  local category='' color=true label_function='' value index status
  while [ $# -gt 0 ]; do
    case $1 in
      --category) category=$2; shift 2 ;;
      --no-color) color=false; shift ;;
      --label-function) label_function=$2; shift 2 ;;
      --) shift; break ;;
      *) break ;;
    esac
  done
  local -a emojis
  local missing=false
  index=0
  for value in "$@"; do
    emoji_for "$value" "$category"
    status=$?
    (( status == 2 )) && return 2
    (( status != 0 )) && missing=true
    emojis[index]=$REPLY
    index=$(( index + 1 ))
  done
  EMOJI_DECORATED=false
  if [ "$color" = true ] && [ $# -gt 0 ] && [ "$missing" = false ]; then EMOJI_DECORATED=true; fi
  EMOJI_LABELS=()
  index=0
  for value in "$@"; do
    if [ -n "$label_function" ]; then "$label_function" "$value"; else REPLY=$value; fi
    if [ "$EMOJI_DECORATED" = true ]; then EMOJI_LABELS[index]="${emojis[index]} $REPLY"; else EMOJI_LABELS[index]=$REPLY; fi
    index=$(( index + 1 ))
  done
  return 0
}
