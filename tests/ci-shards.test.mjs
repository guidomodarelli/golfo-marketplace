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

test('Linux cubre la paridad, los shells y la pseudoterminal sin runners de macOS', () => {
  assert.equal(jobs.shell['runs-on'], 'ubuntu-latest');
  for (const job of Object.values(jobs)) assert.doesNotMatch(job['runs-on'], /^macos-/);
  const parity = jobs.shell.steps.find(({ env }) => env?.EMOJI_PORTS_REQUIRED === 'bash');
  const kits = jobs.shell.steps.find(({ env }) => env?.KIT_SHELLS_REQUIRED === 'bash,zsh');
  assert.equal(parity.if, "matrix.shard == 'emoji'");
  assert.equal(kits.if, parity.if);
  assert.ok(shards.some(({ shard, suites }) => shard === 'terminal' && suites.split(/\s+/).includes('cli-prompts')));
});

test('el control final exige que pasen Linux y Windows', () => {
  const aggregate = jobs.tests;
  assert.deepEqual(aggregate.needs.sort(), ['cli-audit-windows', 'shell']);
  const outcomes = ['success', 'failure', 'cancelled', 'skipped'];
  for (const shell of outcomes) {
    for (const windows of outcomes) {
      const result = spawnSync('bash', ['-ec', aggregate.steps[0].run], {
        env: { ...process.env, SHELL_RESULT: shell, CLI_AUDIT_WINDOWS_RESULT: windows },
      });
      const everyPassed = [shell, windows].every((outcome) => outcome === 'success');
      assert.equal(result.status, everyPassed ? 0 : 1, `${shell} / ${windows}`);
    }
  }
});
