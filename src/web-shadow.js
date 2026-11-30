import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';
import { parse as parseYaml } from 'yaml';

const MODULE_DIR = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_PACKAGE_ROOT = path.resolve(MODULE_DIR, '..');
const DEFAULT_INSTALL_DIR = path.join(os.homedir(), '.shadow');
const DEFAULT_PORT = 4173;
const LOOPBACK_HOST = '127.0.0.1';
const ALLOWED_HOSTS = new Set(['127.0.0.1', 'localhost']);
const SECURITY_HEADERS = Object.freeze({
  'Content-Security-Policy': "default-src 'none'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'no-referrer',
  'Cache-Control': 'no-store',
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
  'Cross-Origin-Resource-Policy': 'same-origin',
});

export function parseWebShadowArgs(args = []) {
  const parsed = { port: DEFAULT_PORT };
  for (let index = 0; index < args.length; index += 1) {
    const arg = args[index];
    if (arg !== '--port') throw new Error('Unknown web-shadow option: ' + arg + '. The interface always binds to 127.0.0.1.');
    const raw = args[index + 1];
    if (!raw || !/^\d+$/u.test(raw)) throw new Error('web-shadow --port requires an integer between 1 and 65535.');
    const port = Number(raw);
    if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('web-shadow --port must be between 1 and 65535.');
    parsed.port = port;
    index += 1;
  }
  return parsed;
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/gu, (character) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[character]);
}

function readConfiguredAliases(installDir) {
  const root = path.resolve(installDir);
  const configPath = path.join(root, 'config', 'shadow.yaml');
  try {
    const rootStat = fs.lstatSync(root);
    if (!rootStat.isDirectory() || rootStat.isSymbolicLink()) return [];
    const configDir = path.join(root, 'config');
    const directoryStat = fs.lstatSync(configDir);
    if (!directoryStat.isDirectory() || directoryStat.isSymbolicLink()) return [];
    const stat = fs.lstatSync(configPath);
    if (!stat.isFile() || stat.isSymbolicLink() || stat.size > 1024 * 1024) return [];
    const parsed = parseYaml(fs.readFileSync(configPath, 'utf8')) || {};
    const list = Array.isArray(parsed.model_list) ? parsed.model_list : [];
    return [...new Set(list.map((entry) => entry?.model_name)
      .filter((name) => typeof name === 'string' && name.trim())
      .map((name) => name.trim().slice(0, 128))
      .filter((name) => /^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$/u.test(name)
        && !/(?:sk-|rk-|pk-|bearer|api[_-]?key|token|password)/iu.test(name)
        && !/^[a-f0-9]{32,}$/iu.test(name)))].slice(0, 100);
  } catch {
    return [];
  }
}

function getLoopbackGatewayOrigin(baseUrl) {
  try {
    const url = new URL(baseUrl);
    if (url.protocol !== 'http:' || url.username || url.password || url.search || url.hash) return null;
    const hostname = url.hostname.toLowerCase();
    if (!ALLOWED_HOSTS.has(hostname)) return null;
    return url.origin;
  } catch {
    return null;
  }
}

async function fetchGatewayStatus(fetchImpl, baseUrl) {
  const origin = getLoopbackGatewayOrigin(baseUrl);
  if (!origin) return 'offline';
  try {
    const response = await fetchImpl(new URL('/health/liveliness', origin), {
      signal: AbortSignal.timeout(2500),
      redirect: 'error',
      headers: { Accept: 'text/plain, application/json' },
    });
    return response.ok ? 'online' : 'offline';
  } catch {
    return 'offline';
  }
}

async function fetchOllamaStatus(fetchImpl) {
  try {
    const response = await fetchImpl('http://127.0.0.1:11434/api/tags', {
      signal: AbortSignal.timeout(2500),
      redirect: 'error',
      headers: { Accept: 'application/json' },
    });
    if (!response.ok) return { status: 'unavailable', modelCount: 0 };
    const data = await response.json();
    const models = Array.isArray(data.models) ? data.models : [];
    const chatModels = models.filter((model) => {
      const name = String(model?.name || '').trim();
      if (!name) return false;
      const capabilities = Array.isArray(model?.capabilities)
        ? model.capabilities.map((item) => String(item).toLowerCase())
        : [];
      if (capabilities.length > 0) {
        return capabilities.some((capability) => ['completion', 'chat', 'tools', 'vision', 'thinking'].includes(capability));
      }
      return !/(embed|embedding|rerank|whisper|tts)/iu.test(name);
    });
    return { status: 'available', modelCount: chatModels.length };
  } catch {
    return { status: 'unavailable', modelCount: 0 };
  }
}

