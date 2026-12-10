// Builds Navivi's own setup program: setup/dist/Navivi-Setup-<version>.exe
//   1. the app (`tauri build --no-bundle`), unless --skip-app reuses src-tauri/target/release/navivi.exe
//   2. the tools and code (scripts/stage-installer.mjs)
//   3. a tar.xz of tools + navivi.exe + src-python, the payload (scripts/pack_payload.py)
//   4. the setup program (setup/, Rust + WebView2), with the payload and a footer appended (see setup/src/payload.rs)
// Run with: npm run build:setup   (add -- --skip-app to repackage without rebuilding the app)
import { needsVcRuntime } from "./pe-imports.mjs";
import { signFile, signingConfigured } from "./sign.mjs";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const tauriDir = join(root, "src-tauri");
const setupDir = join(root, "setup");
const stage = join(setupDir, "stage");
const dist = join(setupDir, "dist");
const skipApp = process.argv.includes("--skip-app");
const npm = process.platform === "win32" ? "npm.cmd" : "npm";
const withKeys = process.argv.includes("--with-keys");
const run = (cmd, args, cwd = root, env = process.env) => execFileSync(cmd, args, { cwd, env, stdio: "inherit", shell: process.platform === "win32" && cmd.endsWith(".cmd") });
const mb = (path) => `${(statSync(path).size / 1048576).toFixed(1)} MB`;

const conf = JSON.parse(readFileSync(join(tauriDir, "tauri.conf.json"), "utf8"));
const version = conf.version;
const appExe = join(tauriDir, "target", "release", "navivi.exe");

// Signs the finished setup for the in-app updater and writes docs/updates/latest.json. Publishing both stays manual:
// upload the exe to the GitHub release v<version> FIRST, then push latest.json to main.
function writeUpdateManifest(setupExe) {
  const keyId = (text) => Buffer.from(Buffer.from(text.trim(), "base64").toString("utf8").split("\n")[1], "base64").subarray(2, 10).toString("hex");
  const publicKey = readFileSync(join(tauriDir, "update-key.pub"), "utf8");
  if (!publicKey.trim()) throw new Error("src-tauri/update-key.pub is empty: the app that was just built would never update itself.");
  const cli = join(root, "node_modules", "@tauri-apps", "cli", "tauri.js");
  const env = { ...process.env, TAURI_SIGNING_PRIVATE_KEY_PASSWORD: process.env.TAURI_SIGNING_PRIVATE_KEY_PASSWORD ?? "" };
  run("node", [cli, "signer", "sign", "--private-key-path", process.env.NAVIVI_UPDATE_KEY, "--app-version", version, setupExe], root, env);
  const signature = readFileSync(`${setupExe}.sig`, "utf8").trim();
  if (keyId(signature) !== keyId(publicKey)) throw new Error("NAVIVI_UPDATE_KEY is not the private key of src-tauri/update-key.pub.");
  const bytes = readFileSync(setupExe);
  const manifest = {
    version,
    pub_date: new Date().toISOString(),
    notes: process.env.NAVIVI_UPDATE_NOTES ?? "",
    platforms: {
      "windows-x86_64": {
        url: `https://github.com/mzxrq/navivi/releases/download/v${version}/Navivi-Setup-${version}.exe`,
        sha256: createHash("sha256").update(bytes).digest("hex"),
        size: bytes.length,
        signature,
      },
    },
  };
  const file = join(root, "docs", "updates", "latest.json");
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, JSON.stringify(manifest, null, 2) + "\n");
  console.log(`  ${file} written. Release v${version} with the exe first, then push it.`);
}

