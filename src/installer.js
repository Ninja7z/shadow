import fs from 'node:fs';
import crypto from 'node:crypto';
import os from 'node:os';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import {
  cancel, confirm, intro, isCancel, log, note, outro, password, select, spinner, text,
} from '@clack/prompts';
import { parse as parseYaml } from 'yaml';
import { parseWebShadowArgs, startWebShadow } from './web-shadow.js';

const THIS_DIR = path.dirname(fileURLToPath(import.meta.url));
const PACKAGE_ROOT = path.resolve(THIS_DIR, '..');
const UV_VERSION = '0.13.9';
const UV_INSTALLER_SHA256 = Object.freeze({
  unix: 'ccc888115ac831bd9c30855c1d4abeae32fce679701d2aac8e72eb0beffb41c2',
  win32: '43b64ed13b8abfcdb3bcfc6ad6a1600dec0849d9e656c18f8ad81305b5d6d4a2',
});
const PYTHON_VERSION = '3.12';
const PACKAGE_NAME = 'shadow-gateway';
const GITHUB_REPO = 'https://github.com/Ninja7z/shadow';
const STAR_URL = GITHUB_REPO + '/stargazers';
const ISSUES_URL = GITHUB_REPO + '/issues/new/choose';
const REGISTRY_LATEST_URL = 'https://registry.npmjs.org/' + PACKAGE_NAME + '/latest';
const UPDATE_CHECK_TTL_MS = 24 * 60 * 60 * 1000;
const UPDATE_CHECK_FAILURE_TTL_MS = 60 * 60 * 1000;

export const RUNTIME_FILES = [
  '.env.example', 'requirements.txt', 'requirements.lock', 'requirements-audio.txt', 'requirements-audio.lock', 'LICENSE',
  'config/shadow.example.yaml', 'config/providers.catalog.yaml',
  'config/shadow.runtime.example.yaml', 'config/mcp-hub.example.json',
  'scripts/shadow.py', 'scripts/smoke_test.py', 'scripts/validate_config.py',
  'scripts/shadow-mcp-hub.sh', 'scripts/shadow-mcp-admin.sh',
  'scripts/patch-mcp-hub-compat.mjs',
  'docs/client-integrations.md', 'docs/claude-code.md', 'docs/mcp-hub.md',
  'docs/smoke-tests.md', 'docs/unified-gateway.md',
  'docs/pt-BR/integracao-clientes.md', 'docs/pt-BR/integracao-claude-code.md',
  'docs/pt-BR/hub-mcp.md', 'docs/pt-BR/testes-smoke.md',
  'docs/pt-BR/gateway-unificado.md', 'docs/pt-BR/licenca.md',
];

const PRIVATE_RUNTIME_FILES = new Set([
  '.env', 'config/shadow.yaml', 'config/providers.local.yaml', 'config/runtime.yaml',
]);

const MANAGED_RUNTIME_FILES = [...RUNTIME_FILES, 'bin/uv', 'bin/uv.exe'];

export function getInstallDir(env = process.env, home = os.homedir()) {
  return path.resolve((env.SHADOW_HOME || '').trim() || path.join(home, '.shadow'));
}

export function getPlatformInfo(platform = process.platform, arch = process.arch) {
  const supported = ['linux', 'darwin', 'win32'].includes(platform);
  const architecture = ['x64', 'arm64'].includes(arch);
  return { platform, arch, supported, architecture, label: platform + '/' + arch };
}

export function parseDotEnv(input) {
  const values = {};
  for (const raw of String(input).split(/\r?\n/u)) {
    const line = raw.trim();
    if (!line || line.startsWith('#')) continue;
    const normalized = line.startsWith('export ') ? line.slice(7).trimStart() : line;
    const separator = normalized.indexOf('=');
    if (separator < 1) continue;
    const key = normalized.slice(0, separator).trim();
    let value = normalized.slice(separator + 1).trim();
    if (!/^[A-Za-z_][A-Za-z0-9_]*$/u.test(key)) continue;
    if (value.startsWith("'") && value.endsWith("'") && value.length >= 2) {
      value = value.slice(1, -1);
    } else if (value.startsWith('"') && value.endsWith('"') && value.length >= 2) {
      value = value.slice(1, -1);
    }
    values[key] = value;
  }
  return values;
}

function pathEntries(env = process.env) {
  return String(env.PATH || env.Path || '').split(path.delimiter).filter(Boolean);
}

export function findExecutable(name, env = process.env, home = os.homedir()) {
  const windows = env.OS === 'Windows_NT' || process.platform === 'win32';
  const extensions = windows
    ? (env.PATHEXT || '.EXE;.CMD;.BAT').split(';').map((item) => item.toLowerCase())
    : [''];
  const candidates = pathEntries(env).flatMap((directory) =>
    extensions.map((extension) => path.join(directory, name + extension)));
  candidates.push(path.join(home, '.local', 'bin', name));
  candidates.push(path.join(home, '.local', 'bin', name + '.exe'));
  for (const candidate of candidates) {
    try {
      fs.accessSync(candidate, fs.constants.X_OK);
      return candidate;
    } catch {
      // Try the next PATH entry.
    }
  }
  return null;
}

function readManagedTextFile(installDir, relative, { missingOk = false } = {}) {
  let root;
  try { root = fs.lstatSync(installDir); }
  catch (error) {
    if (error.code === 'ENOENT' && missingOk) return null;
    throw new Error('Shadow installation directory is missing or inaccessible.');
  }
  if (!root.isDirectory() || root.isSymbolicLink()) {
    throw new Error('Refusing to read installation files through a symbolic-link root.');
  }

  const entry = getSafeManagedEntry(installDir, relative, { createParents: false });
  if (!entry.exists) {
    if (missingOk) return null;
    throw new Error('Required managed file is missing: ' + relative);
  }
  if (!entry.stat.isFile()) {
    throw new Error('Managed file is not a regular file: ' + relative);
  }
  let descriptor;
  try {
    const noFollow = process.platform === 'win32' ? 0 : (fs.constants.O_NOFOLLOW || 0);
    descriptor = fs.openSync(entry.destination, fs.constants.O_RDONLY | noFollow);
    const opened = fs.fstatSync(descriptor);
    if (!opened.isFile() || opened.nlink > 1) {
      throw new Error('Refusing to read a managed file that is not a single-link regular file: ' + relative);
    }
    return fs.readFileSync(descriptor, 'utf8');
  } catch (error) {
    if (error.code === 'ELOOP') {
      throw new Error('Refusing to read a managed file through a symbolic link: ' + relative);
    }
    throw error;
  } finally {
    if (descriptor !== undefined) fs.closeSync(descriptor);
  }
}

function isManagedDirectory(installDir) {
  try {
    const info = fs.lstatSync(installDir);
    return info.isDirectory() && !info.isSymbolicLink();
  } catch {
    return false;
  }
}

function getManagedRegularFile(installDir, relative) {
  try {
    const root = fs.lstatSync(installDir);
    if (!root.isDirectory() || root.isSymbolicLink()) return null;
    let parent = installDir;
    for (const segment of relative.split(/[\\/]/u).slice(0, -1)) {
      parent = path.join(parent, segment);
      const directory = fs.lstatSync(parent);
      if (!directory.isDirectory() || directory.isSymbolicLink()) return null;
    }
    const target = path.join(installDir, relative);
    const file = fs.lstatSync(target);
    return file.isFile() && !file.isSymbolicLink() && file.nlink === 1 ? target : null;
  } catch {
    return null;
  }
}

function securePrivatePaths(installDir) {
  if (process.platform === 'win32') return;
  let root;
  try { root = fs.lstatSync(installDir); } catch { return; }
  if (!root.isDirectory() || root.isSymbolicLink()) return;
  fs.chmodSync(installDir, 0o700);

  const configDir = path.join(installDir, 'config');
  try {
    const directory = fs.lstatSync(configDir);
    if (directory.isDirectory() && !directory.isSymbolicLink()) fs.chmodSync(configDir, 0o700);
  } catch { /* Missing or unreadable config directory. */ }

  for (const relative of PRIVATE_RUNTIME_FILES) {
    const target = getManagedRegularFile(installDir, relative);
    if (target) fs.chmodSync(target, 0o600);
  }
  const manifest = getManagedRegularFile(installDir, '.shadow-cli.json');
  if (manifest) fs.chmodSync(manifest, 0o600);
}

function ensureRealInstallRoot(installDir) {
  const root = path.resolve(installDir);
  let rootInfo;
  try {
    rootInfo = fs.lstatSync(root);
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
    fs.mkdirSync(root, { recursive: true, mode: 0o700 });
    rootInfo = fs.lstatSync(root);
  }
  if (!rootInfo.isDirectory() || rootInfo.isSymbolicLink()) {
    throw new Error('Refusing to use a symbolic link or non-directory as the Shadow installation root.');
  }
  return root;
}

function getSafeManagedEntry(installRoot, relative, { createParents = true } = {}) {
  const root = path.resolve(installRoot);
  let rootInfo;
  try { rootInfo = fs.lstatSync(root); }
  catch { throw new Error('Shadow managed directory is missing or inaccessible: ' + root); }
  if (!rootInfo.isDirectory() || rootInfo.isSymbolicLink()) {
    throw new Error('Refusing to access a managed path through a symbolic link or non-directory root.');
  }

  const segments = relative.split(/[\\/]/u);
  if (!segments.length || segments.some((segment) => !segment || segment === '.' || segment === '..')) {
    throw new Error('Refusing an unsafe managed runtime path: ' + relative);
  }

  let parent = root;
  for (let index = 0; index < segments.length - 1; index += 1) {
    const candidate = path.join(parent, segments[index]);
    let info;
    try {
      info = fs.lstatSync(candidate);
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
      if (!createParents) {
        return { destination: path.join(candidate, ...segments.slice(index + 1)), exists: false, stat: null };
      }
      try { fs.mkdirSync(candidate, { mode: 0o700 }); }
      catch (mkdirError) { if (mkdirError.code !== 'EEXIST') throw mkdirError; }
      info = fs.lstatSync(candidate);
    }
    if (!info.isDirectory() || info.isSymbolicLink()) {
      throw new Error('Refusing to access managed path through a symbolic link: ' + relative);
    }
    parent = candidate;
  }

  const destination = path.join(parent, segments.at(-1));
  try {
    const info = fs.lstatSync(destination);
    if (info.isSymbolicLink()) {
      throw new Error('Refusing to access a managed path through a symbolic link: ' + relative);
    }
    return { destination, exists: true, stat: info };
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
    return { destination, exists: false, stat: null };
  }
}

function getSafeRuntimeDestination(installRoot, relative) {
  const entry = getSafeManagedEntry(installRoot, relative);
  if (entry.exists && !entry.stat.isFile()) {
    throw new Error('Managed runtime target is not a regular file: ' + relative);
  }
  return { destination: entry.destination, exists: entry.exists };
}

