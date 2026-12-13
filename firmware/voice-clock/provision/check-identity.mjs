// Offline cross-language contract: a factory label must be accepted in the UI,
// fit the input control and exactly match the firmware's prefix and NVS length.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {makeIdentity, validIdentity} from "./identity.mjs";

const load = path => readFileSync(new URL(path, import.meta.url), "utf8");
const header = load("../components/network/include/clock_identity.h");
const prefix = header.match(/^#define CLOCK_ID_PREFIX "([^"]+)"$/m)[1];
const digits = Number(header.match(/^#define CLOCK_ID_HEX_CHARS (\d+)$/m)[1]);
const fieldMax = Number(load("./index.html").match(/id="identity"[^>]+maxlength="(\d+)"/)[1]);
const label = makeIdentity(Uint8Array.of(0, 0x11, 0x22, 0x33, 0xaa, 0xbb, 0xcc, 0xff));
assert.ok(validIdentity(label) && label.startsWith(prefix));
assert.equal(Buffer.byteLength(label) + 1, Buffer.byteLength(prefix) + digits + 1);
assert.match(label.slice(prefix.length), /^[0-9A-F]+$/);
assert.ok(fieldMax >= label.length);
for (const invalid of [label.slice(0, -8), label + "0", label.toLowerCase(), `${label}\n`]) {
    assert.ok(!validIdentity(invalid));
}
console.log(`Factory/browser/firmware identity: ${label.length} ASCII bytes + NUL. OK`);
