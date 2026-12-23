#!/usr/bin/env node
/**
 * Mantiene `shared/tools/cli-audit/kit-history.json`: la huella de cada versión publicada de los módulos que las skills
 * copian en los proyectos. Con ella `kit.py` distingue una copia vieja de una que alguien modificó.
 *
 *   pnpm update-kit-history             agrega la versión actual de cada módulo
 *   pnpm update-kit-history --check     falla si falta alguna
 *   pnpm update-kit-history --from-git  la rehace desde el historial de git
 */
'use strict';
const { execFileSync } = require('node:child_process');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '..');
const HISTORY = path.join(ROOT, 'shared/tools/cli-audit/kit-history.json');
const PROMPTS = 'plugins/golfo-cli/skills/interactive-cli-design/scripts/prompts';
const VISUAL = 'plugins/golfo-engineering/skills/vivid-visual-output/scripts';
/** Dos kits pueden tener un módulo con el mismo nombre y distinto contenido: la historia va por kit. */
const DIRECTORIES = [
  ['prompts', `${PROMPTS}/node`], ['prompts', `${PROMPTS}/python/cli_prompts`],
  ['launcher', `${VISUAL}/launcher`], ['terminal', `${VISUAL}/terminal`], ['emoji', `${VISUAL}/emoji`],
];
/** Las mismas carpetas con los nombres de plugin que tuvieron antes. */
const PUBLISHED = /(?:interactive-cli-design\/scripts\/(prompts)\/(?:node|python\/cli_prompts)|vivid-visual-output\/scripts\/(launcher|terminal|emoji))\/([^/]+)$/;
const MODULE = /\.(?:mjs|py|sh|ps1|json)$/;
/** Ejemplos y herramientas del repo: no se copian. */
const EXCLUDED = /^(?:example|time[-_]demo|demo|gallery|gallery[-_]views|showcase|install-launcher|build-width-data)\./;
const DIGEST_LENGTH = 12;

const isModule = name => MODULE.test(name) && !EXCLUDED.test(name);
/** Un checkout con autocrlf tiene que dar la misma huella que uno con LF. */
const digest = content => createHash('sha256').update(content.toString('latin1').replaceAll('\r\n', '\n'), 'latin1').digest('hex').slice(0, DIGEST_LENGTH);

/** La versión actual queda última. */
function append(history, kit, name, content) {
  const value = digest(content);
  const modules = history[kit] ??= {};
  modules[name] = [...(modules[name] ?? []).filter(known => known !== value), value];
}

function fromGit() {
  const git = (...options) => execFileSync('git', options, { cwd: ROOT, maxBuffer: 1 << 28 });
  const history = {};
  for (const line of git('log', '--reverse', '--raw', '--no-abbrev', '--no-renames', '--format=').toString().split('\n')) {
    const [details, file = ''] = line.split('\t');
    const [, prompts, visual, name] = PUBLISHED.exec(file) ?? [];
    const blob = details.split(' ')[3];
    if (name && isModule(name) && !/^0+$/.test(blob)) append(history, prompts ?? visual, name, git('cat-file', 'blob', blob));
  }
  return history;
}

const mode = process.argv[2];
const previous = fs.existsSync(HISTORY) ? fs.readFileSync(HISTORY, 'utf8') : '{}';
const history = mode === '--from-git' ? fromGit() : JSON.parse(previous);
for (const [kit, directory] of DIRECTORIES) {
  for (const name of fs.readdirSync(path.join(ROOT, directory)).filter(isModule)) append(history, kit, name, fs.readFileSync(path.join(ROOT, directory, name)));
}
const modulesOf = kit => Object.keys(history[kit]).sort();
const kits = Object.keys(history).sort();
const text = `{\n${kits.map(kit => `  "${kit}": {\n${modulesOf(kit).map(name => `    "${name}": ${JSON.stringify(history[kit][name])}`).join(',\n')}\n  }`).join(',\n')}\n}\n`;
if (mode === '--check' && text !== previous) {
  console.error('✖ kit-history.json no tiene la versión actual de los kits. Corré pnpm update-kit-history.');
  process.exitCode = 1;
} else if (mode !== '--check') {
  fs.writeFileSync(HISTORY, text);
  console.log(`✔ ${kits.map(kit => `${kit}: ${modulesOf(kit).length} módulos`).join(' · ')}`);
}
