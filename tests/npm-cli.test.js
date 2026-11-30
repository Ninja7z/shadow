import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawn, spawnSync } from 'node:child_process';
import { createServer, request as httpRequest } from 'node:http';
import crypto from 'node:crypto';
import { getDeprecationPlan, LEGACY_VERSION_RANGE, LEGACY_PACKAGE_SPEC, buildLegacyDeprecationMessage, parseWebAuthChallenge, pollWebAuthToken, sanitizeNpmEnvironment } from '../scripts/deprecate-legacy-versions.mjs';
import { createWebShadowServer, listenWebShadow, parseWebShadowArgs } from '../src/web-shadow.js';
import {
  RUNTIME_FILES,
  copyRuntime,
  findExecutable,
  getInstallDir,
  getPlatformInfo,
  getPythonVenvPath,
  parseDotEnv,
  checkOllama,
  ensurePython,
  showStatus,
  getConfiguredAliases,
  compareVersions,
  checkForCliUpdate,
  inspectInstallation,
  collectDoctorReport,
  resetManagedRuntime,
  createRuntimeBackup,
  recoverInterruptedInstall,
  acquireInstallLock,
  __test__,
  runCli,
} from '../src/installer.js';

test('getInstallDir uses SHADOW_HOME when provided', () => {
  const home = path.join(os.tmpdir(), 'shadow-home-test');
  assert.equal(getInstallDir({ SHADOW_HOME: './custom-shadow' }, home), path.resolve('./custom-shadow'));
});

test('getInstallDir defaults to a hidden folder under the user home', () => {
  const home = path.join(os.tmpdir(), 'shadow-default-home');
  assert.equal(getInstallDir({}, home), path.join(home, '.shadow'));
});

test('platform detection accepts Linux, macOS and Windows x64/arm64', () => {
  assert.equal(getPlatformInfo('linux', 'x64').supported, true);
  assert.equal(getPlatformInfo('darwin', 'arm64').supported, true);
  assert.equal(getPlatformInfo('win32', 'x64').supported, true);
  assert.equal(getPlatformInfo('freebsd', 'x64').supported, false);
  assert.equal(getPlatformInfo('linux', 'ia32').architecture, false);
});

test('parseDotEnv recognizes exported values without exposing or mutating them', () => {
  const parsed = parseDotEnv([
    '# private file',
    'A=plain',
    "B='quoted value'",
    'export C=value',
    'BAD LINE',
    '=empty',
  ].join('\n'));
  assert.deepEqual(parsed, { A: 'plain', B: 'quoted value', C: 'value' });
});