function ensureSafeManagedDirectory(installRoot, relative) {
  const entry = getSafeManagedEntry(installRoot, relative);
  if (entry.exists && !entry.stat.isDirectory()) {
    throw new Error('Managed directory target is not a directory: ' + relative);
  }
  if (!entry.exists) {
    fs.mkdirSync(entry.destination, { mode: 0o700 });
    const verified = getSafeManagedEntry(installRoot, relative, { createParents: false });
    if (!verified.exists || !verified.stat.isDirectory()) {
      throw new Error('Managed directory could not be created safely: ' + relative);
    }
  }
  return entry.destination;
}

function removeSafeManagedEntry(installRoot, relative) {
  const entry = getSafeManagedEntry(installRoot, relative, { createParents: false });
  if (!entry.exists) return false;
  if (!entry.stat.isFile() && !entry.stat.isDirectory()) {
    throw new Error('Refusing to remove a non-regular managed path: ' + relative);
  }
  fs.rmSync(entry.destination, { recursive: entry.stat.isDirectory(), force: true });
  return true;
}

function copyFileAtomically(source, destination) {
  const temporary = path.join(
    path.dirname(destination),
    '.' + path.basename(destination) + '.' + process.pid + '.' + crypto.randomBytes(8).toString('hex') + '.tmp',
  );
  try {
    fs.copyFileSync(source, temporary, fs.constants.COPYFILE_EXCL);
    fs.renameSync(temporary, destination);
  } finally {
    fs.rmSync(temporary, { force: true });
  }
}

export function copyRuntime(packageRoot, installDir, packageVersion, { force = false, onCopyFile } = {}) {
  const root = ensureRealInstallRoot(installDir);
  const manifestPath = path.join(root, '.shadow-cli.json');
  const manifestTarget = getSafeRuntimeDestination(root, '.shadow-cli.json');
  let previousVersion = null;
  if (manifestTarget.exists) {
    try {
      previousVersion = JSON.parse(fs.readFileSync(manifestPath, 'utf8')).packageVersion || null;
    } catch {
      // New installation or an incomplete previous manifest.
    }
  }
  const changed = force || previousVersion !== packageVersion;
  let copied = 0;

  for (const relative of RUNTIME_FILES) {
    const source = path.join(packageRoot, relative);
    let sourceInfo;
    try { sourceInfo = fs.lstatSync(source); }
    catch { throw new Error('The npm package is incomplete. Missing runtime file: ' + relative); }
    if (!sourceInfo.isFile() || sourceInfo.isSymbolicLink()) {
      throw new Error('The npm package contains a non-regular runtime file: ' + relative);
    }

    const target = getSafeRuntimeDestination(root, relative);
    if (!changed && target.exists) continue;
    if (PRIVATE_RUNTIME_FILES.has(relative) && target.exists) continue;
    copyFileAtomically(source, target.destination);
    copied += 1;
    onCopyFile?.(relative);
  }

  const manifest = {
    packageName: PACKAGE_NAME,
    packageVersion,
    runtimeUpdatedAt: new Date().toISOString(),
  };
  writeFileAtomically(manifestPath, JSON.stringify(manifest, null, 2) + '\n', 0o600);
  securePrivatePaths(root);
  return { changed, copied, previousVersion, manifestPath };
}

export function getPythonVenvPath(installDir, platform = process.platform) {
  return platform === 'win32'
    ? path.join(installDir, '.venv', 'Scripts', 'python.exe')
    : path.join(installDir, '.venv', 'bin', 'python');
}

function getUvPath(installDir, platform = process.platform) {
  return platform === 'win32'
    ? path.join(installDir, 'bin', 'uv.exe')
    : path.join(installDir, 'bin', 'uv');
}

function mergePath(env, extraDirectory) {
  const key = Object.hasOwn(env, 'Path') && !Object.hasOwn(env, 'PATH') ? 'Path' : 'PATH';
  return { ...env, [key]: [extraDirectory, env[key]].filter(Boolean).join(path.delimiter) };
}

function withoutInheritedPythonEnv(env) {
  const clean = { ...env };
  delete clean.VIRTUAL_ENV;
  delete clean.VIRTUAL_ENV_PROMPT;
  delete clean.CONDA_PREFIX;
  delete clean.PYTHONHOME;
  return clean;
}

function signalProcessTree(child, signal) {
  if (!child?.pid) return;
  if (process.platform === 'win32') {
    try { child.kill(signal); } catch { /* The child may already have exited. */ }
    return;
  }
  try {
    process.kill(-child.pid, signal);
  } catch {
    try { child.kill(signal); } catch { /* The process may already have exited. */ }
  }
}

function forceKillProcessTree(child, callback) {
  if (!child?.pid) {
    callback();
    return;
  }
  if (process.platform !== 'win32') {
    signalProcessTree(child, 'SIGKILL');
    callback();
    return;
  }

  let killer;
  try {
    killer = spawn('taskkill.exe', ['/PID', String(child.pid), '/T', '/F'], {
      stdio: 'ignore',
      windowsHide: true,
    });
  } catch {
    try { child.kill('SIGKILL'); } catch { /* Already exited. */ }
    callback();
    return;
  }
  let completed = false;
  const finish = () => {
    if (completed) return;
    completed = true;
    callback();
  };
  killer.once('error', () => {
    try { child.kill('SIGKILL'); } catch { /* Already exited. */ }
    finish();
  });
  killer.once('close', finish);
}

function run(command, args, options = {}) {
  const cwd = options.cwd;
  const env = options.env || process.env;
  const input = options.input;
  const timeoutMs = options.timeoutMs || 0;
  const signal = options.signal;
  const stdio = input === undefined ? (options.stdio || 'inherit') : ['pipe', 'inherit', 'inherit'];

  if (signal?.aborted) {
    return Promise.reject(signal.reason instanceof Error ? signal.reason : new Error('Process was aborted.'));
  }

  return new Promise((resolve, reject) => {
    const child = spawn(command, args, {
      cwd,
      env,
      shell: false,
      stdio,
      windowsHide: false,
      detached: process.platform !== 'win32',
    });
    let timeout;
    let forceTimer;
    let termination = null;
    let closeInfo = null;
    let settled = false;

    const cleanup = () => {
      if (timeout) clearTimeout(timeout);
      if (forceTimer) clearTimeout(forceTimer);
      signal?.removeEventListener('abort', onAbort);
    };
    const settle = () => {
      if (settled || !closeInfo || (termination && !termination.forceKillFinished)) return;
      settled = true;
      cleanup();
      if (termination) {
        reject(termination.error);
      } else if (closeInfo.code === 0) {
        resolve({ code: closeInfo.code, signal: closeInfo.signal });
      } else {
        reject(new Error(path.basename(command) + ' exited with code ' + (closeInfo.code ?? 'unknown') +
          (closeInfo.signal ? ' (' + closeInfo.signal + ')' : '') + '.'));
      }
    };
    const terminate = (error) => {
      if (termination) return;
      termination = { error, forceKillFinished: false };
      const forceKill = () => {
        forceKillProcessTree(child, () => {
          termination.forceKillFinished = true;
          settle();
        });
      };
      if (process.platform === 'win32') {
        // Terminating only the PowerShell/npm parent can orphan descendants.
        // taskkill /T must see the original parent PID to terminate its tree.
        forceKill();
      } else {
        signalProcessTree(child, 'SIGTERM');
        // Keep the escalation timer referenced: after SIGTERM the process
        // group may exit immediately, but this timer must still run SIGKILL
        // to reap any descendants that ignored SIGTERM.
        forceTimer = setTimeout(forceKill, 500);
      }
    };
    const onAbort = () => terminate(
      signal.reason instanceof Error ? signal.reason : new Error('Process was aborted.')
    );

    if (timeoutMs > 0) {
      timeout = setTimeout(() => {
        terminate(new Error(path.basename(command) + ' timed out after ' + timeoutMs + ' ms.'));
      }, timeoutMs);
      timeout.unref?.();
    }
    signal?.addEventListener('abort', onAbort, { once: true });

    child.once('error', (error) => {
      closeInfo = { code: 1, signal: null, error };
      if (!termination) termination = { error, forceKillFinished: true };
      settle();
    });
    child.once('close', (code, childSignal) => {
      closeInfo = { code: code ?? 1, signal: childSignal };
      settle();
    });
    if (input !== undefined) child.stdin.end(input);
  });
}

function capture(command, args, options = {}) {
  const cwd = options.cwd;
  const env = options.env || process.env;
  const timeoutMs = options.timeoutMs || 15000;
  const signal = options.signal;
  if (signal?.aborted) {
    return Promise.reject(signal.reason instanceof Error ? signal.reason : new Error('Process was aborted.'));
  }
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, {
      cwd,
      env,
      shell: false,
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
      detached: process.platform !== 'win32',
    });
    let stdout = '';
    let stderr = '';
    let timeout;
    let forceTimer;
    let termination = null;
    let closeInfo = null;
    let settled = false;

    const cleanup = () => {
      if (timeout) clearTimeout(timeout);
      if (forceTimer) clearTimeout(forceTimer);
      signal?.removeEventListener('abort', onAbort);
    };
    const settle = () => {
      if (settled || !closeInfo || (termination && !termination.forceKillFinished)) return;
      settled = true;
      cleanup();
      if (termination) reject(termination.error);
      else resolve({ code: closeInfo.code ?? 1, stdout: stdout.trim(), stderr: stderr.trim() });
    };
    const terminate = (error) => {
      if (termination) return;
      termination = { error, forceKillFinished: false };
      const forceKill = () => forceKillProcessTree(child, () => {
        termination.forceKillFinished = true;
        settle();
      });
      if (process.platform === 'win32') forceKill();
      else {
        signalProcessTree(child, 'SIGTERM');
        // Keep the escalation timer referenced: after SIGTERM the process
        // group may exit immediately, but this timer must still run SIGKILL
        // to reap any descendants that ignored SIGTERM.
        forceTimer = setTimeout(forceKill, 500);
      }
    };
    const onAbort = () => terminate(
      signal.reason instanceof Error ? signal.reason : new Error('Process was aborted.')
    );

    child.stdout.setEncoding('utf8').on('data', (chunk) => { stdout += chunk; });
    child.stderr.setEncoding('utf8').on('data', (chunk) => { stderr += chunk; });
    if (timeoutMs > 0) {
      timeout = setTimeout(() => {
        terminate(new Error(path.basename(command) + ' timed out after ' + timeoutMs + ' ms.'));
      }, timeoutMs);
      timeout.unref?.();
    }
    signal?.addEventListener('abort', onAbort, { once: true });
    child.once('error', (error) => {
      closeInfo = { code: 1 };
      if (!termination) termination = { error, forceKillFinished: true };
      settle();
    });
    child.once('close', (code) => {
      closeInfo = { code: code ?? 1 };
      settle();
    });
  });
}

