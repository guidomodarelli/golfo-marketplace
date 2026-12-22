#!/usr/bin/env bash
# Kit de terminal para bash (desde 3.2) y zsh. Cargarlo con `. kit.sh` en el nivel superior del script. Uso y
# funciones: references/terminal.md, «Kit de bash y zsh». El recuadro, la tabla que entra en el ancho y la
# apilada salen iguales que en kit.mjs, kit.py y kit.ps1. Límites conocidos: mide caracteres y no celdas, así que CJK y
# emoji desalinean, y una tabla que no entra se apila sin probar antes a partir celdas, como hacen Node y Python.
# Todo cambio de esas salidas va en los cuatro kits, con su caso en tests/terminal-kit-shell.test.mjs.
case "${LC_ALL:-${LC_CTYPE:-${LANG:-}}}" in
  *[Uu][Tt][Ff]-8* | *[Uu][Tt][Ff]8*) ;;
  # LC_ALL le gana a LC_CTYPE: con LC_ALL=C heredado hay que sacarlo, o se miden bytes y se parten caracteres.
  *)
    unset LC_ALL
    export LC_CTYPE=C.UTF-8
    ;;
esac

ESC=$(printf '\033')
# El carácter del proyecto vive acá y en color_code. Reemplazar estos valores: solo muestran la forma.
SPINNER_FRAMES='⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'
MAXIMUM_LAYOUT_COLUMNS=80 # tablas y recuadros: nunca más anchos que esto
SPINNER_FRAME_COUNT=10
SPINNER_INTERVAL_SECONDS=0.09
HEARTBEAT_SECONDS=20

# Modo agente (sección 1 de terminal.md): renombrar TOOL_AGENT por herramienta.
is_agent_session() { # 0 si corre bajo un agente
  case "$(printf '%s' "${TOOL_AGENT:-}" | tr '[:upper:]' '[:lower:]')" in
    0 | false) return 1 ;;
    1 | true) return 0 ;;
  esac
  [ -n "${AI_AGENT:-}" ] || [ "${CLAUDECODE:-}" = 1 ] || [ -n "${CODEX_SESSION_ID:-}" ] ||
    [ -n "${CODEX_THREAD_ID:-}" ] || [ "$(printf '%s' "${HERMES_AGENT:-}" | tr '[:upper:]' '[:lower:]')" = true ]
}

color_depth() { # 1 si el stream es una TTY, 0 si no
  if is_agent_session; then echo 1; return; fi # aunque haya TTY y FORCE_COLOR
  if [ -n "${NO_COLOR:-}" ] || [ "${TERM:-}" = dumb ]; then echo 1; return; fi
  case "${FORCE_COLOR:-}" in
    0 | false) echo 1; return ;;
    1) echo 4; return ;;
    2) echo 8; return ;;
    3) echo 24; return ;;
    '') ;;
    *) echo 4; return ;;
  esac
  case "$(printf '%s' "${CI:-}" | tr '[:upper:]' '[:lower:]')" in
    '' | 0 | false) ;;
    *) echo 1; return ;;
  esac
  [ "$1" = 1 ] || { echo 1; return; }
  case "${COLORTERM:-}" in
    truecolor | 24bit) echo 24; return ;;
  esac
  terminal_colors=$(tput colors 2>/dev/null || echo 8)
  if [ "$terminal_colors" -ge 256 ]; then echo 8; elif [ "$terminal_colors" -ge 8 ]; then echo 4; else echo 1; fi
}

terminal_width() { # 1 si el stream es una TTY, 0 si no; devuelve 0 cuando no hay límite
  [ "$1" = 1 ] || { echo 0; return; }
  terminal_size=$(stty size </dev/tty 2>/dev/null)
  terminal_columns=${terminal_size##* }
  case "$terminal_columns" in
    '' | *[!0-9]*) echo 80 ;;
    *) echo "$terminal_columns" ;;
  esac
}

