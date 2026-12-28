import { test } from 'node:test';
import assert from 'node:assert/strict';
import { globSync, readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { parse } from 'yaml';

const { jobs } = parse(readFileSync('.github/workflows/tests.yml', 'utf8'));
const { scripts } = JSON.parse(readFileSync('package.json', 'utf8'));
const shards = jobs.shell.strategy.matrix.include;

test('cada suite local tiene exactamente un shard Linux', () => {
  const assigned = shards.flatMap(({ suites }) => suites.split(/\s+/).map((name) => `test:${name}`));
  assert.deepEqual(assigned.sort(), Object.keys(scripts).filter((name) => name.startsWith('test:')).sort());
  assert.equal(new Set(shards.map(({ shard }) => shard)).size, shards.length);
});

test('el lanzador y el catálogo particionan todos los archivos de vivid sin repetirlos', () => {
  const directory = 'plugins/golfo-engineering/skills/vivid-visual-output/tests';
  const selected = ['test:vivid-launcher', 'test:vivid-emoji'].flatMap((name) => {
    const patterns = scripts[name].split(' ').slice(2).map((pattern) => pattern.replaceAll('"', ''));
    return globSync(patterns);
  });
  assert.deepEqual(selected.sort(), globSync(`${directory}/*.test.mjs`).sort());
});

test('la paridad corre en Linux y una sola máquina macOS cubre los shells nativos', () => {
  assert.equal(jobs.shell['runs-on'], 'ubuntu-latest');
  const [parity] = jobs.shell.steps.filter(({ env }) => env?.EMOJI_PORTS_REQUIRED === 'bash');
  assert.equal(parity.if, "matrix.shard == 'emoji'");
  const native = jobs['terminal-macos'];
  assert.equal(native['runs-on'], 'macos-latest');
  assert.equal(native.strategy?.matrix, undefined);
  const shells = native.steps.find(({ env }) => env?.KIT_BASH);
  assert.equal(shells.env.KIT_BASH, '/bin/bash');
  assert.equal(shells.env.KIT_SHELLS_REQUIRED, 'bash,zsh');
  const commands = native.steps.filter(({ run }) => run);
  assert.equal(commands.length, 2);
  assert.ok(commands.every((step) => !step.if));
});

test('el check agregado falla si cualquier matriz falla, se cancela o se omite', () => {
  const aggregate = jobs.tests;
  assert.deepEqual(aggregate.needs.sort(), ['cli-audit-windows', 'shell', 'terminal-macos']);
  const outcomes = ['success', 'failure', 'cancelled', 'skipped'];
  for (const shell of outcomes) {
    for (const macos of outcomes) {
      for (const windows of outcomes) {
        const result = spawnSync('bash', ['-ec', aggregate.steps[0].run], {
          env: { ...process.env, SHELL_RESULT: shell, TERMINAL_MACOS_RESULT: macos, CLI_AUDIT_WINDOWS_RESULT: windows },
        });
        const everyPassed = [shell, macos, windows].every((outcome) => outcome === 'success');
        assert.equal(result.status, everyPassed ? 0 : 1, `${shell} / ${macos} / ${windows}`);
      }
    }
  }
});
