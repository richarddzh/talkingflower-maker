import assert from "node:assert/strict";
import test from "node:test";
import {connectForSetup, flowerNumber, fragmentBytes, networkPayload, request} from "./flower-net.mjs";

test("a failed post-pairing probe names the failing operation and frees the connection", async () => {
    const endpoint = {
        async writeValueWithResponse(frame) { assert.deepEqual([...frame], [2,1,0,0,0]); },
        async readValue() { throw new DOMException("Access denied", "NetworkError"); },
    };
    const gatt = {connected: true, disconnect() { this.connected = false; },
        async getPrimaryService() { return {getCharacteristic: () => endpoint}; }};
    await assert.rejects(connectForSetup({gatt}), /读取蓝牙回执失败（NetworkError/);
    assert.equal(gatt.connected, false);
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