# Ancho para render_table y render_box: el de la terminal, hasta MAXIMUM_LAYOUT_COLUMNS. Sin TTY, ese tope.
layout_width() { # 1 si el stream es una TTY, 0 si no
  available_columns=$(terminal_width "$1")
  if [ "$available_columns" -eq 0 ] || [ "$available_columns" -gt "$MAXIMUM_LAYOUT_COLUMNS" ]; then
    echo "$MAXIMUM_LAYOUT_COLUMNS"
  else
    echo "$available_columns"
  fi
}

color_code() { # rol, profundidad
  case "$1:$2" in
    accent:24) echo '38;2;94;196;182' ;;
    accent:8) echo '38;5;79' ;;
    accent:*) echo 36 ;;
    done:24) echo '38;2;126;211;135' ;;
    done:8) echo '38;5;114' ;;
    done:*) echo 32 ;;
    skipped:24) echo '38;2;138;147;166' ;;
    skipped:8) echo '38;5;102' ;;
    skipped:*) echo 90 ;;
    changed:24) echo '38;2;122;176;255' ;;
    changed:8) echo '38;5;111' ;;
    changed:*) echo 34 ;;
    warning:24) echo '38;2;240;196;96' ;;
    warning:8) echo '38;5;221' ;;
    warning:*) echo 33 ;;
    error:24) echo '38;2;244;118;118' ;;
    error:8) echo '38;5;210' ;;
    error:*) echo 31 ;;
  esac
}

paint() { # profundidad, rol, texto
  if [ "$1" -le 1 ]; then
    printf '%s' "$3"
  else
    printf '%s[%sm%s%s[0m' "$ESC" "$(color_code "$2" "$1")" "$3" "$ESC"
  fi
}

status_label() {
  case "$1" in
    done) echo '✔ hecho' ;;
    skipped) echo '↷ saltado' ;;
    changed) echo '~ cambiado' ;;
    warning) echo '! aviso' ;;
    error) echo '✖ error' ;;
  esac
}

# mawk, el awk por defecto de Debian y Ubuntu, cuenta bytes aunque el locale sea UTF-8: length y substr
# partirían una ñ. El de macOS también. Estas funciones cuentan caracteres en los dos casos.
AWK_TEXT_HELPERS='
    # Los bytes que siguen al primero de un carácter. Se buscan con index: el awk de macOS falla con un rango de
    # bytes en una expresión regular, y gawk en UTF-8 lo rechaza si está escrito en el programa.
    function is_continuation(byte, code) {
      if (continuation == "") for (code = 128; code <= 191; code++) continuation = continuation sprintf("%c", code)
      return index(continuation, byte) > 0
    }
    function text_length(text, position, characters) {
      if (length("ñ") == 1) return length(text)
      characters = 0
      for (position = 1; position <= length(text); position++) if (!is_continuation(substr(text, position, 1))) characters++
      return characters
    }
    function text_units(text, count, position, seen) {
      if (length("ñ") == 1) return count
      seen = 0
      for (position = 1; position <= length(text); position++) {
        if (!is_continuation(substr(text, position, 1)) && ++seen > count) return position - 1
      }
      return length(text)
    }
    function text_prefix(text, count) { return substr(text, 1, text_units(text, count)) }
    function text_rest(text, count) { return substr(text, text_units(text, count) + 1) }
'

