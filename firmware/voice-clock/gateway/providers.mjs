import { randomUUID } from 'node:crypto';
import { gunzipSync } from 'node:zlib';
import WebSocket from 'ws';

const ASR = 'wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_nostream';
const AGENT = 'https://open.feedcoopapi.com/agent_api/agent/chat/completion';
const TTS = 'https://openspeech.bytedance.com/api/v3/tts/unidirectional';
const ASR_LIMIT = 65536;
export const MAX_INPUT = 320000, MAX_REPLY = 960000;

export class TurnError extends Error {
  constructor(status = 502) { super('Dialog unavailable'); this.status = status; }
}

export function wavHeader(size) {
  const b = Buffer.alloc(44);
  b.write('RIFF'); b.writeUInt32LE(size + 36, 4); b.write('WAVEfmt ', 8);
  b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22);
  b.writeUInt32LE(16000, 24); b.writeUInt32LE(32000, 28);
  b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34);
  b.write('data', 36); b.writeUInt32LE(size, 40);
  return b;
}

export function capturedPCM(wav) {
  const size = wav.length - 44;
  if (size <= 0 || size > MAX_INPUT || size % 2 || !wav.subarray(0, 44).equals(wavHeader(size))) {
    throw new TurnError(400);
  }
  return wav.subarray(44);
}

function frame(typeFlags, serialization, payload) {
  const b = Buffer.allocUnsafe(8 + payload.length);
  b.set([0x11, typeFlags, serialization << 4, 0]); // V1, four-byte header, no compression
  b.writeUInt32BE(payload.length, 4); payload.copy(b, 8);
  return b;
}

export function finalASR(b) {
  if (b.length < 8 || b[0] >> 4 !== 1 || b.length > ASR_LIMIT) throw new TurnError();
  const header = (b[0] & 15) * 4, flags = b[1] & 15;
  if (header < 4 || (b[1] >> 4) !== 9 || flags > 3 || (b[2] >> 4) !== 1) throw new TurnError();
  const pos = header + ((flags & 1) ? 4 : 0); // Some responses include a sequence number.
  if (pos + 4 > b.length || b.readUInt32BE(pos) !== b.length - pos - 4) throw new TurnError();
  let payload = b.subarray(pos + 4);
  if ((b[2] & 15) === 1) payload = gunzipSync(payload, { maxOutputLength: ASR_LIMIT });
  else if (b[2] & 15) throw new TurnError();
  const event = JSON.parse(payload.toString('utf8'));
  if (event.code != null && ![0, 20000000].includes(event.code)) throw new TurnError();
  if (!(flags & 2)) return null; // Never use an interim hypothesis, even if the socket closes.
  const result = Array.isArray(event.result) ? event.result[0] : event.result;
  const text = typeof result?.text === 'string' && result.text.trim();
  if (!text) throw new TurnError(422);
  if (Buffer.byteLength(text) > 4096) throw new TurnError();
  return text;
}

function recognize(pcm, key, signal, Socket) {
  signal.throwIfAborted();
  return new Promise((resolve, reject) => {
    const ws = new Socket(ASR, {
      headers: { 'X-Api-Key': key, 'X-Api-Resource-Id': 'volc.seedasr.sauc.duration',
        'X-Api-Request-Id': randomUUID(), 'X-Api-Sequence': '-1' },
      maxPayload: ASR_LIMIT, perMessageDeflate: false, followRedirects: false,
      rejectUnauthorized: true, handshakeTimeout: 8000,
    });
    let timer, done = false, finalSent = false, offset = 0, responses = 0;
    function finish(err, text) {
      if (done) return;
      done = true;
      clearTimeout(timer);
      signal.removeEventListener('abort', aborted);
      ws.terminate();
      if (err) reject(err); else resolve(text);
    }
    const aborted = () => finish(new TurnError(504));
    signal.addEventListener('abort', aborted, { once: true });
    ws.on('error', () => finish(new TurnError()));
    ws.on('unexpected-response', (_, res) => {
      res.destroy();
      finish(new TurnError(res.statusCode === 429 ? 429 : 502));
    });
    ws.on('close', () => finish(new TurnError()));
    ws.on('message', (message, binary) => {
      try {
        if (!binary || ++responses > 128) throw new TurnError();
        const text = finalASR(message);
        if (text !== null) {
          if (!finalSent) throw new TurnError();
          finish(null, text);
        }
      } catch (e) { finish(e); }
    });
    function sendAudio() {
      if (done) return;
      const piece = pcm.subarray(offset, offset + 6400); // 200 ms, including the final (possibly short) block
      offset += piece.length;
      finalSent = offset === pcm.length;
      ws.send(frame(finalSent ? 0x22 : 0x20, 0, piece), err => {
        if (err) finish(new TurnError());
        else if (!done && !finalSent) timer = setTimeout(sendAudio, 200);
      });
    }
    ws.once('open', () => {
      const metadata = { user: { uid: 'flower' }, audio: { format: 'pcm', codec: 'raw',
        rate: 16000, bits: 16, channel: 1, language: 'zh-CN' },
        request: { model_name: 'bigmodel', enable_itn: true, enable_punc: true } };
      ws.send(frame(0x10, 1, Buffer.from(JSON.stringify(metadata))),
        err => err ? finish(new TurnError()) : sendAudio());
    });
  });
}

