import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const CLI = fileURLToPath(new URL('../cli.mjs', import.meta.url));

function fixture(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'sdd-telemetry-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return dir;
}

function writeState(dir, state) {
  fs.mkdirSync(path.join(dir, '.harness', 'state'), { recursive: true });
  fs.writeFileSync(path.join(dir, '.harness', 'state', 'active.json'), JSON.stringify(state));
}

function writeTasks(dir, featureDir, content) {
  const featurePath = path.join(dir, featureDir);
  fs.mkdirSync(featurePath, { recursive: true });
  fs.writeFileSync(path.join(featurePath, 'tasks.md'), content);
}

function run(dir, ...args) {
  return spawnSync(process.execPath, [CLI, 'telemetry', ...args], { cwd: dir, encoding: 'utf8' });
}

const TASKS_MIXED = '- [x] **T01:** done\n- [ ] **T02:** pending\n- [ ] **T03:** later\n';

test('implementation phase maps to execution with first pending task and milestone', (t) => {
  const dir = fixture(t);
  writeState(dir, {
    activeFeatureDir: 'specs/009-demo',
    phase: 'implementation',
    milestone: 'v1-mvp',
  });
  writeTasks(dir, 'specs/009-demo', TASKS_MIXED);
  const res = run(dir, '--format=env');
  assert.equal(res.status, 0);
  assert.equal(
    res.stdout.trim(),
    'OTEL_RESOURCE_ATTRIBUTES=sdd.repo=none,sdd.milestone=v1-mvp,sdd.feature=009-demo,sdd.phase=execution,sdd.task=T02'
  );
});

test('idle state produces ad-hoc defaults', (t) => {
  const dir = fixture(t);
  const res = run(dir, '--format=env');
  assert.equal(res.status, 0);
  assert.equal(res.stderr, '');
  assert.equal(
    res.stdout.trim(),
    'OTEL_RESOURCE_ATTRIBUTES=sdd.repo=none,sdd.milestone=standalone,sdd.feature=none,sdd.phase=ad-hoc,sdd.task=none'
  );
});

test('milestone defaults to standalone when absent', (t) => {
  const dir = fixture(t);
  writeState(dir, { activeFeatureDir: 'specs/009-demo', phase: 'implementation' });
  writeTasks(dir, 'specs/009-demo', TASKS_MIXED);
  const res = run(dir, '--format=env');
  assert.match(res.stdout, /sdd\.milestone=standalone,/);
});

test('phase mapping covers all harness phases and unknown falls back to ad-hoc', (t) => {
  const expected = {
    specify: 'spec',
    design: 'design',
    plan: 'plan',
    implementation: 'execution',
    retro: 'retro',
    idle: 'ad-hoc',
    bogus: 'ad-hoc',
  };
  for (const [phase, mapped] of Object.entries(expected)) {
    const dir = fixture(t);
    writeState(dir, { activeFeatureDir: null, phase });
    const res = run(dir, '--format=env');
    assert.match(res.stdout, new RegExp(`sdd\\.phase=${mapped}(,|$)`), `phase ${phase}`);
  }
});

test('overrides take precedence (pr-review scenario)', (t) => {
  const dir = fixture(t);
  const res = run(dir, '--format=env', '--phase=pr-review', '--task=pr-142');
  assert.equal(
    res.stdout.trim(),
    'OTEL_RESOURCE_ATTRIBUTES=sdd.repo=none,sdd.milestone=standalone,sdd.feature=none,sdd.phase=pr-review,sdd.task=pr-142'
  );
});

test('all tasks complete yields task none', (t) => {
  const dir = fixture(t);
  writeState(dir, { activeFeatureDir: 'specs/009-demo', phase: 'implementation' });
  writeTasks(dir, 'specs/009-demo', '- [x] **T01:** done\n');
  const res = run(dir, '--format=env');
  assert.match(res.stdout.trim(), /sdd\.task=none$/);
});

test('write preserves unrelated keys and replaces the attributes line', (t) => {
  const dir = fixture(t);
  writeState(dir, { activeFeatureDir: 'specs/009-demo', phase: 'implementation' });
  writeTasks(dir, 'specs/009-demo', TASKS_MIXED);
  const envPath = path.join(dir, '.qwen', '.env');
  fs.mkdirSync(path.dirname(envPath), { recursive: true });
  fs.writeFileSync(envPath, 'OTHER_KEY=abc\nOTEL_RESOURCE_ATTRIBUTES=old=value\n');
  const res = run(dir);
  assert.equal(res.status, 0);
  const content = fs.readFileSync(envPath, 'utf8');
  assert.match(content, /^OTHER_KEY=abc$/m);
  const attrLines = content.split('\n').filter((l) => l.startsWith('OTEL_RESOURCE_ATTRIBUTES='));
  assert.equal(attrLines.length, 1);
  assert.equal(attrLines[0], res.stdout.trim());
  assert.match(attrLines[0], /sdd\.task=T02/);
});

test('--format=env does not create the env file', (t) => {
  const dir = fixture(t);
  run(dir, '--format=env');
  assert.equal(fs.existsSync(path.join(dir, '.qwen', '.env')), false);
});

test('repo name comes from git toplevel basename', (t) => {
  const dir = fixture(t);
  const init = spawnSync('git', ['init', '-q'], { cwd: dir, encoding: 'utf8' });
  assert.equal(init.status, 0);
  const res = run(dir, '--format=env');
  assert.match(res.stdout, new RegExp(`sdd\\.repo=${path.basename(dir)},`));
});

test('special characters in values are percent-encoded', (t) => {
  const dir = fixture(t);
  const res = run(dir, '--format=env', '--feature=a,b=c%d');
  assert.match(res.stdout, /sdd\.feature=a%2Cb%3Dc%25d/);
});

test('status regenerates the env file pointing at the pending task', (t) => {
  const dir = fixture(t);
  writeState(dir, { activeFeatureDir: 'specs/009-demo', phase: 'implementation' });
  writeTasks(dir, 'specs/009-demo', TASKS_MIXED);
  const res = spawnSync(process.execPath, [CLI, 'status'], { cwd: dir, encoding: 'utf8' });
  assert.equal(res.status, 0);
  const content = fs.readFileSync(path.join(dir, '.qwen', '.env'), 'utf8');
  assert.match(content, /^OTEL_RESOURCE_ATTRIBUTES=.*sdd\.phase=execution,sdd\.task=T02$/m);
});