# Lee filas separadas por | desde stdin; la primera son los títulos. La columna $3 trae un estado.
# Pasar como ancho "$(layout_width "$DATA_IS_TTY")", que ya aplica el tope de MAXIMUM_LAYOUT_COLUMNS.
render_table() { # profundidad, ancho (de layout_width), número de la columna de estado
  awk -F'|' -v depth="$1" -v width="$2" -v status_column="$3" -v esc="$ESC" \
    -v done_code="$(color_code done "$1")" -v skipped_code="$(color_code skipped "$1")" \
    -v changed_code="$(color_code changed "$1")" -v warning_code="$(color_code warning "$1")" \
    -v error_code="$(color_code error "$1")" "$AWK_TEXT_HELPERS"'
    BEGIN {
      label["done"] = "✔ hecho"; label["skipped"] = "↷ saltado"; label["changed"] = "~ cambiado"
      label["warning"] = "! aviso"; label["error"] = "✖ error"
      code["done"] = done_code; code["skipped"] = skipped_code; code["changed"] = changed_code
      code["warning"] = warning_code; code["error"] = error_code
    }
    function paint(status_name, text) {
      return depth <= 1 ? text : esc "[" code[status_name] "m" text esc "[0m"
    }
    function bold(text) { return depth <= 1 ? text : esc "[1m" text esc "[0m" }
    # Parte el texto antes de pintarlo, en un espacio: un dato largo no se trunca ni rompe la fila.
    # Una palabra mas ancha que la linea (URL, mail, ID) va sola y entera: partirla rompe el clic y el copiado.
    # Con sangria, se parte ese tanto mas angosto y cada linea la lleva, salvo un dato que no entra ni partido.
    function print_stacked(text, style, indent, head, position, space, room, chunk) {
      room = width - text_length(indent)
      if (room < 1) room = 1
      while (text_length(text) > room) {
        head = text_prefix(text, room + 1)
        space = 0
        for (position = length(head); position > 1; position--) {
          if (substr(head, position, 1) == " ") { space = position; break }
        }
        if (!space) space = index(text, " ")
        if (!space) break
        chunk = substr(text, 1, space - 1)
        print_styled((text_length(chunk) > room ? "" : indent) chunk, style)
        text = substr(text, space + 1)
        sub(/^ +/, "", text)
      }
      print_styled((text_length(text) > room ? "" : indent) text, style)
    }
    function print_styled(text, style) {
      if (style == "title") print bold(text)
      else if (style != "") print paint(style, text)
      else print text
    }
    {
      for (i = 1; i <= NF; i++) {
        value = (NR > 1 && i == status_column) ? label[$i] : $i
        cell[NR, i] = value
        status[NR] = (i == status_column) ? $i : status[NR]
        if (text_length(value) > widest[i]) widest[i] = text_length(value)
      }
      column_count = NF
    }
    END {
      total = 2 * (column_count - 1)
      for (i = 1; i <= column_count; i++) total += widest[i]
      if (width > 0 && total > width) {
        for (row = 2; row <= NR; row++) {
          print_stacked(cell[row, 1], "title", "")
          for (i = 2; i <= column_count; i++) {
            print_stacked(cell[1, i] ": " cell[row, i], (i == status_column) ? status[row] : "", "  ")
          }
          # Linea divisoria atenuada entre filas, de lado a lado del ancho.
          if (row < NR) {
            divider = ""
            for (i = 1; i <= width; i++) divider = divider "─"
            print paint("skipped", divider)
          }
        }
        exit
      }
      for (row = 1; row <= NR; row++) {
        line = ""
        for (i = 1; i <= column_count; i++) {
          padded = sprintf("%s%" (widest[i] - text_length(cell[row, i])) "s", cell[row, i], "")
          if (row == 1) padded = bold(padded)
          else if (i == status_column) padded = paint(status[row], padded)
          line = line (i > 1 ? "  " : "") padded
        }
        sub(/ +$/, "", line)
        print line
      }
    }'
}

# Lee las líneas del recuadro desde stdin; la primera es el título. Para el resumen y los avisos largos.
render_box() { # profundidad, ancho (de layout_width)
  awk -v depth="$1" -v width="$2" -v esc="$ESC" -v accent_code="$(color_code accent "$1")" "$AWK_TEXT_HELPERS"'
    function accent(text) { return depth <= 1 ? text : esc "[" accent_code "m" text esc "[0m" }
    function repeat_text(text, count, result) {
      result = ""
      while (count-- > 0) result = result text
      return result
    }
    function append_wrapped(text, word_count, position, current) {
      word_count = split(text, words, " ")
      current = ""
      for (position = 1; position <= word_count; position++) {
        if (current == "") current = words[position]
        else if (text_length(current) + 1 + text_length(words[position]) <= inner) current = current " " words[position]
        else { wrapped[++wrapped_count] = current; current = words[position] }
      }
      wrapped[++wrapped_count] = current
    }
    function print_row(text) {
      # Un dato mas ancho que el recuadro va entero y sin borde.
      if (text_length(text) > inner) { print text; return }
      print accent("│") " " sprintf("%s%" (inner - text_length(text)) "s", text, "") " " accent("│")
    }
    function print_wrapped(row) {
      for (row = 1; row <= wrapped_count; row++) print_row(wrapped[row])
      wrapped_count = 0
    }
    # El título no es un dato que se copia: una palabra más ancha que el recuadro se recorta.
    function print_title_wrapped(row, line) {
      for (row = 1; row <= wrapped_count; row++) {
        line = wrapped[row]
        if (text_length(line) > inner) line = text_prefix(line, inner - 1) "…"
        print_row(line)
      }
      wrapped_count = 0
    }
    {
      source[NR] = $0
      if (text_length($0) > widest) widest = text_length($0)
    }
    END {
      inner = widest
      if (width > 0 && inner > width - 4) inner = width - 4
      print accent("╭" repeat_text("─", inner + 2) "╮")
      if (NR >= 1) {
        append_wrapped(source[1])
        print_title_wrapped()
      }
      for (row = 2; row <= NR; row++) append_wrapped(source[row])
      print_wrapped()
      print accent("╰" repeat_text("─", inner + 2) "╯")
    }'
}

