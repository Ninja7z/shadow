#!/usr/bin/env node
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { execFileSync, spawn } from 'node:child_process';
import { setTimeout as delay } from 'node:timers/promises';

const cliPath = process.argv[2] ? path.resolve(process.argv[2]) : '';
if (!cliPath || !fs.statSync(cliPath, { throwIfNoEntry: false })?.isFile()) {
  console.error('Usage: node scripts/verify-packaged-web-shadow.mjs <installed-package>/bin/shadow.js');
  process.exit(2);
}

async function reserveLoopbackPort() {
  const server = net.createServer();
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  const { port } = server.address();
  await new Promise((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
  return port;
}

function rawRequest(url, { method = 'GET', headers = {} } = {}) {
  return new Promise((resolve, reject) => {
    const request = http.request(url, { method, headers, timeout: 2500 }, (response) => {
      const chunks = [];
      response.on('data', (chunk) => chunks.push(chunk));
      response.on('end', () => resolve({
        status: response.statusCode,
        headers: response.headers,
        body: Buffer.concat(chunks).toString('utf8'),
      }));
    });
    request.once('timeout', () => request.destroy(new Error('HTTP request timed out')));
    request.once('error', reject);
    request.end();
  });
}

const tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'shadow-packaged-web-shadow-'));
const installDir = path.join(tempRoot, 'shadow-home');
fs.mkdirSync(path.join(installDir, 'config'), { recursive: true, mode: 0o700 });
fs.writeFileSync(
  path.join(installDir, 'config', 'shadow.yaml'),
  [
    'model_list:',
    '  - model_name: shadow-local',
    '    litellm_params:',
    '      model: openai/example',
    '      api_key: sk-shadow-package-test-secret',
    '  - model_name: sk-secret-alias-must-not-display',
  ].join('\n') + '\n',
  { mode: 0o600 },
);
fs.writeFileSync(path.join(installDir, '.env'), 'LITELLM_MASTER_KEY=shadow-package-test-secret-must-not-leak\n', { mode: 0o600 });

let child;
let childOutput = '';
try {
  const port = await reserveLoopbackPort();
  const base = `http://127.0.0.1:${port}`;
  const childEnv = {
    PATH: process.env.PATH || '/usr/bin:/bin',
    HOME: installDir,
    SHADOW_HOME: installDir,
    SHADOW_BASE_URL: 'https://example.invalid/private?token=do-not-display',
    NO_PROXY: '127.0.0.1,localhost',
    no_proxy: '127.0.0.1,localhost',
    NODE_ENV: 'test',
  };
  child = spawn(process.execPath, [cliPath, 'web-shadow', '--port', String(port)], {
    cwd: path.dirname(path.dirname(cliPath)),
    env: childEnv,
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  child.stdout.on('data', (chunk) => { childOutput += chunk.toString(); });
  child.stderr.on('data', (chunk) => { childOutput += chunk.toString(); });

  let ready = false;
  let lastError = 'server has not responded';
  const deadline = Date.now() + 10000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`web-shadow exited early (${child.exitCode}): ${childOutput}`);
    try {
      const response = await fetch(base + '/', { signal: AbortSignal.timeout(1000) });
      if (response.status === 200) { ready = true; break; }
      lastError = `unexpected startup HTTP ${response.status}`;
    } catch (error) {
      lastError = error.message;
    }
    await delay(100);
  }
  assert.ok(ready, `packaged web-shadow did not become ready: ${lastError}\n${childOutput}`);
  assert.match(childOutput, new RegExp(`127\\.0\\.0\\.1:${port}`));
  const listeners = execFileSync('ss', ['-H', '-ltn'], { encoding: 'utf8' })
    .split('\n')
    .filter((line) => line.includes(`:${port} `));
  assert.equal(listeners.length, 1, `expected one packaged dashboard listener for port ${port}: ${listeners.join(' | ')}`);
  assert.match(listeners[0], new RegExp(`\\s127\\.0\\.0\\.1:${port}\\s`));
  assert.doesNotMatch(listeners[0], new RegExp(`\\s(?:0\\.0\\.0\\.0|\\*|\\[::\\]):${port}\\s`));

  const page = await fetch(base + '/', { signal: AbortSignal.timeout(2500) });
  const html = await page.text();
  assert.equal(page.status, 200);
  assert.match(html, /Shadow Gateway/u);
  assert.match(html, /Read-only local dashboard/u);
  assert.match(html, /shadow-local/u);
  assert.doesNotMatch(html, /sk-shadow-package-test-secret|shadow-package-test-secret-must-not-leak|do-not-display|sk-secret-alias/u);
  assert.match(page.headers.get('content-security-policy') || '', /frame-ancestors 'none'/u);
  assert.equal(page.headers.get('x-content-type-options'), 'nosniff');
  assert.equal(page.headers.get('cache-control'), 'no-store');

  const statusResponse = await fetch(base + '/api/status', { signal: AbortSignal.timeout(2500) });
  const statusBody = await statusResponse.text();
  const status = JSON.parse(statusBody);
  assert.equal(statusResponse.status, 200);
  assert.deepEqual(status.gateway, { status: 'offline', endpoint: 'not configured' });
  assert.deepEqual(status.aliases, ['shadow-local']);
  assert.doesNotMatch(statusBody, /shadow-package-test-secret|do-not-display|example\.invalid/u);
  assert.equal(statusResponse.headers.get('access-control-allow-origin'), null);

  const css = await fetch(base + '/styles.css', { signal: AbortSignal.timeout(2500) });
  assert.equal(css.status, 200);
  assert.match(css.headers.get('content-type') || '', /text\/css/u);
  assert.match(await css.text(), /color-scheme: dark/u);

  const hostileHost = await rawRequest(base + '/api/status', { headers: { Host: 'attacker.example' } });
  assert.equal(hostileHost.status, 421);
  const hostileOrigin = await rawRequest(base + '/api/status', { headers: { Origin: 'http://attacker.example' } });
  assert.equal(hostileOrigin.status, 421);
  const crossSite = await rawRequest(base + '/api/status', { headers: { 'Sec-Fetch-Site': 'cross-site' } });
  assert.equal(crossSite.status, 421);
  const writeRequest = await rawRequest(base + '/api/status', { method: 'POST' });
  assert.equal(writeRequest.status, 405);
  assert.equal(writeRequest.headers.allow, 'GET, HEAD');
  const unknownRoute = await rawRequest(base + '/admin');
  assert.equal(unknownRoute.status, 404);
  const head = await rawRequest(base + '/', { method: 'HEAD' });
  assert.equal(head.status, 200);
  assert.equal(head.body, '');

  console.log('Packaged web-shadow smoke passed: loopback bind, HTML/CSS/status, secret-safe aliases, CSP, hostile Host/Origin, cross-site rejection, GET/HEAD-only API and 404 allowlist.');
} catch (error) {
  console.error(error.stack || error.message);
  if (childOutput) console.error(childOutput);
  process.exitCode = 1;
} finally {
  if (child && child.exitCode === null) {
    child.kill('SIGTERM');
    await Promise.race([
      new Promise((resolve) => child.once('exit', resolve)),
      delay(2500),
    ]);
    if (child.exitCode === null) child.kill('SIGKILL');
  }
  fs.rmSync(tempRoot, { recursive: true, force: true });
}
