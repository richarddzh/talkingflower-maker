import assert from "node:assert/strict";
import {webcrypto} from "node:crypto";
import test from "node:test";
import {flowerNumber, fragmentBytes, networkPayload, request} from "./flower-net.mjs";
import {AesCtrStream, beginSecurity1} from "./sec1.mjs";

const concat = (...parts) => Uint8Array.from(parts.flatMap(part => [...part]));

test("Security1 performs the standard no-PoP handshake and preserves one CTR byte stream", async () => {
    const subtle = webcrypto.subtle;
    const client = await beginSecurity1(subtle);
    assert.deepEqual([...client.command0.subarray(0, 9)], [16,1,90,37,162,1,34,10,32]);
    assert.deepEqual(client.command0.subarray(9), client.publicKey);

    const devicePair = await subtle.generateKey({name: "X25519"}, true, ["deriveBits"]);
    const devicePublic = new Uint8Array(await subtle.exportKey("raw", devicePair.publicKey));
    const clientPublic = await subtle.importKey("raw", client.publicKey, {name: "X25519"}, false, []);
    const shared = await subtle.deriveBits({name: "X25519", public: clientPublic}, devicePair.privateKey, 256);
    const key = await subtle.importKey("raw", shared, {name: "AES-CTR"}, false, ["encrypt"]);
    const random = Uint8Array.from({length: 16}, (_, i) => i + 1);
    const deviceStream = new AesCtrStream(key, random, subtle);
    const response0 = concat([16,1,90,57,8,1,170,1,52,18,32], devicePublic, [26,16], random);

    const finish = await client.acceptResponse0(response0);
    assert.deepEqual([...finish.command1.subarray(0, 9)], [16,1,90,39,8,2,178,1,34]);
    const clientProof = finish.command1.subarray(11);
    assert.deepEqual(await deviceStream.update(clientProof), devicePublic);
    const deviceProof = await deviceStream.update(client.publicKey);
    const response1 = concat([16,1,90,39,8,3,186,1,34,26,32], deviceProof);
    const clientStream = await finish.acceptResponse1(response1);

    const requestPlain = Uint8Array.from({length: 23}, (_, i) => i + 20);
    const encryptedA = await clientStream.update(requestPlain.subarray(0, 5));
    const encryptedB = await clientStream.update(requestPlain.subarray(5));
    assert.deepEqual(concat(await deviceStream.update(encryptedA), await deviceStream.update(encryptedB)), requestPlain);
    const responsePlain = Uint8Array.of(6,5,4,3,2);
    const encryptedResponse = await deviceStream.update(responsePlain);
    assert.deepEqual(await clientStream.update(encryptedResponse), responsePlain);
});

test("the spoken number is exactly two decimal digits, including its leading zero", () => {
    for (const number of ["00", "07", "42", "99"]) assert.equal(flowerNumber(`Flower-${number}`), number);
    for (const name of [undefined, "Flower-7", "Flower-007", "Flower-0F", "Flower-07\n"]) {
        assert.equal(flowerNumber(name), undefined);
    }
});

test("count SSID bytes without trimming; an explicitly open network carries no password", () => {
    const ssid = " 家庭 ";
    const bytes = new TextEncoder().encode(ssid);
    assert.deepEqual(networkPayload(ssid, "unused", true), Uint8Array.of(0, bytes.length, 0, ...bytes));
    for (const name of ["", "花".repeat(11), "a\0b"]) assert.throws(() => networkPayload(name, "", true), /ssid/);
    assert.throws(() => networkPayload("home", "short", false), /password/);
    assert.throws(() => networkPayload("home", "q".repeat(64), false), /password/);
    assert.equal(networkPayload("home", "a".repeat(64), false).length, 71);
});

test("fragment offsets and queries preserve one little-endian txid and reject misrouted receipts", async () => {
    const id = 0x12345678, header = [0x78, 0x56, 0x34, 0x12];
    const payload = networkPayload("home", "p".repeat(30), false);
    const replies = [[1, ...header], [1, ...header], [1, ...header], [2, ...header],
        [5, ...header], [5, ...header], [5, 0, 0, 0, 0], [5]];
    const writes = [], ep = {
        async writeValueWithResponse(f) { writes.push([...f]); },
        async readValue() { return new DataView(Uint8Array.from(replies.shift()).buffer); },
    };
    for (let offset = 0; offset < payload.length; offset += fragmentBytes)
        assert.equal(await request(ep, 1, id, payload, offset), offset + fragmentBytes < payload.length ? 1 : 2);
    assert.equal(await request(ep, 2, id), 5);
    assert.equal(await request(ep, 3, id), 5);
    assert.ok(writes.every(w => w.length <= 20), "fits an unnegotiated 23-byte ATT MTU");
    assert.deepEqual(writes.slice(0, -2).map(w => w[7]), [0,11,22,33]);
    assert.deepEqual(writes.slice(0, -2).flatMap(w => w.slice(9)), [...payload]);
    assert.deepEqual(writes.slice(-2), [[2, ...header], [3, ...header]]);
    await assert.rejects(request(ep, 2, id), /receipt/);
    await assert.rejects(request(ep, 2, id), /receipt/);
});