# Letras de bloque del lanzador: 2 filas del mismo ancho por carácter, sin distinguir mayúsculas. En código de un
# byte para que awk mida y pinte sin contar bytes de UTF-8: T es la mitad de arriba, B la de abajo, F el bloque
# lleno y x una celda vacía.
WORDMARK_FONT='a BTF FTF;b FBB FBF;c FTT FBB;d FTB FBT;e FTT FFB;f FTT FTx;g FTT FBF;h FxF FTF;i F F;j xxF FBF
k FBT FxF;l Fxx FBB;m FTBTF FxTxF;n FBxF FxTF;o FTF FBF;p FTF FTT;q FTF TTF;r FTF FTB;s FT BF;t TFT xFx;u FxF FBF
v FxF TBT;w FxFxF TBTBT;x TBT FxF;y FBF xFx;z TF FB;0 FTF FBF;1 BF xF;2 TF FB;3 TTF BFF;4 FxF TTF;5 FT BF
6 FBB FBF;7 TTF xxF;8 FFF FBF;9 FTF TTF;- BB xx;_ xx BB;. x B;space xx xx'
GRADIENT_FROM='94;196;182'
GRADIENT_TO='122;176;255'
SHIMMER_HIGHLIGHT='236;246;255'
SHIMMER_BAND_COLUMNS=7
SHIMMER_STEP_COLUMNS=2
SHIMMER_REST_FRAMES=12
SHIMMER_FRAME_SECONDS=0.04

