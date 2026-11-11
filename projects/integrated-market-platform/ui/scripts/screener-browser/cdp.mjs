/**
 * Browser driving for the Screener gate: finds an installed Chromium, launches it headless on an ephemeral debugging port,
 * and speaks CDP over the built-in WebSocket. No browser download, no Playwright install.
 */
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const CANDIDATES = {
  win32: ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe"],
  darwin: ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"],
  linux: ["/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser",
    "/snap/bin/chromium"],
};

export function findBrowser() {
  const override = process.env.SCREENER_BROWSER;
  if (override) {
    if (!existsSync(override)) throw new Error(`SCREENER_BROWSER points at a missing executable: ${override}`);
    return override;
  }
  const found = (CANDIDATES[process.platform] ?? []).find((path) => existsSync(path));
  if (!found) {
    throw new Error(`No Chromium browser found. Install Chrome/Edge or set SCREENER_BROWSER to its executable. Tried:\n  ${(CANDIDATES[process.platform] ?? []).join("\n  ")}`);
  }
  return found;
}

export async function launchBrowser(executable) {
  const profile = mkdtempSync(join(tmpdir(), "screener-gate-"));
  const args = ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-dev-shm-usage",
    "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--window-size=1280,900"];
  if (process.platform === "linux" && process.getuid?.() === 0) args.push("--no-sandbox");
  const child = spawn(executable, [...args, "about:blank"], { stdio: "ignore" });
  const portFile = join(profile, "DevToolsActivePort");
  let port = null;
  for (let attempt = 0; attempt < 150 && !port; attempt += 1) {
    try {
      const [first] = readFileSync(portFile, "utf8").split("\n");
      if (/^\d+$/.test(first.trim())) port = Number(first.trim());
    } catch { /* not written yet */ }
    if (!port) await sleep(100);
  }
  if (!port) {
    await stopBrowser(child);
    throw new Error(`Browser did not expose a debugging port: ${executable}`);
  }
  return { child, port, profile };
}

export async function stopBrowser(child) {
  if (!child || child.exitCode !== null) return;
  if (process.platform === "win32") {
    // The tree under this PID is the test browser we spawned; kill it by PID, never by process-name pattern.
    spawnSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], { stdio: "ignore" });
  } else {
    child.kill("SIGTERM");
    setTimeout(() => { try { child.kill("SIGKILL"); } catch { /* already gone */ } }, 2_000).unref?.();
  }
  await sleep(300);
}

export function removeProfile(profile) {
  try { rmSync(profile, { recursive: true, force: true, maxRetries: 3 }); } catch { /* a locked profile is not a gate failure */ }
}

/** Minimal CDP client over the global WebSocket (Node 22+). */
export function connect(wsUrl) {
  const socket = new WebSocket(wsUrl);
  let next = 0;
  const pending = new Map();
  const events = [];
  socket.addEventListener("message", (event) => {
    const message = JSON.parse(typeof event.data === "string" ? event.data : Buffer.from(event.data).toString());
    if (message.id && pending.has(message.id)) {
      const { resolve, reject } = pending.get(message.id);
      pending.delete(message.id);
      message.error ? reject(new Error(`${message.error.message} (${message.error.code})`)) : resolve(message.result);
    } else if (message.method) {
      events.push(message);
    }
  });
  const opened = new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve);
    socket.addEventListener("error", () => reject(new Error("CDP socket failed")));
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++next;
    pending.set(id, { resolve, reject });
    socket.send(JSON.stringify({ id, method, params }));
  });
  return { send, opened, events, close: () => socket.close() };
}

export async function openPage(port, url) {
  const response = await fetch(`http://127.0.0.1:${port}/json/new?${encodeURIComponent(url)}`, { method: "PUT" });
  if (!response.ok) throw new Error(`Could not open a browser target: HTTP ${response.status}`);
  const target = await response.json();
  const page = connect(target.webSocketDebuggerUrl);
  await page.opened;
  await page.send("Page.enable");
  await page.send("Runtime.enable");
  return page;
}
