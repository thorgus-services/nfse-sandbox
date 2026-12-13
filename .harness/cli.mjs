#!/usr/bin/env node
import { execSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const args = process.argv.slice(2);
const command = args[0];

const HARNESS_DIR = '.harness';
const CONFIG_PATH = path.join(HARNESS_DIR, 'config.json');
const STATE_DIR = path.join(HARNESS_DIR, 'state');
const TEMPLATES_DIR = path.join(HARNESS_DIR, 'templates');
const RULES_DIR = path.join(HARNESS_DIR, 'rules');
const ACTIVE_PATH = path.join(STATE_DIR, 'active.json');
const PROGRESS_PATH = path.join(STATE_DIR, 'progress.md');
const LESSONS_PATH = path.join(HARNESS_DIR, 'lessons.md');
const QWEN_ENV_PATH = path.join('.qwen', '.env');
const PHASE_MAP = {
  specify: 'spec',
  design: 'design',
  plan: 'plan',
  implementation: 'execution',
  retro: 'retro',
  idle: 'ad-hoc',
};

function run(cmd) {
  console.log(`▶ Running: ${cmd}`);
  execSync(cmd, { stdio: 'inherit' });
}

function getOutput(cmd) {
  return execSync(cmd, { encoding: 'utf8' }).trim();
}

function toStr(value) {
  return value == null ? '' : String(value);
}

function isProgressLine(line) {
  return /^\s*[.FEsx]+\s*(\[\s*\d+%\]\s*)?$/.test(line);
}

function isNoiseLine(line) {
  return /(^|[/\\])(\.venv|site-packages|node_modules|__pycache__)([/\\]|$)/.test(line);
}

// Keep sensor output out of the LLM context: on success print only the tail
// summary (e.g. "N passed in 1.2s"); on failure print a trimmed, dependency-free
// excerpt so tracebacks don't flood the agent's context window.
function summarizeSensorOutput(output, { onFailure = false } = {}) {
  const lines = (output || '')
    .split(/\r?\n/)
    .map((line) => line.trimEnd())
    .filter((line) => line.trim() !== '' && !isProgressLine(line) && !isNoiseLine(line));

  const total = lines.length;
  const limit = onFailure ? 40 : 5;
  if (total <= limit) return lines.join('\n');

  const head = onFailure ? 8 : 0;
  const tail = limit - head;
  const omitted = total - head - tail;
  const base = onFailure ? lines.slice(0, head).concat(lines.slice(-tail)) : lines.slice(-tail);
  if (onFailure && omitted > 0) {
    base.splice(head, 0, `… ${omitted} filtered lines omitted (rerun the command directly for full output) …`);
  }
  return base.join('\n');
}

function runSensor(cmd, stage) {
  console.log(`▶ Running: ${cmd}`);
  try {
    const output = execSync(cmd, {
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'pipe'],
      maxBuffer: 8 * 1024 * 1024,
    });
    console.log(`✅ [${stage}] passed: ${cmd}`);
    const summary = summarizeSensorOutput(output);
    if (summary) process.stdout.write(`${summary}\n`);
  } catch (err) {
    const output = `${toStr(err.stdout)}\n${toStr(err.stderr)}`;
    console.error(`❌ Sensor failed [${stage}] on command: ${cmd} (exit ${err.status ?? 'unknown'})`);
    const summary = summarizeSensorOutput(output, { onFailure: true });
    if (summary) console.error(summary);
    console.error('ℹ️ Rerun the command above directly to see the full, untrimmed output.');
    process.exit(1);
  }
}

function loadConfig() {
  if (!fs.existsSync(CONFIG_PATH)) {
    return {
      enforceStateOnCommit: true,
      sensors: { 'pre-commit': [], 'pre-push': [] },
    };
  }
  try {
    return JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf8'));
  } catch (err) {
    console.error(`❌ Failed to parse ${CONFIG_PATH}: ${err.message}`);
    process.exit(1);
  }
}

function loadActiveState() {
  if (!fs.existsSync(ACTIVE_PATH)) {
    return { activeFeatureDir: null, phase: 'idle' };
  }
  try {
    return JSON.parse(fs.readFileSync(ACTIVE_PATH, 'utf8'));
  } catch {
    return { activeFeatureDir: null, phase: 'idle' };
  }
}

function countCheckboxes(content) {
  const pending = (content.match(/^- \[ \]/gm) || []).length;
  const done = (content.match(/^- \[x\]/gim) || []).length;
  return { total: pending + done, done, pending };
}

function countTasks(tasksFilePath) {
  if (!fs.existsSync(tasksFilePath)) return { total: 0, done: 0, pending: 0 };
  return countCheckboxes(fs.readFileSync(tasksFilePath, 'utf8'));
}

function repoName() {
  try {
    const toplevel = execSync('git rev-parse --show-toplevel', {
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'ignore'],
    }).trim();
    return path.basename(toplevel);
  } catch {
    return 'none';
  }
}

