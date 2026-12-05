#!/usr/bin/env node

'use strict';

/**
 * Decides which heavy areas of `.github/workflows/tests.yml` a change needs.
 *
 * There is one area today, `agent_ready`: the agent-ready-setup suites on Linux, Windows and
 * macOS, the bootstrap shards and the browser registration test. A pull request needs it when it
 * changes a path in AGENT_READY_TRIGGER_PATHS, or a golfo-agent-ready manifest in anything other than its
 * `version` field (adding or removing a manifest file also counts). A pure version bump does not:
 * the suites never read the real version, and check-version-bump.js already validates it.
 *
 * `package.json` and the tests workflow are shared by every suite, so only the parts the agent-ready
 * jobs use count:
 * - `package.json`: any field other than `scripts` (dependencies, `packageManager`, `engines`), the
 *   install lifecycle scripts, and the scripts the agent-ready jobs run, with every script they call.
 *   Adding the script of another suite, or a step to the `test` aggregate, does not count.
 * - `.github/workflows/tests.yml`: anything outside `jobs:`, and any job that mentions `agent_ready`
 *   (the jobs gated on the area, the detection job and the final `Tests` check). A step added to the
 *   `shell` job does not count. Neither does adding, changing or removing a job outside the area
 *   together with its check in the `Tests` job: before comparing, the references to jobs outside the
 *   area are taken out of each agent-ready job (their id in `needs:`, an `env:` entry set only from
 *   `needs.<job>.…`, and an `if [[ … ]]; then … fi` block that tests that variable and only reports
 *   with `echo` and sets `failed=1` or `exit 1`). Any other edit to those references still counts,
 *   including a block that reads or writes agent-ready state and a step `if:` condition.
 * If either file cannot be parsed, any change to it counts.
 *
 * Any event other than `pull_request` (a push to main, workflow_dispatch) runs every area. If the
 * detection itself fails, every area runs too: skipping a suite by mistake is worse than running it.
 *
 * Usage:
 *   node scripts/detect-test-areas.js [base-ref]   (default: origin/main)
 *
 * Reads GITHUB_EVENT_NAME and, when set, appends `agent_ready=true|false` to GITHUB_OUTPUT.
 * Prints the same line on stdout and the reason on stderr.
 */

const childProcess = require('child_process');
const fs = require('fs');

const DEFAULT_BASE_REFERENCE = 'origin/main';
const FILTERED_EVENT = 'pull_request';
const AGENT_READY_AREA = 'agent_ready';

/** Paths whose change needs the agent-ready-setup suites. A trailing slash matches a directory. */
const AGENT_READY_TRIGGER_PATHS = [
  'plugins/golfo-agent-ready/skills/agent-ready-setup/',
  'pnpm-lock.yaml',
  'pnpm-workspace.yaml',
  '.nvmrc',
  '.gitattributes',
  'scripts/detect-test-areas.js',
  'tests/detect-test-areas.bats',
  'scripts/run-bats.sh',
];

/** golfo-agent-ready manifests that agent-ready-setup reads or copies; a pure version bump does not count. */
const MANIFEST_PATHS = [
  'plugins/golfo-agent-ready/plugin.json',
  'plugins/golfo-agent-ready/.claude-plugin/',
  'plugins/golfo-agent-ready/.codex-plugin/',
];
const IGNORED_MANIFEST_FIELD = 'version';
const MODIFIED_STATUS = 'M';
const JSON_EXTENSION = '.json';

