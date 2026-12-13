// ESP-IDF SessionData / Sec2Payload (SRP-6a, RFC 5054 3072-bit group,
// SHA-512). This client intentionally rejects the original fixed-IV profile.
const enc = new TextEncoder();
const N = BigInt("0x" +
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74" +
    "020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F1437" +
    "4FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED" +
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF05" +
    "98DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB" +
    "9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B" +
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF695581718" +
    "3995497CEA956AE515D2261898FA051015728E5A8AAAC42DAD33170D04507A33A8" +
    "5521ABDF1CBA64ECFB850458DBEF0A8AEA71575D060C7DB3970F85A6E1E4C7AB" +
    "F5AE8CDB0933D71E8C94E04A25619DCEE3D2261AD2EE6BF12FFA06D98A0864" +
    "D87602733EC86A64521F2B18177B200CBBE117577A615D6C770988C0BAD946E208" +
    "E24FA074E5AB3143DB5BFCE0FD108E4B82D120A93AD2CAFFFFFFFFFFFFFFFF");
const g = 5n;

function requireValue(ok) {
    if (!ok) throw new Error("配网身份、口令或协议不匹配。");
}
function join(...arrays) {
    const result = new Uint8Array(arrays.reduce((n, a) => n + a.length, 0));
    let offset = 0;
    for (const a of arrays) { result.set(a, offset); offset += a.length; }
    return result;
}
function number(bytes) {
    let value = 0n;
    for (const b of bytes) value = value * 256n + BigInt(b);
    return value;
}
function bytes(n, width = 0) {
    const h = n.toString(16);
    return Uint8Array.from(h.padStart(Math.max(h.length + (h.length & 1), width * 2), "0")
        .match(/../g), x => parseInt(x, 16));
}
function pow(x, n) {
    let r = 1n;
    for (x = (x % N + N) % N; n; n >>= 1n) {
        if (n & 1n) r = r * x % N;
        x = x * x % N;
    }
    return r;
}
async function hash(...items) {
    return new Uint8Array(await crypto.subtle.digest("SHA-512", join(...items)));
}
function varint(value) {
    const out = [];
    while (value > 127) { out.push(128 | (value & 127)); value >>>= 7; }
    out.push(value);
    return out;
}
function field(key, value) {
    if (typeof value === "number") return join(varint(key * 8), varint(value));
    return join(varint(key * 8 + 2), varint(value.length), value);
}
function fields(b) {
    const map = new Map();
    let i = 0;
    function read() {
        let n = 0;
        for (let shift = 0; shift <= 14; shift += 7) {
            requireValue(i < b.length);
            const v = b[i++];
            n |= (v & 127) << shift;
            if (v < 128) return n;
        }
        requireValue(false);
    }
    while (i < b.length) {
        const tag = read(), type = tag & 7, key = tag >>> 3;
        requireValue(key > 0 && !map.has(key) && (type === 0 || type === 2));
        const value = read();
        if (type === 0) map.set(key, value);
        else {
            requireValue(i + value <= b.length);
            map.set(key, b.subarray(i, i + value)); i += value;
        }
    }
    return map;
}
function command(type, payload) {
    return join(field(2, 2), field(12, join(field(1, type), field(20 + type, payload))));
}
function response(packet, type) {
    requireValue(packet.length <= 512);
    const msg = fields(packet);
    requireValue(msg.get(2) === 2 && msg.get(12) instanceof Uint8Array);
    const sec = fields(msg.get(12));
    requireValue(sec.get(1) === type && sec.get(20 + type) instanceof Uint8Array);
    const out = fields(sec.get(20 + type));
    requireValue((out.get(1) ?? 0) === 0 && out.get(2) instanceof Uint8Array && out.get(3) instanceof Uint8Array);
    return [out.get(2), out.get(3)];
}

export async function authenticate(username, password, exchange) {
    const user = enc.encode(username);
    let a, A;
    do {
        a = number(crypto.getRandomValues(new Uint8Array(32)));
        A = bytes(pow(g, a));
    } while (A.length !== 384);
    const [B, salt] = response(await exchange(command(0, join(field(1, user), field(2, A)))), 1);
    const b = number(B);
    requireValue(B.length > 0 && B.length <= 384 && b > 0n && b < N && salt.length === 16);
    const gn = bytes(g, 384), nn = bytes(N);
    const [kh, uh, xh, hn, hg, hi] = await Promise.all([
        hash(nn, gn), hash(A, bytes(b, 384)), hash(salt, await hash(enc.encode(username + ":" + password))),
        hash(nn), hash(gn), hash(user)
    ]);
    const u = number(uh), x = number(xh);
    requireValue(u !== 0n);
    const secret = pow(b - number(kh) * pow(g, x), a + u * x);
    requireValue(secret !== 0n);
    const K = await hash(bytes(secret));
    const M = await hash(hn.map((n, i) => n ^ hg[i]), hi, salt, A, B, K);
    const expected = await hash(A, M, K);
    const [proof, iv] = response(await exchange(command(2, field(1, M))), 3);
    requireValue(proof.length === expected.length && proof.every((v, i) => v === expected[i]));
    requireValue(iv.length === 12 && new DataView(iv.buffer, iv.byteOffset, iv.byteLength).getUint32(8) === 1);
    const key = await crypto.subtle.importKey("raw", K.subarray(0, 32), "AES-GCM", false, ["encrypt", "decrypt"]);
    K.fill(0);
    let counter = 1;
    function algorithm() {
        requireValue(counter < 0xffffffff);
        const nonce = Uint8Array.from(iv);
        new DataView(nonce.buffer, nonce.byteOffset, nonce.byteLength).setUint32(8, counter++);
        return {name: "AES-GCM", iv: nonce, tagLength: 128};
    }
    return async (frame, transport) => {
        const encrypted = new Uint8Array(await crypto.subtle.encrypt(algorithm(), key, frame));
        const received = await transport(encrypted);
        return new Uint8Array(await crypto.subtle.decrypt(algorithm(), key, received));
    };
}