async function post(url, headers, body, signal) {
  const res = await fetch(url, { method: 'POST', redirect: 'error', signal,
    headers: { 'content-type': 'application/json', accept: 'application/json',
      'accept-encoding': 'identity', ...headers }, body: JSON.stringify(body) });
  if (res.status !== 200 || !res.body) {
    await res.body?.cancel();
    throw new TurnError(res.status === 429 ? 429 : 502);
  }
  return res.body;
}

async function ask(text, cfg, signal) {
  const stream = await post(AGENT, { Authorization: `Bearer ${cfg.agentKey}`, ServiceName: 'ask_echo' },
    { bot_id: cfg.botId, stream: false, messages: [{ role: 'user', content: text }],
      extension_options: { disable_citation: true, disable_follow_up: true,
        disable_image_text_mix: true, disable_video_text_mix: true, disable_text_to_image: true } }, signal);
  const parts = [];
  let size = 0;
  for await (const chunk of stream) {
    if ((size += chunk.length) > 262144) throw new TurnError();
    parts.push(chunk);
  }
  const body = JSON.parse(Buffer.concat(parts).toString('utf8'));
  const choice = body.choices?.[0], msg = choice?.message;
  if (body.error || body.ResponseMetadata?.Error || (body.code != null && body.code !== 0) ||
      choice?.finish_reason !== 'stop' || msg?.role !== 'assistant' ||
      typeof msg.content !== 'string' || !msg.content.trim()) throw new TurnError();
  const chars = Array.from(msg.content.trim());
  return chars.length <= 100 ? chars.join('') : chars.slice(0, 99).join('') + '…';
}

// Each provider event is a JSON object; it need not align with HTTP chunks or lines.
async function* ttsEvents(stream) {
  let parts = [], depth = 0, quoted = false, escaped = false, total = 0;
  for await (const chunk of stream) {
    const b = Buffer.from(chunk);
    if ((total += b.length) > 2 * 1024 * 1024) throw new TurnError();
    let start = depth ? 0 : -1;
    for (let i = 0; i < b.length; ++i) {
      const c = b[i];
      if (!depth) {
        if (c === 32 || c === 10 || c === 13 || c === 9) continue;
        if (c !== 123) throw new TurnError();
        depth = 1; start = i;
      } else if (quoted) {
        if (escaped) escaped = false;
        else if (c === 92) escaped = true;
        else if (c === 34) quoted = false;
      } else if (c === 34) quoted = true;
      else if (c === 123) ++depth;
      else if (c === 125 && --depth === 0) {
        parts.push(b.subarray(start, i + 1));
        yield JSON.parse(Buffer.concat(parts).toString('utf8'));
        parts = []; start = -1;
      }
    }
    if (start >= 0) parts.push(b.subarray(start));
  }
  if (depth) throw new TurnError();
}

export async function collectTTS(stream) {
  const parts = [];
  let size = 0, ended = false, count = 0;
  for await (const event of ttsEvents(stream)) {
    if (++count > 2048 || ended || ![0, 20000000].includes(event.code)) throw new TurnError();
    if (event.data != null) {
      if (typeof event.data !== 'string') throw new TurnError();
      const bytes = Buffer.from(event.data, 'base64');
      if (bytes.toString('base64') !== event.data || (size += bytes.length) > MAX_REPLY) throw new TurnError();
      parts.push(bytes);
    }
    ended = event.code === 20000000;
  }
  if (!ended || !size || size % 2) throw new TurnError();
  return Buffer.concat([wavHeader(size), ...parts], size + 44);
}

async function speak(text, key, signal) {
  const stream = await post(TTS, {
    'X-Api-Key': key, 'X-Api-Resource-Id': 'seed-icl-2.0', 'X-Api-Connect-Id': randomUUID(),
  }, { user: { uid: 'flower' }, event: 200, req_params: { text, speaker: 'S_yOMisdm22',
    audio_params: { format: 'pcm', sample_rate: 16000 } } }, signal);
  return collectTTS(stream);
}

export async function dialog(wav, cfg, signal, Socket = WebSocket) {
  async function stage(ms, run) {
    const bounded = AbortSignal.any([signal, AbortSignal.timeout(ms)]);
    try { bounded.throwIfAborted(); return await run(bounded); }
    catch (e) { if (bounded.aborted) throw new TurnError(504); throw e; }
  }
  const pcm = capturedPCM(wav);
  const text = await stage(23000, s => recognize(pcm, cfg.asrKey, s, Socket));
  const answer = await stage(27000, s => ask(text, cfg, s));
  return stage(24000, s => speak(answer, cfg.ttsKey, s));
}
