import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { gzipSync } from 'node:zlib';
import test from 'node:test';
import { capturedPCM, collectTTS, dialog, wavHeader } from './providers.mjs';
import { handler } from './gateway.mjs';

function recognition(text, last) {
  const json = gzipSync(Buffer.from(JSON.stringify({ result: { text } })));
  const b = Buffer.alloc(12);
  b.set([0x11, last ? 0x93 : 0x91, 0x11, 0]);
  b.writeInt32BE(last ? -3 : 1, 4);
  b.writeUInt32BE(json.length, 8);
  return Buffer.concat([b, json]);
}

test('one committed WAV goes through final ASR, Agent and the exact TTS voice', async t => {
  const pcm = Buffer.alloc(6402, 0x47), capture = Buffer.concat([wavHeader(pcm.length), pcm]);
  const frames = [];
  class LocalSpeech extends EventEmitter {
    constructor(url, options) {
      super();
      assert.equal(new URL(url).pathname, '/api/v3/sauc/bigmodel_nostream');
      assert.equal(options.headers['X-Api-Key'], 'asr-unit');
      queueMicrotask(() => this.emit('open'));
    }
    send(frame, callback) {
      frames.push(frame);
      callback();
      queueMicrotask(() => this.emit('message', recognition(frame[1] === 0x22 ? '最终文本' : '中间结果',
        frame[1] === 0x22), true));
    }
    terminate() {}
  }
  const fetchCalls = [];
  t.mock.method(globalThis, 'fetch', async (url, opts) => {
    const body = JSON.parse(opts.body);
    fetchCalls.push(url);
    assert.equal(opts.redirect, 'error');
    if (url === 'https://open.feedcoopapi.com/agent_api/agent/chat/completion') {
      assert.deepEqual(body.messages, [{ role: 'user', content: '最终文本' }]);
      assert.equal(body.bot_id, 'bot-unit');
      assert.equal(opts.headers.Authorization, 'Bearer agent-unit');
      return Response.json({ choices: [{ finish_reason: 'stop', message: { role: 'assistant', content: '你好！' } }] });
    }
    assert.equal(url, 'https://openspeech.bytedance.com/api/v3/tts/unidirectional');
    assert.equal(body.req_params.text, '你好！');
    assert.equal(body.req_params.speaker, 'S_yOMisdm22');
    assert.equal(opts.headers['X-Api-Resource-Id'], 'seed-icl-2.0');
    assert.equal(opts.headers['X-Api-Key'], 'tts-unit');
    assert.deepEqual(body.req_params.audio_params, { format: 'pcm', sample_rate: 16000 });
    return new Response('{"code":0,"data":"AQI="}\n{"code":20000000,"data":null}');
  });
  const reply = await dialog(capture, { asrKey: 'asr-unit', agentKey: 'agent-unit', botId: 'bot-unit',
    ttsKey: 'tts-unit' }, new AbortController().signal, LocalSpeech);
  assert.deepEqual(frames.map(f => f[1]), [0x10, 0x20, 0x22]);
  assert.deepEqual(Buffer.concat(frames.slice(1).map(f => f.subarray(8))), pcm);
  assert.equal(fetchCalls.length, 2);
  assert.deepEqual(capturedPCM(reply), Buffer.from([1, 2]));
});

test('a disconnect after an interim hypothesis never starts the paid Agent or TTS', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', () => { throw new Error('unexpected network call'); });
  class Interrupted extends EventEmitter {
    constructor() { super(); queueMicrotask(() => this.emit('open')); }
    send(_, cb) { cb(); queueMicrotask(() => { this.emit('message', recognition('旧结果', false), true); this.emit('close'); }); }
    terminate() {}
  }
  await assert.rejects(dialog(Buffer.concat([wavHeader(2), Buffer.alloc(2)]), {},
    new AbortController().signal, Interrupted));
  assert.equal(fetch.mock.callCount(), 0);
});

test('TTS requires completed, even-length PCM despite arbitrary HTTP chunk boundaries', async () => {
  const chunk = '{"code":0,"data":"AQI=","sentence":{"text":"花}\\""}}';
  const done = '{"code":20000000}';
  const bytes = Buffer.from(chunk + done);
  const fragmented = [...bytes].map(n => Buffer.from([n]));
  assert.deepEqual((await collectTTS(fragmented)).subarray(44), Buffer.from([1, 2]));
  for (const body of [chunk, chunk + '{"code":42}', chunk + done + chunk,
    '{"code":0,"data":"AA=="}' + done, '{"code":0,"data":"bad!"}' + done]) {
    await assert.rejects(collectTTS([Buffer.from(body)]));
  }
});

test('revoked or unknown devices are rejected without reading their upload', async () => {
  let code;
  await handler({}, new Set())({ method: 'POST', url: '/v1/dialog', headers: {
    authorization: `Bearer ${'A'.repeat(43)}`, 'content-type': 'audio/wav', 'content-length': '320044',
  } }, { writeHead(status) { code = status; }, end() {} });
  assert.equal(code, 401);
});
