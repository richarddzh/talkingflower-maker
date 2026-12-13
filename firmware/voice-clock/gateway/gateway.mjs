import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { createServer } from 'node:https';
import { finished } from 'node:stream/promises';
import { pathToFileURL } from 'node:url';
import { dialog, MAX_INPUT, TurnError } from './providers.mjs';

function respond(res, status, body = Buffer.alloc(0)) {
  res.writeHead(status, { 'Content-Length': body.length, 'Cache-Control': 'no-store',
    Connection: 'close', 'Content-Type': status === 200 ? 'audio/wav' : 'application/octet-stream' });
  res.end(body);
}

export function handler(cfg, allowed) {
  const active = new Set(), last = new Map();
  return async (req, res) => {
    if (req.method !== 'POST' || req.url !== '/v1/dialog') return respond(res, 404);
    const token = /^Bearer ([A-Za-z0-9_-]{43})$/.exec(req.headers.authorization ?? '');
    const id = token && createHash('sha256').update(token[1]).digest('hex');
    if (!allowed.has(id)) return respond(res, 401);
    if (req.headers['content-type'] !== 'audio/wav' || req.headers['content-encoding']) return respond(res, 415);
    const bytes = Number(req.headers['content-length']);
    if (!Number.isSafeInteger(bytes) || bytes <= 44 || bytes > MAX_INPUT + 44 || bytes % 2) {
      return respond(res, 413);
    }
    if (active.has(id) || active.size >= 4 || Date.now() - (last.get(id) ?? 0) < 5000) return respond(res, 429);
    last.set(id, Date.now());
    active.add(id);
    const turn = new AbortController();
    const disconnected = () => turn.abort();
    res.once('close', disconnected);
    const uploadTimeout = setTimeout(() => req.destroy(), 12000);
    const overall = AbortSignal.any([turn.signal, AbortSignal.timeout(75000)]);
    try {
      const wav = Buffer.allocUnsafe(bytes);
      let n = 0;
      for await (const chunk of req) {
        if (n + chunk.length > bytes) throw new TurnError(413);
        chunk.copy(wav, n); n += chunk.length;
      }
      clearTimeout(uploadTimeout);
      if (n !== bytes || !req.complete) throw new TurnError(400);
      const answer = await dialog(wav, cfg, overall);
      overall.throwIfAborted();
      respond(res, 200, answer);
      await finished(res);
    } catch (e) {
      if (!res.destroyed && !res.headersSent) respond(res, overall.aborted ? 504 : e instanceof TurnError ? e.status : 502);
    } finally {
      clearTimeout(uploadTimeout);
      res.removeListener('close', disconnected);
      turn.abort();
      active.delete(id);
    }
  };
}

function setting(name) {
  if (!process.env[name]) throw new Error('Missing configuration');
  return process.env[name];
}

function main() {
  if (process.env.NODE_TLS_REJECT_UNAUTHORIZED === '0') throw new Error('TLS verification required');
  const cfg = { asrKey: setting('FLOWER_ASR_API_KEY'), agentKey: setting('FLOWER_AGENT_API_KEY'),
    botId: setting('FLOWER_AGENT_BOT_ID'), ttsKey: setting('FLOWER_TTS_API_KEY') };
  const lines = readFileSync(setting('FLOWER_DEVICE_HASHES_FILE'), 'utf8').trim().split(/\s+/).filter(Boolean);
  if (!lines.every(s => /^[a-f0-9]{64}$/.test(s))) throw new Error('Invalid device registry');
  const server = createServer({
    cert: readFileSync(setting('FLOWER_TLS_CERT_FILE')), key: readFileSync(setting('FLOWER_TLS_KEY_FILE')),
    minVersion: 'TLSv1.2', handshakeTimeout: 8000, headersTimeout: 8000,
    requestTimeout: 15000, connectionsCheckingInterval: 1000, maxHeaderSize: 4096,
  }, handler(cfg, new Set(lines)));
  server.maxConnections = 32;
  server.setTimeout(80000, socket => socket.destroy());
  server.on('error', () => { console.error('Gateway listener unavailable'); process.exitCode = 1; });
  server.listen(Number(process.env.FLOWER_PORT || 8443), process.env.FLOWER_BIND || '127.0.0.1');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try { main(); }
  catch { console.error('Gateway configuration invalid; check deployment settings'); process.exitCode = 1; }
}