# Cuadros del wordmark, uno por renglón y con sus 2 filas unidas por un \n literal (para printf %b): con
# "frames", el ciclo del brillo (barrido y descanso); con "settled", solo el degradé. Sale con 1 si algún
# carácter no está en la fuente, y con "width", imprime el ancho del wordmark.
wordmark_frames() { # profundidad, nombre, modo (width, settled o frames)
  # El awk de macOS no admite un salto de línea en -v: los renglones de la fuente se unen con ;.
  awk -v depth="$1" -v name="$2" -v mode="$3" -v esc="$ESC" -v font="$(printf '%s' "$WORDMARK_FONT" | tr '\n' ';')" \
    -v from="$GRADIENT_FROM" -v to="$GRADIENT_TO" -v highlight="$SHIMMER_HIGHLIGHT" \
    -v band="$SHIMMER_BAND_COLUMNS" -v step="$SHIMMER_STEP_COLUMNS" -v rest="$SHIMMER_REST_FRAMES" \
    -v accent_code="$(color_code accent "$1")" '
    function glyph(code) { return code == "T" ? "▀" : code == "B" ? "▄" : "█" }
    function paint_row(code, row_index, center, out, column, cell, diagonal, closeness, channel, base, rgb) {
      if (depth < 24) {
        gsub(/x/, " ", code); gsub(/T/, "▀", code); gsub(/B/, "▄", code); gsub(/F/, "█", code)
        return esc "[1;" accent_code "m" code esc "[0m"
      }
      out = ""
      for (column = 1; column <= length(code); column++) {
        cell = substr(code, column, 1)
        if (cell == "x") { out = out " "; continue }
        diagonal = column - 1 + 2 * row_index # la fila de abajo va corrida: el degradé cae en diagonal
        closeness = center == "" ? 0 : 1 - (diagonal > center ? diagonal - center : center - diagonal) / band
        if (closeness < 0) closeness = 0
        rgb = ""
        for (channel = 1; channel <= 3; channel++) {
          base = from_rgb[channel] + (to_rgb[channel] - from_rgb[channel]) * diagonal / last_diagonal
          rgb = rgb (channel > 1 ? ";" : "") int(base + (highlight_rgb[channel] - base) * closeness * closeness + 0.5)
        }
        out = out esc "[38;2;" rgb "m" glyph(cell)
      }
      return out esc "[0m"
    }
    function frame(center) { return esc "[2K" paint_row(top, 0, center) "\\n" esc "[2K" paint_row(bottom, 1, center) }
    BEGIN {
      split(from, from_rgb, ";"); split(to, to_rgb, ";"); split(highlight, highlight_rgb, ";")
      glyph_count = split(font, entries, ";")
      for (entry = 1; entry <= glyph_count; entry++) {
        split(entries[entry], parts, " ")
        top_of[parts[1]] = parts[2]; bottom_of[parts[1]] = parts[3]
      }
      lowered = tolower(name)
      for (position = 1; position <= length(lowered); position++) {
        key = substr(lowered, position, 1)
        if (key == " ") key = "space"
        if (!(key in top_of)) exit 1 # también un carácter no ASCII: sus bytes no están en la fuente
        top = top (position > 1 ? "x" : "") top_of[key]
        bottom = bottom (position > 1 ? "x" : "") bottom_of[key]
      }
      if (top == "") exit 1
      last_diagonal = length(top) - 1 + 2
      if (mode == "width") { print length(top); exit 0 }
      if (mode == "settled") { print frame(""); exit 0 }
      for (center = -band; center <= last_diagonal + band; center += step) print frame(center)
      settled = frame("")
      for (frame_index = 0; frame_index < rest; frame_index++) print settled
    }'
}

# Ajusta el texto a un ancho, en palabras; una palabra más ancha que la línea va sola y entera.
wrap_words() { # ancho, texto
  printf '%s\n' "$2" | awk -v width="$1" "$AWK_TEXT_HELPERS"'
    {
      word_count = split($0, words, " ")
      line = ""
      for (position = 1; position <= word_count; position++) {
        if (line == "") line = words[position]
        else if (text_length(line) + 1 + text_length(words[position]) <= width) line = line " " words[position]
        else { print line; line = words[position] }
      }
      print line
    }'
}