function firstPendingTask(tasksFilePath) {
  if (!fs.existsSync(tasksFilePath)) return 'none';
  const match = fs.readFileSync(tasksFilePath, 'utf8').match(/^- \[ \] \*\*(T\d+):/m);
  return match ? match[1] : 'none';
}

// OTel resource attribute values must not carry literal '%' ',' '=' (parser splits on them).
function encodeAttrValue(value) {
  return String(value).replace(/%/g, '%25').replace(/,/g, '%2C').replace(/=/g, '%3D');
}

function deriveTelemetry(overrides = {}) {
  const active = loadActiveState();
  const feature = active.activeFeatureDir ? path.basename(active.activeFeatureDir) : 'none';
  const attrs = {
    'sdd.repo': repoName(),
    'sdd.milestone': active.milestone || 'standalone',
    'sdd.feature': feature,
    'sdd.phase': PHASE_MAP[active.phase] || 'ad-hoc',
    'sdd.task': active.activeFeatureDir
      ? firstPendingTask(path.join(active.activeFeatureDir, 'tasks.md'))
      : 'none',
  };
  for (const key of ['milestone', 'feature', 'phase', 'task']) {
    if (overrides[key]) attrs[`sdd.${key}`] = overrides[key];
  }
  return attrs;
}

function resourceAttributesLine(attrs) {
  const pairs = Object.entries(attrs).map(([k, v]) => `${k}=${encodeAttrValue(v)}`);
  return `OTEL_RESOURCE_ATTRIBUTES=${pairs.join(',')}`;
}

function writeQwenEnv(line) {
  fs.mkdirSync(path.dirname(QWEN_ENV_PATH), { recursive: true });
  const existing = fs.existsSync(QWEN_ENV_PATH) ? fs.readFileSync(QWEN_ENV_PATH, 'utf8') : '';
  const lines = existing.split(/\r?\n/).filter((l) => !l.startsWith('OTEL_RESOURCE_ATTRIBUTES='));
  while (lines.length > 0 && lines[lines.length - 1].trim() === '') lines.pop();
  lines.push(line);
  fs.writeFileSync(QWEN_ENV_PATH, `${lines.join('\n')}\n`, 'utf8');
}

function emitTelemetry(overrides = {}, { write = true } = {}) {
  const line = resourceAttributesLine(deriveTelemetry(overrides));
  if (write) writeQwenEnv(line);
  console.log(line);
}

function refreshTelemetryEnv() {
  try {
    writeQwenEnv(resourceAttributesLine(deriveTelemetry()));
  } catch (err) {
    console.error(`⚠️ Could not refresh ${QWEN_ENV_PATH}: ${err.message}`);
  }
}

function readIndexContent(relPath) {
  try {
    return getOutput(`git show ":${relPath}"`);
  } catch {
    return null;
  }
}

function extractAcceptanceCriteria(specContent) {
  const lines = specContent.split(/\r?\n/);
  let inSection = false;
  const collected = [];
  for (const line of lines) {
    if (/^##\s+.*acceptance\s+criteria/i.test(line)) {
      inSection = true;
      continue;
    }
    if (inSection && /^##\s/.test(line)) {
      break;
    }
    if (inSection) {
      collected.push(line);
    }
  }
  return collected.join('\n');
}

function countAcceptanceCriteria(specContent) {
  return countCheckboxes(extractAcceptanceCriteria(specContent));
}

