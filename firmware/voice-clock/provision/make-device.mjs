// Offline factory tool, not imported by the page. Node built-ins only.
import {createHash, getDiffieHellman, randomBytes} from "node:crypto";
import {mkdir, realpath, writeFile} from "node:fs/promises";
import {resolve, join, relative, sep, isAbsolute} from "node:path";
import {fileURLToPath} from "node:url";
import {makeIdentity} from "./identity.mjs";

const name = process.argv[2];
if (process.argv.length !== 3 || !/^[a-zA-Z0-9][a-zA-Z0-9_-]{0,48}$/.test(name)) {
    throw new Error("Usage: node make-device.mjs <new-unit-folder-name> (under ignored scripts/local)");
}
const project = fileURLToPath(new URL("../../../", import.meta.url));
const parent = resolve(project, "scripts", "local");
await mkdir(parent, {recursive: true, mode: 0o700});
const priv = await realpath(parent);
const where = relative(await realpath(project), priv);
if (isAbsolute(where) || where.split(sep).join("/") !== "scripts/local") throw new Error("Unexpected output directory");
const dir = join(priv, name);
await mkdir(dir, {recursive: false, mode: 0o700}); // never replace an existing unit

const identity = makeIdentity(randomBytes(8));
const code = randomBytes(20).toString("base64url");
const key = randomBytes(32), salt = randomBytes(16);
const h = (...args) => { const hash = createHash("sha512"); args.forEach(a => hash.update(a)); return hash.digest(); };
const N = BigInt(`0x${getDiffieHellman("modp15").getPrime("hex")}`);
let x = BigInt("0x" + h(salt, h(identity + ":" + code)).toString("hex"));
let verifier = 1n, base = 5n;
while (x) { if (x & 1n) verifier = verifier * base % N; base = base * base % N; x >>= 1n; }
const csv = ["key,type,encoding,value", "flower,namespace,,", `identity,data,string,${identity}`,
    `tfkey,data,hex2bin,${key.toString("hex")}`, `salt,data,hex2bin,${salt.toString("hex")}`,
    `verifier,data,hex2bin,${verifier.toString(16).padStart(768, "0")}`, ""].join("\n");
await writeFile(join(dir, "device.csv"), csv, {mode: 0o600, flag: "wx"});
await writeFile(join(dir, "setup-label.txt"), `${identity}\n${code}\n`, {mode: 0o600, flag: "wx"});
key.fill(0);
console.log("Created private device.csv and setup-label.txt; no device was connected or written.");