# Lanzador: el nombre como wordmark de 2 filas y, debajo, la versión y qué hace. Escribe en stderr y deja en
# LAUNCHER_LINE_COUNT cuántas líneas escribió, en LAUNCHER_WIDEST el ancho de la más ancha y en LAUNCHER_NAME el nombre si dibujó el wordmark (vacío si bajó
# a una línea o no hay color), que run_with_launcher_shimmer necesita. Llamarla directo, no dentro de $(...).
render_launcher() { # profundidad, ancho (de layout_width), nombre, versión, descripción
  launcher_depth=$1
  launcher_width=$2
  launcher_text=''
  LAUNCHER_NAME=''
  wordmark_width=$(wordmark_frames "$launcher_depth" "$3" width) || wordmark_width=''
  if [ "$launcher_depth" -le 1 ]; then
    launcher_text=$(printf '%s v%s\n%s' "$3" "$4" "$(wrap_words "$launcher_width" "$5")")
  elif [ -z "$wordmark_width" ] || [ "$wordmark_width" -gt "$launcher_width" ]; then
    launcher_text=$(printf '%s %s\n%s' "$(printf '%s[1;%sm%s%s[0m' "$ESC" "$(color_code accent "$launcher_depth")" "$3" "$ESC")" \
      "$(paint "$launcher_depth" skipped "v$4")" "$(wrap_words "$launcher_width" "$5" | while IFS= read -r line; do paint "$launcher_depth" skipped "$line"; echo; done)")
  else
    LAUNCHER_NAME=$3
    # La descripción sigue a la versión; si se parte, sus renglones quedan alineados debajo de su primera palabra.
    meta_prefix_width=$((${#4} + 4))
    meta_prefix="$(printf '%s[1;%sm%s%s[0m' "$ESC" "$(color_code accent "$launcher_depth")" "v$4" "$ESC") $(paint "$launcher_depth" skipped '·') "
    launcher_text=$(
      printf '%b\n' "$(wordmark_frames "$launcher_depth" "$3" settled)" | sed "s/^${ESC}\[2K//"
      wrap_words $((launcher_width - meta_prefix_width)) "$5" | while IFS= read -r line; do
        printf '%s%s\n' "$meta_prefix" "$(paint "$launcher_depth" skipped "$line")"
        meta_prefix=$(printf '%*s' "$meta_prefix_width" '')
      done
    )
  fi
  printf '%s\n' "$launcher_text" >&2
  LAUNCHER_LINE_COUNT=$(printf '%s\n' "$launcher_text" | wc -l | tr -d ' ')
  LAUNCHER_WIDEST=$(printf '%s\n' "$launcher_text" | sed "s/${ESC}\[[0-9;]*m//g" | awk "$AWK_TEXT_HELPERS"'
    { if (text_length($0) > widest) widest = text_length($0) } END { print widest + 0 }')
}

# Con menos filas que el lanzador, el wordmark ya salió por arriba: ESC[nA se frena en el borde y redibujaría
# un renglón más abajo, pisando la línea de meta. Una línea más ancha que la terminal (una URL larga en la
# descripción) ocupa dos renglones y corre el redibujo igual. Si el tamaño no se puede leer, no entra.
launcher_fits_on_screen() {
  terminal_size=$(stty size </dev/tty 2>/dev/null)
  case "$terminal_size" in
    [0-9]*' '[0-9]*) ;;
    *) return 1 ;;
  esac
  [ "${terminal_size%% *}" -gt "$LAUNCHER_LINE_COUNT" ] && [ "${terminal_size##* }" -ge "$LAUNCHER_WIDEST" ]
}

# Corre el comando con el brillo sobre el lanzador recién escrito, que tiene que ser lo último en la terminal:
# el brillo sube el cursor para redibujar el wordmark. Sin 24 bits, sin animación o en una terminal más baja que
# el lanzador, solo espera el comando. El alto se vuelve a medir en cada cuadro, por si la terminal se achica.
run_with_launcher_shimmer() { # comando...
  (
    set -e
    "$@"
  ) &
  WORK_PID=$!
  if [ -n "$LAUNCHER_NAME" ] && [ "$UI_ANIMATES" = 1 ] && [ "$UI_DEPTH" = 24 ] && launcher_fits_on_screen; then
    shimmer_frames=$(wordmark_frames "$UI_DEPTH" "$LAUNCHER_NAME" frames)
    lines_below_wordmark=$((LAUNCHER_LINE_COUNT - 1))
    shimmer_drawn=0
    printf '%s[?25l' "$ESC" >&2
    while kill -0 "$WORK_PID" 2>/dev/null; do
      while IFS= read -r shimmer_frame; do
        kill -0 "$WORK_PID" 2>/dev/null || break
        if launcher_fits_on_screen; then
          printf '%s[%sA\r%b\r%s[%sB' "$ESC" "$LAUNCHER_LINE_COUNT" "$shimmer_frame" "$ESC" "$lines_below_wordmark" >&2
          shimmer_drawn=1
        fi
        sleep "$SHIMMER_FRAME_SECONDS"
      done <<SHIMMER_FRAMES
$shimmer_frames
SHIMMER_FRAMES
    done
    if [ "$shimmer_drawn" = 1 ] && launcher_fits_on_screen; then # se asienta en el degradé
      printf '%s[%sA\r%b\r%s[%sB' "$ESC" "$LAUNCHER_LINE_COUNT" "$(wordmark_frames "$UI_DEPTH" "$LAUNCHER_NAME" settled)" \
        "$ESC" "$lines_below_wordmark" >&2
    fi
    printf '%s[?25h' "$ESC" >&2
  fi
  wait "$WORK_PID"
  work_status=$?
  WORK_PID=''
  return "$work_status"
}

# Se miran acá y no dentro de $(...), donde el descriptor 1 es un pipe.
DATA_IS_TTY=0
UI_IS_TTY=0
if [ -t 1 ]; then DATA_IS_TTY=1; fi
if [ -t 2 ]; then UI_IS_TTY=1; fi
DATA_DEPTH=$(color_depth "$DATA_IS_TTY")
UI_DEPTH=$(color_depth "$UI_IS_TTY")
UI_ANIMATES=0
if [ "$UI_DEPTH" -gt 1 ] && [ "$UI_IS_TTY" = 1 ]; then UI_ANIMATES=1; fi
UI_IS_AGENT=0 # 1: sin lanzador, emojis ni íconos
if is_agent_session; then UI_IS_AGENT=1; fi
WORK_PID=''

# Matar solo el PID deja corriendo lo que el trabajo lanzó, con sus efectos después de cancelar.
# Git Bash no entiende `ps -o`, por eso el fallback a `ps -ef`.
kill_process_tree() { # pid
  local child_pids child_pid
  child_pids=$({ ps -A -o pid= -o ppid= 2>/dev/null || ps -ef 2>/dev/null | awk 'NR > 1 { print $2, $3 }'; } |
    awk -v parent="$1" '$2 == parent { print $1 }')
  kill "$1" 2>/dev/null
  for child_pid in $(printf '%s\n' "$child_pids"); do
    kill_process_tree "$child_pid"
  done
}

restore_terminal() {
  if [ -n "$WORK_PID" ]; then kill_process_tree "$WORK_PID"; fi
  if [ "$UI_ANIMATES" = 1 ]; then printf '\r%s[2K%s[?25h' "$ESC" "$ESC" >&2; fi
}

# En el nivel superior del script: en zsh, un trap EXIT dentro de una función es local a ella.
trap restore_terminal EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

run_with_spinner() { # etiqueta, comando...
  spinner_label=$1
  shift
  # Con set -e, un trabajo de varios pasos no sigue si un paso falla o Ctrl+C lo corta. Pero bash lo apaga
  # si el llamador usa `if run_with_spinner ...` o `||`: ahí el trabajo tiene que encadenar sus pasos con &&.
  (
    set -e
    "$@"
  ) &
  WORK_PID=$!
  spinner_started_at=$SECONDS
  next_heartbeat=$HEARTBEAT_SECONDS
  frame_index=0
  if [ "$UI_ANIMATES" = 1 ]; then printf '%s[?25l' "$ESC" >&2; else printf '... %s\n' "$spinner_label" >&2; fi
  while kill -0 "$WORK_PID" 2>/dev/null; do
    spinner_elapsed=$((SECONDS - spinner_started_at))
    if [ "$UI_ANIMATES" = 1 ]; then
      frame=${SPINNER_FRAMES:$((frame_index % SPINNER_FRAME_COUNT)):1}
      spinner_columns=$(($(terminal_width "$UI_IS_TTY") - 3))
      spinner_text=$(printf '%s %02d:%02d' "$spinner_label" $((spinner_elapsed / 60)) $((spinner_elapsed % 60)))
      # Con texto no ASCII se corta a la mitad: alcanza aunque cada carácter ocupe dos celdas.
      case "$spinner_text" in
        *[!\ -~]*) spinner_columns=$((spinner_columns / 2)) ;;
      esac
      printf '\r%s[2K%s %s' "$ESC" "$(paint "$UI_DEPTH" accent "$frame")" "${spinner_text:0:$spinner_columns}" >&2
      frame_index=$((frame_index + 1))
    elif [ "$spinner_elapsed" -ge "$next_heartbeat" ]; then
      printf '... %s (%ss)\n' "$spinner_label" "$spinner_elapsed" >&2
      next_heartbeat=$((next_heartbeat + HEARTBEAT_SECONDS))
    fi
    sleep "$SPINNER_INTERVAL_SECONDS"
  done
  if [ "$UI_ANIMATES" = 1 ]; then printf '\r%s[2K%s[?25h' "$ESC" "$ESC" >&2; fi
  wait "$WORK_PID"
  work_status=$?
  WORK_PID=''
  return "$work_status"
}
