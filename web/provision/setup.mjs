import {connect, connectForSetup, flowerNumber, fragmentBytes, networkPayload, request, serviceUUID} from "./flower-net.mjs";

const $ = id => document.getElementById(id);
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const steps = [...document.querySelectorAll(".steps li")];
const phases = [
    "没有找到本次设置的记录。",
    "正在接收网络设置…",
    "已收到设置，准备连接路由器…",
    "花花正在尝试连接 Wi-Fi…",
    "已连接网络，正在写入并检查 TF 卡…",
    "网络设置已保存到 TF 卡。",
    "未能连上 Wi-Fi。请检查网络名称、密码和 2.4 GHz 信号后重试。",
    "网络已连上，但设置没有成功保存。请检查 TF 卡后重试。",
    "花花未接受这组设置。请检查网络信息后重试。",
    "花花正在处理其他设置。请稍后再试。",
];
let device, endpoint, transaction, busy = false;

function show(id, step, focus = true) {
    for (const screen of document.querySelectorAll(".screen")) screen.hidden = screen.id !== id;
    steps.forEach((item, i) => {
        if (i === step - 1) item.setAttribute("aria-current", "step");
        else item.removeAttribute("aria-current");
        item.classList.toggle("past", i < step - 1);
        item.firstElementChild.textContent = i < step - 1 ? "✓" : String(i + 1);
    });
    status("");
    if (focus) $(id).querySelector("h1").focus();
}

function status(message) { $("status").textContent = message; }

function clearPassword() {
    $("password").value = "";
    $("password").type = "password";
    $("reveal").textContent = "显示";
    $("reveal").setAttribute("aria-pressed", "false");
}

function clearError(id) {
    $(id).removeAttribute("aria-invalid");
    $(id === "ssid" ? "ssid-error" : "pass-error").hidden = true;
}

function wifiScreen() {
    for (const id of ["ssid", "password"]) clearError(id);
    show("wifi", 2);
}

function lost() {
    endpoint = undefined;
    if (!busy && !$("wifi").hidden) {
        status("蓝牙连接已断开。请把花花放在附近，提交时会重新连接这台设备。");
    }
}

function release() {
    if (device) {
        device.removeEventListener("gattserverdisconnected", lost);
        if (device.gatt?.connected) device.gatt.disconnect();
    }
    device = endpoint = transaction = undefined;
    $("ssid").value = "";
    $("open").checked = false;
    $("password").disabled = $("reveal").disabled = false;
    $("password").placeholder = "输入这个网络的密码";
    clearPassword();
}

function connectFailure(e) {
    if (e.message === "receipt") return "选到了花花，但没有读到本次配网回执。请重新连接后再试。";
    if (e.message.startsWith("sec1-")) return "没能与花花建立安全会话。请重新连接这台花花。";
    if (e.cause) return `${e.message}。请把花花放在附近并重新连接。`;
    if (e.name === "NotFoundError") return "没有找到配网服务。请确认选中了花花，并重新开启它的配网模式。";
    if (e.name === "SecurityError" || e.name === "NotAllowedError") return "蓝牙连接未获允许。请检查浏览器与系统的蓝牙权限；如有配对提示，请允许后重试。";
    return "没能连接花花。请确认它在身边、蓝牙已打开，且仍处于配网模式，然后重试。";
}

async function choose(newDevice = false) {
    if (busy) return;
    busy = true;
    $("choose").disabled = $("pick-another").disabled = true;
    status("");
    let choosing = false;
    try {
        if (!device || newDevice) {
            choosing = true;
            const selected = await navigator.bluetooth.requestDevice({filters: [{services: [serviceUUID]}]});
            choosing = false;
            release();
            const number = flowerNumber(selected.name);
            if (number === undefined) {
                status("这台设备的名称不是 Flower- 加两位数字。请重新选择花花刚刚念出的编号。");
                return;
            }
            device = selected;
            device.addEventListener("gattserverdisconnected", lost);
            for (const label of document.querySelectorAll("[data-device]")) label.textContent = `${number} 号花花`;
        }
        $("choose-text").textContent = "正在连接花花…";
        status("正在连接并建立安全会话…");
        endpoint = await connectForSetup(device);
        wifiScreen();
    } catch (e) {
        if (choosing && (e.name === "NotFoundError" || e.name === "AbortError")) {
            status("没有选择设备。准备好后可以再选；若列表为空，请查看找不到花花的帮助。");
        } else status(connectFailure(e));
    } finally {
        busy = false;
        $("choose").disabled = $("pick-another").disabled = false;
        $("choose-text").textContent = device ? "重新连接这台花花" : "选择我的花花";
        $("pick-another").hidden = !device;
        if (!$("connect").hidden) $("choose").focus();
    }
}

function startOver() {
    if (busy) return;
    release();
    $("choose-text").textContent = "选择我的花花";
    $("pick-another").hidden = true;
    show("connect", 1);
}

function receipt(mode, detail) {
    const [title, copy] = {
        work: ["正在连接 Wi-Fi", "让花花自己试一试。请保持设备在附近，暂时不要关闭本页。"],
        unknown: ["还没确认结果", "可以重新连接同一台花花，查询刚才的结果，无需再次发送密码。"],
        missing: ["没有查到结果", "之前的配网窗口可能已结束。请先听花花的提示；如果仍未联网，可以重新设置。"],
        fail: ["这次没有完成", "请根据下面的提示调整后再试。"],
        done: ["花花已连上 Wi-Fi", "设置完成，可以关掉这个页面了。校时结果请听花花的提示。"],
    }[mode];
    $("receipt-title").textContent = title;
    $("receipt-copy").textContent = copy;
    $("receipt-kicker").textContent = mode === "done" ? "03 / COMPLETE" : "02 / WI-FI";
    $("receipt-icon").querySelector("use").setAttribute("href", mode === "done" ? "#check" : "#bluetooth");
    $("check-receipt").hidden = mode !== "unknown";
    $("edit").hidden = !["unknown", "missing", "fail"].includes(mode);
    $("restart").hidden = mode !== "done";
    show("receipt", mode === "done" ? 3 : 2);
    if ($("receipt-detail").textContent !== detail) $("receipt-detail").textContent = detail;
}

