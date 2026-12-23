#!/usr/bin/env node
/* smoke.mjs — headless-Chrome smoke test for the twin page, no npm dependencies (Node ≥ 22: global WebSocket).
   Launches its own Chrome (fresh temp profile, random devtools port, software WebGL), opens a URL, waits, then reports
   console errors/warnings, failed network requests, an optional JS expression result, and saves a screenshot.
   Lanes use THIS instead of the shared browser pane so parallel lanes never fight over one tab.

   node pipeline/twin/dev/smoke.mjs [--url http://localhost:8800/twin/] [--wait 20] [--eval "TWIN.modules.size"]
                                     [--shot /path/out.png] [--size 1400x900] [--hash "#vp=mbs"] [--quiet]
   Exit code 0 = page loaded with no console errors; 2 = console errors; 3 = could not load.
   404s are counted under missingResources/failedSamples (expected for modules that do not exist yet), not as errors.
   Software WebGL is slow: allow --wait 30–60 for Cesium to settle; a black canvas with 0 errors usually means more wait. */
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const args = Object.fromEntries(process.argv.slice(2).map((a, i, arr) => a.startsWith("--") ? [a.slice(2), arr[i + 1] && !arr[i + 1].startsWith("--") ? arr[i + 1] : "1"] : []).filter(Boolean));
const url = (args.url || "http://localhost:8800/twin/") + (args.hash || "");
const waitS = Number(args.wait || 20);
const [W, H] = (args.size || "1400x900").split("x").map(Number);
const CHROME = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const profile = mkdtempSync(join(tmpdir(), "twin-smoke-"));
const chrome = spawn(CHROME, [
  "--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, `--window-size=${W},${H}`,
  "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist",
  "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--mute-audio", "about:blank",
], { stdio: ["ignore", "ignore", "pipe"] });

const wsUrl = await new Promise((res, rej) => {
  let buf = ""; const t = setTimeout(() => rej(new Error("chrome did not start")), 15000);
  chrome.stderr.on("data", d => { buf += d; const m = buf.match(/DevTools listening on (ws:\/\/\S+)/); if (m) { clearTimeout(t); res(m[1]); } });
  chrome.on("exit", c => rej(new Error("chrome exited " + c)));
});

let id = 0; const pending = new Map(); const events = [];
const ws = new WebSocket(wsUrl);
await new Promise(r => ws.onopen = r);
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } else if (m.method) events.push(m); };
const send = (method, params = {}, sessionId) => new Promise((r, j) => { const i = ++id; pending.set(i, m => m.error ? j(new Error(`${method}: ${JSON.stringify(m.error)}`)) : r(m)); ws.send(JSON.stringify({ id: i, method, params, sessionId })); });

const { result: { targetId } } = await send("Target.createTarget", { url: "about:blank" });
const { result: { sessionId } } = await send("Target.attachToTarget", { targetId, flatten: true });
const S = (m, p) => send(m, p, sessionId);
await S("Page.enable"); await S("Runtime.enable"); await S("Log.enable"); await S("Network.enable");
await S("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 1, mobile: false });
const t0 = Date.now();
await S("Page.navigate", { url });
await new Promise(r => setTimeout(r, waitS * 1000));

const consoleMsgs = [], failed = [];
for (const ev of events) {
  if (ev.sessionId && ev.sessionId !== sessionId) continue;
  if (ev.method === "Runtime.consoleAPICalled") consoleMsgs.push({ level: ev.params.type, text: ev.params.args.map(a => a.value ?? a.description ?? a.type).join(" ").slice(0, 300) });
  if (ev.method === "Runtime.exceptionThrown") consoleMsgs.push({ level: "exception", text: (ev.params.exceptionDetails.exception?.description || ev.params.exceptionDetails.text || "").slice(0, 400) });
  if (ev.method === "Log.entryAdded") consoleMsgs.push({ level: ev.params.entry.level, text: `${ev.params.entry.source}: ${ev.params.entry.text}`.slice(0, 300) });
  if (ev.method === "Network.loadingFailed") failed.push(ev.params.errorText);
  if (ev.method === "Network.responseReceived" && ev.params.response.status >= 400) failed.push(`${ev.params.response.status} ${ev.params.response.url.slice(0, 160)}`);
}
let evalResult = null;
if (args.eval) { const r = await S("Runtime.evaluate", { expression: args.eval, returnByValue: true, awaitPromise: true }); evalResult = r.result?.result?.value ?? r.result?.exceptionDetails?.text ?? null; }
if (args.shot) { const r = await S("Page.captureScreenshot", { format: "png" }); writeFileSync(args.shot, Buffer.from(r.result.data, "base64")); }
const title = (await S("Runtime.evaluate", { expression: "document.title", returnByValue: true })).result?.result?.value;

const isNet = m => /^network: Failed to load resource/.test(m.text);
const errors = consoleMsgs.filter(m => ["error", "exception"].includes(m.level) && !isNet(m));
const missing = consoleMsgs.filter(m => isNet(m)).length;
const warnings = consoleMsgs.filter(m => m.level === "warning");
const out = { url, title, waitedS: (Date.now() - t0) / 1000, errors: errors.length, warnings: warnings.length, missingResources: missing, failedRequests: failed.length,
  errorSamples: errors.slice(0, 12), warningSamples: warnings.slice(0, 8), failedSamples: [...new Set(failed)].slice(0, 12), eval: evalResult, screenshot: args.shot || null };
console.log(JSON.stringify(out, null, args.quiet ? 0 : 2));
try { ws.close(); } catch {}
chrome.kill("SIGKILL"); try { rmSync(profile, { recursive: true, force: true }); } catch {}
process.exit(title === undefined ? 3 : errors.length ? 2 : 0);
