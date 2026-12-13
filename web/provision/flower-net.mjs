import {beginSecurity1} from "./sec1.mjs";

export const serviceUUID = "a3c4f100-4191-45ab-91ad-3651db2fb640";
const sessionUUID = "a3c4f104-4191-45ab-91ad-3651db2fb640";
const networkUUID = "a3c4f105-4191-45ab-91ad-3651db2fb640";
export const fragmentBytes = 11; // Default ATT MTU (23) minus write overhead (3) and frame header (9).

export function flowerNumber(name) {
    return typeof name === "string" && name.length === 9 ? /^Flower-([0-9]{2})$/.exec(name)?.[1] : undefined;
}

async function gattStep(stage, action) {
    try { return await action(); }
    catch (cause) {
        const error = new Error(`${stage}失败（${cause.name}: ${cause.message}）`, {cause});
        error.name = cause.name;
        throw error;
    }
}

async function writeGatt(characteristic, bytes) {
    if (characteristic.properties?.write !== false && characteristic.writeValueWithResponse) {
        return characteristic.writeValueWithResponse(bytes);
    }
    if (characteristic.properties?.writeWithoutResponse && characteristic.writeValueWithoutResponse) {
        return characteristic.writeValueWithoutResponse(bytes);
    }
    throw new Error("gatt-write");
}

async function exchange(characteristic, bytes, stage) {
    await gattStep(`写入${stage}`, () => writeGatt(characteristic, bytes));
    const response = await gattStep(`读取${stage}`, () => characteristic.readValue());
    return new Uint8Array(response.buffer, response.byteOffset, response.byteLength);
}

async function secureEndpoint(session, network) {
    const setup = await beginSecurity1();
    const response0 = await exchange(session, setup.command0, "安全会话");
    const finish = await setup.acceptResponse0(response0);
    const response1 = await exchange(session, finish.command1, "安全会话");
    const stream = await finish.acceptResponse1(response1);
    return {
        async writeValueWithResponse(bytes) {
            const encrypted = await stream.update(bytes);
            try { return await writeGatt(network, encrypted); }
            finally { encrypted.fill(0); }
        },
        async readValue() {
            const value = await network.readValue();
            const encrypted = new Uint8Array(value.buffer, value.byteOffset, value.byteLength);
            const plain = await stream.update(encrypted);
            return new DataView(plain.buffer);
        },
    };
}

export async function connect(device) {
    for (let attempt = 0; ; ++attempt) {
        const server = device.gatt.connected ? device.gatt : await gattStep("建立蓝牙连接", () => device.gatt.connect());
        try {
            const service = await gattStep("查找配网服务", () => server.getPrimaryService(serviceUUID));
            const session = await gattStep("查找安全会话特征", () => service.getCharacteristic(sessionUUID));
            const network = await gattStep("查找配网特征", () => service.getCharacteristic(networkUUID));
            return await secureEndpoint(session, network);
        } catch (e) {
            if (attempt || device.gatt.connected) throw e;
        }
    }
}

export async function connectForSetup(device) {
    try {
        const endpoint = await connect(device);
        await request(endpoint, 2, 1); // No credentials; verifies the fresh encrypted session.
        return endpoint;
    } catch (e) {
        if (device.gatt.connected) device.gatt.disconnect();
        throw e;
    }
}

export function networkPayload(name, password, open) {
    const utf8 = new TextEncoder();
    const ssid = utf8.encode(name);
    if (!ssid.length || ssid.length > 32 || ssid.includes(0)) throw new Error("ssid");
    if (!open && !/^(?:[\x20-\x7e]{8,63}|[0-9A-Fa-f]{64})$/.test(password)) throw new Error("password");
    const pass = utf8.encode(open ? "" : password);
    const bytes = Uint8Array.of(open ? 0 : 1, ssid.length, pass.length, ...ssid, ...pass);
    pass.fill(0);
    return bytes;
}

export async function request(endpoint, op, id, payload, offset = 0) {
    const chunk = payload?.subarray(offset, offset + fragmentBytes);
    const frame = new Uint8Array(chunk ? 9 + chunk.length : 5);
    const v = new DataView(frame.buffer);
    frame[0] = op;
    v.setUint32(1, id, true);
    if (chunk) {
        v.setUint16(5, payload.length, true);
        v.setUint16(7, offset, true);
        frame.set(chunk, 9);
    }
    try { await gattStep(op === 2 ? "写入状态查询" : "写入数据", () => endpoint.writeValueWithResponse(frame)); }
    finally { frame.fill(0); }
    const response = await gattStep("读取蓝牙回执", () => endpoint.readValue());
    if (response.byteLength !== 5 || response.getUint32(1, true) !== id || response.getUint8(0) > 9) {
        throw new Error("receipt");
    }
    return response.getUint8(0);
}
