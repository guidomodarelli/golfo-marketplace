#!/usr/bin/env node
/**
 * Verificador de emojis en etiquetas de salida (opciones fijas, filas de tabla, resúmenes). Comprueba las reglas de
 * references/terminal.md («Emojis») sobre grupos de etiquetas ya armadas, como se van a mostrar:
 *
 * - `all-or-none`: en un grupo, todas las etiquetas llevan emoji o ninguna.
 * - `variation-selector`: sin U+FE0F; las terminales no se ponen de acuerdo en su ancho y desalinea las columnas.
 * - `single-grapheme`: el emoji es un solo grapheme.
 * - `wide-presentation`: el emoji se dibuja como emoji (ancho 2) sin U+FE0F: Emoji_Presentation o una bandera.
 * - `emoji-alone`: el emoji va junto a una palabra («🧪 test»), con letras o dígitos, nunca solo.
 * - `inconsistent-emoji`: el mismo valor lleva el mismo emoji en todos los grupos.
 *
 * Uso como CLI: `node verify.mjs grupos.json` o por stdin. El JSON es `{ "groups": [{ "name": "entornos",
 * "labels": ["🧪 test", "🚨 prod"] }] }` o directamente el array de grupos. Sale con 0 sin hallazgos, 1 con hallazgos y
 * 2 si la entrada no es válida. `verifyCatalog()` aplica las mismas reglas a cada emoji de catalog.mjs. Color con TTY o
 * con FORCE_COLOR, salvo NO_COLOR o TERM=dumb.
 *
 * Es la referencia de las versiones de otros lenguajes (verify.sh, verify.py): un cambio de comportamiento acá va también en
 * ellas y en tests/emoji-parity.test.mjs, que exige los mismos bytes (references/terminal.md, «Paridad entre lenguajes»).
 */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { EMOJI_CATEGORIES } from './catalog.mjs';

export const EXIT_OK = 0;
export const EXIT_FINDINGS = 1;
export const EXIT_USAGE = 2;

const VARIATION_SELECTOR_16 = '\u{FE0F}';
const segmenter = new Intl.Segmenter('es', { granularity: 'grapheme' });
const REGIONAL_INDICATOR_PAIR = /^\p{Regional_Indicator}{2}$/u;
const EXTENDED_PICTOGRAPHIC = /\p{Extended_Pictographic}|\p{Regional_Indicator}/u;
const EMOJI_PRESENTATION_START = /^\p{Emoji_Presentation}/u;

const WHITESPACE = /^\s+$/u;
const WORD_CHARACTER = /[\p{L}\p{N}]/u;

/**
 * Separa una etiqueta en `{ emoji, text }`. `emoji` es todo el prefijo pictográfico, con los espacios entre emojis
 * («🧪🚨» o «🧪 🚨»), para que `single-grapheme` vea el segundo emoji en vez de tomarlo como parte del texto.
 */
export function splitLabel(label) {
  const value = String(label);
  let prefixLength = 0;
  for (const { segment } of segmenter.segment(value)) {
    if (!EXTENDED_PICTOGRAPHIC.test(segment) && !WHITESPACE.test(segment)) break;
    prefixLength += segment.length;
  }
  const emoji = value.slice(0, prefixLength).trim();
  if (!emoji) return { emoji: null, text: value.trim() };
  return { emoji, text: value.slice(prefixLength).trim() };
}

/** Hallazgos del emoji suelto (sin contexto de grupo): FE0F, un solo grapheme y presentación ancha. */
export function emojiIssues(emoji) {
  const issues = [];
  if (emoji.includes(VARIATION_SELECTOR_16)) issues.push({ rule: 'variation-selector', detail: 'lleva U+FE0F' });
  const graphemes = [...segmenter.segment(emoji)].filter(({ segment }) => !WHITESPACE.test(segment));
  if (graphemes.length !== 1) issues.push({ rule: 'single-grapheme', detail: `${graphemes.length} graphemes` });
  const bare = emoji.replaceAll(VARIATION_SELECTOR_16, '');
  if (!REGIONAL_INDICATOR_PAIR.test(bare) && !EMOJI_PRESENTATION_START.test(bare)) {
    issues.push({ rule: 'wide-presentation', detail: 'sin U+FE0F se dibuja como texto, de ancho 1' });
  }
  return issues;
}

/**
 * Verifica grupos de etiquetas. Devuelve la lista de hallazgos `{ rule, group, label, detail }`; vacía si todo cumple.
 * @param {Array<{ name?: string, labels: string[] }>} groups
 */