function verifyAcceptanceCriteria() {
  if (!fs.existsSync('specs')) return;

  const featureDirs = fs
    .readdirSync('specs', { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => `specs/${entry.name}`)
    .sort();

  const violations = [];

  for (const dir of featureDirs) {
    const tasksContent = readIndexContent(`${dir}/tasks.md`);
    const specContent = readIndexContent(`${dir}/spec.md`);
    if (tasksContent === null || specContent === null) continue;

    const tasks = countCheckboxes(tasksContent);
    const ac = countAcceptanceCriteria(specContent);

    if (tasks.total > 0 && tasks.pending === 0 && ac.total > 0 && ac.pending > 0) {
      violations.push(
        `${dir}: ${tasks.done}/${tasks.total} tasks complete but ${ac.pending} acceptance criteria still unchecked`
      );
    }
  }

  if (violations.length > 0) {
    console.error('❌ BLOCKED BY HARNESS: Completed feature has unverified acceptance criteria.');
    for (const violation of violations) {
      console.error(`   - ${violation}`);
    }
    process.exit(1);
  }
  console.log('✅ Acceptance criteria synchronized with completed tasks.');
}

function initHarness() {
  fs.mkdirSync(STATE_DIR, { recursive: true });
  fs.mkdirSync(RULES_DIR, { recursive: true });
  fs.mkdirSync('specs', { recursive: true });
  fs.mkdirSync('.githooks', { recursive: true });

  if (!fs.existsSync(CONFIG_PATH)) {
    const defaultConfig = {
      enforceStateOnCommit: true,
      sensors: { 'pre-commit': [], 'pre-push': [] },
    };
    fs.writeFileSync(CONFIG_PATH, `${JSON.stringify(defaultConfig, null, 2)}\n`, 'utf8');
  }

  if (!fs.existsSync(ACTIVE_PATH)) {
    fs.writeFileSync(
      ACTIVE_PATH,
      `${JSON.stringify({ activeFeatureDir: null, phase: 'idle' }, null, 2)}\n`,
      'utf8'
    );
  }

  if (!fs.existsSync(PROGRESS_PATH)) {
    const tplProgress = path.join(TEMPLATES_DIR, 'progress.md');
    if (fs.existsSync(tplProgress)) {
      fs.copyFileSync(tplProgress, PROGRESS_PATH);
    }
  }

  if (!fs.existsSync(LESSONS_PATH)) {
    fs.writeFileSync(
      LESSONS_PATH,
      '# Lessons Learned & Repository Pitfalls\n\n> Maintained via the `retro` playbook. Keep rules short, actionable, and reusable.\n',
      'utf8'
    );
  }

  for (const stage of ['pre-commit', 'pre-push']) {
    const hookFile = path.join('.githooks', stage);
    if (!fs.existsSync(hookFile)) {
      fs.writeFileSync(hookFile, `#!/bin/sh\nnode .harness/cli.mjs check --stage=${stage}\n`, {
        mode: 0o755,
      });
    }
  }

  run('git config core.hooksPath .githooks');

  console.log('✅ Harness initialized (Git hooks and state files ready).');
}

function verifyState() {
  const stagedFiles = getOutput('git diff --cached --name-only')
    .split(/\r?\n/)
    .filter(Boolean);

  const isHarnessMeta = (f) =>
    f.startsWith('.harness/') ||
    f.startsWith('specs/') ||
    ['AGENTS.md', 'QWEN.md', 'CLAUDE.md'].includes(f);

  const codeChanged = stagedFiles.some((f) => !isHarnessMeta(f));
  const stateChanged = stagedFiles.some(
    (f) => f === '.harness/state/progress.md' || (f.startsWith('specs/') && f.endsWith('tasks.md'))
  );

  if (codeChanged && !stateChanged) {
    console.error(
      '❌ BLOCKED BY HARNESS: Code changed without updating .harness/state/progress.md or specs/<feature>/tasks.md.'
    );
    process.exit(1);
  }
  console.log('✅ Harness state synchronized.');
}

function runChecks(stage) {
  const config = loadConfig();
  refreshTelemetryEnv();
  console.log(`🔍 Running sensors [${stage}]...`);

  if (stage === 'pre-commit' && config.enforceStateOnCommit !== false) {
    verifyState();
    verifyAcceptanceCriteria();
  }

  const commands = config.sensors?.[stage] || [];
  if (commands.length === 0) {
    console.log(`ℹ️ No external sensors configured for "${stage}" in ${CONFIG_PATH}.`);
    return;
  }

  for (const cmd of commands) {
    runSensor(cmd, stage);
  }

  console.log(`✅ All [${stage}] sensors passed.`);
}

function showStatus() {
  refreshTelemetryEnv();
  const active = loadActiveState();
  if (!active.activeFeatureDir) {
    console.log('ℹ️ Phase: idle | No active feature. Run `spec <idea>` to start.');
    return;
  }
  const tasksFile = path.join(active.activeFeatureDir, 'tasks.md');
  const counts = countTasks(tasksFile);
  console.log(`📌 Feature: ${active.activeFeatureDir}`);
  console.log(`🔄 Phase:   ${active.phase}`);
  console.log(`✅ Tasks:   ${counts.done}/${counts.total} completed (${counts.pending} pending)`);
}

switch (command) {
  case 'init':
    initHarness();
    break;
  case 'status':
    showStatus();
    break;
  case 'check': {
    const stageArg = args.find((a) => a.startsWith('--stage='));
    const stage = stageArg ? stageArg.split('=')[1] : 'pre-commit';
    runChecks(stage);
    break;
  }
  case 'telemetry': {
    const overrides = {};
    for (const key of ['phase', 'task', 'milestone', 'feature']) {
      const arg = args.find((a) => a.startsWith(`--${key}=`));
      if (arg) overrides[key] = arg.slice(key.length + 3);
    }
    const formatArg = args.find((a) => a.startsWith('--format='));
    const write = !(formatArg && formatArg.split('=')[1] === 'env');
    emitTelemetry(overrides, { write });
    break;
  }
  default:
    console.log(
      'Usage: node .harness/cli.mjs <init | status | check --stage=pre-commit|pre-push | telemetry [--format=env] [--phase=…] [--task=…] [--milestone=…] [--feature=…]>'
    );
    process.exit(1);
}
