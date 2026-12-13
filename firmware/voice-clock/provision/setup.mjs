import {authenticate} from "./security2.mjs";
import {validIdentity} from "./identity.mjs";

const $ = id => document.getElementById(id);
const uuid = n => `a3c4${n}-4191-45ab-91ad-3651db2fb640`;
const states = ["设备没有此笔记录", "接收中", "已接收", "正在试连 Wi-Fi", "已获取 IP，正写卡",
    "已写卡并读回验证。花花将尝试校时，请听设备提示。", "试连失败：请检查路由器、网络类型和密码。",
    "写卡/验证失败：请检查 TF 卡。", "无效的配网数据", "设备正在处理另一笔配置"];
let previous;
const supported = isSecureContext && navigator.bluetooth && crypto.subtle;
$("submit").disabled = !supported;
if (!supported) $("result").textContent = "需要支持 Web Bluetooth 的 Chrome / Edge，以及 HTTPS 或 localhost。";
$("auth").onchange = () => {
    $("password").disabled = $("auth").value === "0";
    if ($("password").disabled) $("password").value = "";
};
async function exchange(characteristic, bytes) {
    await characteristic.writeValueWithResponse(bytes);
    const value = await characteristic.readValue();
    return new Uint8Array(value.buffer, value.byteOffset, value.byteLength).slice();
}
async function run(query) {
    const identity = $("identity").value.trim();
    if (!validIdentity(identity) || !$("setup").value || (query && previous?.identity !== identity)) {
        $("result").textContent = "请输入与标签一致的完整身份和配网码；查询必须使用上次的设备。";
        return;
    }
    const utf8 = new TextEncoder();
    const ssid = utf8.encode($("ssid").value), pass = utf8.encode($("password").value);
    const auth = Number($("auth").value);
    if (!query && (!ssid.length || ssid.length > 32 || ssid.includes(0) ||
        (auth ? !/^(?:[ -~]{8,63}|[0-9A-Fa-f]{64})$/.test($("password").value) : pass.length !== 0))) {
        $("result").textContent = "SSID 为 1～32 字节；个人网络口令为 8～63 位可打印 ASCII 或 64 位十六进制 PSK。";
        return;
    }
    let device, content;
    $("submit").disabled = $("query").disabled = true;
    try {
        device = await navigator.bluetooth.requestDevice({filters: [{services: [uuid("f100")], name: identity}]});
        if (device.name !== identity) throw new Error();
        const server = await device.gatt.connect();
        const service = await server.getPrimaryService(uuid("f100"));
        const version = await service.getCharacteristic(uuid("f101"));
        if (new TextDecoder().decode(await exchange(version, Uint8Array.of(1))) !== "flower/1;sec=2;patch=1") {
            throw new Error("不支持此设备协议，拒绝发送凭据。");
        }
        const session = await service.getCharacteristic(uuid("f102"));
        const endpoint = await service.getCharacteristic(uuid("f103"));
        const code = $("setup").value;
        $("setup").value = "";
        $("result").textContent = "正在验证设备身份…";
        const secure = await authenticate(identity, code, b => exchange(session, b));
        let id = query ? previous.id : 0;
        while (!id) id = crypto.getRandomValues(new Uint32Array(1))[0];
        previous = {identity, id}; // memory only: reconnect to query, never re-submit implicitly
        const send = async (op, offset = 0, chunk = null) => {
            const frame = new Uint8Array(chunk ? 9 + chunk.length : 5);
            const v = new DataView(frame.buffer);
            frame[0] = op;
            v.setUint32(1, id, true);
            if (chunk) {
                v.setUint16(5, content.length, true);
                v.setUint16(7, offset, true);
                frame.set(chunk, 9);
            }
            let reply;
            try { reply = await secure(frame, b => exchange(endpoint, b)); }
            finally { frame.fill(0); }
            if (reply.length !== 5 || new DataView(reply.buffer, reply.byteOffset).getUint32(1, true) !== id ||
                reply[0] >= states.length) throw new Error("设备返回无效回执。");
            $("result").textContent = states[reply[0]];
            return reply[0];
        };
        let phase;
        if (!query) {
            content = Uint8Array.of(auth, ssid.length, pass.length, ...ssid, ...pass);
            $("password").value = "";
            for (let i = 0; i < content.length; i += 32) {
                phase = await send(1, i, content.subarray(i, i + 32));
                if (phase !== 1 && phase !== 2) return;
            }
        } else phase = await send(2);
        for (let i = 0; i < 50 && phase >= 2 && phase <= 4; ++i) {
            await new Promise(resolve => setTimeout(resolve, 600));
            phase = await send(2);
        }
        // SAVED was already authenticated; losing the optional receipt ACK
        // does not undo the write or require sending the password again.
        if (phase === 5) { try { await send(3); } catch { /* device may have closed BLE */ } }
        else if (phase >= 1 && phase <= 4) $("result").textContent += "；请在配网窗口内重新认证查询。";
    } catch (e) {
        // Avoid including system exception messages (which may contain device identifiers).
        $("result").textContent = e.name === "NotFoundError" ? "未选择设备或配网窗口已关闭。" :
            "认证或通信未完成。核对标签、配网码与蓝牙支持；如已提交，请重新输入配网码查询，不要重复提交。";
    } finally {
        $("setup").value = $("password").value = "";
        pass.fill(0); ssid.fill(0); content?.fill(0);
        if (device?.gatt?.connected) device.gatt.disconnect();
        $("submit").disabled = !supported;
        $("query").disabled = !supported || !previous;
    }
}
$("submit").onclick = () => run(false);
$("query").onclick = () => run(true);