/** Files shared by every suite: only the parts the agent-ready jobs use count (see the header). */
const PACKAGE_MANIFEST_PATH = 'package.json';
const TESTS_WORKFLOW_PATH = '.github/workflows/tests.yml';
const SCRIPTS_FIELD = 'scripts';
/** Scripts that `pnpm install` itself runs in every agent-ready job. */
const INSTALL_LIFECYCLE_SCRIPTS = ['pnpm:devPreinstall', 'preinstall', 'install', 'postinstall', 'preprepare', 'prepare', 'postprepare'];
/** Hooks a package manager may run around a script (pnpm only with enable-pre-post-scripts). */
const SCRIPT_HOOK_PREFIXES = ['pre', 'post'];
/** The text every job tied to the area carries: its `if:`, the detection outputs or the final check. */
const AGENT_READY_JOB_MARKER = 'agent_ready';
/** `pnpm run <script>`, `pnpm <script>` or `npm run <script>` inside a workflow step or another script. */
const SCRIPT_CALL_PATTERN = /(?<![\w-])(?:pnpm|npm)\s+(?:run\s+)?([\w:.@/-]+)/g;
const WORKFLOW_JOBS_LINE = /^jobs:\s*(#.*)?$/;
const WORKFLOW_JOB_KEY_LINE = /^ {2}([\w-]+):\s*(#.*)?$/;
const WORKFLOW_BLANK_OR_COMMENT_LINE = /^\s*(#.*)?$/;
const WORKFLOW_TOP_LEVEL_LINE = /^[^\s#]/;
/** `needs: [a, b]` or `needs: a` of a job, the only forms whose ids of other jobs are taken out. */
const WORKFLOW_NEEDS_LINE = /^(\s*needs:\s*)(\[[^\]]*\]|[\w-]+)(\s*(#.*)?)$/;
/** An env line whose whole value is one `${{ needs.<job>.<field> }}` expression. */
const WORKFLOW_NEEDS_ENV_LINE = /^\s*([A-Za-z_]\w*):\s*\$\{\{\s*needs\.([\w-]+)\.[\w.-]+\s*\}\}\s*$/;
const SHELL_IF_LINE = /^\s*if\s.*;\s*then\s*(#.*)?$/;
const SHELL_FI_LINE = /^\s*fi\s*(#.*)?$/;
/** A `$NAME` or `${NAME…}` read in a shell line; the name is the first group. */
const SHELL_VARIABLE_READ = /\$\{?([A-Za-z_]\w*)/g;
/** Fragments that run code or expand workflow values, which a removable gate check cannot have. */
const SHELL_UNSAFE_FRAGMENTS = ['${{', '$(', '`'];
/** The `if` of a removable gate check: one `[[ … ]]` test and nothing else. */
const SHELL_GATE_CHECK_IF_LINE = /^\s*if\s+\[\[[^\]]*\]\];\s*then\s*(#.*)?$/;
/** A body line of a removable gate check that only reports: one quoted `echo` argument. */
const SHELL_GATE_REPORT_LINE = /^\s*echo\s+("[^"]*"|'[^']*')\s*$/;
/** A body line of a removable gate check that only marks the gate as failed. */
const SHELL_GATE_FAILURE_LINE = /^\s*(failed=1|exit 1)\s*$/;
/** `env:` as a key of a job or a step; the group is everything before the `env` key. */
const WORKFLOW_ENV_KEY_LINE = /^(\s*(?:-\s+)?)env:\s*(#.*)?$/;

/**
 * Executes a Git command from the current directory and returns stdout.
 *
 * @param {string[]} args Git command arguments.
 * @returns {string} Command stdout.
 */
function git(args) {
  return childProcess.execFileSync('git', args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
}

/**
 * Tells whether a repository path matches one of the patterns.
 *
 * @param {string} filePath Path relative to the repository root, with forward slashes.
 * @param {string[]} patterns Exact paths, or directories ending in `/`.
 * @returns {boolean} True when it matches.
 */
function matchesAny(filePath, patterns) {
  return patterns.some((pattern) => (pattern.endsWith('/') ? filePath.startsWith(pattern) : filePath === pattern));
}

/**
 * Lists the files a change touched, with their Git status letter.
 *
 * @param {string} mergeBase Commit to compare against.
 * @returns {{status: string, filePath: string}[]} One entry per changed file.
 */
function changedFiles(mergeBase) {
  return git(['diff', '--name-status', '--no-renames', mergeBase, 'HEAD'])
    .split('\n')
    .filter(Boolean)
    .map((line) => {
      const [status, filePath] = line.split('\t');
      return { status: status.charAt(0), filePath };
    });
}

/**
 * Returns a manifest without the field that a version bump changes, ready to compare.
 *
 * @param {string} contents Raw JSON of the manifest.
 * @returns {string} Canonical JSON without the ignored field.
 */
function withoutVersion(contents) {
  const manifest = JSON.parse(contents);
  delete manifest[IGNORED_MANIFEST_FIELD];
  return JSON.stringify(manifest);
}

/**
 * Tells whether a manifest change goes beyond a version bump.
 *
 * @param {string} mergeBase Commit to compare against.
 * @param {{status: string, filePath: string}} change The changed manifest file.
 * @returns {boolean} True when the agent-ready-setup suites have to run.
 */
function isManifestChangeRelevant(mergeBase, change) {
  if (change.status !== MODIFIED_STATUS || !change.filePath.endsWith(JSON_EXTENSION)) {
    return true; // added, removed or not JSON: the suites copy these folders as they are
  }
  const before = git(['show', `${mergeBase}:${change.filePath}`]);
  const after = git(['show', `HEAD:${change.filePath}`]);
  return withoutVersion(before) !== withoutVersion(after);
}

/**
 * Reads a file at a commit, or returns null when the file does not exist there.
 *
 * @param {string} commit Commit to read from.
 * @param {string} filePath Path relative to the repository root.
 * @returns {string|null} The contents, or null.
 */
function fileAtCommit(commit, filePath) {
  try {
    return git(['show', `${commit}:${filePath}`]);
  } catch {
    return null;
  }
}

/**
 * Splits a workflow into what lies outside `jobs:` and the text of each job, without a YAML parser:
 * the detection job runs before `pnpm install`. Blank and comment lines right before a job key go with
 * that job.
 *
 * @param {string} contents Raw workflow YAML.
 * @returns {{outside: string, jobs: Map<string, string>}} The text outside `jobs:` and each job by id.
 * @throws {Error} When there is no top-level `jobs:` key or a line does not belong to any job.
 */
function splitWorkflowJobs(contents) {
  const lines = contents.split(/\r?\n/);
  const jobsIndex = lines.findIndex((line) => WORKFLOW_JOBS_LINE.test(line));
  if (jobsIndex === -1) {
    throw new Error('the workflow has no top-level jobs: key');
  }
  const afterJobs = lines.findIndex((line, index) => index > jobsIndex && WORKFLOW_TOP_LEVEL_LINE.test(line));
  const jobsEnd = afterJobs === -1 ? lines.length : afterJobs;
  const jobs = new Map();
  let currentJob = null;
  let pendingLines = [];
  for (const line of lines.slice(jobsIndex + 1, jobsEnd)) {
    const jobKey = WORKFLOW_JOB_KEY_LINE.exec(line);
    if (jobKey) {
      if (jobs.has(jobKey[1])) {
        throw new Error(`the workflow declares the job ${jobKey[1]} twice`);
      }
      currentJob = jobKey[1];
      jobs.set(currentJob, [...pendingLines, line]);
      pendingLines = [];
    } else if (WORKFLOW_BLANK_OR_COMMENT_LINE.test(line)) {
      pendingLines.push(line);
    } else if (currentJob === null) {
      throw new Error(`the line «${line.trim().slice(0, 60)}» under jobs: does not belong to any job`);
    } else {
      jobs.get(currentJob).push(...pendingLines, line);
      pendingLines = [];
    }
  }
  if (currentJob !== null) {
    jobs.get(currentJob).push(...pendingLines);
  }
  const outside = [...lines.slice(0, jobsIndex + 1), ...lines.slice(jobsEnd)].join('\n');
  return { outside, jobs: new Map([...jobs].map(([jobId, jobLines]) => [jobId, jobLines.join('\n')])) };
}

/**
 * Lists the jobs of a workflow tied to the agent_ready area.
 *
 * @param {{jobs: Map<string, string>}} workflow A workflow split by splitWorkflowJobs.
 * @returns {string[]} The text of each job that mentions the area.
 */
function agentReadyJobTexts(workflow) {
  return [...workflow.jobs.values()].filter((jobText) => jobText.includes(AGENT_READY_JOB_MARKER));
}

/**
 * Lists the jobs outside the area: those that do not mention it in any version where they exist.
 *
 * @param {{jobs: Map<string, string>}[]} workflows Both versions of the workflow, split by splitWorkflowJobs.
 * @returns {Set<string>} The ids of the jobs outside the area.
 */
function jobsOutsideArea(workflows) {
  const jobIds = new Set(workflows.flatMap((workflow) => [...workflow.jobs.keys()]));
  return new Set(
    [...jobIds].filter((jobId) =>
      workflows.every((workflow) => !(workflow.jobs.get(jobId) ?? '').includes(AGENT_READY_JOB_MARKER)),
    ),
  );
}

/**
 * Tells whether a shell line reads one of the variables.
 *
 * @param {string} line A line of a `run:` script.
 * @param {Set<string>} variableNames Variable names.
 * @returns {boolean} True when the line uses `$NAME` or `${NAME…}` of one of them.
 */
function readsVariable(line, variableNames) {
  return [...variableNames].some((name) => new RegExp(`\\$\\{?${name}(?![\\w])`).test(line));
}

/**
 * Counts the spaces that indent a line.
 *
 * @param {string} line A line of the workflow.
 * @returns {number} The number of leading spaces.
 */
function leadingSpaces(line) {
  return line.length - line.trimStart().length;
}

/**
 * Tells whether a shell block is exactly a gate check on jobs outside the area, so it can be taken out:
 * its `if` is a single `[[ … ]]` test and its body only reports (`echo "…"` or `echo '…'`) and marks the
 * gate as failed (`failed=1` or `exit 1`). Every variable it reads must be one of their result
 * variables, and it can have no workflow expression, command substitution nor mention of the area.
 * Anything else (an agent-ready variable read or written, a nested block, another command) is kept and
 * compared, so an unknown shape counts as a change to the area.
 *
 * @param {string[]} blockLines The lines from the `if` to its `fi`.
 * @param {Set<string>} outsideVariables The variables set only from jobs outside the area.
 * @returns {boolean} True when the block can be taken out.
 */
function concernsOnlyOutsideJobs(blockLines, outsideVariables) {
  const [ifLine, ...bodyLines] = blockLines;
  const closingLine = bodyLines.pop();
  if (!SHELL_GATE_CHECK_IF_LINE.test(ifLine) || !SHELL_FI_LINE.test(closingLine)) {
    return false;
  }
  if (!bodyLines.every((line) => SHELL_GATE_REPORT_LINE.test(line) || SHELL_GATE_FAILURE_LINE.test(line))) {
    return false;
  }
  return blockLines.every((line) => {
    if (SHELL_UNSAFE_FRAGMENTS.some((fragment) => line.includes(fragment)) || line.includes(AGENT_READY_JOB_MARKER)) {
      return false;
    }
    const readNames = [...line.matchAll(SHELL_VARIABLE_READ)].map((match) => match[1]);
    return readNames.every((name) => outsideVariables.has(name));
  });
}

/**
 * Takes out of an agent-ready job its references to jobs outside the area, so adding or removing one of
 * those jobs together with its check does not count as a change to the area. Only the exact forms it
 * knows are taken out; anything else stays and is compared as it is.
 *
 * @param {string} jobText The text of an agent-ready job.
 * @param {Set<string>} outsideJobIds The jobs outside the area (see jobsOutsideArea).
 * @returns {string} The job without those references.
 * @throws {Error} When an `if` block that tests one of their variables has no closing `fi`.
 */
function withoutOutsideJobReferences(jobText, outsideJobIds) {
  const resultVariables = new Set();
  const keptLines = [];
  let envKeyColumn = null;
  for (const line of jobText.split('\n')) {
    if (envKeyColumn !== null && !WORKFLOW_BLANK_OR_COMMENT_LINE.test(line) && leadingSpaces(line) <= envKeyColumn) {
      envKeyColumn = null;
    }
    const envKeyLine = WORKFLOW_ENV_KEY_LINE.exec(line);
    if (envKeyLine) {
      envKeyColumn = envKeyLine[1].length;
      keptLines.push(line);
      continue;
    }
    const needsLine = WORKFLOW_NEEDS_LINE.exec(line);
    if (needsLine) {
      const [, prefix, value, suffix] = needsLine;
      const jobIds = value.replace(/^\[|\]$/g, '').split(',').map((jobId) => jobId.trim()).filter(Boolean);
      const keptIds = jobIds.filter((jobId) => !outsideJobIds.has(jobId));
      keptLines.push(value.startsWith('[') ? `${prefix}[${keptIds.join(', ')}]${suffix}` : `${prefix}${keptIds.join(', ')}${suffix}`);
      continue;
    }
    const envLine = envKeyColumn === null ? null : WORKFLOW_NEEDS_ENV_LINE.exec(line);
    if (envLine && outsideJobIds.has(envLine[2])) {
      resultVariables.add(envLine[1]);
      continue;
    }
    keptLines.push(line);
  }
  if (resultVariables.size === 0) {
    return keptLines.join('\n');
  }
  const lines = [];
  for (let index = 0; index < keptLines.length; index += 1) {
    const line = keptLines[index];
    if (!(SHELL_IF_LINE.test(line) && readsVariable(line, resultVariables))) {
      lines.push(line);
      continue;
    }
    let depth = 1;
    let end = index + 1;
    for (; end < keptLines.length && depth > 0; end += 1) {
      if (SHELL_IF_LINE.test(keptLines[end])) {
        depth += 1;
      } else if (SHELL_FI_LINE.test(keptLines[end])) {
        depth -= 1;
      }
    }
    if (depth > 0) {
      throw new Error(`the block «${line.trim().slice(0, 60)}» has no closing fi`);
    }
    if (!concernsOnlyOutsideJobs(keptLines.slice(index, end), resultVariables)) {
      lines.push(line);
      continue;
    }
    index = end - 1;
  }
  return lines.join('\n');
}

/**
 * Tells why a change to the tests workflow needs the agent-ready-setup suites.
 *
 * @param {string} before Workflow at the merge base.
 * @param {string} after Workflow at HEAD.
 * @returns {string|null} The part that changed, or null when only jobs outside the area changed.
 * @throws {Error} When either version cannot be split into jobs.
 */
function workflowChangeReason(before, after) {
  const baseWorkflow = splitWorkflowJobs(before);
  const headWorkflow = splitWorkflowJobs(after);
  if (baseWorkflow.outside !== headWorkflow.outside) {
    return 'outside its jobs';
  }
  const outsideJobIds = jobsOutsideArea([baseWorkflow, headWorkflow]);
  for (const jobId of new Set([...baseWorkflow.jobs.keys(), ...headWorkflow.jobs.keys()])) {
    if (outsideJobIds.has(jobId)) {
      continue;
    }
    const baseJob = withoutOutsideJobReferences(baseWorkflow.jobs.get(jobId) ?? '', outsideJobIds);
    const headJob = withoutOutsideJobReferences(headWorkflow.jobs.get(jobId) ?? '', outsideJobIds);
    if (baseJob !== headJob) {
      return `job ${jobId}`;
    }
  }
  return null;
}

/**
 * Lists the scripts named by `pnpm run`, `pnpm` or `npm run` calls in a text.
 *
 * @param {string} text A workflow step or a script body.
 * @returns {string[]} The script names, in order.
 */
function calledScripts(text) {
  return [...text.matchAll(SCRIPT_CALL_PATTERN)].map((match) => match[1]);
}

/**
 * Collects the scripts the agent-ready jobs can run: the install lifecycle, the ones their steps call,
 * every script those call in either version, and the hooks around each.
 *
 * @param {string[]} jobTexts Agent-ready jobs of both versions of the workflow.
 * @param {Record<string, string>[]} scriptTables The `scripts` field of both versions of package.json.
 * @returns {Set<string>} The script names to compare.
 */
function agentReadyScriptNames(jobTexts, scriptTables) {
  const names = new Set();
  const called = (name) => ({ name, isHook: false });
  const pending = [...INSTALL_LIFECYCLE_SCRIPTS, ...jobTexts.flatMap(calledScripts)].map(called);
  while (pending.length > 0) {
    const { name, isHook } = pending.pop();
    if (names.has(name)) {
      continue;
    }
    names.add(name);
    // A hook has no hooks of its own: `prepretest` never runs, and expanding it would never end.
    if (!isHook) {
      pending.push(...SCRIPT_HOOK_PREFIXES.map((prefix) => ({ name: `${prefix}${name}`, isHook: true })));
    }
    for (const scripts of scriptTables) {
      if (typeof scripts[name] === 'string') {
        pending.push(...calledScripts(scripts[name]).map(called));
      }
    }
  }
  return names;
}

/**
 * Tells why a change to package.json needs the agent-ready-setup suites.
 *
 * @param {string} before package.json at the merge base.
 * @param {string} after package.json at HEAD.
 * @param {string[]|null} jobTexts Agent-ready jobs of both versions of the workflow, or null when the
 *   workflow could not be read: then any change to `scripts` counts.
 * @returns {string|null} The field or script that changed, or null when only scripts of other suites changed.
 */
function packageChangeReason(before, after, jobTexts) {
  const basePackage = JSON.parse(before);
  const headPackage = JSON.parse(after);
  for (const field of new Set([...Object.keys(basePackage), ...Object.keys(headPackage)])) {
    if (field !== SCRIPTS_FIELD && JSON.stringify(basePackage[field]) !== JSON.stringify(headPackage[field])) {
      return `field ${field}`;
    }
  }
  const baseScripts = basePackage[SCRIPTS_FIELD] ?? {};
  const headScripts = headPackage[SCRIPTS_FIELD] ?? {};
  if (jobTexts === null) {
    return JSON.stringify(baseScripts) === JSON.stringify(headScripts) ? null : `field ${SCRIPTS_FIELD}`;
  }
  for (const name of agentReadyScriptNames(jobTexts, [baseScripts, headScripts])) {
    if (baseScripts[name] !== headScripts[name]) {
      return `script ${name}`;
    }
  }
  return null;
}

/**
 * Reads the agent-ready jobs of the tests workflow at the merge base and at HEAD.
 *
 * @param {string} mergeBase Commit to compare against.
 * @returns {string[]|null} The job texts, or null when either version exists and cannot be split.
 */
function agentReadyJobsOfBothVersions(mergeBase) {
  try {
    return [mergeBase, 'HEAD']
      .map((commit) => fileAtCommit(commit, TESTS_WORKFLOW_PATH))
      .filter((contents) => contents !== null)
      .flatMap((contents) => agentReadyJobTexts(splitWorkflowJobs(contents)));
  } catch {
    return null;
  }
}

/**
 * Tells why a change to package.json or the tests workflow needs the agent-ready-setup suites.
 *
 * @param {string} mergeBase Commit to compare against.
 * @param {{status: string, filePath: string}} change The changed file.
 * @returns {string|null} The part that changed, or null when it only touches other suites.
 */
function sharedFileChangeReason(mergeBase, change) {
  if (change.status !== MODIFIED_STATUS) {
    return 'added or removed';
  }
  const before = git(['show', `${mergeBase}:${change.filePath}`]);
  const after = git(['show', `HEAD:${change.filePath}`]);
  try {
    return change.filePath === PACKAGE_MANIFEST_PATH
      ? packageChangeReason(before, after, agentReadyJobsOfBothVersions(mergeBase))
      : workflowChangeReason(before, after);
  } catch (parseError) {
    return `could not be parsed (${parseError.message})`;
  }
}

/**
 * Decides whether the change needs the agent-ready-setup suites.
 *
 * @param {string} eventName The GitHub event that started the workflow, or an empty string.
 * @param {string} baseReference Branch or commit the change is compared against.
 * @returns {{needed: boolean, reason: string}} The decision and why.
 */
function decideAgentReady(eventName, baseReference) {
  if (eventName && eventName !== FILTERED_EVENT) {
    return { needed: true, reason: `event ${eventName} runs every area` };
  }
  let mergeBase;
  let changes;
  try {
    mergeBase = git(['merge-base', baseReference, 'HEAD']).trim();
    changes = changedFiles(mergeBase);
  } catch (gitError) {
    const detail = (gitError.stderr || gitError.message || '').toString().trim();
    return { needed: true, reason: `could not compare against ${baseReference} (${detail}); every area runs` };
  }
  for (const change of changes) {
    if (change.filePath === PACKAGE_MANIFEST_PATH || change.filePath === TESTS_WORKFLOW_PATH) {
      let reason;
      try {
        reason = sharedFileChangeReason(mergeBase, change);
      } catch (sharedFileError) {
        return { needed: true, reason: `could not compare ${change.filePath} (${sharedFileError.message}); every area runs` };
      }
      if (reason !== null) {
        return { needed: true, reason: `${change.filePath} changed: ${reason}` };
      }
      continue;
    }
    if (matchesAny(change.filePath, AGENT_READY_TRIGGER_PATHS)) {
      return { needed: true, reason: `${change.filePath} changed` };
    }
    if (matchesAny(change.filePath, MANIFEST_PATHS)) {
      let isRelevant;
      try {
        isRelevant = isManifestChangeRelevant(mergeBase, change);
      } catch (manifestError) {
        return { needed: true, reason: `could not compare ${change.filePath} (${manifestError.message}); every area runs` };
      }
      if (isRelevant) {
        return { needed: true, reason: `${change.filePath} changed beyond its version` };
      }
    }
  }
  return { needed: false, reason: 'no change under the agent-ready-setup trigger paths' };
}

function main() {
  const baseReference = process.argv[2] || DEFAULT_BASE_REFERENCE;
  const decision = decideAgentReady(process.env.GITHUB_EVENT_NAME || '', baseReference);
  const line = `${AGENT_READY_AREA}=${decision.needed}`;
  console.error(`detect-test-areas: ${AGENT_READY_AREA} ${decision.needed ? 'runs' : 'is skipped'}: ${decision.reason}.`);
  console.log(line);
  if (process.env.GITHUB_OUTPUT) {
    fs.appendFileSync(process.env.GITHUB_OUTPUT, `${line}\n`);
  }
}

if (require.main === module) {
  main();
}

module.exports = {
  AGENT_READY_TRIGGER_PATHS,
  MANIFEST_PATHS,
  agentReadyScriptNames,
  decideAgentReady,
  matchesAny,
  packageChangeReason,
  jobsOutsideArea,
  splitWorkflowJobs,
  withoutOutsideJobReferences,
  withoutVersion,
  workflowChangeReason,
};
