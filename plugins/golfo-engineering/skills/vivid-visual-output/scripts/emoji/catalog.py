"""Catálogo de emojis por valor para Python: la versión de catalog.mjs, con los mismos datos (catalog_data.py, generado
desde catalog.json) y las mismas reglas (references/terminal.md, «Emojis»):

- ``emoji_for(value, category=None)`` devuelve el emoji de un entorno, sistema, tipo de archivo o país, o None.
- ``decorate_group(values, category=None, color=True, label=str)`` decora todo el grupo o nada.

Uso: ``from catalog import emoji_for, decorate_group`` (con scripts/emoji en sys.path). Python 3.9 o más nuevo, sin
dependencias. No usa ``unicodedata`` ni ``str.lower()``: siguen la versión de Unicode de cada Python, y las tablas de
catalog_data.py son las del ICU de Node.

Paridad: da los mismos resultados que catalog.mjs. Un cambio de comportamiento acá va también en las otras versiones y
en tests/emoji-parity.test.mjs (references/terminal.md, «Paridad entre lenguajes»).
"""

from bisect import bisect_right

import catalog_data

REGIONAL_INDICATOR_A = 0x1F1E6
REGIONAL_INDICATOR_Z = 0x1F1FF
CAPITAL_SIGMA = 0x03A3
FINAL_SIGMA = "ς"
HANGUL_FIRST = 0xAC00
HANGUL_LAST = 0xD7A3
ASCII_UPPERCASE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

CATEGORY_NAMES = catalog_data.CATEGORY_NAMES


def in_table(name, code_point):
    """True si CODE_POINT está en la tabla NAME de catalog_data.py (PRESENTATION, PICTOGRAPHIC, EXTEND, WORD, ...)."""
    starts = getattr(catalog_data, f"{name}_STARTS")
    index = bisect_right(starts, code_point) - 1
    return index >= 0 and code_point <= getattr(catalog_data, f"{name}_ENDS")[index]


def is_whitespace(code_point):
    """Espacio en blanco de JavaScript (``\\s``, el que quita ``trim()``)."""
    return in_table("WHITESPACE", code_point)


def is_regional_indicator(code_point):
    """True si CODE_POINT es un indicador regional (cada mitad de una bandera)."""
    return REGIONAL_INDICATOR_A <= code_point <= REGIONAL_INDICATOR_Z


def js_trim(text):
    """``String.prototype.trim()``: sin el espacio en blanco de JavaScript de los bordes."""
    start, end = 0, len(text)
    while start < end and is_whitespace(ord(text[start])):
        start += 1
    while end > start and is_whitespace(ord(text[end - 1])):
        end -= 1
    return text[start:end]


def utf16_length(text):
    """Largo en unidades UTF-16, como ``String.length`` de JavaScript."""
    return sum(2 if ord(character) > 0xFFFF else 1 for character in text)


def is_final_sigma(code_points, index):
    """True si la «Σ» en INDEX es final, como la decide ``toLowerCase()`` (Final_Sigma de Unicode): saltando los
    Case_Ignorable, antes hay una letra con caso y después no."""
    before = index - 1
    while before >= 0 and in_table("CASE_IGNORABLE", code_points[before]):
        before -= 1
    if before < 0 or not in_table("CASED", code_points[before]):
        return False
    after = index + 1
    while after < len(code_points) and in_table("CASE_IGNORABLE", code_points[after]):
        after += 1
    return after == len(code_points) or not in_table("CASED", code_points[after])


def js_lower(text):
    """``toLowerCase()``: code point por code point, salvo la «Σ» final, que pasa a «ς»."""
    code_points = [ord(character) for character in text]
    pieces = []
    for index, code_point in enumerate(code_points):
        if code_point == CAPITAL_SIGMA and is_final_sigma(code_points, index):
            pieces.append(FINAL_SIGMA)
        else:
            pieces.append(catalog_data.LOWER.get(code_point, text[index]))
    return "".join(pieces)