export async function fetchInstaller(url, destination, { timeoutMs = 45000, fetchImpl = fetch, expectedSha256 } = {}) {
  const partialPath = destination + '.part';
  const maxBytes = 4 * 1024 * 1024;
  let descriptor = null;
  let reader = null;
  try {
    const response = await fetchImpl(url, { signal: AbortSignal.timeout(timeoutMs), redirect: 'follow' });
    if (!response.ok) throw new Error('Could not download the official uv installer (HTTP ' + response.status + ').');
    const declaredLength = Number(response.headers?.get?.('content-length'));
    if (Number.isFinite(declaredLength) && declaredLength > maxBytes) {
      throw new Error('The downloaded uv installer exceeds the 4 MiB safety limit.');
    }
    if (!response.body || typeof response.body.getReader !== 'function') {
      throw new Error('The uv installer response does not contain a readable download stream.');
    }

    reader = response.body.getReader();
    descriptor = fs.openSync(partialPath, 'wx', 0o600);
    const digest = crypto.createHash('sha256');
    let totalBytes = 0;
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      const chunk = Buffer.from(value);
      totalBytes += chunk.length;
      if (totalBytes > maxBytes) {
        throw new Error('The downloaded uv installer exceeds the 4 MiB safety limit.');
      }
      digest.update(chunk);
      let offset = 0;
      while (offset < chunk.length) {
        const written = fs.writeSync(descriptor, chunk, offset, chunk.length - offset);
        if (written <= 0) throw new Error('Could not write the temporary uv installer file.');
        offset += written;
      }
    }
    if (totalBytes === 0) throw new Error('The downloaded uv installer is empty.');
    const actualSha256 = digest.digest('hex');
    if (expectedSha256 && actualSha256 !== expectedSha256.toLowerCase()) {
      throw new Error('The downloaded uv installer failed its SHA-256 integrity check.');
    }
    fs.fsyncSync(descriptor);
    fs.closeSync(descriptor);
    descriptor = null;
    fs.renameSync(partialPath, destination);
  } catch (error) {
    try { await reader?.cancel(); } catch { /* The stream may already be aborted or closed. */ }
    throw error;
  } finally {
    if (descriptor !== null) {
      try { fs.closeSync(descriptor); } catch { /* Already closed by the OS. */ }
    }
    fs.rmSync(partialPath, { force: true });
  }
}
export function cleanupStaleUvTempDirs({
  tempRoot = os.tmpdir(),
  now = Date.now(),
  maxAgeMs = 24 * 60 * 60 * 1000,
} = {}) {
  const root = path.resolve(tempRoot);
  if (!fs.existsSync(root)) return 0;
  let entries;
  try { entries = fs.readdirSync(root, { withFileTypes: true }); }
  catch { return 0; }
  let removed = 0;
  for (const entry of entries) {
    if (!entry.name.startsWith('shadow-uv-')) continue;
    const candidate = path.join(root, entry.name);
    try {
      const info = fs.lstatSync(candidate);
      if (!info.isDirectory() || info.isSymbolicLink() || now - info.mtimeMs < maxAgeMs) continue;
      const resolved = fs.realpathSync(candidate);
      if (path.dirname(resolved) !== fs.realpathSync(root)) continue;
      fs.rmSync(candidate, { recursive: true, force: true });
      removed += 1;
    } catch {
      // Temporary cleanup is best-effort and must not block installation.
    }
  }
  return removed;
}

export async function ensureUv(installDir, { env = process.env } = {}) {
  cleanupStaleUvTempDirs();
  const root = ensureRealInstallRoot(installDir);
  const privateRelative = process.platform === 'win32' ? 'bin/uv.exe' : 'bin/uv';
  const privateTarget = getSafeRuntimeDestination(root, privateRelative);
  const privateUv = privateTarget.destination;
  if (privateTarget.exists) return { path: privateUv, installed: false };
  const existing = findExecutable('uv', env);
  if (existing) return { path: existing, installed: false };
  if (!['linux', 'darwin', 'win32'].includes(process.platform)) {
    throw new Error('Automatic uv installation is not supported on ' + process.platform + '.');
  }
  const binDir = ensureSafeManagedDirectory(root, 'bin');
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-uv-'));
  const windows = process.platform === 'win32';
  const installerPath = path.join(tempDir, windows ? 'install-uv.ps1' : 'install-uv.sh');
  const installerUrl = windows
    ? 'https://astral.sh/uv/' + UV_VERSION + '/install.ps1'
    : 'https://astral.sh/uv/' + UV_VERSION + '/install.sh';
  try {
    await fetchInstaller(installerUrl, installerPath, {
      expectedSha256: windows ? UV_INSTALLER_SHA256.win32 : UV_INSTALLER_SHA256.unix,
    });
    const installEnv = {
      ...mergePath(env, binDir),
      UV_INSTALL_DIR: binDir,
      UV_NO_MODIFY_PATH: '1',
    };
    if (windows) {
      const programFiles = installEnv.ProgramW6432 || installEnv.ProgramFiles || 'C:\\Program Files';
      const pwshDefault = path.join(programFiles, 'PowerShell', '7', 'pwsh.exe');
      const shell = findExecutable('pwsh.exe', installEnv)
        || (fs.existsSync(pwshDefault) ? pwshDefault : null)
        || findExecutable('powershell.exe', installEnv)
        || 'powershell.exe';
      await run(shell, ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', installerPath], {
        env: installEnv, timeoutMs: 180000,
      });
    } else {
      await run('sh', [installerPath], { env: installEnv, timeoutMs: 180000 });
    }
  } finally {
    fs.rmSync(tempDir, { recursive: true, force: true });
  }
  const installedTarget = getSafeRuntimeDestination(root, privateRelative);
  if (installedTarget.exists) return { path: installedTarget.destination, installed: true };
  const discovered = findExecutable('uv', mergePath(env, binDir));
  if (!discovered) throw new Error('uv installer finished but the uv executable was not found.');
  return { path: discovered, installed: true };
}

export async function ensurePython(uvPath, { env = process.env } = {}) {
  // Do not let an activated project venv (e.g. a different Shadow project) become
  // the base interpreter for a fresh gateway installation.
  const pythonEnv = { ...withoutInheritedPythonEnv(env), UV_MANAGED_PYTHON: '1', UV_NO_PROJECT: '1' };
  const findArgs = ['python', 'find', '--managed-python', '--no-project', PYTHON_VERSION];
  let found = await capture(uvPath, findArgs, { env: pythonEnv, timeoutMs: 30000 });
  if (found.code !== 0 || !found.stdout) {
    await run(uvPath, ['python', 'install', PYTHON_VERSION], { env: pythonEnv, timeoutMs: 600000 });
    found = await capture(uvPath, findArgs, { env: pythonEnv, timeoutMs: 30000 });
  }
  if (found.code !== 0 || !found.stdout) {
    throw new Error('uv could not provision managed Python ' + PYTHON_VERSION + '. ' + found.stderr);
  }
  const pythonPath = found.stdout.split(/\r?\n/u).at(-1)?.trim();
  if (!pythonPath || !fs.existsSync(pythonPath)) {
    throw new Error('uv returned a Python path that does not exist.');
  }
  return pythonPath;
}

async function runCore(installDir, args, options = {}) {
  const pythonRelative = path.relative(path.resolve(installDir), getPythonVenvPath(installDir));
  const python = getManagedRegularFile(installDir, pythonRelative);
  if (!python) throw new Error('Shadow Python environment is missing or contains an unsafe path. Run shadow-gateway setup first.');
  const script = getManagedRegularFile(installDir, 'scripts/shadow.py');
  if (!script) throw new Error('Shadow runtime entry point is missing or contains an unsafe path.');
  return run(python, [script, ...args], {
    cwd: installDir,
    env: options.env || mergePath(withoutInheritedPythonEnv(process.env), path.join(installDir, 'bin')),
    input: options.input,
    timeoutMs: options.timeoutMs || 0,
  });
}

async function readCatalog(installDir) {
  const catalogText = readManagedTextFile(installDir, 'config/providers.catalog.yaml');
  const catalog = parseYaml(catalogText);
  if (!catalog || !Array.isArray(catalog.providers)) throw new Error('Provider catalog is invalid.');
  return catalog.providers;
}

async function configureCatalogProviders(installDir) {
  const providers = await readCatalog(installDir);
  const selected = new Set();
  while (true) {
    const options = providers.filter((provider) => !selected.has(provider.id)).map((provider) => ({
      value: provider.id,
      label: provider.label,
      hint: provider.access + ' · ' + provider.model_name,
    }));
    options.push({ value: '__done__', label: 'Done selecting providers', hint: 'Continue to the next setup step' });
    const choice = await select({ message: 'Which provider would you like to connect?', options });
    if (isCancel(choice)) return false;
    if (choice === '__done__') break;
    const provider = providers.find((item) => item.id === choice);
    if (!provider) continue;
    selected.add(choice);
    const keys = [provider.api_key_env, ...(provider.required_env || [])];
    const envText = readManagedTextFile(installDir, '.env', { missingOk: true }) || '';
    const envValues = parseDotEnv(envText);
    const credentials = {};
    for (const key of keys) {
      if (envValues[key]) {
        const replace = await confirm({ message: key + ' is already configured. Replace it?', initialValue: false });
        if (isCancel(replace)) return false;
        if (!replace) continue;
      }
      const isIdentifier = key.endsWith('_ID') || key.endsWith('_ACCOUNT');
      const value = isIdentifier
        ? await text({ message: provider.label + ': ' + key, validate: (input) => input.trim() ? undefined : 'This value is required.' })
        : await password({ message: provider.label + ': ' + key, validate: (input) => input.trim() ? undefined : 'API key cannot be empty.' });
      if (isCancel(value)) return false;
      credentials[key] = value.trim();
    }
    if (Object.keys(credentials).length > 0) {
      await runCore(installDir, ['_import_credentials'], { input: JSON.stringify(credentials) });
      log.success(provider.label + ' credentials saved locally.');
    } else {
      log.info(provider.label + ' was left unchanged.');
    }
  }
  if (selected.size > 0) await runCore(installDir, ['refresh']);
  return true;
}

function getOllamaChatModelNames(entries = []) {
  return entries.filter((entry) => {
    const name = String(typeof entry === 'string' ? entry : entry?.name || '').trim();
    if (!name) return false;
    const capabilities = Array.isArray(entry?.capabilities)
      ? entry.capabilities.map((item) => String(item).toLowerCase())
      : [];
    if (capabilities.length > 0) {
      return capabilities.some((capability) => ['completion', 'chat', 'tools', 'vision', 'thinking'].includes(capability));
    }
    return !/(embed|embedding|rerank|whisper|tts)/iu.test(name);
  }).map((entry) => String(typeof entry === 'string' ? entry : entry.name).trim());
}

