export const serviceUUID = "a3c4f100-4191-45ab-91ad-3651db2fb640";
const networkUUID = "a3c4f103-4191-45ab-91ad-3651db2fb640";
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

export async function connect(device) {
    const server = device.gatt.connected ? device.gatt : await gattStep("建立蓝牙连接", () => device.gatt.connect());
    const service = await gattStep("查找配网服务", () => server.getPrimaryService(serviceUUID));
    return gattStep("查找配网特征", () => service.getCharacteristic(networkUUID));
}

export async function connectForSetup(device) {
    try {
        const endpoint = await connect(device);
        await request(endpoint, 2, 1); // No credentials; this also exercises OS pairing.
        return endpoint;
    } catch (e) {
        if (device.gatt.connected) device.gatt.disconnect(); // The board has only one connection slot.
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