export async function collectWebShadowStatus({
  installDir = DEFAULT_INSTALL_DIR,
  baseUrl = process.env.SHADOW_BASE_URL || 'http://127.0.0.1:4000',
  fetchImpl = globalThis.fetch,
} = {}) {
  const [gateway, ollama] = await Promise.all([
    fetchGatewayStatus(fetchImpl, baseUrl),
    fetchOllamaStatus(fetchImpl),
  ]);
  return {
    gateway: { status: gateway, endpoint: getLoopbackGatewayOrigin(baseUrl) || 'not configured' },
    ollama,
    aliases: readConfiguredAliases(installDir),
  };
}

function parseLoopbackAuthority(value) {
  try {
    const parsed = new URL('http://' + String(value || ''));
    if (parsed.username || parsed.password || parsed.pathname !== '/' || parsed.search || parsed.hash) return null;
    const hostname = parsed.hostname.toLowerCase();
    if (!ALLOWED_HOSTS.has(hostname)) return null;
    return { hostname, port: parsed.port || '80' };
  } catch {
    return null;
  }
}

function requestHostAllowed(req, port) {
  const authority = parseLoopbackAuthority(req.headers.host);
  return Boolean(authority && authority.port === String(port));
}

function originAllowed(req, port) {
  const fetchSite = String(req.headers['sec-fetch-site'] || '').toLowerCase();
  if (fetchSite === 'cross-site') return false;
  const origin = req.headers.origin;
  if (origin === undefined) return true;
  try {
    const parsed = new URL(String(origin));
    if (parsed.protocol !== 'http:' || parsed.username || parsed.password
      || parsed.pathname !== '/' || parsed.search || parsed.hash) return false;
    const originAuthority = parseLoopbackAuthority(parsed.host);
    const requestAuthority = parseLoopbackAuthority(req.headers.host);
    return Boolean(originAuthority && requestAuthority
      && originAuthority.port === String(port)
      && originAuthority.hostname === requestAuthority.hostname);
  } catch {
    return false;
  }
}

function send(res, status, contentType, body, method = 'GET', extraHeaders = {}) {
  const payload = Buffer.from(body);
  res.writeHead(status, {
    ...SECURITY_HEADERS,
    'Content-Type': contentType,
    'Content-Length': payload.length,
    ...extraHeaders,
  });
  res.end(method === 'HEAD' ? undefined : payload);
}

function renderPage(status, language = 'en') {
  const pt = language === 'pt';
  const labels = pt
    ? { subtitle: 'Painel local somente leitura', local: 'SOMENTE NESTE DISPOSITIVO', gateway: 'Gateway', ollama: 'Ollama', aliases: 'Aliases configurados', online: 'Online', offline: 'Offline', available: 'Disponível', unavailable: 'Indisponível', models: (count) => count + ' modelo(s) local(is)', empty: 'Nenhum alias encontrado na configuração local.', refresh: 'Atualização automática a cada 15 segundos. Nenhuma chave ou configuração privada é exibida.' }
    : { subtitle: 'Read-only local dashboard', local: 'THIS DEVICE ONLY', gateway: 'Gateway', ollama: 'Ollama', aliases: 'Configured aliases', online: 'Online', offline: 'Offline', available: 'Available', unavailable: 'Unavailable', models: (count) => count + ' local model(s)', empty: 'No aliases found in the local configuration.', refresh: 'Auto-refreshes every 15 seconds. No keys or private configuration are displayed.' };
  const gatewayOnline = status.gateway.status === 'online';
  const ollamaAvailable = status.ollama.status === 'available';
  const aliasItems = status.aliases.length
    ? status.aliases.map((alias) => '<li>' + escapeHtml(alias) + '</li>').join('')
    : '<li class="empty">' + labels.empty + '</li>';
  return `<!doctype html>
<html lang="${pt ? 'pt-BR' : 'en'}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="refresh" content="15">
  <title>Shadow Gateway</title>
  <link rel="stylesheet" href="/styles.css">
</head>
<body>
  <main>
    <header>
      <div class="brand"><div class="mark" aria-hidden="true">S</div><div><h1>Shadow Gateway</h1><p class="subtitle">${labels.subtitle}</p></div></div>
      <div class="local">${labels.local}</div>
    </header>
    <section class="grid" aria-label="Runtime status">
      <article class="card"><h2>${labels.gateway}</h2><p class="value status"><span class="dot ${gatewayOnline ? 'ok' : ''}" aria-hidden="true"></span>${gatewayOnline ? labels.online : labels.offline}</p><p class="detail">${escapeHtml(status.gateway.endpoint)}</p></article>
      <article class="card"><h2>${labels.ollama}</h2><p class="value status"><span class="dot ${ollamaAvailable ? 'ok' : 'warn'}" aria-hidden="true"></span>${ollamaAvailable ? labels.available : labels.unavailable}</p><p class="detail">${labels.models(status.ollama.modelCount)}</p></article>
      <article class="card"><h2>${labels.aliases}</h2><p class="value">${status.aliases.length}</p><p class="detail">${pt ? 'Somente nomes públicos dos aliases' : 'Alias names only'}</p></article>
    </section>
    <section class="card aliases"><h2>${labels.aliases}</h2><ul class="alias-list">${aliasItems}</ul></section>
    <footer>${labels.refresh}</footer>
  </main>
</body>
</html>`;
}