export async function checkOllama({ executableFinder = findExecutable, fetchImpl = globalThis.fetch, timeoutMs = 6000 } = {}) {
  const executable = executableFinder('ollama');
  try {
    const response = await fetchImpl('http://127.0.0.1:11434/api/tags', {
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (!response.ok) {
      return {
        installed: Boolean(executable),
        running: false,
        models: [],
        chatModels: [],
        detail: 'Ollama returned HTTP ' + response.status,
      };
    }
    const data = await response.json();
    const entries = Array.isArray(data.models) ? data.models : [];
    const models = entries.map((model) => String(model?.name || '').trim()).filter(Boolean);
    const chatModels = getOllamaChatModelNames(entries);
    // The local API is authoritative: a system service may be running even
    // when its CLI binary is not on the current user's PATH.
    return { installed: true, running: true, models, chatModels };
  } catch (error) {
    return {
      installed: Boolean(executable),
      running: false,
      models: [],
      chatModels: [],
      detail: error instanceof Error ? error.message : 'Ollama API did not respond',
    };
  }
}

async function persistOllamaModel(installDir, modelName) {
  await runCore(installDir, ['_import_credentials'], {
    input: JSON.stringify({ SHADOW_OLLAMA_MODEL: modelName }),
  });
}

async function installOllamaIfMissing() {
  const available = await checkOllama();
  if (available.installed) return available;

  const proceed = await confirm({
    message: 'Ollama is missing. Would you like to install it now?',
    initialValue: true,
  });
  if (isCancel(proceed) || !proceed) {
    log.info('You can install Ollama later from https://ollama.com/download.');
    return available;
  }

  if (process.platform === 'linux') {
    const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-ollama-'));
    const installerPath = path.join(tempDir, 'install-ollama.sh');
    try {
      const installSpin = spinner();
      installSpin.start('Downloading the official Ollama installer');
      await fetchInstaller('https://ollama.com/install.sh', installerPath);
      installSpin.stop('Official installer downloaded');
      await run('sh', [installerPath], { timeoutMs: 600000 });
    } finally {
      fs.rmSync(tempDir, { recursive: true, force: true });
    }
  } else if (process.platform === 'win32') {
    const winget = findExecutable('winget');
    if (!winget) {
      log.warn('WinGet is not available. Opening the official Ollama download page.');
      openExternal('https://ollama.com/download/windows');
      return { installed: false, running: false, models: [] };
    }
    await run(winget, [
      'install', '--id', 'Ollama.Ollama', '--exact',
      '--accept-package-agreements', '--accept-source-agreements',
    ], { timeoutMs: 600000 });
  } else if (process.platform === 'darwin') {
    const brew = findExecutable('brew');
    if (!brew) {
      log.warn('Homebrew is not available. Opening the official Ollama download page.');
      openExternal('https://ollama.com/download/mac');
      return { installed: false, running: false, models: [] };
    }
    await run(brew, ['install', '--cask', 'ollama'], { timeoutMs: 600000 });
  } else {
    log.warn('Automatic Ollama installation is not supported on this platform.');
    openExternal('https://ollama.com/download');
    return { installed: false, running: false, models: [] };
  }

  const after = await checkOllama();
  if (!after.installed) {
    log.warn('Ollama installer finished, but its command is not visible in this terminal yet. Open a new terminal after installation.');
  } else if (!after.running) {
    log.warn('Ollama was installed. Start the application/service and run setup again to select a model.');
  } else {
    log.success('Ollama installed and responding.');
  }
  return after;
}


function openExternal(url) {
  let command;
  let args;
  if (process.platform === 'win32') {
    command = 'cmd.exe';
    args = ['/c', 'start', '', url];
  } else if (process.platform === 'darwin') {
    command = 'open';
    args = [url];
  } else {
    command = 'xdg-open';
    args = [url];
  }
  const child = spawn(command, args, { detached: true, stdio: 'ignore', windowsHide: true });
  child.on('error', () => log.info('Open this link in your browser: ' + url));
  child.unref();
}

function npmCommandSpec(args) {
  const npm = findExecutable('npm');
  if (!npm) throw new Error('npm was not found. Install Node.js/npm first.');
  if (process.platform === 'win32' && /\.(cmd|bat)$/iu.test(npm)) {
    const commandLine = '""' + npm + '" ' + args.join(' ') + '"';
    return { command: 'cmd.exe', args: ['/d', '/s', '/c', commandLine] };
  }
  return { command: npm, args };
}

async function runNpm(args, options = {}) {
  const spec = npmCommandSpec(args);
  return run(spec.command, spec.args, options);
}

async function updateCliAndRuntime(installDir, previousCliVersion) {
  const release = acquireInstallLock(installDir);
  const spin = spinner();
  let cliUpdated = false;
  try {
    spin.start('Updating Shadow CLI from the npm registry');
    await runNpm(['install', '--global', PACKAGE_NAME + '@latest'], { cwd: installDir, timeoutMs: 300000 });
    cliUpdated = true;
    const rootSpec = npmCommandSpec(['root', '--global']);
    const globalRoot = await capture(rootSpec.command, rootSpec.args, { timeoutMs: 30000 });
    if (globalRoot.code !== 0 || !globalRoot.stdout) throw new Error('npm updated the CLI but its global package directory could not be found.');
    const packageRoot = path.join(globalRoot.stdout.split(/\r?\n/u).at(-1).trim(), PACKAGE_NAME);
    const packageJsonPath = path.join(packageRoot, 'package.json');
    if (!fs.existsSync(packageJsonPath)) throw new Error('The updated Shadow package was not found in npm global modules.');
    const packageJson = JSON.parse(fs.readFileSync(packageJsonPath, 'utf8'));
    await installCoreDependenciesLocked(installDir, packageRoot, packageJson.version, { quiet: true });
    spin.stop('Shadow CLI and local runtime updated to ' + packageJson.version);
    return 0;
  } catch (error) {
    if (cliUpdated) {
      if (!previousCliVersion) {
        spin.stop('Update failed. The previous CLI version could not be identified.');
        throw new Error((error?.message || String(error)) + ' npm installed the new CLI, but the previous CLI version is unknown and could not be restored automatically.');
      }
      try {
        await runNpm(['install', '--global', PACKAGE_NAME + '@' + previousCliVersion], {
          cwd: installDir, timeoutMs: 300000,
        });
      } catch (rollbackError) {
        spin.stop('Update failed. CLI rollback could not be completed.');
        throw new Error((error?.message || String(error)) +
          ' The managed runtime rollback was attempted when applicable, but npm could not restore CLI version ' +
          previousCliVersion + ': ' + (rollbackError?.message || String(rollbackError)));
      }
      spin.stop('Update failed. The previous CLI and managed runtime versions were restored.');
    } else {
      spin.stop('Update failed. The existing CLI version was kept.');
    }
    throw error;
  } finally {
    release();
  }
}

const INSTALL_STATE_FILE = '.shadow-install-state.json';

function managedRuntimePaths(installDir) {
  const root = path.resolve(installDir);
  return {
    venv: path.join(root, '.venv'),
    cache: path.join(root, '.cache', 'shadow-installer'),
    state: path.join(root, INSTALL_STATE_FILE),
    rollback: path.join(root, '.shadow-rollback'),
    rollbackTemp: path.join(root, '.shadow-rollback.tmp'),
    lock: path.join(root, '.shadow-install.lock'),
  };
}

export function resetManagedRuntime(installDir) {
  const root = ensureRealInstallRoot(installDir);
  const paths = managedRuntimePaths(root);
  // Deliberately narrow: never remove .env, config/, user data, Ollama models,
  // the shared uv cache, or files outside the exact Shadow-managed paths.
  removeSafeManagedEntry(root, '.venv');
  removeSafeManagedEntry(root, '.cache/shadow-installer');
  ensureSafeManagedDirectory(root, '.cache');
  return paths;
}

async function isRuntimeHealthy(venvPython, installDir) {
  const relative = path.relative(path.resolve(installDir), path.resolve(venvPython));
  const managedPython = getManagedRegularFile(installDir, relative);
  if (!managedPython) return false;
  const result = await capture(managedPython, ['-c', 'import litellm, yaml'], { timeoutMs: 30000 });
  return result.code === 0;
}

function writeFileAtomically(destination, content, mode = 0o600) {
  const parent = path.dirname(destination);
  let parentInfo;
  try { parentInfo = fs.lstatSync(parent); }
  catch { throw new Error('Refusing to write a managed file inside a missing or inaccessible directory.'); }
  if (!parentInfo.isDirectory() || parentInfo.isSymbolicLink()) {
    throw new Error('Refusing to write a managed file through a symbolic link or non-directory.');
  }

  try {
    const targetInfo = fs.lstatSync(destination);
    if (targetInfo.isSymbolicLink()) {
      throw new Error('Refusing to replace a managed file through a symbolic link.');
    }
    if (!targetInfo.isFile()) {
      throw new Error('Managed file target is not a regular file.');
    }
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
  }

  const temporary = path.join(
    parent,
    '.' + path.basename(destination) + '.' + process.pid + '.' + crypto.randomBytes(8).toString('hex') + '.tmp',
  );
  let descriptor;
  try {
    descriptor = fs.openSync(temporary, 'wx', mode);
    fs.writeFileSync(descriptor, content);
    fs.fsyncSync(descriptor);
    fs.closeSync(descriptor);
    descriptor = undefined;
    fs.renameSync(temporary, destination);
  } finally {
    if (descriptor !== undefined) fs.closeSync(descriptor);
    fs.rmSync(temporary, { force: true });
  }
}

function writeInstallState(statePath, state) {
  writeFileAtomically(statePath, JSON.stringify(state, null, 2) + '\n', 0o600);
}

export function createRuntimeBackup(installDir, previousVersion, packageVersion, { onBackupFile, onVenvMoved } = {}) {
  const root = ensureRealInstallRoot(installDir);
  const paths = managedRuntimePaths(root);
  removeSafeManagedEntry(root, '.shadow-rollback.tmp');
  const rollbackTemp = ensureSafeManagedDirectory(root, '.shadow-rollback.tmp');
  const existingFiles = [];

  for (const relative of MANAGED_RUNTIME_FILES) {
    const source = getSafeManagedEntry(root, relative, { createParents: false });
    if (!source.exists) continue;
    if (!source.stat.isFile()) throw new Error('Managed runtime source is not a regular file: ' + relative);
    const destination = getSafeRuntimeDestination(rollbackTemp, relative);
    copyFileAtomically(source.destination, destination.destination);
    existingFiles.push(relative);
    onBackupFile?.(relative);
  }

  const manifestSource = getSafeRuntimeDestination(root, '.shadow-cli.json');
  const hadManifest = manifestSource.exists;
  if (hadManifest) {
    const manifestBackup = getSafeRuntimeDestination(rollbackTemp, '.shadow-cli.json');
    copyFileAtomically(manifestSource.destination, manifestBackup.destination);
  }

  const venvSource = getSafeManagedEntry(root, '.venv', { createParents: false });
  if (venvSource.exists && !venvSource.stat.isDirectory()) {
    throw new Error('The managed Python environment is not a regular directory.');
  }
  const hadVenv = venvSource.exists;
  const metadata = { previousVersion, packageVersion, existingFiles, hadManifest, hadVenv };
  const metadataPath = getSafeRuntimeDestination(rollbackTemp, 'backup.json');
  writeFileAtomically(metadataPath.destination, JSON.stringify(metadata, null, 2) + '\n', 0o600);

  if (hadVenv) {
    const backupVenv = getSafeManagedEntry(rollbackTemp, '.venv', { createParents: false });
    if (backupVenv.exists) throw new Error('Rollback backup already contains a Python environment.');
    fs.renameSync(venvSource.destination, backupVenv.destination);
    onVenvMoved?.();
  }

  try {
    removeSafeManagedEntry(root, '.shadow-rollback');
    fs.renameSync(rollbackTemp, paths.rollback);
    writeInstallState(paths.state, {
      status: 'updating',
      packageVersion,
      previousVersion,
      backupReady: true,
      startedAt: new Date().toISOString(),
    });
    return metadata;
  } catch (error) {
    try {
      const rollbackEntry = getSafeManagedEntry(root, '.shadow-rollback', { createParents: false });
      if (rollbackEntry.exists) {
        restoreRuntimeBackup(root);
      } else {
        const tempVenv = getSafeManagedEntry(rollbackTemp, '.venv', { createParents: false });
        const currentVenv = getSafeManagedEntry(root, '.venv', { createParents: false });
        if (tempVenv.exists && !currentVenv.exists) fs.renameSync(tempVenv.destination, currentVenv.destination);
        removeSafeManagedEntry(root, '.shadow-rollback.tmp');
      }
    } catch { /* Keep any recoverable backup on disk for the next invocation. */ }
    throw error;
  }
}

export function restoreRuntimeBackup(installDir, { onRestoreStep } = {}) {
  const root = ensureRealInstallRoot(installDir);
  const paths = managedRuntimePaths(root);
  const rollbackEntry = getSafeManagedEntry(root, '.shadow-rollback', { createParents: false });
  if (!rollbackEntry.exists) return false;
  if (!rollbackEntry.stat.isDirectory()) {
    throw new Error('The managed runtime rollback backup is not a regular directory.');
  }
  const rollbackRoot = rollbackEntry.destination;
  const metadataFile = getSafeRuntimeDestination(rollbackRoot, 'backup.json');
  if (!metadataFile.exists) throw new Error('Rollback backup metadata is missing.');
  const metadata = JSON.parse(fs.readFileSync(metadataFile.destination, 'utf8'));
  const existing = new Set(Array.isArray(metadata.existingFiles) ? metadata.existingFiles : []);

  for (const relative of MANAGED_RUNTIME_FILES) {
    const shouldExist = existing.has(relative);
    const destination = getSafeManagedEntry(root, relative, { createParents: shouldExist });
    if (destination.exists && !destination.stat.isFile()) {
      throw new Error('Managed runtime destination is not a regular file: ' + relative);
    }
    if (shouldExist) {
      const backup = getSafeRuntimeDestination(rollbackRoot, relative);
      if (!backup.exists) throw new Error('Rollback backup is incomplete: ' + relative);
      copyFileAtomically(backup.destination, destination.destination);
    } else if (destination.exists) {
      fs.rmSync(destination.destination, { force: true });
    }
    onRestoreStep?.('runtime-file', relative);
  }

  const manifestTarget = getSafeRuntimeDestination(root, '.shadow-cli.json');
  const backupManifest = getSafeRuntimeDestination(rollbackRoot, '.shadow-cli.json');
  if (metadata.hadManifest) {
    if (!backupManifest.exists) throw new Error('Rollback backup is missing the previous runtime manifest.');
    copyFileAtomically(backupManifest.destination, manifestTarget.destination);
  } else if (manifestTarget.exists) {
    fs.rmSync(manifestTarget.destination, { force: true });
  }
  onRestoreStep?.('manifest');

  const currentVenv = getSafeManagedEntry(root, '.venv', { createParents: false });
  const backupVenv = getSafeManagedEntry(rollbackRoot, '.venv', { createParents: false });
  if (metadata.hadVenv) {
    if (backupVenv.exists) {
      if (!backupVenv.stat.isDirectory()) throw new Error('Rollback backup Python environment is not a directory.');
      if (currentVenv.exists) {
        if (!currentVenv.stat.isDirectory()) throw new Error('Current managed Python environment is not a directory.');
        fs.rmSync(currentVenv.destination, { recursive: true, force: true });
      }
      fs.renameSync(backupVenv.destination, currentVenv.destination);
    } else if (!currentVenv.exists) {
      throw new Error('Rollback backup is missing the previous Python environment.');
    }
  } else if (currentVenv.exists) {
    if (!currentVenv.stat.isDirectory()) throw new Error('Current managed Python environment is not a directory.');
    fs.rmSync(currentVenv.destination, { recursive: true, force: true });
  }
  onRestoreStep?.('venv');

  securePrivatePaths(root);
  writeInstallState(paths.state, { status: 'rolled_back', restoredAt: new Date().toISOString() });
  try {
    removeSafeManagedEntry(root, '.shadow-rollback');
    removeSafeManagedEntry(root, '.shadow-rollback.tmp');
    removeSafeManagedEntry(root, INSTALL_STATE_FILE);
    removeSafeManagedEntry(root, INSTALL_STATE_FILE + '.tmp');
  } catch { /* The rolled_back marker makes cleanup resumable on the next run. */ }
  return true;
}

export function recoverInterruptedInstall(installDir) {
  const root = ensureRealInstallRoot(installDir);
  const paths = managedRuntimePaths(root);
  const stateFile = getSafeRuntimeDestination(root, INSTALL_STATE_FILE);
  let state = null;
  if (stateFile.exists) {
    try { state = JSON.parse(fs.readFileSync(stateFile.destination, 'utf8')); }
    catch { /* Missing or legacy marker. */ }
  }
  const rollback = getSafeManagedEntry(root, '.shadow-rollback', { createParents: false });
  const rollbackTemp = getSafeManagedEntry(root, '.shadow-rollback.tmp', { createParents: false });
  if ((rollback.exists && !rollback.stat.isDirectory()) || (rollbackTemp.exists && !rollbackTemp.stat.isDirectory())) {
    throw new Error('Managed runtime recovery state is not a regular directory.');
  }

  if (state?.status === 'committed' || state?.status === 'rolled_back') {
    // A crash during backup cleanup must never try to restore a partially
    // deleted generation after the new generation was committed/restored.
    removeSafeManagedEntry(root, '.shadow-rollback');
    removeSafeManagedEntry(root, '.shadow-rollback.tmp');
    removeSafeManagedEntry(root, INSTALL_STATE_FILE);
    removeSafeManagedEntry(root, INSTALL_STATE_FILE + '.tmp');
    return { recovered: true, rolledBack: state.status === 'rolled_back' };
  }
  if (rollback.exists) {
    restoreRuntimeBackup(root);
    return { recovered: true, rolledBack: true };
  }
  // A legacy marker without a rollback generation came from the older
  // clean-rebuild installer. Rebuild it safely rather than trusting partial files.
  if (stateFile.exists) {
    removeSafeManagedEntry(root, INSTALL_STATE_FILE);
    removeSafeManagedEntry(root, INSTALL_STATE_FILE + '.tmp');
    return { recovered: true, rolledBack: false };
  }
  if (rollbackTemp.exists) {
    const tempVenv = getSafeManagedEntry(rollbackTemp.destination, '.venv', { createParents: false });
    const currentVenv = getSafeManagedEntry(root, '.venv', { createParents: false });
    if (tempVenv.exists) {
      if (!tempVenv.stat.isDirectory()) throw new Error('Interrupted backup Python environment is not a directory.');
      if (!currentVenv.exists) fs.renameSync(tempVenv.destination, currentVenv.destination);
    }
    removeSafeManagedEntry(root, '.shadow-rollback.tmp');
  }
  return { recovered: false, rolledBack: false };
}

async function installCoreDependenciesLocked(installDir, packageRoot, packageVersion, options = {}) {
  const { quiet = false, forceClean = false } = options;
  // These overrides are reachable only through the internal __test__ export.
  // Normal CLI execution always uses the real uv/Python process implementations.
  const hooks = options.hooks || {};
  const phase = (name) => hooks.onPhase?.(name);
  const ensureUvRuntime = hooks.ensureUv || ensureUv;
  const ensurePythonRuntime = hooks.ensurePython || ensurePython;
  const runRuntime = hooks.run || run;
  const checkRuntimeHealth = hooks.isRuntimeHealthy || isRuntimeHealthy;
  const paths = managedRuntimePaths(installDir);
  const recovery = recoverInterruptedInstall(installDir);
  let installedVersion = null;
  try {
    const manifestText = readManagedTextFile(installDir, '.shadow-cli.json', { missingOk: true });
    if (manifestText) installedVersion = JSON.parse(manifestText).packageVersion || null;
  } catch (error) {
    if (!String(error?.message || '').includes('missing')) throw error;
    // Fresh installation or missing manifest.
  }

  const transaction = Boolean(installedVersion && (installedVersion !== packageVersion || forceClean));
  if (transaction) {
    createRuntimeBackup(installDir, installedVersion, packageVersion, {
      onBackupFile: (relative) => {
        hooks.onBackupFileCopied?.(relative);
        phase('during_backup_file');
      },
      onVenvMoved: () => phase('during_backup_venv_move'),
    });
    phase('after_backup');
  }

  try {
    const update = copyRuntime(packageRoot, installDir, packageVersion, {
      onCopyFile: (relative) => hooks.onRuntimeFileCopied?.(relative),
    });
    phase('after_runtime_sync');
    const interrupted = fs.existsSync(paths.state);
    const binDir = path.join(installDir, 'bin');
    const currentEnv = mergePath(withoutInheritedPythonEnv(process.env), binDir);
    const uvResult = await ensureUvRuntime(installDir, { env: currentEnv });
    phase('after_uv_bootstrap');
    const env = mergePath(currentEnv, path.dirname(uvResult.path));
    const pythonExe = await ensurePythonRuntime(uvResult.path, { env });
    phase('after_python_provision');
    const venvPython = getPythonVenvPath(installDir);
    const healthy = await checkRuntimeHealth(venvPython, installDir);
    const rebuild = forceClean || interrupted || update.changed || !healthy;

    if (rebuild) {
      fs.mkdirSync(installDir, { recursive: true, mode: 0o700 });
      if (!transaction) {
        writeInstallState(paths.state, {
          status: 'installing', packageVersion, startedAt: new Date().toISOString(),
        });
      }
      if (!quiet) {
        log.info(recovery.rolledBack
          ? 'An interrupted update was rolled back. Preparing the restored runtime.'
          : interrupted
            ? 'An interrupted installation was detected. Rebuilding the managed runtime cleanly.'
            : 'Preparing a clean Shadow runtime installation.');
      }
      resetManagedRuntime(installDir);
      phase('after_managed_reset');
      writeInstallState(paths.state, {
        status: transaction ? 'updating' : 'installing',
        packageVersion,
        previousVersion: installedVersion,
        backupReady: transaction,
        startedAt: new Date().toISOString(),
      });
      const setupScript = getManagedRegularFile(installDir, 'scripts/shadow.py');
      if (!setupScript) throw new Error('Shadow setup script is missing or contains an unsafe path.');
      await runRuntime(pythonExe, [setupScript, 'setup'], { cwd: installDir, env });
      if (!(await checkRuntimeHealth(venvPython, installDir))) throw new Error('The rebuilt Python runtime failed its import health check.');
      phase('after_import_validation');
    }

    const envFile = getManagedRegularFile(installDir, '.env');
    const localConfig = getManagedRegularFile(installDir, 'config/shadow.yaml');
    if (!envFile || !localConfig) {
      const setupScript = getManagedRegularFile(installDir, 'scripts/shadow.py');
      if (!setupScript) throw new Error('Shadow setup script is missing or contains an unsafe path.');
      await run(pythonExe, [setupScript, 'setup'], { cwd: installDir, env });
    }
    securePrivatePaths(installDir);

    // Commit point: only discard the previous generation after the new
    // runtime has passed its import check and required user config exists.
    if (!getManagedRegularFile(installDir, '.env') || !getManagedRegularFile(installDir, 'config/shadow.yaml')) {
      throw new Error('Runtime validation failed: required local configuration is missing or unsafe.');
    }
    writeInstallState(paths.state, { status: 'committed', packageVersion, committedAt: new Date().toISOString() });
    phase('after_commit');
    let cleanupDeferred = false;
    try {
      fs.rmSync(paths.rollback, { recursive: true, force: true });
      fs.rmSync(paths.rollbackTemp, { recursive: true, force: true });
      fs.rmSync(paths.state, { force: true });
      fs.rmSync(paths.state + '.tmp', { force: true });
    } catch { cleanupDeferred = true; }
    if (cleanupDeferred && !quiet) log.warn('Update succeeded. Final rollback cleanup will resume on the next Shadow command.');

    if (!quiet && update.changed && update.previousVersion) {
      log.success('Shadow runtime updated from ' + update.previousVersion + ' to ' + packageVersion + '.');
    }
    return { installDir, env, uvPath: uvResult.path, pythonExe, venvPython, update, rebuilt: rebuild };
  } catch (error) {
    if (transaction && fs.existsSync(paths.rollback)) {
      try {
        restoreRuntimeBackup(installDir);
        throw new Error('Update failed. The previous working Shadow runtime was restored. ' + (error?.message || String(error)));
      } catch (rollbackError) {
        if (rollbackError.message.startsWith('Update failed. The previous working Shadow runtime was restored.')) {
          throw rollbackError;
        }
        throw new Error('Update failed and automatic rollback could not finish. The previous generation was retained for recovery. ' + (rollbackError?.message || String(rollbackError)));
      }
    }
    // For a first installation there is no previous generation. Keep the
    // marker so the next invocation knows to clean and retry.
    throw new Error((transaction ? 'Shadow update failed. ' : 'Clean runtime installation failed. User credentials and configuration were preserved. ') +
      (error?.message || String(error)) + (transaction ? '' : ' Run the command again to retry.'));
  }
}


export function acquireInstallLock(installDir) {
  const root = ensureRealInstallRoot(installDir);
  const paths = managedRuntimePaths(root);
  getSafeManagedEntry(root, '.shadow-install.lock', { createParents: false });
  const lockInfo = { pid: process.pid, hostname: os.hostname(), startedAt: new Date().toISOString() };
  let fd;
  try {
    fd = fs.openSync(paths.lock, 'wx', 0o600);
  } catch (error) {
    if (error.code !== 'EEXIST') throw error;
    let existing = null;
    try { existing = JSON.parse(fs.readFileSync(paths.lock, 'utf8')); } catch { /* Treat unreadable locks as active. */ }
    if (!existing || existing.hostname !== os.hostname() || !Number.isInteger(existing.pid)) {
      throw new Error('Another Shadow installation operation may be active. Lock retained at ' + paths.lock);
    }
    let alive = true;
    try { process.kill(existing.pid, 0); } catch (probeError) { alive = probeError.code !== 'ESRCH'; }
    if (alive) throw new Error('Another Shadow installation operation is already running (PID ' + existing.pid + ').');
    const stalePath = paths.lock + '.stale-' + process.pid + '-' + Date.now();
    try { fs.renameSync(paths.lock, stalePath); }
    catch (renameError) {
      throw new Error('The Shadow installation lock changed while it was being recovered. Retry the command.');
    }
    try {
      fd = fs.openSync(paths.lock, 'wx', 0o600);
    } catch (createError) {
      fs.rmSync(stalePath, { force: true });
      if (createError.code === 'EEXIST') throw new Error('Another Shadow installation operation started concurrently.');
      throw createError;
    }
    fs.rmSync(stalePath, { force: true });
  }
  try {
    fs.writeFileSync(fd, JSON.stringify(lockInfo) + '\n');
  } catch (writeError) {
    fs.closeSync(fd);
    fs.rmSync(paths.lock, { force: true });
    throw writeError;
  }
  fs.closeSync(fd);
  return () => {
    try {
      const currentFile = getSafeRuntimeDestination(root, '.shadow-install.lock');
      if (!currentFile.exists) return;
      const current = JSON.parse(fs.readFileSync(currentFile.destination, 'utf8'));
      if (current.pid === lockInfo.pid && current.startedAt === lockInfo.startedAt) fs.rmSync(currentFile.destination, { force: true });
    } catch { /* The lock may already have been recovered or removed. */ }
  };
}

async function installCoreDependencies(installDir, packageRoot, packageVersion, options = {}) {
  const release = acquireInstallLock(installDir);
  try {
    return await installCoreDependenciesLocked(installDir, packageRoot, packageVersion, options);
  } finally {
    release();
  }
}

async function ensureInstalled({ packageVersion, packageRoot = PACKAGE_ROOT, quiet = false } = {}) {
  const installDir = getInstallDir();
  return installCoreDependencies(installDir, packageRoot, packageVersion, { quiet });
}

async function interactiveInstall(packageVersion, packageRoot = PACKAGE_ROOT) {
  const platform = getPlatformInfo();
  if (!platform.supported || !platform.architecture) {
    throw new Error('Unsupported platform ' + platform.label + '. Supported: Linux/macOS/Windows on x64 or arm64.');
  }
  if (!process.stdin.isTTY || !process.stdout.isTTY) {
    throw new Error('The Shadow installer needs an interactive terminal. Run it from a terminal window.');
  }

  intro('◈ SHADOW  /  PERSONAL AI GATEWAY');
  note('One gateway for local models, free-tier providers and your own paid APIs.\nYour credentials stay in your own Shadow installation.', 'Welcome');
  log.info('The installer will provision uv, Python 3.12 and isolated gateway dependencies if they are missing.');

  const target = await select({
    message: 'How would you like to use Shadow?',
    options: [
      { value: 'local', label: 'Local-first', hint: 'Use Ollama on this machine' },
      { value: 'remote', label: 'Connect cloud providers', hint: 'Use your own free or paid API accounts' },
      { value: 'both', label: 'Local + cloud providers', hint: 'Keep Ollama local and add APIs' },
      { value: 'later', label: 'Set up the gateway first', hint: 'Configure providers later' },
    ],
  });
  if (isCancel(target)) {
    cancel('Setup cancelled. No existing configuration was removed.');
    return 0;
  }

  const spin = spinner();
  spin.start('Preparing the Shadow runtime');
  const installed = await ensureInstalled({ packageVersion, packageRoot, quiet: true });
  spin.stop('Runtime ready · Python environment and gateway dependencies are installed');

  if (target === 'local' || target === 'both') {
    let ollama = await checkOllama();
    if (!ollama.installed) ollama = await installOllamaIfMissing();
    if (!ollama.installed) {
      log.warn('Local inference is not configured yet. You can continue with remote providers or install Ollama later.');
    } else if (!ollama.running) {
      log.warn('Ollama is installed but did not answer. Start Ollama before using local models.');
    } else {
      log.success('Ollama detected · ' + (ollama.models.slice(0, 5).join(', ') || 'service ready'));
      const chatModels = Array.isArray(ollama.chatModels) ? ollama.chatModels : getOllamaChatModelNames(ollama.models);
      if (chatModels.length > 0) {
        const selectedModel = await select({
          message: 'Which installed Ollama model should power shadow-local and shadow-auto?',
          options: chatModels.map((name) => ({ value: name, label: name, hint: 'Installed locally' })),
        });
        if (isCancel(selectedModel)) {
          cancel('Local model selection cancelled. The existing local configuration was preserved.');
          return 0;
        }
        await persistOllamaModel(installed.installDir, selectedModel);
        log.success('Local model saved · ollama_chat/' + selectedModel + ' (kept across refresh and updates)');
      } else {
        log.info('Ollama is ready, but no chat model is installed (embedding/reranking models are not used for chat).');
        const pull = await confirm({
          message: 'Download the starter chat model llama3.2:3b now? This may download several GB.',
          initialValue: false,
        });
        if (isCancel(pull)) {
          cancel('Setup paused. Download a model later with: ollama pull llama3.2:3b');
          return 0;
        }
        if (pull) {
          spin.start('Downloading llama3.2:3b through Ollama');
          await run('ollama', ['pull', 'llama3.2:3b'], { cwd: installed.installDir, timeoutMs: 900000 });
          spin.stop('Starter model downloaded');
          await persistOllamaModel(installed.installDir, 'llama3.2:3b');
        }
      }
    }
  }

  if (target === 'remote' || target === 'both') {
    const keepGoing = await configureCatalogProviders(installed.installDir);
    if (!keepGoing) {
      cancel('Provider setup cancelled. Previously saved credentials were preserved.');
      return 0;
    }
  }

  const addCustom = await confirm({
    message: 'Would you like to add a custom OpenAI-compatible or Anthropic API endpoint?',
    initialValue: false,
  });
  if (isCancel(addCustom)) {
    cancel('Setup paused. You can add an API later with shadow-gateway provider add.');
    return 0;
  }
  if (addCustom) {
    note('API keys are entered in a hidden prompt and saved only in the private .env file.', 'Custom provider');
    await runCore(installed.installDir, ['add-provider']);
    await runCore(installed.installDir, ['refresh']);
  }

  await runCore(installed.installDir, ['refresh']);
  await runCore(installed.installDir, ['validate']);

  const addGlobal = await confirm({
    message: 'Install the permanent shadow-gateway command globally with npm?',
    initialValue: true,
  });
  let globalInstalled = false;
  if (isCancel(addGlobal)) {
    cancel('Setup completed. Global installation can be done later.');
  } else if (addGlobal) {
    if (!findExecutable('npm')) {
      log.warn('npm was not found. Use npx ' + PACKAGE_NAME + ' start or install Node.js/npm first.');
    } else {
      const globalSpin = spinner();
      globalSpin.start('Installing the permanent Shadow command');
      await runNpm(['install', '--global', PACKAGE_NAME + '@' + packageVersion], {
        cwd: installed.installDir, timeoutMs: 300000,
      });
      globalSpin.stop('Global command installed');
      globalInstalled = true;
    }
  }

  note([
    'Start the gateway:',
    '  ' + (globalInstalled ? 'shadow-gateway start' : 'npx ' + PACKAGE_NAME + ' start'),
    '',
    'Useful commands:',
    '  ' + (globalInstalled ? 'shadow-gateway status' : 'npx ' + PACKAGE_NAME + ' status'),
    '  ' + (globalInstalled ? 'shadow-gateway doctor' : 'npx ' + PACKAGE_NAME + ' doctor'),
    '  ' + (globalInstalled ? 'shadow-gateway provider add' : 'npx ' + PACKAGE_NAME + ' provider add'),
    '',
    'Community:',
    '  ' + (globalInstalled ? 'shadow-repository' : 'npx -p ' + PACKAGE_NAME + ' shadow-repository') + '  (⭐ star the repository)',
    '  ' + (globalInstalled ? 'shadow-feedback' : 'npx -p ' + PACKAGE_NAME + ' shadow-feedback') + '  (feedback and bug reports)',
    '',
    'Install folder: ' + installed.installDir,
    'OpenAI-compatible: http://127.0.0.1:4000/v1',
    'Anthropic Messages: http://127.0.0.1:4000',
  ].join('\n'), 'You are ready');
  log.message('⭐ Give Shadow a star: run shadow-repository');
  log.message('💬 Share feedback or report a problem: run shadow-feedback');
  log.message('You can also open these links anytime with the commands above.');
  outro('Shadow is ready. Your gateway, your rules.');
  return 0;
}

export function getConfiguredAliases(installDir) {
  try {
    const configText = readManagedTextFile(installDir, 'config/shadow.yaml', { missingOk: true });
    const config = parseYaml(configText || '') || {};
    return [...new Set((Array.isArray(config.model_list) ? config.model_list : [])
      .map((item) => item?.model_name).filter((name) => typeof name === 'string' && name))];
  } catch {
    return [];
  }
}

export async function showStatus(installDir) {
  let env = {};
  try {
    const envText = readManagedTextFile(installDir, '.env', { missingOk: true });
    if (envText !== null) env = parseDotEnv(envText);
  } catch {
    log.warn('Local environment file is missing or unsafe; refusing to read it.');
  }
  const url = process.env.SHADOW_BASE_URL || 'http://127.0.0.1:4000';
  try {
    const health = await fetch(url + '/health/liveliness', { signal: AbortSignal.timeout(4000) });
    if (!health.ok) {
      log.warn('Gateway responded with HTTP ' + health.status + '.');
      return 1;
    }
    log.success('Gateway online · ' + url);
    if (env.LITELLM_MASTER_KEY) {
      const models = await fetch(url + '/v1/models', {
        headers: { Authorization: 'Bearer ' + env.LITELLM_MASTER_KEY },
        signal: AbortSignal.timeout(5000),
      });
      if (models.ok) {
        const data = await models.json();
        log.success((Array.isArray(data.data) ? data.data.length : 0) + ' model aliases available through the API.');
      } else {
        let error = {};
        try { error = (await models.json()).error || {}; } catch { /* Non-JSON upstream response. */ }
        if (models.status === 400 && error.type === 'no_db_connection') {
          const aliases = getConfiguredAliases(installDir);
          if (aliases.length) {
            log.warn('LiteLLM model discovery requires a database with master-key auth in this runtime.');
            log.success(aliases.length + ' model aliases loaded from your local Shadow config: ' + aliases.join(', '));
            log.info('You can enter these aliases manually in clients while API catalog discovery is unavailable.');
          } else {
            log.warn('Model catalog needs a database and no local aliases could be read.');
          }
        } else {
          log.warn('Model catalog responded with HTTP ' + models.status + '.');
        }
      }
    } else {
      log.warn('Local master key is missing from the private .env file.');
    }
    return 0;
  } catch {
    log.warn('Gateway offline · ' + url);
    log.info('Start it with: shadow-gateway start');
    return 1;
  }
}

export function inspectInstallation(installDir, { platform = process.platform } = {}) {
  const check = (label, ok, detail = '') => ({ label, ok: Boolean(ok), detail });
  const pythonRelative = path.relative(path.resolve(installDir), getPythonVenvPath(installDir, platform));
  const litellmRelative = path.relative(
    path.resolve(installDir),
    path.join(installDir, '.venv', platform === 'win32' ? 'Scripts/litellm.exe' : 'bin/litellm'),
  );
  const manifest = getManagedRegularFile(installDir, '.shadow-cli.json');
  const python = getManagedRegularFile(installDir, pythonRelative);
  const litellm = getManagedRegularFile(installDir, litellmRelative);

  const checks = [
    check('Runtime directory', isManagedDirectory(installDir), isManagedDirectory(installDir) ? '' : 'missing or unsafe installation root'),
    check('CLI runtime manifest', Boolean(manifest)),
    check('Python environment', Boolean(python)),
    check('LiteLLM executable', Boolean(litellm)),
  ];

  let env = {};
  let envAvailable = false;
  try {
    const envText = readManagedTextFile(installDir, '.env', { missingOk: true });
    envAvailable = envText !== null;
    if (envText !== null) env = parseDotEnv(envText);
  } catch { /* Report an unsafe or unreadable environment without exposing its contents. */ }
  checks.push(check('Private environment', envAvailable && Object.keys(env).length > 0));
  checks.push(check('Local master key', typeof env.LITELLM_MASTER_KEY === 'string' && env.LITELLM_MASTER_KEY.length >= 16));

  let configOk = false;
  let configDetail = 'missing';
  try {
    const configText = readManagedTextFile(installDir, 'config/shadow.yaml', { missingOk: true });
    if (configText !== null) {
      const config = parseYaml(configText) || {};
      const modelList = Array.isArray(config.model_list) ? config.model_list : [];
      const names = modelList.map((item) => item?.model_name).filter(Boolean);
      configOk = new Set(names).size === names.length && names.includes('shadow-local') && names.includes('shadow-auto');
      configDetail = configOk ? names.length + ' model aliases' : 'required aliases missing or duplicated';

      const legacyOllamaChatAliases = modelList
        .filter((item) => {
          const alias = String(item?.model_name || '').toLowerCase();
          const model = String(item?.litellm_params?.model || '');
          const isLocalChatAlias = alias === 'shadow-local'
            || alias === 'shadow-auto'
            || /(?:^|[-_])local$/u.test(alias);
          return isLocalChatAlias && /^ollama\//iu.test(model);
        })
        .map((item) => String(item.model_name));
      if (legacyOllamaChatAliases.length > 0) {
        checks.push({
          label: 'Ollama chat adapter',
          ok: true,
          warning: true,
          detail: legacyOllamaChatAliases.join(', ') +
            ' use ollama/; local chat and tool calling should use ollama_chat/. Keep ollama/ for embeddings and reranking.',
        });
      }
    }
  } catch {
    configDetail = 'invalid or unsafe YAML';
  }
  checks.push(check('Gateway configuration', configOk, configDetail));

  if (platform !== 'win32') {
    for (const [label, relative] of [['.env permissions', '.env'], ['Gateway config permissions', 'config/shadow.yaml']]) {
      const target = getManagedRegularFile(installDir, relative);
      const privateMode = Boolean(target && (fs.lstatSync(target).mode & 0o077) === 0);
      checks.push(check(
        label,
        privateMode,
        privateMode ? 'owner-only' : 'must be a regular file inside the managed install directory with chmod 600',
      ));
    }
  }
  return checks;
}

export async function collectDoctorReport(installDir, {
  platform = process.platform,
  baseUrl = process.env.SHADOW_BASE_URL || 'http://127.0.0.1:4000',
  fetchImpl = globalThis.fetch,
  ollamaCheck = checkOllama,
} = {}) {
  const checks = inspectInstallation(installDir, { platform }).map((item) => ({
    id: item.label.toLowerCase().replace(/[^a-z0-9]+/gu, '_').replace(/^_|_$/gu, ''),
    label: item.label,
    status: item.warning ? 'warning' : item.ok ? 'ok' : 'error',
    ...(item.detail && item.label !== 'Runtime directory' ? { detail: item.detail } : {}),
  }));

  let gateway = { status: 'offline' };
  try {
    const origin = new URL(baseUrl).origin;
    const response = await fetchImpl(new URL('/health/liveliness', origin).toString(), {
      signal: AbortSignal.timeout(4000),
    });
    gateway = response.ok
      ? { status: 'online', httpStatus: response.status }
      : { status: 'offline', httpStatus: response.status };
  } catch {
    gateway = { status: 'offline' };
  }

  let ollama = { status: 'not_installed', modelCount: 0 };
  try {
    const result = await ollamaCheck();
    ollama = result.installed
      ? result.running
        ? { status: 'available', modelCount: result.models.length }
        : { status: 'unavailable', modelCount: 0 }
      : { status: 'not_installed', modelCount: 0 };
  } catch {
    ollama = { status: 'unavailable', modelCount: 0 };
  }

  const hasErrors = checks.some((item) => item.status === 'error') || gateway.status !== 'online';
  const hasWarnings = checks.some((item) => item.status === 'warning') || ollama.status === 'unavailable';
  return {
    schemaVersion: 1,
    command: 'doctor',
    status: hasErrors ? 'error' : hasWarnings ? 'warning' : 'ok',
    checks,
    gateway: {
      ...gateway,
      // Only expose the origin. Never echo URL credentials, paths, query strings or fragments.
      endpoint: (() => { try { return new URL(baseUrl).origin; } catch { return 'invalid'; } })(),
    },
    ollama,
  };
}

async function runDoctor(installDir, { json = false } = {}) {
  if (json) {
    const report = await collectDoctorReport(installDir);
    console.log(JSON.stringify(report, null, 2));
    return report.status === 'error' ? 1 : 0;
  }
  const checks = inspectInstallation(installDir);
  for (const item of checks) {
    const detail = item.detail ? ' · ' + item.detail : '';
    if (item.warning) {
      log.warn(item.label + ': WARNING' + detail);
    } else {
      (item.ok ? log.success : log.error)(item.label + ': ' + (item.ok ? 'OK' : 'PROBLEM') + detail);
    }
  }
  const ollama = await checkOllama();
  if (ollama.installed && ollama.running) log.success('Ollama: ' + (Array.isArray(ollama.chatModels) ? ollama.chatModels.length : getOllamaChatModelNames(ollama.models).length) + ' chat model(s)');
  else log.info('Ollama: ' + (ollama.installed ? 'installed, not responding (optional)' : 'optional and not installed'));
  if (checks.some((entry) => !entry.ok)) {
    log.info('Run shadow-gateway setup to repair the local installation. Existing credentials and local configuration are preserved.');
    return 1;
  }
  return showStatus(installDir);
}

function printHelp() {
  console.log([
    'Shadow · Self-hosted AI Gateway',
    'Commands and explanations / Comandos e explicações',
    '',
    'GENERAL / GERAL',
    '  shadow-help',
    '    EN: Display this complete command list.',
    '    PT: Exibe esta lista completa de comandos.',
    '  shadow-gateway',
    '    EN: Launch the interactive setup wizard (same as setup).',
    '    PT: Inicia o assistente interativo de configuração (equivalente a setup).',
    '  shadow-gateway setup',
    '    EN: Open the interactive installer to install, repair or configure Shadow.',
    '    PT: Abre o instalador interativo para instalar, reparar ou configurar a Shadow.',
    '  shadow-gateway onboard',
    '    EN: Alias for the interactive setup wizard.',
    '    PT: Atalho para o assistente interativo de configuração.',
    '  shadow-gateway --help | -h | help',
    '    EN: Display the complete command reference.',
    '    PT: Exibe a referência completa de comandos.',
    '  shadow-gateway --version | -v | version',
    '    EN: Print the installed CLI version.',
    '    PT: Exibe a versão instalada do CLI.',
    '',
    'GATEWAY / SERVIDOR',
    '  shadow-gateway start [--port 4000]',
    '    EN: Start the local API gateway, optionally on a custom port.',
    '    PT: Inicia o gateway de API local, opcionalmente em uma porta personalizada.',
    '  shadow-gateway status',
    '    EN: Check gateway health and configured model aliases.',
    '    PT: Verifica a saúde do gateway e os aliases de modelos configurados.',
    '  shadow-gateway web-shadow [--port 4173]',
    '    EN: Start the optional read-only web dashboard, bound to 127.0.0.1 only.',
    '    PT: Inicia o painel web opcional somente leitura, vinculado apenas a 127.0.0.1.',
    '  shadow-gateway doctor',
    '    EN: Diagnose the installation, runtime and configuration without repairing them.',
    '    PT: Diagnostica a instalação, o ambiente e as configurações sem fazer reparos.',
    '  shadow-gateway doctor --json',
    '    EN: Print a versioned, secret-safe JSON health report for automation.',
    '    PT: Exibe um relatório JSON versionado e sem segredos para automação.',
    '',
    'PROVIDERS / PROVEDORES',
    '  shadow-gateway provider [list]',
    '    EN: Show the provider catalog, activation status and custom providers.',
    '    PT: Mostra o catálogo de provedores, o status de ativação e os provedores personalizados.',
    '  shadow-gateway provider add',
    '    EN: Add a custom provider or API endpoint.',
    '    PT: Adiciona um provedor personalizado ou endpoint de API.',
    '  shadow-gateway provider refresh',
    '    EN: Regenerate the local gateway configuration from current provider settings.',
    '    PT: Regenera a configuração local do gateway com as definições atuais dos provedores.',
    '',
    'CLIENTS / CLIENTES',
    '  shadow-gateway clients',
    '    EN: Show the locations of setup guides for supported AI clients.',
    '    PT: Mostra onde encontrar os guias de integração dos clientes de IA compatíveis.',
    '',
    'MAINTENANCE / MANUTENÇÃO',
    '  shadow-gateway update',
    '    EN: Update the Shadow CLI and managed runtime using the published npm package.',
    '    PT: Atualiza o CLI da Shadow e o ambiente gerenciado usando o pacote publicado no npm.',
    '  shadow-gateway reinstall',
    '    EN: Clean-rebuild Shadow-managed dependencies; preserve credentials, API keys, user data and custom configuration.',
    '    PT: Reconstrói do zero as dependências gerenciadas pela Shadow; preserva chaves de API, dados e configurações personalizadas.',
    '',
    'COMMUNITY / COMUNIDADE',
    '  shadow-repository',
    '    EN: Open the official GitHub repository. Star the project to support its growth.',
    '    PT: Abre o repositório oficial no GitHub. Deixe sua estrela para apoiar o crescimento do projeto.',
    '  shadow-feedback',
    '    EN: Open GitHub to send feedback, report bugs or suggest improvements.',
    '    PT: Abre o GitHub para enviar feedback, relatar bugs ou sugerir melhorias.',
    '  shadow-gateway repository',
    '    EN: Alias for shadow-repository.',
    '    PT: Atalho equivalente ao comando shadow-repository.',
    '  shadow-gateway feedback',
    '    EN: Alias for shadow-feedback.',
    '    PT: Atalho equivalente ao comando shadow-feedback.',
    '',
    'INSTALLATION / INSTALAÇÃO',
    '  npx shadow-gateway',
    '    EN: Run the interactive installer without a global installation.',
    '    PT: Executa o instalador interativo sem instalação global.',
    '  npm install --global shadow-gateway',
    '    EN: Install the Shadow CLI globally.',
    '    PT: Instala o CLI da Shadow globalmente.',
    '',
    'EXAMPLES / EXEMPLOS',
    '  shadow-gateway provider list',
    '  shadow-gateway start --port 4000',
    '  shadow-gateway doctor',
    '  shadow-gateway web-shadow',
    '  shadow-repository',
    '  shadow-feedback',
  ].join('\n'));
}


export function compareVersions(current, latest) {
  const parse = (value) => String(value).replace(/^v/u, '').split(/[+-]/u, 1)[0].split('.').map((part) => Number(part));
  const a = parse(current); const b = parse(latest);
  if (a.length !== 3 || b.length !== 3 || [...a, ...b].some((part) => !Number.isInteger(part) || part < 0)) return 0;
  for (let i = 0; i < 3; i += 1) { if (b[i] > a[i]) return 1; if (b[i] < a[i]) return -1; }
  return 0;
}

export async function checkForCliUpdate(currentVersion, {
  installDir = getInstallDir(), fetchImpl = globalThis.fetch, now = Date.now(),
} = {}) {
  if (!currentVersion) return null;
  const cachePath = path.join(installDir, '.cache', 'npm-update-check.json');
  try {
    const cached = JSON.parse(fs.readFileSync(cachePath, 'utf8'));
    const ttl = cached.latestVersion ? UPDATE_CHECK_TTL_MS : UPDATE_CHECK_FAILURE_TTL_MS;
    if (cached.checkedAt && now - cached.checkedAt < ttl) {
      return cached.latestVersion && compareVersions(currentVersion, cached.latestVersion) > 0 ? cached.latestVersion : null;
    }
  } catch { /* No valid cache: check the registry. */ }
  const writeCache = (latestVersion) => {
    fs.mkdirSync(path.dirname(cachePath), { recursive: true, mode: 0o700 });
    const tempPath = cachePath + '.tmp';
    fs.writeFileSync(tempPath, JSON.stringify({ checkedAt: now, latestVersion }) + '\n', { mode: 0o600 });
    fs.renameSync(tempPath, cachePath);
  };
  try {
    const response = await fetchImpl(REGISTRY_LATEST_URL, { signal: AbortSignal.timeout(1800), headers: { Accept: 'application/json' } });
    if (!response.ok) { writeCache(null); return null; }
    const metadata = await response.json();
    const latestVersion = typeof metadata.version === 'string' ? metadata.version : '';
    if (!latestVersion) { writeCache(null); return null; }
    writeCache(latestVersion);
    return compareVersions(currentVersion, latestVersion) > 0 ? latestVersion : null;
  } catch { try { writeCache(null); } catch { /* Cache is optional. */ } return null; }
}

async function announceCliUpdate(currentVersion) {
  const latest = await checkForCliUpdate(currentVersion);
  if (latest) {
    log.warn('A new Shadow CLI version is available: ' + latest + ' (you have ' + currentVersion + ').');
    log.info('Update with: npm install --global ' + PACKAGE_NAME + '@latest');
    log.info('Or run: npx ' + PACKAGE_NAME + '@latest');
  }
}

export async function runCli(argv, { packageVersion, packageRoot = PACKAGE_ROOT } = {}) {
  const args = [...argv];
  const command = args.shift() || 'setup';
  if (['--version', '-v', 'version'].includes(command)) {
    console.log(packageVersion);
    return 0;
  }
  if (['--help', '-h', 'help'].includes(command)) {
    printHelp();
    return 0;
  }

  if (command === 'doctor') {
    const unsupported = args.filter((arg) => arg !== '--json');
    if (unsupported.length > 0) throw new Error('Unknown doctor option: ' + unsupported.join(' '));
    return runDoctor(getInstallDir(), { json: args.includes('--json') });
  }
  if (command === 'web-shadow') {
    const options = parseWebShadowArgs(args);
    return startWebShadow({ installDir: getInstallDir(), packageRoot, ...options });
  }
  await announceCliUpdate(packageVersion);
  if (command === 'repository' || command === 'shadow-repository') { openExternal(GITHUB_REPO); return 0; }
  if (command === 'feedback' || command === 'shadow-feedback') { openExternal(ISSUES_URL); return 0; }

  const installDir = getInstallDir();
  if (command === 'update') return updateCliAndRuntime(installDir, packageVersion);
  if (command === 'reinstall') {
    const approved = await confirm({ message: 'Remove and recreate only Shadow-managed dependencies? Credentials and local configuration will be preserved.', initialValue: false });
    if (isCancel(approved) || !approved) { log.info('Reinstallation cancelled.'); return 0; }
    await installCoreDependencies(installDir, packageRoot, packageVersion, { forceClean: true });
    log.success('Clean Shadow runtime installed. Your credentials and configuration were preserved.');
    return 0;
  }
  if (command === 'clients') {
    note([
      path.join(installDir, 'docs', 'client-integrations.md'),
      path.join(installDir, 'docs', 'pt-BR', 'integracao-clientes.md'),
    ].join('\n'), 'Client setup guides');
    return 0;
  }

  if (command === 'setup' || command === 'onboard') return interactiveInstall(packageVersion, packageRoot);
  const installed = await installCoreDependencies(installDir, packageRoot, packageVersion, { quiet: true });
  if (command === 'start') {
    const portIndex = args.indexOf('--port');
    if (portIndex >= 0 && args[portIndex + 1]) {
      return runCore(installed.installDir, ['start', '--port', args[portIndex + 1]]);
    }
    return runCore(installed.installDir, ['start']);
  }
  if (command === 'status') return showStatus(installDir);
  if (command === 'provider') {
    const subcommand = args.shift() || 'list';
    if (subcommand === 'add') return runCore(installDir, ['add-provider']);
    if (subcommand === 'refresh') return runCore(installDir, ['refresh']);
    if (subcommand === 'list') return runCore(installDir, ['configure']);
    throw new Error('Unknown provider command: ' + subcommand);
  }
  throw new Error('Unknown command: ' + command + '. Run shadow --help.');
}

export const __test__ = {
  getUvPath,
  collectDoctorReport,
  mergePath,
  withoutInheritedPythonEnv,
  PRIVATE_RUNTIME_FILES,
  ensurePython,
  run,
  capture,
  fetchInstaller,
  UV_INSTALLER_SHA256,
  cleanupStaleUvTempDirs,
  securePrivatePaths,
  getManagedRegularFile,
  installCoreDependenciesLocked,
  INSTALL_STATE_FILE,
  writeInstallState,
  ensureUv,
  runCore,
  readCatalog,
  readManagedTextFile,
};
