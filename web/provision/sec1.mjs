const concat = (...parts) => {
    const bytes = new Uint8Array(parts.reduce((sum, part) => sum + part.length, 0));
    let offset = 0;
    for (const part of parts) {
        bytes.set(part, offset);
        offset += part.length;
    }
    return bytes;
};

const varint = value => {
    const bytes = [];
    do {
        let byte = value & 0x7f;
        value >>>= 7;
        if (value) byte |= 0x80;
        bytes.push(byte);
    } while (value);
    return Uint8Array.from(bytes);
};

const field = (number, payload) => concat(varint((number << 3) | 2), varint(payload.length), payload);
const scalar = (number, value) => concat(varint(number << 3), varint(value));

function fields(bytes) {
    const result = new Map();
    let offset = 0;
    const readVarint = () => {
        let value = 0, shift = 0;
        while (offset < bytes.length && shift < 35) {
            const byte = bytes[offset++];
            value |= (byte & 0x7f) << shift;
            if (!(byte & 0x80)) return value >>> 0;
            shift += 7;
        }
        throw new Error("sec1-protobuf");
    };
    while (offset < bytes.length) {
        const tag = readVarint(), number = tag >>> 3, wire = tag & 7;
        let value;
        if (wire === 0) value = readVarint();
        else if (wire === 2) {
            const length = readVarint(), end = offset + length;
            if (end > bytes.length) throw new Error("sec1-protobuf");
            value = bytes.subarray(offset, end);
            offset = end;
        } else throw new Error("sec1-protobuf");
        result.set(number, value);
    }
    return result;
}

function sessionPacket(message, payloadField, payload) {
    const sec1 = concat(message ? scalar(1, message) : new Uint8Array(), field(payloadField, payload));
    return concat(scalar(2, 1), field(11, sec1));
}

export function command0(publicKey) {
    return sessionPacket(0, 20, field(1, publicKey));
}

export function parseResponse0(packet) {
    const outer = fields(packet);
    if (outer.get(2) !== 1) throw new Error("sec1-scheme");
    const sec1 = fields(outer.get(11));
    if (sec1.get(1) !== 1) throw new Error("sec1-response0");
    const response = fields(sec1.get(21));
    if ((response.get(1) ?? 0) !== 0) throw new Error("sec1-status");
    const devicePublicKey = response.get(2), deviceRandom = response.get(3);
    if (devicePublicKey?.length !== 32 || deviceRandom?.length !== 16) throw new Error("sec1-response0");
    return {devicePublicKey, deviceRandom};
}

export function command1(proof) {
    return sessionPacket(2, 22, field(2, proof));
}

export function parseResponse1(packet) {
    const outer = fields(packet);
    if (outer.get(2) !== 1) throw new Error("sec1-scheme");
    const sec1 = fields(outer.get(11));
    if (sec1.get(1) !== 3) throw new Error("sec1-response1");
    const response = fields(sec1.get(23));
    if ((response.get(1) ?? 0) !== 0) throw new Error("sec1-status");
    const proof = response.get(3);
    if (proof?.length !== 32) throw new Error("sec1-response1");
    return proof;
}

export class AesCtrStream {
    constructor(key, counter, subtle = crypto.subtle) {
        this.key = key;
        this.counter = Uint8Array.from(counter);
        this.subtle = subtle;
        this.block = new Uint8Array();
        this.offset = 0;
    }

    increment() {
        for (let i = this.counter.length - 1; i >= 0; --i) {
            if (++this.counter[i]) break;
        }
    }

    async update(input) {
        const output = new Uint8Array(input.length);
        for (let i = 0; i < input.length; ++i) {
            if (this.offset === this.block.length) {
                this.block = new Uint8Array(await this.subtle.encrypt(
                    {name: "AES-CTR", counter: this.counter, length: 128}, this.key, new Uint8Array(16)));
                this.increment();
                this.offset = 0;
            }
            output[i] = input[i] ^ this.block[this.offset++];
        }
        return output;
    }
}

export async function beginSecurity1(subtle = crypto.subtle) {
    const pair = await subtle.generateKey({name: "X25519"}, true, ["deriveBits"]);
    const publicKey = new Uint8Array(await subtle.exportKey("raw", pair.publicKey));
    return {
        publicKey,
        command0: command0(publicKey),
        async acceptResponse0(packet) {
            const {devicePublicKey, deviceRandom} = parseResponse0(packet);
            const peer = await subtle.importKey("raw", devicePublicKey, {name: "X25519"}, false, []);
            const shared = await subtle.deriveBits({name: "X25519", public: peer}, pair.privateKey, 256);
            const aesKey = await subtle.importKey("raw", shared, {name: "AES-CTR"}, false, ["encrypt"]);
            const stream = new AesCtrStream(aesKey, deviceRandom, subtle);
            return {
                command1: command1(await stream.update(devicePublicKey)),
                async acceptResponse1(packet) {
                    const verified = await stream.update(parseResponse1(packet));
                    if (!verified.every((byte, i) => byte === publicKey[i])) throw new Error("sec1-verify");
                    return stream;
                },
            };
        },
    };
}