export function createWebShadowServer({
  installDir = DEFAULT_INSTALL_DIR,
  packageRoot = DEFAULT_PACKAGE_ROOT,
  baseUrl = process.env.SHADOW_BASE_URL || 'http://127.0.0.1:4000',
  fetchImpl = globalThis.fetch,
} = {}) {
  const cssPath = path.join(packageRoot, 'web-shadow', 'styles.css');
  let css = '';
  try {
    const stat = fs.lstatSync(cssPath);
    if (stat.isFile() && !stat.isSymbolicLink()) css = fs.readFileSync(cssPath, 'utf8');
  } catch { /* Missing styles must not prevent a safe read-only status page. */ }

  const server = http.createServer(async (req, res) => {
    const address = serverAddressPort(server);
    if (!requestHostAllowed(req, address) || !originAllowed(req, address)) {
      send(res, 421, 'text/plain; charset=utf-8', 'Misdirected Request', req.method);
      return;
    }
    if (req.method !== 'GET' && req.method !== 'HEAD') {
      send(res, 405, 'text/plain; charset=utf-8', 'Method Not Allowed', req.method, { Allow: 'GET, HEAD' });
      return;
    }
    let pathname;
    try { pathname = new URL(req.url || '/', 'http://127.0.0.1').pathname; }
    catch { send(res, 400, 'text/plain; charset=utf-8', 'Bad Request', req.method); return; }

    if (pathname === '/styles.css') {
      send(res, 200, 'text/css; charset=utf-8', css, req.method);
      return;
    }
    if (pathname === '/api/status') {
      const status = await collectWebShadowStatus({ installDir, baseUrl, fetchImpl });
      send(res, 200, 'application/json; charset=utf-8', JSON.stringify(status), req.method);
      return;
    }
    if (pathname === '/') {
      const status = await collectWebShadowStatus({ installDir, baseUrl, fetchImpl });
      const language = String(req.headers['accept-language'] || '').toLowerCase().startsWith('pt') ? 'pt' : 'en';
      send(res, 200, 'text/html; charset=utf-8', renderPage(status, language), req.method);
      return;
    }
    send(res, 404, 'text/plain; charset=utf-8', 'Not Found', req.method);
  });
  server.headersTimeout = 5000;
  server.requestTimeout = 5000;
  server.keepAliveTimeout = 1000;
  server.maxHeadersCount = 64;
  server.maxConnections = 32;
  return server;
}

function serverAddressPort(server) {
  const address = server.address();
  return address && typeof address === 'object' ? address.port : DEFAULT_PORT;
}

export async function listenWebShadow(server, port = DEFAULT_PORT) {
  await new Promise((resolve, reject) => {
    const onError = (error) => { server.off('listening', onListening); reject(error); };
    const onListening = () => { server.off('error', onError); resolve(); };
    server.once('error', onError);
    server.once('listening', onListening);
    server.listen(port, LOOPBACK_HOST);
  });
  return server.address();
}

export async function startWebShadow({ installDir, packageRoot, port = DEFAULT_PORT, baseUrl } = {}) {
  const server = createWebShadowServer({ installDir, packageRoot, baseUrl });
  const address = await listenWebShadow(server, port);
  // Install termination handlers before announcing readiness. Service managers
  // and launchers may send SIGTERM as soon as the readiness marker is written;
  // publishing that marker first leaves a race where Node applies the default
  // signal action instead of closing the listener gracefully.
  const stopped = new Promise((resolve) => {
    let closing = false;
    const close = () => {
      if (closing) return;
      closing = true;
      server.close(() => resolve(0));
    };
    const onClose = () => {
      process.off('SIGINT', close);
      process.off('SIGTERM', close);
      resolve(0);
    };
    server.once('close', onClose);
    process.once('SIGINT', close);
    process.once('SIGTERM', close);
  });
  const url = 'http://' + LOOPBACK_HOST + ':' + address.port + '/';
  console.log('Shadow Web is running at ' + url);
  console.log('Read-only local dashboard. Press Ctrl+C to stop.');
  return stopped;
}

export const WEB_SHADOW_DEFAULT_PORT = DEFAULT_PORT;