def hangul_jamos(code_point):
    """Los jamos de una sílaba hangul, su NFD según la fórmula de Unicode (sección 3.12)."""
    index = code_point - HANGUL_FIRST
    jamos = chr(0x1100 + index // 588) + chr(0x1161 + index % 588 // 28)
    return jamos + chr(0x11A7 + index % 28) if index % 28 else jamos


def normalize_value(value):
    """Sin acentos, en minúsculas y sin espacios de más: «Producción » -> «produccion». La normalización de
    catalog.json (NFD sin diacríticos): las letras precompuestas salen de una tabla, las sílabas hangul de su fórmula
    y las demás solo pasan a minúsculas."""
    text = str(value)
    code_points = [ord(character) for character in text]
    pieces = []
    sigma_indexes = []
    for index, code_point in enumerate(code_points):
        if HANGUL_FIRST <= code_point <= HANGUL_LAST:
            pieces.append(hangul_jamos(code_point))
        elif code_point in catalog_data.FOLD:
            pieces.append(catalog_data.FOLD[code_point])
        elif in_table("DIACRITIC", code_point):
            pieces.append("")
        else:
            pieces.append(catalog_data.LOWER.get(code_point, text[index]))
            if code_point == CAPITAL_SIGMA:
                sigma_indexes.append(index)
    # toLowerCase() corre sobre el texto ya sin diacríticos: el contexto de cada «Σ» son los code points que quedaron.
    if sigma_indexes:
        kept = []
        positions = []
        for index, code_point in enumerate(code_points):
            positions.append(len(kept))
            if pieces[index]:
                kept.append(code_point)
        for index in sigma_indexes:
            if is_final_sigma(kept, positions[index]):
                pieces[index] = FINAL_SIGMA
    # trim() va después de quitar los diacríticos: un diacrítico suelto en el borde también se va.
    start, end = 0, len(pieces)
    while start < end and (not pieces[start] or is_whitespace(code_points[start])):
        start += 1
    while end > start and (not pieces[end - 1] or is_whitespace(code_points[end - 1])):
        end -= 1
    return "".join(pieces[start:end])


def flag_for_country_code(code):
    """Bandera de un código ISO 3166-1 alfa-2 (``AR``; un alias como ``UK`` da la del vigente), o None si no es un país
    con bandera."""
    upper = []
    # toUpperCase(): las letras ASCII y las pocas no ASCII cuya mayúscula es ASCII (ı -> I, ß -> SS).
    for character in js_trim(str(code)):
        code_point = ord(character)
        if 97 <= code_point <= 122:
            upper.append(ASCII_UPPERCASE[code_point - 97])
        elif 65 <= code_point <= 90:
            upper.append(character)
        elif code_point in catalog_data.UPPER_ASCII:
            upper.append(catalog_data.UPPER_ASCII[code_point])
        else:
            return None
    region = "".join(upper)
    if len(region) != 2:
        return None
    region = catalog_data.REGION_ALIASES.get(region, region)  # `UK` -> `GB`: la bandera de un alias no existe
    if region not in catalog_data.COUNTRY_CODES:
        return None
    return "".join(chr(REGIONAL_INDICATOR_A + ord(letter) - 65) for letter in region)


def flag_for_country(value):
    """Bandera de un país por nombre (en español o inglés) o por código ISO: «Brasil», «Argentina», «MX»."""
    normalized = normalize_value(value)
    code = catalog_data.COUNTRY_CODE_FOR_NAME.get(normalized)
    if code is None and utf16_length(normalized) == 2:
        code = normalized
    return flag_for_country_code(code) if code is not None else None


def emoji_for(value, category=None):
    """El emoji de un valor, o None si no tiene uno obvio. Con CATEGORY busca solo en esa categoría (``country`` o una
    de CATEGORY_NAMES); sin ella, prueba todas y devuelve None si el valor es ambiguo entre categorías. Lanza
    ValueError si la categoría no existe."""
    normalized = normalize_value(value)
    if category == "country":
        return flag_for_country(value)
    if category:
        if category not in CATEGORY_NAMES:
            raise ValueError(
                f"emoji/catalog.py:emoji_for: categoría desconocida «{category}». "
                f"Categorías: country, {', '.join(CATEGORY_NAMES)}."
            )
        return catalog_data.ALIASES.get(f"{category}:{normalized}")
    matches = []
    for name in CATEGORY_NAMES:
        emoji = catalog_data.ALIASES.get(f"{name}:{normalized}")
        if emoji is not None and emoji not in matches:
            matches.append(emoji)
    if len(matches) == 1:
        return matches[0]
    if matches:
        return None  # ambiguo: el mismo valor significa cosas distintas según la categoría
    # Un código de 2 letras suelto no se toma como país.
    return flag_for_country(value) if utf16_length(normalized) > 2 else None


def decorate_group(values, category=None, color=True, label=str):
    """Decora un grupo de valores (las opciones de un menú, una columna de tabla): todos con su emoji o ninguno.

    Devuelve ``(decorated, labels)``; cada label es «emoji palabra» o la palabra sola. LABEL(value) arma la palabra (por
    defecto, el valor). Sin color, no decora.
    """
    values = list(values)
    emojis = [emoji_for(value, category) for value in values]
    decorated = bool(color) and len(values) > 0 and all(emojis)
    labels = [f"{emoji} {label(value)}" if decorated else label(value) for value, emoji in zip(values, emojis)]
    return decorated, labels