async function run(payload) {
    const query = !payload;
    if (busy || !device || (query && !transaction)) return;
    busy = true;
    clearPassword();
    receipt("work", query ? "正在查询刚才的设置…" : "正在连接花花…");
    let submitted = query;
    try {
        if (!endpoint || !device.gatt.connected) endpoint = await connect(device);
        let phase;
        if (!query) {
            let id;
            do { id = crypto.getRandomValues(new Uint32Array(1))[0]; } while (!id);
            transaction = id; // Only the transaction number is needed to recover a lost receipt.
            for (let offset = 0; offset < payload.length; offset += fragmentBytes) {
                if (offset + fragmentBytes >= payload.length) submitted = true;
                phase = await request(endpoint, 1, id, payload, offset);
                if (phase >= 6) break;
                if (phase !== (offset + fragmentBytes < payload.length ? 1 : 2)) throw new Error("receipt");
            }
            payload.fill(0);
        } else phase = await request(endpoint, 2, transaction);
        for (let attempt = 0; phase >= 1 && phase <= 4 && attempt < 50; ++attempt) {
            if ($("receipt-detail").textContent !== phases[phase]) $("receipt-detail").textContent = phases[phase];
            await wait(600);
            phase = await request(endpoint, 2, transaction);
        }
        if (phase === 5) {
            const ackEndpoint = endpoint, id = transaction;
            transaction = undefined;
            receipt("done", phases[phase]);
            $("ssid").value = "";
            try { await request(ackEndpoint, 3, id); } catch { /* SAVED already arrived. */ }
            if (device.gatt.connected) device.gatt.disconnect();
        } else if (phase >= 1 && phase <= 4) {
            receipt("unknown", "花花还没有返回最终结果。请稍后查询。");
        } else {
            transaction = undefined;
            receipt(phase === 0 ? "missing" : "fail", phases[phase]);
        }
    } catch (e) {
        endpoint = undefined;
        if (device.gatt.connected) device.gatt.disconnect();
        if (transaction && submitted) {
            const reason = e.message === "receipt" ? "蓝牙返回的状态与本次提交不符" :
                e.name === "NetworkError" ? "蓝牙读写中断" : "未读到本次状态";
            receipt("unknown", `${reason}。先听花花是否已说“网络设置收好啦”；仍在配网时可查询，不需重发密码。`);
        } else if (transaction) {
            transaction = undefined;
            receipt("fail", "蓝牙传输在设置送齐前中断，设备还未开始试连。请重新连接后提交。");
        } else {
            wifiScreen();
            status(connectFailure(e));
        }
    } finally { payload?.fill(0); busy = false; }
}

$("choose").onclick = () => choose();
$("pick-another").onclick = () => choose(true);
$("switch").onclick = $("restart").onclick = startOver;
$("open").onchange = () => {
    clearPassword();
    clearError("password");
    const open = $("open").checked;
    $("password").disabled = $("reveal").disabled = open;
    $("password").placeholder = open ? "开放网络不需要密码" : "输入这个网络的密码";
};
$("reveal").onclick = () => {
    const visible = $("password").type === "password";
    $("password").type = visible ? "text" : "password";
    $("reveal").textContent = visible ? "隐藏" : "显示";
    $("reveal").setAttribute("aria-pressed", String(visible));
};
$("ssid").oninput = () => clearError("ssid");
$("password").oninput = () => clearError("password");
$("network").onsubmit = event => {
    event.preventDefault();
    if (busy) return;
    let payload;
    try { payload = networkPayload($("ssid").value, $("password").value, $("open").checked); }
    catch (e) {
        const ssid = e.message === "ssid";
        const input = $(ssid ? "ssid" : "password"), error = $(ssid ? "ssid-error" : "pass-error");
        error.textContent = ssid ? "请输入网络名称，最长 32 个 UTF-8 字节（约 10 个汉字），不能含空字符。" :
            "请输入 8～63 位可打印 ASCII 字符，或 64 位十六进制密钥。若网络没有密码，请勾选「无密码网络」。";
        error.hidden = false;
        input.setAttribute("aria-invalid", "true");
        input.focus();
        return;
    }
    void run(payload);
};
$("check-receipt").onclick = () => run();
$("edit").onclick = () => {
    if (busy) return;
    const unknown = !!transaction;
    transaction = undefined;
    wifiScreen();
    if (unknown) status("上次结果尚未确认。只有再次提交，才会发送一份新的设置。");
};
window.addEventListener("pagehide", release);
window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });

if (location.protocol === "file:" || !window.isSecureContext) {
    status("请从 HTTPS 或本机 localhost 打开配网页。普通 HTTP 和直接双击文件不能完成蓝牙设置。");
} else if (!navigator.bluetooth?.requestDevice) {
    status("当前浏览器不支持网页蓝牙。请使用电脑或安卓设备上支持 Web Bluetooth 的 Chrome / Edge；iPhone 的 Safari 不支持。");
} else $("choose").disabled = false;
