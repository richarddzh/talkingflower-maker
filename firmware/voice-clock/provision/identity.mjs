export function validIdentity(id) {
    return /^Flower-[0-9A-F]{16}$/.test(id) && id.length === 23;
}
export function makeIdentity(deviceBytes) {
    const id = "Flower-" + Array.from(deviceBytes, b => b.toString(16).padStart(2, "0")).join("").toUpperCase();
    if (!validIdentity(id)) throw new Error("Invalid device identity bytes");
    return id;
}
