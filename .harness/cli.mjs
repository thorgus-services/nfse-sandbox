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

function run(cmd) {
  console.log(`▶ Running: ${cmd}`);
  execSync(cmd, { stdio: 'inherit' });
}

function getOutput(cmd) {
  return execSync(cmd, { encoding: 'utf8' }).trim();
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

function countTasks(tasksFilePath) {
  if (!fs.existsSync(tasksFilePath)) return { total: 0, done: 0, pending: 0 };
  const content = fs.readFileSync(tasksFilePath, 'utf8');
  const pending = (content.match(/^- \[ \]/gm) || []).length;
  const done = (content.match(/^- \[x\]/gim) || []).length;
  return { total: pending + done, done, pending };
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

  const aliases = ['QWEN.md', 'CLAUDE.md'];
  if (fs.existsSync('AGENTS.md')) {
    for (const alias of aliases) {
      if (!fs.existsSync(alias)) {
        try {
          fs.symlinkSync('AGENTS.md', alias);
        } catch {
          fs.copyFileSync('AGENTS.md', alias);
        }
      }
    }
  }

  console.log('✅ Harness initialized (Git hooks, state files, and agent aliases ready).');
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
  console.log(`🔍 Running sensors [${stage}]...`);

  if (stage === 'pre-commit' && config.enforceStateOnCommit !== false) {
    verifyState();
  }

  const commands = config.sensors?.[stage] || [];
  if (commands.length === 0) {
    console.log(`ℹ️ No external sensors configured for "${stage}" in ${CONFIG_PATH}.`);
    return;
  }

  for (const cmd of commands) {
    try {
      run(cmd);
    } catch {
      console.error(`❌ Sensor failed [${stage}] on command: ${cmd}`);
      process.exit(1);
    }
  }

  console.log(`✅ All [${stage}] sensors passed.`);
}

function showStatus() {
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
  default:
    console.log('Usage: node .harness/cli.mjs <init | status | check --stage=pre-commit|pre-push>');
    process.exit(1);
}