console.log(`\n[1/4] The app`);
// Vite inlines VITE_* values from a root .env into the JS inside navivi.exe, where anyone can extract them. The developer's own
// keys therefore stay out of the shipped app unless --with-keys is given; users enter theirs in Settings > API keys (the app
// prefers those and only falls back to the build-time value).
const secrets = new Map(); // variable name -> value, from the root .env files and the environment
for (const name of [".env", ".env.local", ".env.production", ".env.production.local"]) {
  const file = join(root, name);
  if (!existsSync(file)) continue;
  for (const line of readFileSync(file, "utf8").split(/\r?\n/)) {
    const match = /^\s*(VITE_\w*(?:KEY|TOKEN|SECRET|PASSWORD)\w*)\s*=\s*(.*)$/.exec(line);
    const value = match?.[2].trim().replace(/^(['"])(.*)\1$/, "$2");
    if (match && value) secrets.set(match[1], value);
  }
}
// The environment beats the .env files in Vite, and it is where the developer's keys actually live (a user or system variable),
// so those count too. Names the app reads are always scrubbed, even when nothing defines them.
for (const [name, value] of Object.entries(process.env)) {
  if (/^VITE_\w*(KEY|TOKEN|SECRET|PASSWORD)/.test(name) && value?.trim()) secrets.set(name, value.trim());
}
const scrubbed = new Set(["VITE_MAPBOX_TOKEN", "VITE_ORS_API_KEY", ...secrets.keys()]);
const appEnv = withKeys ? process.env : { ...process.env, ...Object.fromEntries([...scrubbed].map((k) => [k, ""])) };
if (withKeys && secrets.size) console.warn(`  WARNING: --with-keys: ${[...secrets.keys()].join(", ")} will be readable inside the shipped navivi.exe.`);
if (!withKeys && secrets.size) console.log(`  Keeping ${[...secrets.keys()].join(", ")} out of the build (use --with-keys to bake them in).`);
if (!skipApp || !existsSync(appExe)) run(npm, ["run", "tauri", "--", "build", "--no-bundle"], root, appEnv);
console.log(`  ${appExe} (${mb(appExe)})`);

// Proof, not trust: the built frontend (what navivi.exe embeds) must not contain any of the secret values.
if (!withKeys && secrets.size) {
  const walk = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(join(dir, e.name)) : [join(dir, e.name)]));
  const files = walk(join(root, "dist")).filter((f) => /\.(js|css|html|map|json)$/.test(f));
  const leaked = [...secrets].filter(([, value]) => files.some((f) => readFileSync(f, "utf8").includes(value))).map(([name]) => name);
  if (leaked.length) throw new Error(`The built frontend in dist/ contains the value of ${leaked.join(", ")}. Rebuild the app (not --skip-app) so the keys are left out, or pass --with-keys to ship them on purpose.`);
  console.log(`  Checked dist/: none of ${secrets.size} secret value(s) found.`);
  // The exe embeds dist/ as it was when the exe was built; a reused exe is only trusted if it is newer than that clean dist/.
  const distStamp = statSync(join(root, "dist", "index.html")).mtimeMs;
  if (statSync(appExe).mtimeMs < distStamp) throw new Error("navivi.exe is older than dist/, so it may embed an older frontend with the keys in it. Run without --skip-app to rebuild it.");
}

console.log(`\n[2/4] Tools and code`);
run("node", ["scripts/stage-installer.mjs"]);

console.log(`\n[3/4] The payload`);
rmSync(stage, { recursive: true, force: true });
mkdirSync(stage, { recursive: true });
if (needsVcRuntime(appExe).length) throw new Error("navivi.exe imports the VC++ runtime; src-tauri/.cargo/config.toml must link it statically");
cpSync(appExe, join(stage, "navivi.exe"));
signFile(join(stage, "navivi.exe"));
cpSync(join(tauriDir, "installer-staging", "src-python"), join(stage, "src-python"), { recursive: true });
cpSync(join(tauriDir, "installer-staging", "tools"), join(stage, "tools"), { recursive: true });
writeFileSync(join(stage, ".navivi-install.json"), JSON.stringify({ name: "Navivi", version, exe: "navivi.exe" }));
const payload = join(setupDir, "payload.txz");
rmSync(payload, { force: true });
run("python", ["scripts/pack_payload.py", stage, payload]);
console.log(`  payload.txz ${mb(payload)}`);

console.log(`\n[4/4] The setup program`);
// cwd must be setup/: cargo reads .cargo/config.toml (static C runtime) from the working directory, not from --manifest-path.
run("cargo", ["build", "--release"], setupDir);
const plain = join(setupDir, "target", "release", "navivi-setup.exe");
if (needsVcRuntime(plain).length) throw new Error("navivi-setup.exe imports the VC++ runtime; it would not start on a clean PC");
mkdirSync(dist, { recursive: true });
const out = join(dist, `Navivi-Setup-${version}.exe`);
const footer = Buffer.alloc(16);
footer.write("NAVIVIPL", 0, "latin1");
footer.writeBigUInt64LE(BigInt(statSync(payload).size), 8);
writeFileSync(out, Buffer.concat([readFileSync(plain), readFileSync(payload), footer]));
signFile(out);
rmSync(stage, { recursive: true, force: true });
if (process.env.NAVIVI_UPDATE_KEY) writeUpdateManifest(out);
console.log(`\nBuilt ${out} (${mb(out)}; the setup program alone is ${mb(plain)})`);
if (!signingConfigured()) console.log("Not code-signed (set NAVIVI_SIGN_PFX or NAVIVI_SIGN_COMMAND, see scripts/sign.mjs): Smart App Control blocks unsigned installers on some PCs.");