test('findExecutable searches PATH entries using the native executable suffix', () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-bin-'));
  try {
    const executable = path.join(directory, process.platform === 'win32' ? 'uv.exe' : 'uv');
    fs.writeFileSync(executable, process.platform === 'win32' ? 'binary-placeholder' : '#!/bin/sh\nexit 0\n', { mode: 0o755 });
    assert.equal(findExecutable('uv', { PATH: directory }, directory), executable);
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

test('findExecutable honors Windows PATHEXT when Windows environment is simulated', () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-win-bin-'));
  try {
    const executable = path.join(directory, 'uv.exe');
    fs.writeFileSync(executable, 'binary-placeholder', { mode: 0o755 });
    assert.equal(findExecutable('uv', { OS: 'Windows_NT', PATH: directory, PATHEXT: '.EXE;.CMD;.BAT' }, directory), executable);
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

test('Python venv paths use platform-specific executable locations', () => {
  const root = path.join(os.tmpdir(), 'shadow-paths');
  assert.equal(getPythonVenvPath(root, 'linux'), path.join(root, '.venv', 'bin', 'python'));
  assert.equal(getPythonVenvPath(root, 'win32'), path.join(root, '.venv', 'Scripts', 'python.exe'));
});

test('clean runtime reset removes only Shadow-managed dependencies and preserves user data', () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-clean-reset-'));
  try {
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'python'), 'broken');
    fs.mkdirSync(path.join(installDir, '.cache', 'shadow-installer'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.cache', 'shadow-installer', 'partial'), 'partial');
    fs.mkdirSync(path.join(installDir, 'config'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.env'), 'API_KEY=keep-me');
    fs.writeFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'model_list: []');
    fs.writeFileSync(path.join(installDir, 'user-data.db'), 'keep-me-too');
    resetManagedRuntime(installDir);
    assert.equal(fs.existsSync(path.join(installDir, '.venv')), false);
    assert.equal(fs.existsSync(path.join(installDir, '.cache', 'shadow-installer')), false);
    assert.equal(fs.readFileSync(path.join(installDir, '.env'), 'utf8'), 'API_KEY=keep-me');
    assert.equal(fs.readFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'utf8'), 'model_list: []');
    assert.equal(fs.readFileSync(path.join(installDir, 'user-data.db'), 'utf8'), 'keep-me-too');
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('runtime sync preserves user credentials and local configuration', () => {
  const packageRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-package-'));
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-install-'));
  try {
    for (const relative of RUNTIME_FILES) {
      const source = path.join(packageRoot, relative);
      fs.mkdirSync(path.dirname(source), { recursive: true });
      fs.writeFileSync(source, 'package:' + relative);
    }
    const privateFiles = [
      ['.env', 'LOCAL_SECRET=do-not-touch'],
      ['config/shadow.yaml', 'local: true'],
      ['config/providers.local.yaml', 'providers: []'],
    ];
    for (const [relative, content] of privateFiles) {
      const destination = path.join(installDir, relative);
      fs.mkdirSync(path.dirname(destination), { recursive: true });
      fs.writeFileSync(destination, content);
    }

    const result = copyRuntime(packageRoot, installDir, '0.1.0');
    assert.equal(result.changed, true);
    assert.equal(result.copied, RUNTIME_FILES.length);
    for (const [relative, content] of privateFiles) {
      assert.equal(fs.readFileSync(path.join(installDir, relative), 'utf8'), content);
    }
    assert.equal(fs.readFileSync(path.join(installDir, 'scripts/shadow.py'), 'utf8'), 'package:scripts/shadow.py');
    const manifest = JSON.parse(fs.readFileSync(result.manifestPath, 'utf8'));
    assert.equal(manifest.packageVersion, '0.1.0');
  } finally {
    fs.rmSync(packageRoot, { recursive: true, force: true });
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('runtime update replaces managed files but never overwrites local credentials', () => {
  const packageRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-package-update-'));
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-install-update-'));
  try {
    for (const relative of RUNTIME_FILES) {
      const source = path.join(packageRoot, relative);
      fs.mkdirSync(path.dirname(source), { recursive: true });
      fs.writeFileSync(source, 'v1:' + relative);
    }
    copyRuntime(packageRoot, installDir, '0.1.0');
    fs.writeFileSync(path.join(packageRoot, 'scripts/shadow.py'), 'v2:shadow.py');
    fs.writeFileSync(path.join(installDir, '.env'), 'LOCAL_SECRET=private');
    const result = copyRuntime(packageRoot, installDir, '0.2.0');
    assert.equal(result.changed, true);
    assert.equal(fs.readFileSync(path.join(installDir, 'scripts/shadow.py'), 'utf8'), 'v2:shadow.py');
    assert.equal(fs.readFileSync(path.join(installDir, '.env'), 'utf8'), 'LOCAL_SECRET=private');
  } finally {
    fs.rmSync(packageRoot, { recursive: true, force: true });
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('runtime sync refuses symlinked parent directories before copying files outside the install', {
  skip: process.platform === 'win32',
}, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-runtime-parent-symlink-'));
  const packageRoot = path.join(root, 'package');
  const installDir = path.join(root, 'install');
  const external = path.join(root, 'external');
  try {
    for (const relative of RUNTIME_FILES) {
      const source = path.join(packageRoot, relative);
      fs.mkdirSync(path.dirname(source), { recursive: true });
      fs.writeFileSync(source, 'package:' + relative);
    }
    fs.mkdirSync(installDir, { recursive: true });
    fs.mkdirSync(external, { recursive: true });
    const outside = path.join(external, 'shadow.py');
    fs.writeFileSync(outside, 'external sentinel');
    fs.symlinkSync(external, path.join(installDir, 'scripts'), 'dir');

    assert.throws(
      () => copyRuntime(packageRoot, installDir, '0.2.0'),
      /symbolic link/u,
    );
    assert.equal(fs.readFileSync(outside, 'utf8'), 'external sentinel');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('runtime sync refuses symlinked runtime files instead of following their targets', {
  skip: process.platform === 'win32',
}, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-runtime-file-symlink-'));
  const packageRoot = path.join(root, 'package');
  const installDir = path.join(root, 'install');
  const external = path.join(root, 'external');
  try {
    for (const relative of RUNTIME_FILES) {
      const source = path.join(packageRoot, relative);
      fs.mkdirSync(path.dirname(source), { recursive: true });
      fs.writeFileSync(source, 'package:' + relative);
    }
    fs.mkdirSync(path.join(installDir, 'scripts'), { recursive: true });
    fs.mkdirSync(external, { recursive: true });
    const outside = path.join(external, 'shadow.py');
    fs.writeFileSync(outside, 'external sentinel');
    fs.symlinkSync(outside, path.join(installDir, 'scripts', 'shadow.py'));

    assert.throws(
      () => copyRuntime(packageRoot, installDir, '0.2.0'),
      /symbolic link/u,
    );
    assert.equal(fs.readFileSync(outside, 'utf8'), 'external sentinel');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('runtime sync refuses a symlinked install root', {
  skip: process.platform === 'win32',
}, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-runtime-root-symlink-'));
  const packageRoot = path.join(root, 'package');
  const realInstall = path.join(root, 'real-install');
  const linkedInstall = path.join(root, 'linked-install');
  try {
    for (const relative of RUNTIME_FILES) {
      const source = path.join(packageRoot, relative);
      fs.mkdirSync(path.dirname(source), { recursive: true });
      fs.writeFileSync(source, 'package:' + relative);
    }
    fs.mkdirSync(realInstall, { recursive: true });
    fs.symlinkSync(realInstall, linkedInstall, 'dir');

    assert.throws(
      () => copyRuntime(packageRoot, linkedInstall, '0.2.0'),
      /symbolic link/u,
    );
    assert.equal(fs.existsSync(path.join(realInstall, 'scripts', 'shadow.py')), false);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('runtime manifest promotion never follows a pre-existing temporary symlink', {
  skip: process.platform === 'win32',
}, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-runtime-manifest-symlink-'));
  const packageRoot = path.join(root, 'package');
  const installDir = path.join(root, 'install');
  const outside = path.join(root, 'external-manifest.tmp');
  try {
    for (const relative of RUNTIME_FILES) {
      const source = path.join(packageRoot, relative);
      fs.mkdirSync(path.dirname(source), { recursive: true });
      fs.writeFileSync(source, 'package:' + relative);
    }
    fs.mkdirSync(installDir, { recursive: true });
    fs.writeFileSync(outside, 'external sentinel');
    fs.symlinkSync(outside, path.join(installDir, '.shadow-cli.json.tmp'));

    assert.doesNotThrow(() => copyRuntime(packageRoot, installDir, '0.2.0'));
    assert.equal(fs.readFileSync(outside, 'utf8'), 'external sentinel');
    assert.equal(JSON.parse(fs.readFileSync(path.join(installDir, '.shadow-cli.json'), 'utf8')).packageVersion, '0.2.0');
    assert.equal(fs.lstatSync(path.join(installDir, '.shadow-cli.json.tmp')).isSymbolicLink(), true);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('install state writes ignore a pre-existing temporary symlink', { skip: process.platform === 'win32' }, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-state-temp-symlink-'));
  const outside = path.join(root, 'outside-state.tmp');
  const installDir = path.join(root, 'install');
  try {
    fs.mkdirSync(installDir, { recursive: true });
    fs.writeFileSync(outside, 'external sentinel');
    fs.symlinkSync(outside, path.join(installDir, '.shadow-install-state.json.tmp'));

    __test__.writeInstallState(path.join(installDir, '.shadow-install-state.json'), { status: 'updating' });

    assert.equal(fs.readFileSync(outside, 'utf8'), 'external sentinel');
    assert.deepEqual(
      JSON.parse(fs.readFileSync(path.join(installDir, '.shadow-install-state.json'), 'utf8')),
      { status: 'updating' },
    );
    assert.equal(fs.lstatSync(path.join(installDir, '.shadow-install-state.json.tmp')).isSymbolicLink(), true);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('managed runtime reset refuses a symlinked cache parent without deleting outside data', {
  skip: process.platform === 'win32',
}, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-reset-cache-symlink-'));
  const installDir = path.join(root, 'install');
  const external = path.join(root, 'external');
  try {
    fs.mkdirSync(installDir, { recursive: true });
    fs.mkdirSync(path.join(external, 'shadow-installer'), { recursive: true });
    fs.writeFileSync(path.join(external, 'shadow-installer', 'sentinel'), 'keep outside');
    fs.symlinkSync(external, path.join(installDir, '.cache'), 'dir');

    assert.throws(() => resetManagedRuntime(installDir), /symbolic link/u);
    assert.equal(fs.readFileSync(path.join(external, 'shadow-installer', 'sentinel'), 'utf8'), 'keep outside');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('runtime rollback refuses symlinked destination parents before restoring outside the install', {
  skip: process.platform === 'win32',
}, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-restore-parent-symlink-'));
  const packageRoot = path.join(root, 'package');
  const installDir = path.join(root, 'install');
  const external = path.join(root, 'external');
  try {
    for (const relative of RUNTIME_FILES) {
      const source = path.join(packageRoot, relative);
      fs.mkdirSync(path.dirname(source), { recursive: true });
      fs.writeFileSync(source, 'package:' + relative);
    }
    copyRuntime(packageRoot, installDir, '0.1.0');
    createRuntimeBackup(installDir, '0.1.0', '0.2.0');
    fs.mkdirSync(external, { recursive: true });
    fs.writeFileSync(path.join(external, 'shadow.py'), 'external sentinel');
    fs.rmSync(path.join(installDir, 'scripts'), { recursive: true, force: true });
    fs.symlinkSync(external, path.join(installDir, 'scripts'), 'dir');

    assert.throws(() => recoverInterruptedInstall(installDir), /symbolic link/u);
    assert.equal(fs.readFileSync(path.join(external, 'shadow.py'), 'utf8'), 'external sentinel');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('uv bootstrap refuses a symlinked managed executable before executing it', {
  skip: process.platform === 'win32',
}, async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-uv-executable-symlink-'));
  const installDir = path.join(root, 'install');
  const external = path.join(root, 'external-uv');
  try {
    fs.mkdirSync(path.join(installDir, 'bin'), { recursive: true });
    fs.writeFileSync(external, '#!/bin/sh\nexit 0\n', { mode: 0o755 });
    fs.symlinkSync(external, path.join(installDir, 'bin', 'uv'));

    await assert.rejects(
      __test__.ensureUv(installDir, { env: { PATH: '' } }),
      /symbolic link/u,
    );
    assert.equal(fs.readFileSync(external, 'utf8'), '#!/bin/sh\nexit 0\n');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('runtime recovery refuses a symlinked rollback directory', {
  skip: process.platform === 'win32',
}, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-rollback-root-symlink-'));
  const packageRoot = path.join(root, 'package');
  const installDir = path.join(root, 'install');
  const external = path.join(root, 'external-backup');
  try {
    for (const relative of RUNTIME_FILES) {
      const source = path.join(packageRoot, relative);
      fs.mkdirSync(path.dirname(source), { recursive: true });
      fs.writeFileSync(source, 'package:' + relative);
    }
    copyRuntime(packageRoot, installDir, '0.1.0');
    createRuntimeBackup(installDir, '0.1.0', '0.2.0');
    fs.renameSync(path.join(installDir, '.shadow-rollback'), external);
    fs.symlinkSync(external, path.join(installDir, '.shadow-rollback'), 'dir');

    assert.throws(() => recoverInterruptedInstall(installDir), /symbolic link/u);
    assert.equal(fs.readFileSync(path.join(external, 'scripts', 'shadow.py'), 'utf8'), 'package:scripts/shadow.py');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('install state writes refuse a symlinked final destination', {
  skip: process.platform === 'win32',
}, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-state-destination-symlink-'));
  const installDir = path.join(root, 'install');
  const outside = path.join(root, 'outside-state.json');
  try {
    fs.mkdirSync(installDir, { recursive: true });
    fs.writeFileSync(outside, '{"status":"external"}');
    fs.symlinkSync(outside, path.join(installDir, '.shadow-install-state.json'));

    assert.throws(
      () => __test__.writeInstallState(path.join(installDir, '.shadow-install-state.json'), { status: 'updating' }),
      /symbolic link/u,
    );
    assert.equal(fs.readFileSync(outside, 'utf8'), '{"status":"external"}');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('runtime sync locks down private installation files on POSIX', { skip: process.platform === 'win32' }, () => {
  const packageRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-package-permissions-'));
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-install-permissions-'));
  try {
    for (const relative of RUNTIME_FILES) {
      const source = path.join(packageRoot, relative);
      fs.mkdirSync(path.dirname(source), { recursive: true });
      fs.writeFileSync(source, 'package:' + relative);
    }
    fs.mkdirSync(path.join(installDir, 'config'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.env'), 'LITELLM_MASTER_KEY=private-master-key');
    fs.writeFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'model_list: []');
    fs.chmodSync(installDir, 0o755);
    fs.chmodSync(path.join(installDir, '.env'), 0o644);
    copyRuntime(packageRoot, installDir, '0.1.0');
    assert.equal(fs.statSync(installDir).mode & 0o777, 0o700);
    assert.equal(fs.statSync(path.join(installDir, 'config')).mode & 0o777, 0o700);
    assert.equal(fs.statSync(path.join(installDir, '.env')).mode & 0o777, 0o600);
    assert.equal(fs.statSync(path.join(installDir, 'config', 'shadow.yaml')).mode & 0o777, 0o600);
  } finally {
    fs.rmSync(packageRoot, { recursive: true, force: true });
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

async function withWebShadowServer(options, callback) {
  const server = createWebShadowServer(options);
  const address = await listenWebShadow(server, 0);
  try {
    await callback('http://127.0.0.1:' + address.port, address);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
}

function createWebShadowFixture() {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-web-readonly-'));
  fs.mkdirSync(path.join(installDir, 'config'), { recursive: true });
  fs.writeFileSync(path.join(installDir, '.env'), 'LITELLM_MASTER_KEY=SUPER_SECRET_MUST_NOT_LEAK\n');
  fs.writeFileSync(path.join(installDir, 'config', 'shadow.yaml'), [
    'model_list:',
    '  - model_name: shadow-local',
    '    litellm_params:',
    '      model: ollama_chat/qwen3.5:4b',
    '      api_key: SUPER_SECRET_MUST_NOT_LEAK',
    '  - model_name: "<img src=x onerror=alert(1)>"',
    '  - model_name: sk-live-not-a-real-key',
  ].join('\n'));
  return installDir;
}

function createWebShadowFetch(calls = []) {
  return async (input, options = {}) => {
    const url = new URL(input);
    calls.push({ url: url.toString(), headers: options.headers || {}, redirect: options.redirect });
    assert.equal(options.redirect, 'error');
    if (url.hostname !== '127.0.0.1') throw new Error('Non-loopback request blocked in test');
    if (url.pathname === '/health/liveliness') return { ok: true, status: 200 };
    if (url.pathname === '/api/tags') return {
      ok: true,
      status: 200,
      json: async () => ({
        models: [
          { name: 'nomic-embed-text:latest', capabilities: ['embedding'] },
          { name: 'qwen3.5:4b', capabilities: ['completion', 'vision', 'tools', 'thinking'] },
        ],
      }),
    };
    throw new Error('Unexpected local request: ' + url.pathname);
  };
}

test('web-shadow CLI rejects remote host options before attempting runtime installation', async () => {
  await assert.rejects(runCli(['web-shadow', '--host', '0.0.0.0'], { packageVersion: '0.2.0' }), /always binds to 127\.0\.0\.1/u);
});

test('web-shadow accepts only its documented port option and rejects remote bind options', () => {
  assert.deepEqual(parseWebShadowArgs([]), { port: 4173 });
  assert.deepEqual(parseWebShadowArgs(['--port', '4180']), { port: 4180 });
  assert.throws(() => parseWebShadowArgs(['--host', '0.0.0.0']), /always binds to 127\.0\.0\.1/u);
  assert.throws(() => parseWebShadowArgs(['--port', '0']), /between 1 and 65535/u);
  assert.throws(() => parseWebShadowArgs(['--port', '65536']), /between 1 and 65535/u);
});

test('web-shadow ignores environment variables that request a non-loopback bind', async () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-web-host-env-'));
  const names = ['HOST', 'WEB_SHADOW_HOST', 'SHADOW_WEB_HOST', 'BIND_ADDRESS'];
  const previous = new Map(names.map((name) => [name, process.env[name]]));
  try {
    for (const name of names) process.env[name] = '0.0.0.0';
    await withWebShadowServer({ installDir }, async (_base, address) => {
      assert.equal(address.address, '127.0.0.1');
    });
  } finally {
    for (const name of names) {
      if (previous.get(name) === undefined) delete process.env[name];
      else process.env[name] = previous.get(name);
    }
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('web-shadow process shuts down and releases its port after SIGTERM', async () => {
  const installDir = createWebShadowFixture();
  const reservation = createServer();
  let child;
  try {
    await new Promise((resolve, reject) => {
      reservation.once('error', reject);
      reservation.listen(0, '127.0.0.1', resolve);
    });
    const { port } = reservation.address();
    await new Promise((resolve, reject) => reservation.close((error) => error ? reject(error) : resolve()));

    child = spawn(process.execPath, [path.resolve('bin/shadow.js'), 'web-shadow', '--port', String(port)], {
      cwd: process.cwd(),
      env: { ...process.env, SHADOW_HOME: installDir, SHADOW_BASE_URL: 'http://127.0.0.1:1' },
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    let output = '';
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', (chunk) => { output += chunk; });
    child.stderr.on('data', (chunk) => { output += chunk; });

    const exitPromise = new Promise((resolve) => {
      child.once('exit', (code, signal) => resolve({ code, signal }));
    });
    await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error('web-shadow did not report successful startup: ' + output)), 5000);
      child.stdout.on('data', () => {
        if (output.includes('Press Ctrl+C to stop.')) {
          clearTimeout(timeout);
          resolve();
        }
      });
      child.once('error', (error) => {
        clearTimeout(timeout);
        reject(error);
      });
      child.once('exit', (code, signal) => {
        clearTimeout(timeout);
        reject(new Error('web-shadow exited before startup (code=' + code + ', signal=' + signal + '): ' + output));
      });
    });

    child.kill('SIGTERM');
    let timeout;
    const outcome = await Promise.race([
      exitPromise,
      new Promise((_, reject) => { timeout = setTimeout(() => reject(new Error('web-shadow did not stop after SIGTERM')), 3000); }),
    ]);
    clearTimeout(timeout);
    if (process.platform === 'win32') {
      // Node's Windows child-process signal emulation terminates the target
      // instead of dispatching POSIX SIGTERM to its JavaScript handler.
      assert.deepEqual(outcome, { code: null, signal: 'SIGTERM' });
      await new Promise((resolve, reject) => {
        reservation.once('error', reject);
        reservation.listen(port, '127.0.0.1', resolve);
      });
      await new Promise((resolve, reject) => reservation.close((error) => error ? reject(error) : resolve()));
    } else {
      // The test sends SIGTERM immediately after the readiness marker. A clean
      // exit proves the signal handler was installed before readiness was
      // announced, and that the listener was closed before process exit.
      assert.deepEqual(
        outcome,
        { code: 0, signal: null },
        'web-shadow should install its signal handler before announcing readiness',
      );
    }
  } finally {
    if (child && child.exitCode === null && child.signalCode === null) {
      child.kill('SIGKILL');
      await new Promise((resolve) => child.once('exit', resolve));
    }
    if (reservation.listening) await new Promise((resolve) => reservation.close(resolve));
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('web-shadow binds loopback and serves a secret-safe read-only status API', async () => {
  const installDir = createWebShadowFixture();
  const calls = [];
  try {
    await withWebShadowServer({ installDir, fetchImpl: createWebShadowFetch(calls) }, async (base, address) => {
      assert.equal(address.address, '127.0.0.1');
      const response = await fetch(base + '/api/status', { headers: { Origin: base } });
      assert.equal(response.status, 200);
      const body = await response.text();
      const data = JSON.parse(body);
      assert.deepEqual(data.gateway, { status: 'online', endpoint: 'http://127.0.0.1:4000' });
      assert.deepEqual(data.ollama, { status: 'available', modelCount: 1 });
      assert.deepEqual(data.aliases, ['shadow-local']);
      assert.doesNotMatch(body, /SUPER_SECRET_MUST_NOT_LEAK/u);
      assert.equal(response.headers.get('access-control-allow-origin'), null);
      assert.equal(response.headers.get('cache-control'), 'no-store');
      assert.equal(response.headers.get('x-content-type-options'), 'nosniff');
      assert.equal(response.headers.get('referrer-policy'), 'no-referrer');
      assert.match(response.headers.get('content-security-policy'), /frame-ancestors 'none'/u);
      assert.equal(calls.length, 2);
      assert.ok(calls.every((call) => new URL(call.url).hostname === '127.0.0.1'));
      assert.ok(calls.every((call) => !JSON.stringify(call.headers).includes('SUPER_SECRET')));
    });
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('web-shadow filters unsafe alias names and serves only local static assets', async () => {
  const installDir = createWebShadowFixture();
  try {
    await withWebShadowServer({ installDir, fetchImpl: createWebShadowFetch() }, async (base) => {
      const page = await fetch(base + '/', { headers: { 'Accept-Language': 'pt-BR' } });
      const html = await page.text();
      assert.equal(page.status, 200);
      assert.match(html, /Painel local somente leitura/u);
      assert.doesNotMatch(html, /<img src=x/u);
      assert.doesNotMatch(html, /onerror=alert/u);
      assert.doesNotMatch(html, /sk-live-not-a-real-key/u);
      assert.doesNotMatch(html, /<script\b/u);
      assert.doesNotMatch(html, /SUPER_SECRET_MUST_NOT_LEAK/u);
      const css = await fetch(base + '/styles.css');
      assert.equal(css.status, 200);
      assert.match(css.headers.get('content-type'), /text\/css/u);
      assert.match(await css.text(), /color-scheme: dark/u);
      const unknown = await fetch(base + '/admin');
      assert.equal(unknown.status, 404);
    });
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('web-shadow rejects hostile Host, cross-site Origin and all write methods', async () => {
  const installDir = createWebShadowFixture();
  try {
    await withWebShadowServer({ installDir, fetchImpl: createWebShadowFetch() }, async (base) => {
      const hostileHost = await new Promise((resolve, reject) => {
        const request = httpRequest(base + '/api/status', { headers: { Host: 'attacker.example' } }, (response) => {
          response.resume();
          resolve(response);
        });
        request.on('error', reject);
        request.end();
      });
      assert.equal(hostileHost.statusCode, 421);
      const hostileOrigin = await fetch(base + '/api/status', { headers: { Origin: 'http://attacker.example' } });
      assert.equal(hostileOrigin.status, 421);
      const originPath = await fetch(base + '/api/status', { headers: { Origin: base + '/unexpected' } });
      assert.equal(originPath.status, 421);
      const originCredentials = await fetch(base + '/api/status', { headers: { Origin: base.replace('://', '://user@') } });
      assert.equal(originCredentials.status, 421);
      const crossSite = await fetch(base + '/api/status', { headers: { 'Sec-Fetch-Site': 'cross-site' } });
      assert.equal(crossSite.status, 421);
      const post = await fetch(base + '/api/status', { method: 'POST' });
      assert.equal(post.status, 405);
      assert.equal(post.headers.get('allow'), 'GET, HEAD');
    });
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('web-shadow refuses to follow a symlinked local config directory', { skip: process.platform === 'win32' }, async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-web-symlink-'));
  const outside = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-web-outside-'));
  try {
    fs.writeFileSync(path.join(outside, 'shadow.yaml'), 'model_list:\n  - model_name: must-not-be-read\n');
    fs.symlinkSync(outside, path.join(root, 'config'), 'dir');
    await withWebShadowServer({ installDir: root, fetchImpl: createWebShadowFetch() }, async (base) => {
      const response = await fetch(base + '/api/status');
      const data = await response.json();
      assert.deepEqual(data.aliases, []);
    });
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
    fs.rmSync(outside, { recursive: true, force: true });
  }
});

test('web-shadow refuses to follow a symlinked install root', { skip: process.platform === 'win32' }, async () => {
  const real = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-web-real-root-'));
  const linkParent = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-web-link-parent-'));
  const linked = path.join(linkParent, 'install');
  try {
    fs.mkdirSync(path.join(real, 'config'), { recursive: true });
    fs.writeFileSync(path.join(real, 'config', 'shadow.yaml'), 'model_list:\n  - model_name: must-not-be-read\n');
    fs.symlinkSync(real, linked, 'dir');
    await withWebShadowServer({ installDir: linked, fetchImpl: createWebShadowFetch() }, async (base) => {
      const response = await fetch(base + '/api/status');
      const data = await response.json();
      assert.deepEqual(data.aliases, []);
    });
  } finally {
    fs.rmSync(linkParent, { recursive: true, force: true });
    fs.rmSync(real, { recursive: true, force: true });
  }
});

test('web-shadow never probes a non-loopback SHADOW_BASE_URL', async () => {
  const installDir = createWebShadowFixture();
  const calls = [];
  try {
    await withWebShadowServer({ installDir, baseUrl: 'https://example.com/private?token=never', fetchImpl: createWebShadowFetch(calls) }, async (base) => {
      const response = await fetch(base + '/api/status');
      const data = await response.json();
      assert.deepEqual(data.gateway, { status: 'offline', endpoint: 'not configured' });
      assert.equal(calls.length, 1);
      assert.equal(new URL(calls[0].url).hostname, '127.0.0.1');
      assert.doesNotMatch(await response.text().catch(() => ''), /token=never/u);
    });
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('doctor JSON report is versioned, secret-safe and reports healthy components', async () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-doctor-json-'));
  const pythonPath = getPythonVenvPath(installDir, process.platform);
  const litellmPath = path.join(installDir, '.venv', process.platform === 'win32' ? 'Scripts/litellm.exe' : 'bin/litellm');
  try {
    fs.mkdirSync(path.dirname(pythonPath), { recursive: true });
    fs.mkdirSync(path.dirname(litellmPath), { recursive: true });
    fs.mkdirSync(path.join(installDir, 'config'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.shadow-cli.json'), JSON.stringify({ version: '0.2.0' }));
    fs.writeFileSync(pythonPath, 'python');
    fs.writeFileSync(litellmPath, 'litellm');
    fs.writeFileSync(path.join(installDir, '.env'), 'LITELLM_MASTER_KEY=super-secret-test-key-123456\n', { mode: 0o600 });
    fs.writeFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'model_list:\n  - model_name: shadow-local\n  - model_name: shadow-auto\n', { mode: 0o600 });
    const report = await collectDoctorReport(installDir, {
      baseUrl: 'https://user:password@example.test/private/path?token=do-not-print',
      fetchImpl: async (url) => {
        assert.equal(url, 'https://example.test/health/liveliness');
        return { ok: true, status: 200 };
      },
      ollamaCheck: async () => ({ installed: true, running: true, models: ['qwen3.5:4b'] }),
    });
    assert.equal(report.schemaVersion, 1);
    assert.equal(report.command, 'doctor');
    assert.equal(report.status, 'ok');
    assert.equal(report.gateway.status, 'online');
    assert.equal(report.gateway.endpoint, 'https://example.test');
    assert.equal(report.ollama.status, 'available');
    assert.equal(report.ollama.modelCount, 1);
    const serialized = JSON.stringify(report);
    assert.equal(serialized.includes('super-secret-test-key'), false);
    assert.equal(serialized.includes('password'), false);
    assert.equal(serialized.includes('do-not-print'), false);
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('doctor --json CLI emits parseable diagnostics and preserves its failure exit code', () => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-doctor-json-cli-'));
  try {
    const cli = path.resolve('bin/shadow.js');
    const result = spawnSync(process.execPath, [cli, 'doctor', '--json'], {
      encoding: 'utf8',
      timeout: 8000,
      env: {
        ...process.env,
        PATH: '',
        SHADOW_HOME: home,
        SHADOW_BASE_URL: 'http://127.0.0.1:1',
      },
    });
    assert.equal(result.error, undefined);
    assert.equal(result.status, 1);
    const report = JSON.parse(result.stdout);
    assert.equal(report.schemaVersion, 1);
    assert.equal(report.command, 'doctor');
    assert.equal(report.status, 'error');
    assert.equal(report.gateway.status, 'offline');
    assert.equal(result.stderr, '');
  } finally {
    fs.rmSync(home, { recursive: true, force: true });
  }
});

test('doctor JSON report exits unhealthy when Gateway health cannot be reached', async () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-doctor-json-offline-'));
  try {
    const report = await collectDoctorReport(installDir, {
      baseUrl: 'http://127.0.0.1:1',
      fetchImpl: async () => { throw new Error('connection refused'); },
      ollamaCheck: async () => ({ installed: false, running: false, models: [] }),
    });
    assert.equal(report.status, 'error');
    assert.equal(report.gateway.status, 'offline');
    assert.equal(report.ollama.status, 'not_installed');
    assert.equal(JSON.stringify(report).includes('connection refused'), false);
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('doctor inspects configuration and private permissions without exposing secrets', { skip: process.platform === 'win32' }, () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-doctor-inspect-'));
  try {
    fs.mkdirSync(path.join(installDir, 'config'), { recursive: true, mode: 0o700 });
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true, mode: 0o700 });
    fs.writeFileSync(path.join(installDir, '.shadow-cli.json'), JSON.stringify({ packageVersion: '0.1.9' }), { mode: 0o600 });
    fs.writeFileSync(path.join(installDir, '.env'), 'LITELLM_MASTER_KEY=do-not-print-this-secret\n', { mode: 0o600 });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'python'), '', { mode: 0o700 });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'litellm'), '', { mode: 0o700 });
    fs.writeFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'model_list:\n  - model_name: shadow-local\n    litellm_params: {}\n  - model_name: shadow-auto\n    litellm_params: {}\n', { mode: 0o600 });
    const checks = inspectInstallation(installDir);
    assert.ok(checks.every((item) => item.ok), JSON.stringify(checks));
    assert.equal(JSON.stringify(checks).includes('do-not-print-this-secret'), false);
    fs.chmodSync(path.join(installDir, '.env'), 0o644);
    const unsafe = inspectInstallation(installDir);
    assert.equal(unsafe.find((item) => item.label === '.env permissions').ok, false);
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('runCore refuses a symlinked Python entry point before executing it', {
  skip: process.platform === 'win32',
}, async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-run-core-script-link-'));
  const installDir = path.join(root, 'install');
  const outside = path.join(root, 'outside-shadow.py');
  try {
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true });
    fs.mkdirSync(path.join(installDir, 'scripts'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'python'), 'not executed');
    fs.writeFileSync(outside, 'outside sentinel');
    fs.symlinkSync(outside, path.join(installDir, 'scripts', 'shadow.py'));

    await assert.rejects(
      __test__.runCore(installDir, ['--help']),
      /entry point is missing or contains an unsafe path/u,
    );
    assert.equal(fs.readFileSync(outside, 'utf8'), 'outside sentinel');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('runCore refuses a symlinked managed Python executable before launching it', {
  skip: process.platform === 'win32',
}, async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-run-core-python-link-'));
  const installDir = path.join(root, 'install');
  const outside = path.join(root, 'outside-python');
  try {
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true });
    fs.mkdirSync(path.join(installDir, 'scripts'), { recursive: true });
    fs.writeFileSync(outside, 'outside python sentinel');
    fs.writeFileSync(path.join(installDir, 'scripts', 'shadow.py'), 'print("must not run")');
    fs.symlinkSync(outside, path.join(installDir, '.venv', 'bin', 'python'));

    await assert.rejects(
      __test__.runCore(installDir, ['--help']),
      /Python environment is missing or contains an unsafe path/u,
    );
    assert.equal(fs.readFileSync(outside, 'utf8'), 'outside python sentinel');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('runCore refuses a hard-linked managed Python executable before launching it', {
  skip: process.platform === 'win32',
}, async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-run-core-python-hardlink-'));
  const installDir = path.join(root, 'install');
  const outside = path.join(root, 'outside-python');
  try {
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true });
    fs.mkdirSync(path.join(installDir, 'scripts'), { recursive: true });
    fs.writeFileSync(outside, 'external python sentinel');
    fs.writeFileSync(path.join(installDir, 'scripts', 'shadow.py'), 'print("must not run")');
    fs.linkSync(outside, path.join(installDir, '.venv', 'bin', 'python'));

    await assert.rejects(
      __test__.runCore(installDir, ['--help']),
      /Python environment is missing or contains an unsafe path/u,
    );
    assert.equal(fs.readFileSync(outside, 'utf8'), 'external python sentinel');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('provider catalog reader refuses a symlinked catalog file', {
  skip: process.platform === 'win32',
}, async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-catalog-link-'));
  const installDir = path.join(root, 'install');
  const outside = path.join(root, 'outside-catalog.yaml');
  try {
    fs.mkdirSync(path.join(installDir, 'config'), { recursive: true });
    fs.writeFileSync(outside, 'providers: []\n');
    fs.symlinkSync(outside, path.join(installDir, 'config', 'providers.catalog.yaml'));

    await assert.rejects(
      __test__.readCatalog(installDir),
      /symbolic link/u,
    );
    assert.equal(fs.readFileSync(outside, 'utf8'), 'providers: []\n');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('managed private file reader refuses files with external hard links', {
  skip: process.platform === 'win32',
}, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-private-hardlink-'));
  const installDir = path.join(root, 'install');
  const outside = path.join(root, 'outside.env');
  try {
    fs.mkdirSync(installDir, { recursive: true });
    fs.writeFileSync(outside, 'LITELLM_MASTER_KEY=hard-link-secret\n');
    fs.linkSync(outside, path.join(installDir, '.env'));

    assert.throws(
      () => __test__.readManagedTextFile(installDir, '.env'),
      /single-link regular file/u,
    );
    assert.equal(fs.readFileSync(outside, 'utf8'), 'LITELLM_MASTER_KEY=hard-link-secret\n');
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('Doctor and Status refuse symlinked private environment and gateway configuration files', {
  skip: process.platform === 'win32',
}, async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-private-read-links-'));
  const installDir = path.join(root, 'install');
  const outsideEnv = path.join(root, 'outside.env');
  const outsideConfig = path.join(root, 'outside-shadow.yaml');
  const originalFetch = globalThis.fetch;
  const originalLog = console.log;
  const originalWarn = console.warn;
  const requests = [];
  try {
    fs.mkdirSync(path.join(installDir, 'config'), { recursive: true });
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.shadow-cli.json'), JSON.stringify({ packageVersion: '0.2.0' }));
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'python'), '');
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'litellm'), '');
    fs.writeFileSync(outsideEnv, 'LITELLM_MASTER_KEY=external-secret-do-not-read\n');
    fs.writeFileSync(outsideConfig, 'model_list:\n  - model_name: shadow-local\n    litellm_params: {}\n  - model_name: shadow-auto\n    litellm_params: {}\n');
    fs.symlinkSync(outsideEnv, path.join(installDir, '.env'));
    fs.symlinkSync(outsideConfig, path.join(installDir, 'config', 'shadow.yaml'));

    const checks = inspectInstallation(installDir);
    assert.equal(checks.find((item) => item.label === 'Private environment').ok, false);
    assert.equal(checks.find((item) => item.label === 'Local master key').ok, false);
    assert.equal(checks.find((item) => item.label === 'Gateway configuration').ok, false);
    assert.deepEqual(getConfiguredAliases(installDir), []);

    globalThis.fetch = async (url, options = {}) => {
      requests.push({ url: String(url), authorization: options.headers?.Authorization || null });
      return { ok: true, status: 200 };
    };
    console.log = () => {};
    console.warn = () => {};
    assert.equal(await showStatus(installDir), 0);
    assert.equal(requests.length, 1, 'Status must not query /v1/models with a credential read through a symlink');
    assert.equal(requests[0].url.endsWith('/health/liveliness'), true);
    assert.equal(requests[0].authorization, null);

    const doctor = await collectDoctorReport(installDir, {
      fetchImpl: async () => ({ ok: true, status: 200 }),
      ollamaCheck: async () => ({ installed: false, running: false, models: [] }),
    });
    assert.equal(doctor.checks.find((item) => item.id === 'private_environment').status, 'error');
    assert.equal(doctor.checks.find((item) => item.id === 'gateway_configuration').status, 'error');
    assert.equal(JSON.stringify(doctor).includes('external-secret-do-not-read'), false);
    assert.equal(fs.readFileSync(outsideEnv, 'utf8'), 'LITELLM_MASTER_KEY=external-secret-do-not-read\n');
    assert.match(fs.readFileSync(outsideConfig, 'utf8'), /shadow-local/u);
  } finally {
    globalThis.fetch = originalFetch;
    console.log = originalLog;
    console.warn = originalWarn;
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('doctor warns when local chat aliases use the legacy ollama adapter but ignores embeddings routes', { skip: process.platform === 'win32' }, () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-doctor-ollama-adapter-'));
  try {
    fs.mkdirSync(path.join(installDir, 'config'), { recursive: true, mode: 0o700 });
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true, mode: 0o700 });
    fs.writeFileSync(path.join(installDir, '.shadow-cli.json'), JSON.stringify({ packageVersion: '0.1.9' }), { mode: 0o600 });
    fs.writeFileSync(path.join(installDir, '.env'), 'LITELLM_MASTER_KEY=local-test-master-key\n', { mode: 0o600 });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'python'), '', { mode: 0o700 });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'litellm'), '', { mode: 0o700 });
    fs.writeFileSync(path.join(installDir, 'config', 'shadow.yaml'), [
      'model_list:',
      '  - model_name: shadow-local',
      '    litellm_params:',
      '      model: ollama/qwen3.5:4b',
      '  - model_name: shadow-auto',
      '    litellm_params:',
      '      model: ollama_chat/qwen3.5:4b',
      '  - model_name: router-local',
      '    litellm_params:',
      '      model: ollama/qwen3.5:4b',
      '  - model_name: shadow-embeddings',
      '    litellm_params:',
      '      model: ollama/nomic-embed-text',
      '',
    ].join('\n'), { mode: 0o600 });

    const checks = inspectInstallation(installDir);
    const warning = checks.find((item) => item.label === 'Ollama chat adapter');
    assert.ok(warning, JSON.stringify(checks));
    assert.equal(warning.ok, true, 'legacy adapter is a warning, not an installation failure');
    assert.equal(warning.warning, true);
    assert.match(warning.detail, /shadow-local, router-local/u);
    assert.doesNotMatch(warning.detail, /shadow-embeddings/u);
    assert.ok(checks.filter((item) => item.label !== 'Ollama chat adapter').every((item) => item.ok));
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('doctor does not warn for ollama_chat local chat aliases or ollama embeddings', { skip: process.platform === 'win32' }, () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-doctor-ollama-chat-'));
  try {
    fs.mkdirSync(path.join(installDir, 'config'), { recursive: true, mode: 0o700 });
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true, mode: 0o700 });
    fs.writeFileSync(path.join(installDir, '.shadow-cli.json'), JSON.stringify({ packageVersion: '0.1.9' }), { mode: 0o600 });
    fs.writeFileSync(path.join(installDir, '.env'), 'LITELLM_MASTER_KEY=local-test-master-key\n', { mode: 0o600 });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'python'), '', { mode: 0o700 });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'litellm'), '', { mode: 0o700 });
    fs.writeFileSync(path.join(installDir, 'config', 'shadow.yaml'), [
      'model_list:',
      '  - model_name: shadow-local',
      '    litellm_params:',
      '      model: ollama_chat/qwen3.5:4b',
      '  - model_name: shadow-auto',
      '    litellm_params:',
      '      model: ollama_chat/qwen3.5:4b',
      '  - model_name: shadow-embeddings',
      '    litellm_params:',
      '      model: ollama/nomic-embed-text',
      '',
    ].join('\n'), { mode: 0o600 });

    const checks = inspectInstallation(installDir);
    assert.equal(checks.some((item) => item.label === 'Ollama chat adapter'), false);
    assert.ok(checks.every((item) => item.ok));
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('doctor reports missing runtime instead of silently installing it', () => {
  const installDir = path.join(os.tmpdir(), 'shadow-doctor-missing-' + process.pid);
  const checks = inspectInstallation(installDir);
  assert.ok(checks.some((item) => item.label === 'Runtime directory' && !item.ok));
  assert.ok(checks.some((item) => item.label === 'Local master key' && !item.ok));
});

test('Python provisioning ignores an activated unrelated project venv', { skip: process.platform === 'win32' }, async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-python-provision-'));
  try {
    const uv = path.join(directory, 'uv');
    const python = path.join(directory, 'managed-python');
    const logPath = path.join(directory, 'uv-args.log');
    fs.writeFileSync(python, '#!/bin/sh\nexit 0\n', { mode: 0o755 });
    fs.writeFileSync(uv, [
      '#!/bin/sh',
      'if [ "${VIRTUAL_ENV+x}" = x ]; then echo inherited-venv-leaked >> "$SHADOW_FAKE_LOG"; exit 4; fi',
      'if [ "$UV_MANAGED_PYTHON" != "1" ]; then echo managed-python-flag-missing >> "$SHADOW_FAKE_LOG"; exit 5; fi',
      'printf "%s\n" "$*" >> "$SHADOW_FAKE_LOG"',
      'if [ "$1" = python ] && [ "$2" = find ]; then printf "%s\n" "$SHADOW_FAKE_PYTHON"; fi',
      'exit 0',
      '',
    ].join('\n'), { mode: 0o755 });
    const result = await ensurePython(uv, {
      env: {
        ...process.env,
        VIRTUAL_ENV: '/home/user/another-project/.venv',
        CONDA_PREFIX: '/home/user/conda-env',
        SHADOW_FAKE_PYTHON: python,
        SHADOW_FAKE_LOG: logPath,
      },
    });
    assert.equal(result, python);
    const logged = fs.readFileSync(logPath, 'utf8');
    assert.match(logged, /python find --managed-python --no-project 3\.12/u);
    assert.doesNotMatch(logged, /inherited-venv-leaked|managed-python-flag-missing/u);
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

test('Ollama detection uses API capabilities to separate chat models from embeddings', async () => {
  let requestedUrl = '';
  const result = await checkOllama({
    executableFinder: () => '/usr/bin/ollama',
    fetchImpl: async (url) => {
      requestedUrl = url;
      return {
        ok: true,
        json: async () => ({
          models: [
            { name: 'nomic-embed-text:latest', capabilities: ['embedding'] },
            { name: 'qwen3.5:4b', capabilities: ['completion', 'vision', 'tools', 'thinking'] },
            { name: 'llama3.2:3b' },
          ],
        }),
      };
    },
  });
  assert.equal(requestedUrl, 'http://127.0.0.1:11434/api/tags');
  assert.deepEqual(result, {
    installed: true,
    running: true,
    models: ['nomic-embed-text:latest', 'qwen3.5:4b', 'llama3.2:3b'],
    chatModels: ['qwen3.5:4b', 'llama3.2:3b'],
  });
});

test('Ollama API is authoritative when the CLI binary is missing from PATH', async () => {
  const result = await checkOllama({
    executableFinder: () => null,
    fetchImpl: async () => ({
      ok: true,
      json: async () => ({ models: [{ name: 'qwen3.5:4b', capabilities: ['completion', 'tools'] }] }),
    }),
  });
  assert.deepEqual(result, {
    installed: true,
    running: true,
    models: ['qwen3.5:4b'],
    chatModels: ['qwen3.5:4b'],
  });
});

test('Ollama timeouts are reported as optional runtime unavailability, not thrown', async () => {
  const result = await checkOllama({
    executableFinder: () => '/usr/bin/ollama',
    fetchImpl: async () => { throw new Error('timeout'); },
  });
  assert.equal(result.installed, true);
  assert.equal(result.running, false);
  assert.deepEqual(result.models, []);
  assert.deepEqual(result.chatModels, []);
  assert.match(result.detail, /timeout/u);
});

test('missing Ollama binary and unreachable local API are treated as optional', async () => {
  const result = await checkOllama({
    executableFinder: () => null,
    fetchImpl: async () => { throw new Error('connection refused'); },
  });
  assert.deepEqual(result, {
    installed: false,
    running: false,
    models: [],
    chatModels: [],
    detail: 'connection refused',
  });
});

test('the npm package exposes a collision-safe shadow-gateway executable', () => {
  const packageJson = JSON.parse(fs.readFileSync(path.resolve('package.json'), 'utf8'));
  assert.deepEqual(packageJson.bin, { 'shadow-gateway': 'bin/shadow.js', 'shadow-repository': 'bin/repository.js', 'shadow-feedback': 'bin/feedback.js', 'shadow-help': 'bin/help.js' });
});

test('doctor diagnoses a missing install without bootstrapping or creating files', { skip: process.platform === 'win32' }, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-doctor-cli-'));
  const installDir = path.join(root, 'not-installed');
  try {
    const result = spawnSync(process.execPath, [path.resolve('bin/shadow.js'), 'doctor'], {
      encoding: 'utf8', env: { ...process.env, SHADOW_HOME: installDir }, timeout: 12000,
    });
    assert.equal(result.status, 1, result.stderr);
    assert.match(result.stdout + result.stderr, /CLI runtime manifest: PROBLEM/u);
    assert.equal(fs.existsSync(installDir), false, 'doctor must not create even update-cache files');
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});

test('the CLI provides help without trying to bootstrap Python', () => {
  const script = path.resolve('bin/shadow.js');
  const result = spawnSync(process.execPath, [script, '--help'], { encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /npx shadow-gateway/);
  assert.match(result.stdout, /shadow-gateway start/);
  assert.match(result.stdout, /shadow-gateway doctor/);
  assert.match(result.stdout, /shadow-gateway web-shadow/);
  assert.match(result.stdout, /127\.0\.0\.1 only/u);
});


test('status falls back to local aliases when LiteLLM DB-less auth blocks model discovery', async () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-status-db-less-'));
  const originalFetch = globalThis.fetch;
  const messages = [];
  const originalWarn = console.warn;
  const originalLog = console.log;
  try {
    fs.mkdirSync(path.join(installDir, 'config'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.env'), 'LITELLM_MASTER_KEY=test-key\n');
    fs.writeFileSync(path.join(installDir, 'config', 'shadow.yaml'), [
      'model_list:',
      '  - model_name: shadow-local',
      '    litellm_params: { model: ollama_chat/test }',
      '  - model_name: shadow-auto',
      '    litellm_params: { model: ollama_chat/test }',
      '  - model_name: shadow-custom-demo',
      '    litellm_params: { model: openai/test }',
    ].join('\n'));
    globalThis.fetch = async (url) => url.endsWith('/health/liveliness')
      ? { ok: true, status: 200 }
      : { ok: false, status: 400, json: async () => ({ error: { type: 'no_db_connection' } }) };
    console.warn = (...args) => messages.push(args.join(' '));
    console.log = (...args) => messages.push(args.join(' '));
    assert.deepEqual(getConfiguredAliases(installDir), ['shadow-local', 'shadow-auto', 'shadow-custom-demo']);
    const result = await showStatus(installDir);
    assert.equal(result, 0);
  } finally {
    globalThis.fetch = originalFetch;
    console.warn = originalWarn;
    console.log = originalLog;
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});


test('Python runtime is hash-locked and included in the npm package', () => {
  const packageJson = JSON.parse(fs.readFileSync(path.resolve('package.json'), 'utf8'));
  const lock = fs.readFileSync(path.resolve('requirements.lock'), 'utf8');
  assert.ok(packageJson.files.includes('requirements.lock'));
  assert.ok(RUNTIME_FILES.includes('requirements.lock'));
  assert.ok(packageJson.files.includes('requirements-audio.txt'));
  assert.ok(packageJson.files.includes('requirements-audio.lock'));
  assert.ok(RUNTIME_FILES.includes('requirements-audio.txt'));
  assert.ok(RUNTIME_FILES.includes('requirements-audio.lock'));
  assert.match(lock, /^litellm==1\.111\.0/mu);
  assert.match(lock, /^pyyaml==6\.0\.4/mu);
  assert.match(lock, /--hash=sha256:/u);
});

test('package manifest and lockfile expose identical npm command shims', () => {
  const packageJson = JSON.parse(fs.readFileSync(path.resolve('package.json'), 'utf8'));
  const lock = JSON.parse(fs.readFileSync(path.resolve('package-lock.json'), 'utf8'));
  assert.deepEqual(lock.packages[''].bin, packageJson.bin);
});

test('npm package includes the local web-shadow static assets', () => {
  const packageJson = JSON.parse(fs.readFileSync(path.resolve('package.json'), 'utf8'));
  assert.ok(packageJson.files.includes('web-shadow/**'));
  assert.equal(fs.existsSync(path.resolve('web-shadow/styles.css')), true);
});

test('npm package includes bilingual versioned release notes', () => {
  const packageJson = JSON.parse(fs.readFileSync(path.resolve('package.json'), 'utf8'));
  assert.ok(packageJson.files.includes('docs/releases-*.md'));
  assert.ok(packageJson.files.includes('docs/pt-BR/releases-*.md'));
  assert.equal(fs.existsSync(path.resolve('docs/releases-0.3.0.md')), true);
  assert.equal(fs.existsSync(path.resolve('docs/pt-BR/releases-0.3.0.md')), true);
});

test('npm package includes the Inflection Pi provider setup guide', () => {
  const packageJson = JSON.parse(fs.readFileSync(path.resolve('package.json'), 'utf8'));
  assert.ok(packageJson.files.includes('docs/inflection-pi-provider.md'));
  assert.equal(fs.existsSync(path.resolve('docs/inflection-pi-provider.md')), true);
});

test('npm package exposes dedicated repository and feedback commands', () => {
  const packageJson = JSON.parse(fs.readFileSync(path.resolve('package.json'), 'utf8'));
  assert.equal(packageJson.bin['shadow-repository'], 'bin/repository.js');
  assert.equal(packageJson.bin['shadow-feedback'], 'bin/feedback.js');
  for (const file of ['bin/repository.js', 'bin/feedback.js']) assert.equal(fs.existsSync(path.resolve(file)), true);
});

test('CLI help documents the clean reinstall command', () => {
  const result = spawnSync(process.execPath, ['bin/shadow.js', '--help'], { encoding: 'utf8' });
  assert.equal(result.status, 0);
  assert.match(result.stdout, /shadow-gateway reinstall/u);
  assert.match(result.stdout, /preserve credentials/u);
  assert.match(result.stdout, /provider catalog, activation status and custom providers/u);
});

test('CLI help documents repository and feedback commands', () => {
  const result = spawnSync(process.execPath, [path.resolve('bin/shadow.js'), '--help'], { encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /shadow-repository/u);
  assert.match(result.stdout, /shadow-feedback/u);
});


test('global update command installs the new CLI and runtime, and rolls both back on runtime failure', {
  skip: process.platform !== 'linux',
}, async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-update-command-e2e-'));
  const tools = path.join(root, 'tools');
  const oldPackage = path.join(root, 'old-package');
  const newPackage = path.join(root, 'new-package');
  fs.mkdirSync(tools, { recursive: true });

  const makePackage = (packageRoot, version) => {
    fs.mkdirSync(packageRoot, { recursive: true });
    for (const relative of RUNTIME_FILES) {
      const source = path.resolve(relative);
      const destination = path.join(packageRoot, relative);
      fs.mkdirSync(path.dirname(destination), { recursive: true });
      fs.copyFileSync(source, destination);
    }
    fs.writeFileSync(path.join(packageRoot, 'package.json'), JSON.stringify({
      name: 'shadow-gateway', version,
    }) + '\n');
  };
  makePackage(oldPackage, '0.1.8');
  makePackage(newPackage, '0.2.0');

  const npmScript = [
    '#!/bin/sh',
    'set -eu',
    'printf "%s\\n" "$*" >> "$SHADOW_TEST_NPM_LOG"',
    'if [ "$1" = "install" ] && [ "$2" = "--global" ]; then',
    '  case "$3" in',
    '    shadow-gateway@latest) src="$SHADOW_TEST_NEW_PACKAGE" ;;',
    '    shadow-gateway@*) src="$SHADOW_TEST_OLD_PACKAGE" ;;',
    '    *) echo "unexpected npm package spec" >&2; exit 90 ;;',
    '  esac',
    '  dest="$SHADOW_TEST_GLOBAL_ROOT/shadow-gateway"',
    '  rm -rf "$dest"',
    '  mkdir -p "$dest"',
    '  cp -a "$src/." "$dest/"',
    '  exit 0',
    'fi',
    'if [ "$1" = "root" ] && [ "$2" = "--global" ]; then',
    '  printf "%s\\n" "$SHADOW_TEST_GLOBAL_ROOT"',
    '  exit 0',
    'fi',
    'echo "unexpected npm command" >&2',
    'exit 91',
  ].join('\n') + '\n';
  const fakeUv = [
    '#!/bin/sh',
    'set -eu',
    'if [ "$1" = "python" ] && [ "$2" = "find" ]; then',
    '  printf "%s\\n" "$SHADOW_TEST_FAKE_PYTHON"',
    '  exit 0',
    'fi',
    'echo "unexpected fake uv call" >&2',
    'exit 92',
  ].join('\n') + '\n';
  const fakePython = [
    '#!/bin/sh',
    'set -eu',
    'if [ "$1" = "-c" ]; then exit 0; fi',
    'script="$1"',
    'action="$2"',
    'if [ "$action" = "setup" ]; then',
    '  runtime="$(dirname "$(dirname "$script")")"',
    '  mkdir -p "$runtime/.venv/bin"',
    '  printf "#!/bin/sh\\nexit 0\\n" > "$runtime/.venv/bin/python"',
    '  chmod 700 "$runtime/.venv/bin/python"',
    '  if [ "$SHADOW_TEST_SETUP_FAIL" = "1" ]; then',
    '    printf "partial\\n" > "$runtime/.venv/partial"',
    '    exit 44',
    '  fi',
    '  exit 0',
    'fi',
    'echo "unexpected fake python call" >&2',
    'exit 93',
  ].join('\n') + '\n';

  fs.writeFileSync(path.join(tools, 'npm'), npmScript, { mode: 0o755 });
  const fakePythonPath = path.join(tools, 'fake-python');
  fs.writeFileSync(fakePythonPath, fakePython, { mode: 0o755 });

  const envKeys = [
    'HOME', 'PATH', 'SHADOW_HOME', 'SHADOW_TEST_GLOBAL_ROOT',
    'SHADOW_TEST_NEW_PACKAGE', 'SHADOW_TEST_OLD_PACKAGE',
    'SHADOW_TEST_NPM_LOG', 'SHADOW_TEST_FAKE_PYTHON', 'SHADOW_TEST_SETUP_FAIL',
  ];
  const savedEnv = new Map(envKeys.map((key) => [key, process.env[key]]));

  const runScenario = async (name, shouldFail) => {
    const scenarioRoot = path.join(root, name);
    const installDir = path.join(scenarioRoot, '.shadow');
    const globalRoot = path.join(scenarioRoot, 'global', 'node_modules');
    const home = path.join(scenarioRoot, 'home');
    const npmLog = path.join(scenarioRoot, 'npm.log');
    fs.mkdirSync(installDir, { recursive: true });
    fs.mkdirSync(globalRoot, { recursive: true });
    fs.mkdirSync(home, { recursive: true });
    copyRuntime(oldPackage, installDir, '0.1.8');

    const uvPath = path.join(installDir, 'bin', 'uv');
    fs.mkdirSync(path.dirname(uvPath), { recursive: true });
    fs.writeFileSync(uvPath, fakeUv, { mode: 0o700 });
    const previousPython = getPythonVenvPath(installDir);
    fs.mkdirSync(path.dirname(previousPython), { recursive: true });
    fs.writeFileSync(previousPython, '#!/bin/sh\nexit 0\n', { mode: 0o700 });
    fs.mkdirSync(path.join(installDir, 'config'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.env'), 'PRIVATE_TEST_KEY=keep-private\n', { mode: 0o600 });
    fs.writeFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'model_list: []\n', { mode: 0o600 });
    fs.writeFileSync(path.join(installDir, 'config', 'providers.local.yaml'), 'providers: []\n', { mode: 0o600 });
    fs.writeFileSync(path.join(installDir, 'user-data.db'), 'keep-user-data');
    fs.mkdirSync(path.join(installDir, '.cache'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.cache', 'npm-update-check.json'), JSON.stringify({
      checkedAt: Date.now(), latestVersion: null,
    }));

    Object.assign(process.env, {
      HOME: home,
      PATH: tools + path.delimiter + savedEnv.get('PATH'),
      SHADOW_HOME: installDir,
      SHADOW_TEST_GLOBAL_ROOT: globalRoot,
      SHADOW_TEST_NEW_PACKAGE: newPackage,
      SHADOW_TEST_OLD_PACKAGE: oldPackage,
      SHADOW_TEST_NPM_LOG: npmLog,
      SHADOW_TEST_FAKE_PYTHON: fakePythonPath,
      SHADOW_TEST_SETUP_FAIL: shouldFail ? '1' : '0',
    });

    if (shouldFail) {
      await assert.rejects(
        runCli(['update'], { packageVersion: '0.1.8' }),
        /Update failed\. The previous working Shadow runtime was restored/u,
      );
    } else {
      assert.equal(await runCli(['update'], { packageVersion: '0.1.8' }), 0);
    }

    const installedManifest = JSON.parse(fs.readFileSync(path.join(installDir, '.shadow-cli.json'), 'utf8'));
    const globalManifest = JSON.parse(fs.readFileSync(path.join(globalRoot, 'shadow-gateway', 'package.json'), 'utf8'));
    assert.equal(installedManifest.packageVersion, shouldFail ? '0.1.8' : '0.2.0');
    assert.equal(globalManifest.version, shouldFail ? '0.1.8' : '0.2.0');
    assert.equal(fs.readFileSync(path.join(installDir, '.env'), 'utf8'), 'PRIVATE_TEST_KEY=keep-private\n');
    assert.equal(fs.readFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'utf8'), 'model_list: []\n');
    assert.equal(fs.readFileSync(path.join(installDir, 'config', 'providers.local.yaml'), 'utf8'), 'providers: []\n');
    assert.equal(fs.readFileSync(path.join(installDir, 'user-data.db'), 'utf8'), 'keep-user-data');
    assert.equal(fs.existsSync(path.join(installDir, '.shadow-rollback')), false);
    assert.equal(fs.existsSync(path.join(installDir, '.shadow-install-state.json')), false);
    assert.equal(fs.existsSync(path.join(installDir, '.shadow-install.lock')), false);
    if (shouldFail) {
      assert.equal(fs.readFileSync(previousPython, 'utf8'), '#!/bin/sh\nexit 0\n');
      assert.equal(fs.existsSync(path.join(installDir, '.venv', 'partial')), false);
      assert.deepEqual(fs.readFileSync(npmLog, 'utf8').trim().split(/\r?\n/u), [
        'install --global shadow-gateway@latest',
        'root --global',
        'install --global shadow-gateway@0.1.8',
      ]);
    } else {
      assert.equal(fs.readFileSync(previousPython, 'utf8'), '#!/bin/sh\nexit 0\n');
      assert.deepEqual(fs.readFileSync(npmLog, 'utf8').trim().split(/\r?\n/u), [
        'install --global shadow-gateway@latest',
        'root --global',
      ]);
    }
  };

  try {
    await runScenario('success', false);
    await runScenario('failure', true);
  } finally {
    for (const key of envKeys) {
      const previous = savedEnv.get(key);
      if (previous === undefined) delete process.env[key];
      else process.env[key] = previous;
    }
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('version comparison detects newer npm releases', () => {
  assert.equal(compareVersions('0.1.7', '0.1.8'), 1);
  assert.equal(compareVersions('0.1.8', '0.1.7'), -1);
  assert.equal(compareVersions('0.1.7', '0.1.7'), 0);
  assert.equal(compareVersions('invalid', '0.1.8'), 0);
});

test('update check caches registry metadata and returns only newer versions', async () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-update-check-'));
  let requests = 0;
  try {
    const fetchImpl = async () => { requests += 1; return { ok: true, json: async () => ({ version: '0.1.8' }) }; };
    assert.equal(await checkForCliUpdate('0.1.7', { installDir, fetchImpl, now: 100000 }), '0.1.8');
    assert.equal(await checkForCliUpdate('0.1.7', { installDir, fetchImpl, now: 100001 }), '0.1.8');
    assert.equal(requests, 1);
    assert.equal(await checkForCliUpdate('0.1.8', { installDir, fetchImpl, now: 100002 }), null);
  } finally { fs.rmSync(installDir, { recursive: true, force: true }); }
});

test('update check fails silently when registry is unavailable', async () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-update-offline-'));
  try {
    assert.equal(await checkForCliUpdate('0.1.7', { installDir, fetchImpl: async () => { throw new Error('offline'); } }), null);
  } finally { fs.rmSync(installDir, { recursive: true, force: true }); }
});

test('offline update checks are throttled for one hour', async () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-update-throttle-'));
  let requests = 0;
  try {
    const fetchImpl = async () => { requests += 1; throw new Error('offline'); };
    assert.equal(await checkForCliUpdate('0.1.7', { installDir, fetchImpl, now: 100000 }), null);
    assert.equal(await checkForCliUpdate('0.1.7', { installDir, fetchImpl, now: 100001 }), null);
    assert.equal(requests, 1);
  } finally { fs.rmSync(installDir, { recursive: true, force: true }); }
});


test('dedicated community commands display update notices and open their own URLs', { skip: process.platform !== 'linux' }, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-community-cli-'));
  const home = path.join(root, 'home');
  const bin = path.join(root, 'bin');
  const cache = path.join(home, '.cache');
  const urls = path.join(root, 'opened-urls.txt');
  fs.mkdirSync(cache, { recursive: true });
  fs.mkdirSync(bin, { recursive: true });
  try {
    fs.writeFileSync(path.join(cache, 'npm-update-check.json'), JSON.stringify({ checkedAt: Date.now(), latestVersion: '999.0.0' }));
    const opener = process.platform === 'darwin' ? 'open' : 'xdg-open';
    fs.writeFileSync(path.join(bin, opener), '#!/bin/sh\nprintf "%s\\n" "$1" >> "$SHADOW_CAPTURED_URLS"\n', { mode: 0o755 });
    const env = { ...process.env, SHADOW_HOME: home, SHADOW_CAPTURED_URLS: urls, PATH: bin + path.delimiter + process.env.PATH };
    const installedVersion = JSON.parse(fs.readFileSync(path.resolve('package.json'), 'utf8')).version;
    for (const [file, expectedUrl] of [
      ['repository.js', 'https://github.com/Ninja7z/shadow'],
      ['feedback.js', 'https://github.com/Ninja7z/shadow/issues/new/choose'],
    ]) {
      const result = spawnSync(process.execPath, [path.resolve('bin', file)], { encoding: 'utf8', env, timeout: 5000 });
      assert.equal(result.status, 0, result.stderr);
      assert.ok((result.stdout + result.stderr).includes(`A new Shadow CLI version is available: 999.0.0 (you have ${installedVersion}).`));
      const opened = fs.readFileSync(urls, 'utf8').trim().split(/\r?\n/u);
      assert.equal(opened.at(-1), expectedUrl);
    }
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});


test('dedicated community wrappers pass package version into the update checker', () => {
  for (const [file, command] of [['bin/repository.js', 'repository'], ['bin/feedback.js', 'feedback']]) {
    const source = fs.readFileSync(path.resolve(file), 'utf8');
    assert.match(source, /createRequire\(import\.meta\.url\)/u);
    assert.ok(source.includes("const { version } = require('../package.json');"));
    assert.ok(source.includes(`runCli(['${command}'], { packageVersion: version })`));
  }
});


test('community subcommands route to the repository and feedback destinations', () => {
  const source = fs.readFileSync(path.resolve('src/installer.js'), 'utf8');
  assert.ok(source.includes("const GITHUB_REPO = 'https://github.com/Ninja7z/shadow';"));
  assert.ok(source.includes("const ISSUES_URL = GITHUB_REPO + '/issues/new/choose';"));
  assert.ok(source.includes("openExternal(GITHUB_REPO)"));
  assert.ok(source.includes("openExternal(ISSUES_URL)"));
});


test('shadow-help is a dedicated executable and prints bilingual explanations for every CLI command', () => {
  const packageJson = JSON.parse(fs.readFileSync(path.resolve('package.json'), 'utf8'));
  assert.equal(packageJson.bin['shadow-help'], 'bin/help.js');
  assert.equal(fs.existsSync(path.resolve('bin/help.js')), true);
  const result = spawnSync(process.execPath, ['bin/help.js'], { encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  for (const command of [
    'shadow-help', 'shadow-gateway setup', 'shadow-gateway onboard', 'shadow-gateway start',
    'shadow-gateway status', 'shadow-gateway doctor', 'shadow-gateway web-shadow',
    'shadow-gateway provider list', 'shadow-gateway provider add',
    'shadow-gateway provider refresh', 'shadow-gateway clients',
    'shadow-gateway update', 'shadow-gateway reinstall',
    'shadow-repository', 'shadow-feedback',
  ]) assert.match(result.stdout, new RegExp(command.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'u'));
  assert.match(result.stdout, /EN:/u);
  assert.match(result.stdout, /PT:/u);
  assert.match(result.stdout, /preserve credentials/u);
  assert.match(result.stdout, /provider catalog, activation status and custom providers/u);
});


test('runtime update rollback restores the previous runtime generation and keeps private user files', () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-rollback-'));
  const packageRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-rollback-package-'));
  try {
    for (const relative of RUNTIME_FILES) {
      const source = path.join(packageRoot, relative);
      fs.mkdirSync(path.dirname(source), { recursive: true });
      fs.writeFileSync(source, 'v1:' + relative);
    }
    copyRuntime(packageRoot, installDir, '0.1.0');
    const removedInOldGeneration = 'docs/client-integrations.md';
    fs.rmSync(path.join(installDir, removedInOldGeneration));
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'previous-python'), 'old environment');
    fs.mkdirSync(path.join(installDir, 'bin'), { recursive: true });
    fs.writeFileSync(path.join(installDir, 'bin', 'uv'), 'previous uv');
    fs.writeFileSync(path.join(installDir, '.env'), 'API_KEY=keep-private');
    fs.writeFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'local: true');

    createRuntimeBackup(installDir, '0.1.0', '0.2.0');
    assert.equal(fs.existsSync(path.join(installDir, '.venv')), false);
    for (const relative of RUNTIME_FILES) {
      fs.writeFileSync(path.join(packageRoot, relative), 'v2:' + relative);
    }
    copyRuntime(packageRoot, installDir, '0.2.0');
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'new-python'), 'new environment');

    const recovered = recoverInterruptedInstall(installDir);
    assert.deepEqual(recovered, { recovered: true, rolledBack: true });
    assert.equal(fs.readFileSync(path.join(installDir, 'scripts/shadow.py'), 'utf8'), 'v1:scripts/shadow.py');
    assert.equal(fs.existsSync(path.join(installDir, removedInOldGeneration)), false);
    assert.equal(JSON.parse(fs.readFileSync(path.join(installDir, '.shadow-cli.json'), 'utf8')).packageVersion, '0.1.0');
    assert.equal(fs.readFileSync(path.join(installDir, '.venv', 'bin', 'previous-python'), 'utf8'), 'old environment');
    assert.equal(fs.existsSync(path.join(installDir, '.venv', 'bin', 'new-python')), false);
    assert.equal(fs.readFileSync(path.join(installDir, 'bin', 'uv'), 'utf8'), 'previous uv');
    assert.equal(fs.readFileSync(path.join(installDir, '.env'), 'utf8'), 'API_KEY=keep-private');
    assert.equal(fs.readFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'utf8'), 'local: true');
    assert.equal(fs.existsSync(path.join(installDir, '.shadow-rollback')), false);
    assert.equal(fs.existsSync(path.join(installDir, '.shadow-install-state.json')), false);
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
    fs.rmSync(packageRoot, { recursive: true, force: true });
  }
});

test('install lock refuses a symlinked lock file without reading or changing its target', {
  skip: process.platform === 'win32',
}, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-lock-symlink-'));
  const installDir = path.join(root, 'install');
  const outside = path.join(root, 'outside-lock.json');
  try {
    fs.mkdirSync(installDir, { recursive: true });
    fs.writeFileSync(outside, JSON.stringify({ pid: 1, hostname: os.hostname(), startedAt: 'external' }));
    fs.symlinkSync(outside, path.join(installDir, '.shadow-install.lock'));

    assert.throws(() => acquireInstallLock(installDir), /symbolic link/u);
    assert.equal(fs.readFileSync(outside, 'utf8'), JSON.stringify({ pid: 1, hostname: os.hostname(), startedAt: 'external' }));
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('install lock blocks concurrent operations and releases cleanly', () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-lock-'));
  try {
    const release = acquireInstallLock(installDir);
    assert.throws(() => acquireInstallLock(installDir), /already running/u);
    release();
    const releaseAgain = acquireInstallLock(installDir);
    releaseAgain();
    assert.equal(fs.existsSync(path.join(installDir, '.shadow-install.lock')), false);
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
  }
});

test('recovery restores the previous venv if the process stops while preparing the rollback generation', () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-rollback-prep-'));
  try {
    const tempBackup = path.join(installDir, '.shadow-rollback.tmp');
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'python'), 'previous environment');
    fs.mkdirSync(tempBackup, { recursive: true });
    fs.writeFileSync(path.join(tempBackup, 'backup.json'), JSON.stringify({ previousVersion: '0.1.0', packageVersion: '0.2.0', existingFiles: [], hadManifest: false, hadVenv: true }));
    fs.renameSync(path.join(installDir, '.venv'), path.join(tempBackup, '.venv'));
    const recovered = recoverInterruptedInstall(installDir);
    assert.deepEqual(recovered, { recovered: false, rolledBack: false });
    assert.equal(fs.readFileSync(path.join(installDir, '.venv', 'bin', 'python'), 'utf8'), 'previous environment');
    assert.equal(fs.existsSync(tempBackup), false);
  } finally { fs.rmSync(installDir, { recursive: true, force: true }); }
});

test('install lock reclaims a dead same-host process but does not steal an unreadable lock', () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-lock-stale-'));
  const lockPath = path.join(installDir, '.shadow-install.lock');
  try {
    fs.writeFileSync(lockPath, JSON.stringify({ pid: 2147483647, hostname: os.hostname(), startedAt: 'old' }));
    const release = acquireInstallLock(installDir);
    release();
    fs.writeFileSync(lockPath, 'not-json');
    assert.throws(() => acquireInstallLock(installDir), /Lock retained/u);
  } finally { fs.rmSync(installDir, { recursive: true, force: true }); }
});

test('committed update marker prevents recovery from restoring a partially cleaned backup', () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-commit-cleanup-'));
  try {
    fs.mkdirSync(path.join(installDir, '.shadow-rollback'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.shadow-rollback', 'partial'), 'already being cleaned');
    fs.writeFileSync(path.join(installDir, '.shadow-cli.json'), JSON.stringify({ packageVersion: '0.2.0' }));
    fs.writeFileSync(path.join(installDir, '.shadow-install-state.json'), JSON.stringify({ status: 'committed', packageVersion: '0.2.0' }));
    const recovered = recoverInterruptedInstall(installDir);
    assert.deepEqual(recovered, { recovered: true, rolledBack: false });
    assert.equal(JSON.parse(fs.readFileSync(path.join(installDir, '.shadow-cli.json'), 'utf8')).packageVersion, '0.2.0');
    assert.equal(fs.existsSync(path.join(installDir, '.shadow-rollback')), false);
    assert.equal(fs.existsSync(path.join(installDir, '.shadow-install-state.json')), false);
  } finally { fs.rmSync(installDir, { recursive: true, force: true }); }
});


test('process termination during rollback restoration is idempotently recoverable', () => {
  const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-kill-rollback-'));
  const oldPackage = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-kill-rollback-old-'));
  const newPackage = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-kill-rollback-new-'));
  const childScript = String.raw`
    import fs from 'node:fs';
    import path from 'node:path';
    import {
      acquireInstallLock, createRuntimeBackup, copyRuntime, restoreRuntimeBackup, RUNTIME_FILES,
    } from './src/installer.js';

    const [installDir, packageRoot] = process.argv.slice(1);
    acquireInstallLock(installDir);
    createRuntimeBackup(installDir, '0.1.0', '0.2.0');
    copyRuntime(packageRoot, installDir, '0.2.0');
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'python'), 'new-python');
    restoreRuntimeBackup(installDir, {
      onRestoreStep: (kind, relative) => {
        if (kind === 'runtime-file' && relative === RUNTIME_FILES[0]) {
          process.stdout.write('INTENTIONAL_TERMINATION:rollback-mid-restore\\n');
          process.kill(process.pid, 'SIGKILL');
          process.exit(137);
        }
      },
    });
    process.exit(98);
  `;

  try {
    for (const relative of RUNTIME_FILES) {
      for (const [root, version] of [[oldPackage, 'v1'], [newPackage, 'v2']]) {
        const file = path.join(root, relative);
        fs.mkdirSync(path.dirname(file), { recursive: true });
        fs.writeFileSync(file, version + ':' + relative);
      }
    }
    copyRuntime(oldPackage, installDir, '0.1.0');
    fs.mkdirSync(path.join(installDir, '.venv', 'bin'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.venv', 'bin', 'python'), 'previous-python');
    fs.mkdirSync(path.join(installDir, 'config'), { recursive: true });
    fs.writeFileSync(path.join(installDir, '.env'), 'PRIVATE_TOKEN=keep-this');
    fs.writeFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'local: preserve');

    const crashed = spawnSync(process.execPath, [
      '--input-type=module', '-e', childScript, installDir, newPackage,
    ], { cwd: path.resolve('.'), encoding: 'utf8', timeout: 10000 });
    assert.equal(crashed.error, undefined, 'rollback child must not time out');
    assert.ok(
      crashed.stdout.includes('INTENTIONAL_TERMINATION:rollback-mid-restore'),
      'rollback child must reach the mid-restore interruption checkpoint',
    );

    const release = acquireInstallLock(installDir);
    let recovered;
    try {
      recovered = recoverInterruptedInstall(installDir);
    } finally {
      release();
    }
    assert.deepEqual(recovered, { recovered: true, rolledBack: true });
    assert.equal(fs.readFileSync(path.join(installDir, 'scripts/shadow.py'), 'utf8'), 'v1:scripts/shadow.py');
    assert.equal(fs.readFileSync(path.join(installDir, '.venv', 'bin', 'python'), 'utf8'), 'previous-python');
    assert.equal(fs.readFileSync(path.join(installDir, '.env'), 'utf8'), 'PRIVATE_TOKEN=keep-this');
    assert.equal(fs.readFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'utf8'), 'local: preserve');
    assert.equal(fs.existsSync(path.join(installDir, '.shadow-rollback')), false);
    assert.equal(fs.existsSync(path.join(installDir, '.shadow-install-state.json')), false);
    assert.equal(fs.existsSync(path.join(installDir, '.shadow-install.lock')), false);
  } finally {
    fs.rmSync(installDir, { recursive: true, force: true });
    fs.rmSync(oldPackage, { recursive: true, force: true });
    fs.rmSync(newPackage, { recursive: true, force: true });
  }
});


test('installer orchestration recovers after real child-process termination at runtime phase hooks', async () => {
  const phases = [
    'during_backup_file',
    'during_backup_venv_move',
    'after_backup',
    'during_runtime_sync',
    'after_runtime_sync',
    'after_uv_bootstrap',
    'after_python_provision',
    'after_managed_reset',
    'after_venv_create',
    'after_dependencies',
    'after_import_validation',
    'after_commit',
  ];
  const childScript = String.raw`
    import fs from 'node:fs';
    import path from 'node:path';
    import {
      acquireInstallLock, __test__, RUNTIME_FILES,
    } from './src/installer.js';

    const [installDir, packageRoot, targetPhase] = process.argv.slice(1);
    const release = acquireInstallLock(installDir);
    const phase = (name) => {
      if (name !== targetPhase) return;
      process.stdout.write('INSTALLER_CHECKPOINT:' + name + '\\n');
      process.kill(process.pid, 'SIGKILL');
      process.exit(137);
    };

    const hooks = {
      onPhase: phase,
      onBackupFileCopied: (relative) => {
        if (relative === RUNTIME_FILES[0]) phase('during_backup_file');
      },
      onRuntimeFileCopied: (relative) => {
        if (relative === RUNTIME_FILES[0]) phase('during_runtime_sync');
      },
      ensureUv: async (root) => {
        const uv = path.join(root, 'bin', 'uv');
        fs.mkdirSync(path.dirname(uv), { recursive: true });
        fs.writeFileSync(uv, 'uv-v2');
        return { path: uv, installed: true };
      },
      ensurePython: async () => path.join(installDir, 'test-managed-python'),
      isRuntimeHealthy: async (venvPython) =>
        fs.existsSync(path.resolve(path.dirname(venvPython), '..', 'import-health.ok')),
      run: async (_python, args) => {
        if (args.at(-1) !== 'setup') throw new Error('Unexpected child runtime command in test fixture');
        const venv = path.join(installDir, '.venv');
        const pythonDir = process.platform === 'win32' ? 'Scripts' : 'bin';
        const pythonName = process.platform === 'win32' ? 'python.exe' : 'python';
        const venvPython = path.join(venv, pythonDir, pythonName);
        fs.mkdirSync(path.dirname(venvPython), { recursive: true });
        fs.writeFileSync(venvPython, 'new-python');
        phase('after_venv_create');
        fs.mkdirSync(path.join(venv, 'site-packages', 'litellm'), { recursive: true });
        fs.writeFileSync(path.join(venv, 'site-packages', 'litellm', '__init__.py'), 'installed');
        phase('after_dependencies');
        fs.writeFileSync(path.join(venv, 'import-health.ok'), 'imports-ok');
      },
    };

    await __test__.installCoreDependenciesLocked(installDir, packageRoot, '0.2.0', {
      quiet: true,
      hooks,
    });
    release();
    process.exit(98);
  `;

  for (const targetPhase of phases) {
    const installDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-installer-orchestration-'));
    const oldPackage = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-installer-old-package-'));
    const newPackage = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-installer-new-package-'));
    try {
      for (const relative of RUNTIME_FILES) {
        for (const [root, version] of [[oldPackage, 'v1'], [newPackage, 'v2']]) {
          const file = path.join(root, relative);
          fs.mkdirSync(path.dirname(file), { recursive: true });
          fs.writeFileSync(file, version + ':' + relative);
        }
      }
      copyRuntime(oldPackage, installDir, '0.1.0');
      const previousPython = getPythonVenvPath(installDir);
      fs.mkdirSync(path.dirname(previousPython), { recursive: true });
      fs.writeFileSync(previousPython, 'previous-python');
      fs.mkdirSync(path.join(installDir, 'bin'), { recursive: true });
      fs.writeFileSync(path.join(installDir, 'bin', 'uv'), 'uv-v1');
      fs.mkdirSync(path.join(installDir, 'config'), { recursive: true });
      fs.writeFileSync(path.join(installDir, '.env'), 'PRIVATE_TOKEN=preserve');
      fs.writeFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'local: keep');
      fs.writeFileSync(path.join(installDir, 'config', 'providers.local.yaml'), 'providers: []');
      fs.writeFileSync(path.join(installDir, 'user-data.db'), 'do-not-delete');

      const crashed = spawnSync(process.execPath, [
        '--input-type=module', '-e', childScript, installDir, newPackage, targetPhase,
      ], { cwd: path.resolve('.'), encoding: 'utf8', timeout: 10000 });
      assert.equal(crashed.error, undefined, targetPhase + ': child must not time out');
      assert.ok(
        crashed.stdout.includes('INSTALLER_CHECKPOINT:' + targetPhase),
        targetPhase + ': actual installer orchestration did not reach the checkpoint. stdout=' +
          crashed.stdout + ' stderr=' + crashed.stderr,
      );

      const release = acquireInstallLock(installDir);
      let recovered;
      try {
        recovered = recoverInterruptedInstall(installDir);
      } finally {
        release();
      }

      const committed = targetPhase === 'after_commit';
      const backupPreparationInterrupted = targetPhase.startsWith('during_backup_');
      assert.deepEqual(
        recovered,
        backupPreparationInterrupted
          ? { recovered: false, rolledBack: false }
          : { recovered: true, rolledBack: !committed },
        targetPhase,
      );
      assert.equal(
        JSON.parse(fs.readFileSync(path.join(installDir, '.shadow-cli.json'), 'utf8')).packageVersion,
        committed ? '0.2.0' : '0.1.0',
        targetPhase,
      );
      assert.equal(
        fs.readFileSync(path.join(installDir, 'scripts/shadow.py'), 'utf8'),
        (committed ? 'v2:' : 'v1:') + 'scripts/shadow.py',
        targetPhase,
      );
      assert.equal(fs.readFileSync(path.join(installDir, '.env'), 'utf8'), 'PRIVATE_TOKEN=preserve', targetPhase);
      assert.equal(fs.readFileSync(path.join(installDir, 'config', 'shadow.yaml'), 'utf8'), 'local: keep', targetPhase);
      assert.equal(fs.readFileSync(path.join(installDir, 'config', 'providers.local.yaml'), 'utf8'), 'providers: []', targetPhase);
      assert.equal(fs.readFileSync(path.join(installDir, 'user-data.db'), 'utf8'), 'do-not-delete', targetPhase);
      assert.equal(fs.existsSync(path.join(installDir, '.shadow-install.lock')), false, targetPhase);
      assert.equal(fs.existsSync(path.join(installDir, '.shadow-rollback')), false, targetPhase);
      assert.equal(fs.existsSync(path.join(installDir, '.shadow-rollback.tmp')), false, targetPhase);
      assert.equal(fs.existsSync(path.join(installDir, '.shadow-install-state.json')), false, targetPhase);
      assert.equal(
        fs.readFileSync(getPythonVenvPath(installDir), 'utf8'),
        committed ? 'new-python' : 'previous-python',
        targetPhase,
      );
      assert.equal(
        fs.readFileSync(path.join(installDir, 'bin', 'uv'), 'utf8'),
        committed ? 'uv-v2' : 'uv-v1',
        targetPhase,
      );
    } finally {
      fs.rmSync(installDir, { recursive: true, force: true });
      fs.rmSync(oldPackage, { recursive: true, force: true });
      fs.rmSync(newPackage, { recursive: true, force: true });
    }
  }
});


test('uv installer download uses an atomic temporary file and removes partial data on stream failure', async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-uv-download-'));
  const destination = path.join(directory, 'install-uv.sh');
  try {
    const failedFetch = async () => new Response(new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode('partial-installer'));
        controller.error(new Error('simulated network interruption'));
      },
    }), { status: 200 });

    await assert.rejects(
      __test__.fetchInstaller('https://unit.test/uv-installer', destination, {
        timeoutMs: 100,
        fetchImpl: failedFetch,
      }),
      /simulated network interruption/u,
    );
    assert.equal(fs.existsSync(destination), false);
    assert.equal(fs.existsSync(destination + '.part'), false);

    await __test__.fetchInstaller('https://unit.test/uv-installer', destination, {
      timeoutMs: 100,
      fetchImpl: async () => new Response('complete-installer', { status: 200 }),
    });
    assert.equal(fs.readFileSync(destination, 'utf8'), 'complete-installer');
    assert.equal(fs.existsSync(destination + '.part'), false);
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

test('uv installer download timeout leaves no partial installer behind', async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-uv-timeout-'));
  const destination = path.join(directory, 'install-uv.sh');
  try {
    const hangingFetch = async (_url, { signal }) => new Promise((_resolve, reject) => {
      // Keep the test event loop alive until AbortSignal.timeout fires.
      // Node versions may unref the timeout signal's internal timer.
      const guard = setTimeout(() => reject(new Error('fetch timeout signal did not fire')), 1000);
      signal.addEventListener('abort', () => {
        clearTimeout(guard);
        reject(signal.reason);
      }, { once: true });
    });
    await assert.rejects(
      __test__.fetchInstaller('https://unit.test/slow-installer', destination, {
        timeoutMs: 25,
        fetchImpl: hangingFetch,
      }),
      /timed out|abort/u,
    );
    assert.equal(fs.existsSync(destination), false);
    assert.equal(fs.existsSync(destination + '.part'), false);
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

test('run timeout terminates child process trees instead of leaving orphan installers', async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-run-tree-'));
  const marker = path.join(directory, 'orphan-survived.txt');
  const childSource = [
    'const { spawn } = require("node:child_process");',
    'const fs = require("node:fs");',
    'const marker = ' + JSON.stringify(marker) + ';',
    'const grandchild = spawn(process.execPath, ["-e", "setTimeout(() => require(\\\"node:fs\\\").writeFileSync(" + JSON.stringify(marker) + ", \\\"orphan\\\"), 1800)"], { stdio: "ignore" });',
    'grandchild.unref();',
    'setInterval(() => {}, 1000);',
  ].join('\n');
  try {
    await assert.rejects(
      __test__.run(process.execPath, ['-e', childSource], {
        timeoutMs: 120,
        stdio: 'ignore',
      }),
      /timed out after 120 ms/u,
    );
    await new Promise((resolve) => setTimeout(resolve, 2100));
    assert.equal(fs.existsSync(marker), false, 'grandchild must not survive a timed-out installer process');
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});


test('capture timeout terminates spawned process trees', async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-capture-tree-'));
  const marker = path.join(directory, 'capture-orphan-survived.txt');
  const childSource = [
    'const { spawn } = require("node:child_process");',
    'const marker = ' + JSON.stringify(marker) + ';',
    'const grandchild = spawn(process.execPath, ["-e", "setTimeout(() => require(\\\"node:fs\\\").writeFileSync(" + JSON.stringify(marker) + ", \\\"orphan\\\"), 1600)"], { stdio: "ignore" });',
    'grandchild.unref();',
    'setInterval(() => {}, 1000);',
  ].join('\n');
  try {
    await assert.rejects(
      __test__.capture(process.execPath, ['-e', childSource], { timeoutMs: 100 }),
      /timed out after 100 ms/u,
    );
    await new Promise((resolve) => setTimeout(resolve, 1900));
    assert.equal(fs.existsSync(marker), false, 'capture must not leave an orphaned grandchild');
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

test('run abort signal terminates the full process tree', async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-run-abort-'));
  const marker = path.join(directory, 'aborted-child-survived.txt');
  const childSource = [
    'const { spawn } = require("node:child_process");',
    'const marker = ' + JSON.stringify(marker) + ';',
    'const grandchild = spawn(process.execPath, ["-e", "setTimeout(() => require(\\\"node:fs\\\").writeFileSync(" + JSON.stringify(marker) + ", \\\"orphan\\\"), 1300)"], { stdio: "ignore" });',
    'grandchild.unref();',
    'setInterval(() => {}, 1000);',
  ].join('\n');
  const controller = new AbortController();
  try {
    const execution = __test__.run(process.execPath, ['-e', childSource], {
      signal: controller.signal,
      stdio: 'ignore',
    });
    setTimeout(() => controller.abort(new Error('test cancellation')), 100);
    await assert.rejects(execution, /test cancellation/u);
    await new Promise((resolve) => setTimeout(resolve, 1600));
    assert.equal(fs.existsSync(marker), false, 'aborted process tree must not leave orphan descendants');
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});


test('uv temporary cleanup removes only stale owned temp directories', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-uv-cleanup-test-'));
  const stale = fs.mkdtempSync(path.join(root, 'shadow-uv-stale-'));
  const fresh = fs.mkdtempSync(path.join(root, 'shadow-uv-fresh-'));
  const unrelated = fs.mkdtempSync(path.join(root, 'other-installer-'));
  const symlink = path.join(root, 'shadow-uv-link');
  let symlinkCreated = false;
  try {
    fs.writeFileSync(path.join(stale, 'install-uv.sh.part'), 'partial download');
    const old = new Date(Date.now() - 48 * 60 * 60 * 1000);
    fs.utimesSync(stale, old, old);
    try {
      fs.symlinkSync(unrelated, symlink, 'dir');
      symlinkCreated = true;
    } catch (error) {
      if (!['EPERM', 'EACCES', 'ENOTSUP'].includes(error.code)) throw error;
    }

    const removed = __test__.cleanupStaleUvTempDirs({ tempRoot: root, now: Date.now() });
    assert.equal(removed, 1);
    assert.equal(fs.existsSync(stale), false);
    assert.equal(fs.existsSync(fresh), true);
    assert.equal(fs.existsSync(unrelated), true);
    if (symlinkCreated) assert.equal(fs.lstatSync(symlink).isSymbolicLink(), true);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});


test('local HTTP download interruption removes partial uv installer data', async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-http-download-'));
  const destination = path.join(directory, 'install-uv.sh');
  const server = createServer((request, response) => {
    response.writeHead(200, { 'Content-Length': '4096', 'Content-Type': 'text/plain' });
    response.write('partial installer body');
    setTimeout(() => response.destroy(), 30);
  });
  try {
    await new Promise((resolve, reject) => {
      server.once('error', reject);
      server.listen(0, '127.0.0.1', resolve);
    });
    const address = server.address();
    await assert.rejects(
      __test__.fetchInstaller('http://127.0.0.1:' + address.port + '/uv.sh', destination, {
        timeoutMs: 1000,
      }),
    );
    assert.equal(fs.existsSync(destination), false);
    assert.equal(fs.existsSync(destination + '.part'), false);
  } finally {
    server.closeAllConnections?.();
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(directory, { recursive: true, force: true });
  }
});


test('uv installer download enforces the size limit while streaming', async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-uv-size-limit-'));
  const destination = path.join(directory, 'install-uv.sh');
  try {
    const oversized = new ReadableStream({
      start(controller) {
        const chunk = new Uint8Array(1024 * 1024);
        for (let index = 0; index < 5; index += 1) controller.enqueue(chunk);
        controller.close();
      },
    });
    await assert.rejects(
      __test__.fetchInstaller('https://unit.test/oversized-installer', destination, {
        timeoutMs: 1000,
        fetchImpl: async () => new Response(oversized, { status: 200 }),
      }),
      /4 MiB safety limit/u,
    );
    assert.equal(fs.existsSync(destination), false);
    assert.equal(fs.existsSync(destination + '.part'), false);

    await assert.rejects(
      __test__.fetchInstaller('https://unit.test/declared-oversized-installer', destination, {
        timeoutMs: 1000,
        fetchImpl: async () => new Response('small', {
          status: 200,
          headers: { 'content-length': String(5 * 1024 * 1024) },
        }),
      }),
      /4 MiB safety limit/u,
    );
    assert.equal(fs.existsSync(destination), false);
    assert.equal(fs.existsSync(destination + '.part'), false);
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});


test('private permission hardening never follows symlinks outside the managed install', {
  skip: process.platform === 'win32',
}, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-private-paths-'));
  const external = path.join(root, 'external');
  const install = path.join(root, 'install');
  const externalConfig = path.join(external, 'config');
  const externalEnv = path.join(external, 'external.env');
  const externalYaml = path.join(external, 'shadow.yaml');
  const externalManifest = path.join(external, 'manifest.json');
  try {
    fs.mkdirSync(externalConfig, { recursive: true });
    fs.mkdirSync(path.join(install, 'config'), { recursive: true });
    for (const file of [externalEnv, externalYaml, externalManifest]) {
      fs.writeFileSync(file, 'external data');
      fs.chmodSync(file, 0o644);
    }

    fs.symlinkSync(externalEnv, path.join(install, '.env'));
    fs.symlinkSync(externalConfig, path.join(install, 'config-link'));
    fs.rmSync(path.join(install, 'config'), { recursive: true, force: true });
    fs.symlinkSync(externalConfig, path.join(install, 'config'), 'dir');
    fs.symlinkSync(externalManifest, path.join(install, '.shadow-cli.json'));

    __test__.securePrivatePaths(install);

    assert.equal(fs.statSync(externalEnv).mode & 0o777, 0o644);
    assert.equal(fs.statSync(externalYaml).mode & 0o777, 0o644);
    assert.equal(fs.statSync(externalManifest).mode & 0o777, 0o644);
    assert.equal(fs.lstatSync(path.join(install, '.env')).isSymbolicLink(), true);
    assert.equal(fs.lstatSync(path.join(install, 'config')).isSymbolicLink(), true);
    assert.equal(fs.lstatSync(path.join(install, '.shadow-cli.json')).isSymbolicLink(), true);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('private permission hardening refuses a symlinked install root', {
  skip: process.platform === 'win32',
}, () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-private-root-'));
  const external = path.join(root, 'external');
  const link = path.join(root, 'managed-link');
  try {
    fs.mkdirSync(path.join(external, 'config'), { recursive: true });
    fs.writeFileSync(path.join(external, '.env'), 'PRIVATE_TOKEN=keep');
    fs.chmodSync(path.join(external, '.env'), 0o644);
    fs.chmodSync(external, 0o755);
    fs.symlinkSync(external, link, 'dir');

    __test__.securePrivatePaths(link);

    assert.equal(fs.statSync(external).mode & 0o777, 0o755);
    assert.equal(fs.statSync(path.join(external, '.env')).mode & 0o777, 0o644);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});


test('uv bootstrap download must match the pinned SHA-256 when integrity is required', async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-uv-integrity-'));
  const destination = path.join(directory, 'install-uv.sh');
  const body = 'pinned-installer-content';
  const expectedSha256 = crypto.createHash('sha256').update(body).digest('hex');
  const fetchImpl = async () => new Response(body, { status: 200 });
  try {
    await __test__.fetchInstaller('https://unit.test/pinned-installer', destination, {
      timeoutMs: 1000,
      fetchImpl,
      expectedSha256,
    });
    assert.equal(fs.readFileSync(destination, 'utf8'), body);
    assert.equal(fs.existsSync(destination + '.part'), false);

    const mismatchPath = path.join(directory, 'mismatch.ps1');
    await assert.rejects(
      __test__.fetchInstaller('https://unit.test/tampered-installer', mismatchPath, {
        timeoutMs: 1000,
        fetchImpl,
        expectedSha256: '0'.repeat(64),
      }),
      /SHA-256 integrity check/u,
    );
    assert.equal(fs.existsSync(mismatchPath), false);
    assert.equal(fs.existsSync(mismatchPath + '.part'), false);
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

test('pinned uv bootstrap hashes are defined for Unix and Windows installers', () => {
  assert.match(__test__.UV_INSTALLER_SHA256.unix, /^[a-f0-9]{64}$/u);
  assert.match(__test__.UV_INSTALLER_SHA256.win32, /^[a-f0-9]{64}$/u);
});


test('legacy deprecation helper is included in the npm package file allowlist', () => {
  const packageJson = JSON.parse(fs.readFileSync(path.resolve('package.json'), 'utf8'));
  assert.ok(packageJson.files.includes('scripts/deprecate-legacy-versions.mjs'));
  assert.ok(fs.existsSync(path.resolve('scripts/deprecate-legacy-versions.mjs')));
  assert.equal(packageJson.scripts['deprecate:legacy'], 'node scripts/deprecate-legacy-versions.mjs');
});

test('legacy release update notice targets every published version through 0.1.6', () => {
  const plan = getDeprecationPlan();
  assert.equal(LEGACY_VERSION_RANGE, '<0.1.7');
  assert.equal(LEGACY_PACKAGE_SPEC, 'shadow-gateway@<0.1.7');
  assert.equal(plan.package, 'shadow-gateway');
  assert.equal(plan.range, '<0.1.7');
  assert.match(plan.message, /UPDATE AVAILABLE/u);
  assert.match(plan.message, /npm install --global shadow-gateway@latest/u);
  assert.match(plan.message, /github.com\/Ninja7z\/shadow\/releases/u);
});

test('legacy update notice plan is printable without npm credentials or registry writes', () => {
  const result = spawnSync(
    process.execPath,
    ['scripts/deprecate-legacy-versions.mjs', '--plan'],
    { cwd: path.resolve('.'), encoding: 'utf8', env: { ...process.env, npm_execpath: '' } },
  );
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /shadow-gateway@<0.1.7/u);
  assert.match(result.stdout, /No registry changes made/u);
});

test('legacy notice message always points users to the current npm tag', () => {
  assert.match(buildLegacyDeprecationMessage(), /shadow-gateway@latest/u);
});

test('legacy deprecation verifies auth and latest before applying the version range', async () => {
  const { main } = await import('../scripts/deprecate-legacy-versions.mjs');
  const calls = [];
  const status = await main({
    argv: [],
    env: { npm_execpath: '/mock/npm-cli.js' },
    run: async (args) => { calls.push(args); return 0; },
  });
  assert.equal(status, 0);
  assert.deepEqual(calls, [
    ['whoami'],
    ['view', 'shadow-gateway@latest', 'version'],
    ['deprecate', 'shadow-gateway@<0.1.7', getDeprecationPlan().message],
  ]);
});

test('legacy deprecation stops before registry mutation when npm authentication fails', async () => {
  const { main } = await import('../scripts/deprecate-legacy-versions.mjs');
  const calls = [];
  const status = await main({
    argv: [],
    env: { npm_execpath: '/mock/npm-cli.js' },
    run: async (args) => { calls.push(args); return 1; },
  });
  assert.equal(status, 1);
  assert.deepEqual(calls, [['whoami']]);
});


test('WebAuthn challenge parser accepts only official npm CLI and registry URLs', () => {
  const challenge = {
    error: {
      code: 'EOTP',
      authUrl: 'https://www.npmjs.com/auth/cli/opaque-session-id',
      doneUrl: 'https://registry.npmjs.org/-/v1/done?authId=opaque-auth-id',
    },
  };
  assert.deepEqual(parseWebAuthChallenge(JSON.stringify(challenge)), {
    authUrl: challenge.error.authUrl,
    doneUrl: challenge.error.doneUrl,
  });
  assert.equal(parseWebAuthChallenge(JSON.stringify({ error: { code: 'E401' } })), null);
  assert.throws(
    () => parseWebAuthChallenge(JSON.stringify({
      error: {
        ...challenge.error,
        authUrl: 'https://attacker.invalid/auth/cli/session',
      },
    })),
    /untrusted URL/u,
  );
});

test('WebAuthn token polling waits for browser approval and returns the short-lived token', async () => {
  const doneUrl = 'https://registry.npmjs.org/-/v1/done?authId=opaque-auth-id';
  const token = 'a'.repeat(64);
  const calls = [];
  const waits = [];
  const responses = [
    new Response(null, { status: 202, headers: { 'retry-after': '1' } }),
    new Response(JSON.stringify({ token }), { status: 200, headers: { 'content-type': 'application/json' } }),
  ];
  const result = await pollWebAuthToken(doneUrl, {
    fetchImpl: async (url, options) => {
      calls.push({ url, options });
      return responses.shift();
    },
    sleep: async (ms) => { waits.push(ms); },
    now: () => 1000,
    timeoutMs: 5000,
  });
  assert.equal(result, token);
  assert.equal(calls.length, 2);
  assert.equal(waits[0], 1000);
  assert.equal(calls[0].options.redirect, 'error');
  assert.equal(calls[0].options.headers.accept, 'application/json');
});

test('WebAuthn token polling rejects non-npm completion hosts', async () => {
  await assert.rejects(
    pollWebAuthToken('https://attacker.invalid/-/v1/done?authId=nope', {
      fetchImpl: async () => { throw new Error('must not fetch an untrusted host'); },
    }),
    /untrusted npm WebAuthn completion URL/u,
  );
});

test('npm environment strips inherited OTP and injects only the one-time WebAuthn token for retry', () => {
  const original = {
    npm_config_otp: 'stale-invalid-value',
    NPM_CONFIG_OTP: 'another-stale-value',
    npm_execpath: '/mock/npm-cli.js',
    PATH: '/bin',
  };
  const clean = sanitizeNpmEnvironment(original);
  assert.equal('npm_config_otp' in clean, false);
  assert.equal('NPM_CONFIG_OTP' in clean, false);
  assert.equal(clean.npm_execpath, original.npm_execpath);

  const retry = sanitizeNpmEnvironment(original, 'short-lived-web-auth-token');
  assert.equal(retry.npm_config_otp, 'short-lived-web-auth-token');
  assert.equal('NPM_CONFIG_OTP' in retry, false);
  assert.equal(original.npm_config_otp, 'stale-invalid-value');
});

test('legacy deprecation retries only after official browser approval returns an npm token', async () => {
  const { main } = await import('../scripts/deprecate-legacy-versions.mjs');
  const calls = [];
  const opened = [];
  const polled = [];
  const authUrl = 'https://www.npmjs.com/auth/cli/opaque-session-id';
  const doneUrl = 'https://registry.npmjs.org/-/v1/done?authId=opaque-auth-id';
  const status = await main({
    argv: [],
    env: { npm_execpath: '/mock/npm-cli.js', npm_config_otp: 'stale-config-value' },
    run: async (args, options = {}) => {
      calls.push({ args, options });
      if (args[0] === 'whoami' || args[0] === 'view') return 0;
      if (options.otp === 'short-lived-web-auth-token') return { status: 0, stdout: '', stderr: '' };
      return {
        status: 1,
        stdout: JSON.stringify({ error: { code: 'EOTP', authUrl, doneUrl } }),
        stderr: '',
      };
    },
    openBrowser: async (url) => { opened.push(url); },
    pollToken: async (url) => { polled.push(url); return 'short-lived-web-auth-token'; },
  });

  assert.equal(status, 0);
  assert.deepEqual(opened, [authUrl]);
  assert.deepEqual(polled, [doneUrl]);
  assert.deepEqual(calls.map((call) => call.args[0]), ['whoami', 'view', 'deprecate', 'deprecate']);
  assert.equal(calls.at(-1).options.otp, 'short-lived-web-auth-token');
  assert.equal(calls.at(-1).options.env.npm_config_otp, 'stale-config-value');
});


test('Python runtime pins the public LiteLLM proxy without the proprietary enterprise extra', () => {
  const requirements = fs.readFileSync(path.join(process.cwd(), 'requirements.txt'), 'utf8');
  const lock = fs.readFileSync(path.join(process.cwd(), 'requirements.lock'), 'utf8');
  assert.match(requirements, /^litellm==1\.111\.0$/mu);
  assert.match(requirements, /^litellm-proxy==1\.111\.0$/mu);
  assert.match(requirements, /^mcp<3,>=2\.3\.0$/mu);
  assert.match(requirements, /^expression<6\.0,>=5\.6\.0$/mu);
  assert.doesNotMatch(requirements, /^soundfile[<=>]/mu);
  assert.doesNotMatch(requirements, /litellm\[proxy\]/u);
  for (const optionalPackage of ['litellm-proxy-extras', 'psycopg', 'psycopg-binary', 'restrictedpython', 'azure-identity', 'azure-storage-blob', 'polars', 'pyroscope-io']) {
    assert.doesNotMatch(requirements, new RegExp('^' + optionalPackage + '[<=>]', 'mu'));
  }
  const claudeLauncher = fs.readFileSync(path.join(process.cwd(), 'scripts/claude-route.sh'), 'utf8');
  assert.doesNotMatch(claudeLauncher, /uv tool install .*litellm\[proxy\]/u);
  for (const optionalPackage of ['litellm-enterprise', 'litellm-proxy-extras', 'psycopg', 'psycopg-binary', 'restrictedpython', 'azure-identity', 'azure-storage-blob', 'azure-core', 'polars', 'polars-runtime-32', 'pyroscope-io']) {
    assert.doesNotMatch(lock, new RegExp('^' + optionalPackage + '==', 'mu'));
  }
  assert.match(lock, /^litellm==1\.111\.0 \\/mu);
  assert.match(lock, /^litellm-proxy==1\.111\.0 \\/mu);
  assert.doesNotMatch(lock, /^soundfile==/mu);
  assert.doesNotMatch(lock, /^numpy==/mu);
  assert.match(lock, /--hash=sha256:[a-f0-9]{64}/u);
});

test('third-party dependency notices are included in the npm package', () => {
  const packageJson = JSON.parse(fs.readFileSync(path.resolve('package.json'), 'utf8'));
  const noticePath = path.resolve('THIRD_PARTY_NOTICES.md');
  assert.equal(fs.existsSync(noticePath), true);
  assert.ok(packageJson.files.includes('THIRD_PARTY_NOTICES.md'));
  const notice = fs.readFileSync(noticePath, 'utf8');
  assert.match(notice, /107 pinned distributions in requirements\.lock/u);
  assert.match(notice, /5 pinned distributions in requirements-audio\.lock/u);
  assert.match(notice, /\| soundfile \| 0\.14\.0 \|/u);
  assert.match(notice, /LGPL-2\.1/u);
  assert.match(notice, /MPL-2\.0/u);
});

test('soundfile is optional and isolated in its own hash-locked audio dependency set', () => {
  const requirements = fs.readFileSync(path.resolve('requirements.txt'), 'utf8');
  const lock = fs.readFileSync(path.resolve('requirements.lock'), 'utf8');
  const audioRequirements = fs.readFileSync(path.resolve('requirements-audio.txt'), 'utf8');
  const audioLock = fs.readFileSync(path.resolve('requirements-audio.lock'), 'utf8');
  const englishInstall = fs.readFileSync(path.resolve('docs/terminal-installation.md'), 'utf8');
  const portugueseInstall = fs.readFileSync(path.resolve('docs/pt-BR/instalacao-terminal.md'), 'utf8');
  const packageJson = JSON.parse(fs.readFileSync(path.resolve('package.json'), 'utf8'));
  const runtimeFiles = fs.readFileSync(path.resolve('src/installer.js'), 'utf8');
  const notice = fs.readFileSync(path.resolve('THIRD_PARTY_NOTICES.md'), 'utf8');
  assert.doesNotMatch(requirements, /^soundfile[<=>]/mu);
  assert.doesNotMatch(lock, /^soundfile==/mu);
  assert.doesNotMatch(lock, /^numpy==/mu);
  assert.match(audioRequirements, /^soundfile==0\.14\.0$/mu);
  assert.match(audioLock, /^soundfile==0\.14\.0 \\/mu);
  assert.equal([...audioLock.matchAll(/^[A-Za-z0-9_.-]+==/gmu)].length, 5);
  assert.match(audioLock, /--hash=sha256:[a-f0-9]{64}/u);
  for (const [guide, content] of [['English', englishInstall], ['Portuguese', portugueseInstall]]) {
    const audioCommands = content.split(/\r?\n/u).filter((line) => line.includes('requirements-audio.lock'));
    assert.equal(audioCommands.length, 2, `${guide} guide should document Linux/macOS and Windows audio installs`);
    assert.ok(audioCommands.every((line) => line.includes('--require-hashes') && line.includes('--only-binary=:all:')),
      `${guide} guide must require hashes and wheels only for optional audio dependencies`);
  }
  for (const file of ['requirements-audio.txt', 'requirements-audio.lock']) {
    assert.ok(packageJson.files.includes(file));
    assert.match(runtimeFiles, new RegExp(file.replace('.', '\\.'), 'u'));
  }
  assert.match(notice, /imports soundfile lazily/u);
  assert.match(notice, /LGPL-2\.1/u);
});


test('package metadata uses MIT and provider terms remain independent', () => {
  const packageJson = JSON.parse(fs.readFileSync(path.join(process.cwd(), 'package.json'), 'utf8'));
  const packageLock = JSON.parse(fs.readFileSync(path.join(process.cwd(), 'package-lock.json'), 'utf8'));
  const portuguese = fs.readFileSync(path.join(process.cwd(), 'docs/pt-BR/licenca.md'), 'utf8');
  const english = fs.readFileSync(path.join(process.cwd(), 'docs/licensing.md'), 'utf8');
  const license = fs.readFileSync(path.join(process.cwd(), 'LICENSE'), 'utf8');
  assert.equal(packageJson.license, 'MIT');
  assert.equal(packageLock.packages[''].license, 'MIT');
  assert.match(license, /^MIT License/mu);
  assert.match(portuguese, /Cada provedor mantém seus próprios termos/u);
  assert.match(english, /Each provider keeps its own terms/u);
  assert.match(portuguese, /não muda retroativamente/u);
  assert.match(english, /does not change its license retroactively/u);
});