export function verifyGroups(groups) {
  const findings = [];
  const emojiByText = new Map();
  groups.forEach((group, groupIndex) => {
    const name = group.name ?? `grupo ${groupIndex + 1}`;
    const parts = group.labels.map((label) => ({ label, ...splitLabel(label) }));
    const withEmoji = parts.filter((part) => part.emoji);
    if (withEmoji.length > 0 && withEmoji.length < parts.length) {
      const missing = parts.filter((part) => !part.emoji).map((part) => part.label);
      findings.push({ rule: 'all-or-none', group: name, label: missing.join(', '), detail: `${withEmoji.length} de ${parts.length} llevan emoji` });
    }
    for (const part of withEmoji) {
      for (const issue of emojiIssues(part.emoji)) findings.push({ ...issue, group: name, label: part.label });
      // Sin letras ni dígitos tampoco hay palabra: «🧪 ✓» o un emoji seguido de puntuación.
      if (!WORD_CHARACTER.test(part.text)) findings.push({ rule: 'emoji-alone', group: name, label: part.label, detail: 'el emoji va sin palabra' });
      const key = part.text.toLowerCase();
      if (!key) continue;
      const seen = emojiByText.get(key);
      if (seen && seen.emoji !== part.emoji) {
        findings.push({ rule: 'inconsistent-emoji', group: name, label: part.label, detail: `en «${seen.group}» es ${seen.emoji}` });
      } else if (!seen) emojiByText.set(key, { emoji: part.emoji, group: name });
    }
  });
  return findings;
}

/** Aplica las reglas del emoji suelto a cada emoji del catálogo. Vacía si el catálogo cumple. */
export function verifyCatalog(categories = EMOJI_CATEGORIES) {
  const findings = [];
  for (const [category, emojis] of Object.entries(categories)) {
    for (const emoji of Object.keys(emojis)) {
      for (const issue of emojiIssues(emoji)) findings.push({ ...issue, group: `catálogo:${category}`, label: emoji });
    }
  }
  return findings;
}

/** Normaliza la entrada del CLI a un array de grupos, o lanza un error que dice qué forma se espera. */
export function parseGroupsInput(text) {
  let data;
  try {
    data = JSON.parse(text);
  } catch (cause) {
    // Sin el detalle del parser, que cambia de un lenguaje a otro: el mensaje es el mismo byte a byte en todas las
    // versiones. El detalle queda en `cause`.
    throw new Error('emoji/verify: la entrada no es JSON válido.', { cause });
  }
  const groups = Array.isArray(data) ? data : data?.groups;
  const valid = Array.isArray(groups) && groups.every((group) => Array.isArray(group?.labels) && group.labels.every((label) => typeof label === 'string'));
  if (!valid) throw new Error('emoji/verify: se espera { "groups": [{ "name": "...", "labels": ["🧪 test", ...] }] } o el array de grupos.');
  return groups;
}

/** Color con TTY o con FORCE_COLOR (distinto de 0), salvo NO_COLOR o TERM=dumb: la misma regla en cada versión. */
function paint(stream, code, text) {
  const forced = Boolean(process.env.FORCE_COLOR) && process.env.FORCE_COLOR !== '0';
  const color = (stream.isTTY || forced) && !process.env.NO_COLOR && process.env.TERM !== 'dumb';
  return color ? `\x1b[${code}m${text}\x1b[0m` : text;
}

function main(argv) {
  const [file] = argv;
  if (file === '--help' || file === '-h') {
    process.stdout.write('Uso: node verify.mjs [grupos.json]   (sin archivo, lee stdin)\nSale con 0 sin hallazgos, 1 con hallazgos y 2 si la entrada no es válida.\n');
    return EXIT_OK;
  }
  let groups;
  try {
    let text;
    try {
      text = readFileSync(file ?? 0, 'utf8');
    } catch (cause) {
      throw new Error(`emoji/verify: no se puede leer «${file ?? 'stdin'}».`, { cause });
    }
    groups = parseGroupsInput(text);
  } catch (error) {
    process.stderr.write(`${paint(process.stderr, 31, '✖')} ${error.message}\n`);
    return EXIT_USAGE;
  }
  const findings = [...verifyCatalog(), ...verifyGroups(groups)];
  if (findings.length === 0) {
    process.stdout.write(`${paint(process.stdout, 32, '✔')} ${groups.length} grupo(s) sin hallazgos de emojis\n`);
    return EXIT_OK;
  }
  for (const finding of findings) {
    process.stdout.write(`${paint(process.stdout, 31, '✖')} ${finding.rule} · ${finding.group} · «${finding.label}»: ${finding.detail}\n`);
  }
  process.stdout.write(`${paint(process.stdout, 31, `${findings.length} hallazgo(s)`)}\n`);
  return EXIT_FINDINGS;
}

if (process.argv[1] && resolve(fileURLToPath(import.meta.url)) === resolve(process.argv[1])) process.exitCode = main(process.argv.slice(2));
