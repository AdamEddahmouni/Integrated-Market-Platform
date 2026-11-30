// Capture the repository's controlled demo in Chromium. Run from the repository checkout.
import { spawnSync } from "node:child_process";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as pause } from "node:timers/promises";

const directory = dirname(fileURLToPath(import.meta.url));
const app = resolve(directory, "../../../projects/integrated-market-platform");
const require = createRequire(join(app, "e2e/package.json"));
const { chromium } = require("playwright");
const replay = `http://localhost:${process.env.IMP_DEMO_REPLAY_UI_PORT || 5181}`;
const paper = `http://localhost:${process.env.IMP_DEMO_PAPER_UI_PORT || 5182}`;
const replayApi = `http://127.0.0.1:${process.env.IMP_DEMO_REPLAY_PORT || 8791}`;
const paperApi = `http://127.0.0.1:${process.env.IMP_DEMO_PAPER_PORT || 8792}`;
const donor = "http://127.0.0.1:8787";
const allowedOrigins = new Set([replay, paper, donor]);
const viewport = { width: 1600, height: 1000 };
const output = resolve(process.env.IMP_SHOWCASE_OUTPUT || directory);
const record = process.argv.includes("--video");
const donorEnabled = process.argv.includes("--donor");

// Verify evidence is present before opening any browser pages.
async function fixture(url, expected) {
  const response = await fetch(url);
  const body = await response.text();
  if (!response.ok || !expected.test(body)) {
    throw new Error(`Expected controlled demo evidence at ${url}`);
  }
  return JSON.parse(body);
}

await fixture(`${replayApi}/context`, /"controlled_projection":true/);
const report = await fixture(`${paperApi}/paper/automation/report`, /SIMULATED_PAPER_FILLS_NOT_MARKET_TRUTH/);
if (!report.recent_decisions.some((decision) =>
  decision.instrument_id === "AMD" && decision.action_state === "REVALIDATION_REQUIRED"
)) {
  throw new Error("The multi-symbol scenario must include the AMD refusal");
}
if (donorEnabled) await fixture(`${donor}/health`, /FROZEN_DEMO/);

const browser = await chromium.launch({
  executablePath: process.env.IMP_SHOWCASE_CHROMIUM || undefined,
  args: ["--disable-background-networking"],
  headless: true,
});
await mkdir(output, { recursive: true });

async function newPage(size = viewport) {
  const context = await browser.newContext({
    viewport: size,
    timezoneId: "UTC",
    locale: "en-US",
    deviceScaleFactor: 1,
    serviceWorkers: "block",
  });
  await context.route("**/*", (route) => allowedOrigins.has(new URL(route.request().url()).origin)
    ? route.continue()
    : route.abort());
  const page = await context.newPage();
  page.setDefaultTimeout(9_000);
  return page;
}

async function open(page, origin, path, ready) {
  await page.goto(origin + path, { waitUntil: "domcontentloaded" });
  if (ready) await page.getByRole("heading", { name: ready, exact: true }).first().waitFor();
}

async function button(page, name) {
  await page.getByRole("button", { name, exact: true }).first().click();
}

async function frame(page, name) {
  await page.evaluate(() => document.fonts.ready);
  await page.mouse.move(5, 5);
  await page.screenshot({ path: join(output, `${name}.png`), animations: "disabled", scale: "css" });
  console.log(name);
}

async function center(locator) {
  await locator.evaluate((node) => node.scrollIntoView({ block: "center", inline: "nearest" }));
}

async function command(page) {
  await open(page, paper, "/screener");
  await button(page, "Command");
  await page.getByRole("heading", { name: "Paper Command" }).waitFor();
  await page.getByText("Controlled simulated inference").first().waitFor();
}

async function screener(page) {
  await open(page, replay, "/screener", "Screener");
  await page.getByRole("row", { name: /NVIDIA Corporation/ }).first().click();
  await page.getByRole("heading", { name: "NVDA", exact: true }).waitFor();
  await page.getByRole("button", { name: "Open Instrument", exact: true }).waitFor();
  const close = page.getByRole("button", { name: "Close Level 2", exact: true }).last();
  if (await close.isVisible()) await close.click();
  await page.getByText("Why it matched", { exact: true }).waitFor();
}

async function workspace(page) {
  await button(page, "Open Instrument");
  await page.getByRole("heading", { name: "NVDA market structure", exact: true }).waitFor();
  await page.locator(".workspace-chart-frame canvas").first().waitFor();
  await page.getByRole("heading", { name: "NVDA market structure", exact: true })
    .evaluate((node) => node.scrollIntoView({ block: "start" }));
}

async function depth(page) {
  const maximize = page.getByRole("button", { name: "Maximize Level 2", exact: true });
  const restore = page.getByRole("button", { name: "Restore Level 2", exact: true });
  if (!(await maximize.isVisible()) && !(await restore.isVisible())) await button(page, "Level 2");
  await page.getByText(/Displayed-liquidity imbalance/i).first().waitFor();
  if (await maximize.isVisible()) await maximize.click();
  const splitter = page.getByRole("separator", { name: "Resize specialist panels" });
  const height = Number(await splitter.getAttribute("aria-valuenow"));
  for (let index = height; index < 520; index += 16) await splitter.press("ArrowUp");
}

async function squeeze(page) {
  await open(page, replay, "/workspace/BIYA/squeeze", "Historical squeeze context");
  await page.getByRole("heading", { name: "BIYA — Short Squeeze", exact: true })
    .evaluate((node) => node.scrollIntoView({ block: "start" }));
}

async function portfolio(page) {
  await open(page, paper, "/portfolio", "Paper Portfolio");
  await page.getByRole("button", { name: "View decision" }).first().waitFor();
}

async function decision(page) {
  const aaplEntry = page.getByRole("row").filter({ hasText: "AAPL" }).filter({ hasText: "BUY" });
  await aaplEntry.getByRole("button", { name: "View decision" }).click();
  await page.locator(".experiment-trade-detail").getByText("Information evaluated", { exact: true }).waitFor();
}

async function trace(page) {
  await button(page, "Open execution trace");
  await page.getByRole("dialog", { name: "Execution trace" }).waitFor();
  await page.getByText("Loading trace…").waitFor({ state: "hidden" });
  await page.getByRole("dialog", { name: "Execution trace" }).getByText(/Simulated fill/i).first().waitFor();
}

async function screenshots() {
  let page = await newPage();
  await command(page);
  await frame(page, "paper-command");

  await button(page, "Activity");
  await page.waitForFunction(() => {
    const heading = document.querySelector("#paper-trader-activity-heading");
    return heading && heading.getBoundingClientRect().top < 185;
  });
  await frame(page, "autonomous-activity");
  const refusal = page.locator(".autonomy-timeline article").filter({ hasText: "Wait for fresh evidence" });
  await refusal.getByText("No order intent recorded").waitFor();
  await refusal.getByText("Decision evidence", { exact: true }).click();
  await center(refusal);
  await frame(page, "risk-refusal");

  await screener(page);
  await frame(page, "market-screener");
  await depth(page);
  await frame(page, "level-2-order-book");

  await screener(page);
  await workspace(page);
  await frame(page, "instrument-workspace");
  await page.context().close();

  page = await newPage();
  await squeeze(page);
  await frame(page, "squeeze-research");

  await portfolio(page);
  await frame(page, "portfolio-accounting");
  await decision(page);
  await frame(page, "decision-evidence");
  await trace(page);
  await frame(page, "execution-trace");

  await open(page, paper, "/portfolio/evaluation", "Prospective outcome evaluation");
  await button(page, "Maximize Portfolio Evaluation");
  await frame(page, "portfolio-evaluation");

  await open(page, replay, "/research/evidence", "Evidence at the current cutoff");
  await button(page, "Maximize Research");
  await frame(page, "research-evidence");

  await open(page, replay, "/lab", "What Lab can do right now");
  await button(page, "Maximize Research · Lab");
  await frame(page, "research-workbench");

  await open(page, replay, "/screener", "Screener");
  await page.locator(".imp-status-bar-details > summary").click();
  await button(page, "Provider matrix");
  await page.locator(".imp-provider-matrix-body .imp-capability-chip").first().waitFor();
  await page.getByText("Loading readiness…", { exact: true }).waitFor({ state: "hidden" });
  await frame(page, "system-diagnostics");
  await page.context().close();

  const split = await newPage({ width: 1280, height: 900 });
  await open(split, replay, "/workspace/NVDA", "NVDA market structure");
  const restore = split.getByRole("button", { name: "Restore Workspace", exact: true });
  if (await restore.isVisible()) await restore.click();
  await split.locator(".workspace-chart-frame canvas").first().waitFor();
  await split.getByRole("heading", { name: "NVDA market structure", exact: true })
    .evaluate((node) => node.scrollIntoView({ block: "start" }));
  await frame(split, "split-workspace");
  await split.context().close();

  if (donorEnabled) {
    const frozen = await newPage();
    await open(frozen, donor, "/");
    await frozen.getByText(/pre-computed research/i).first().waitFor();
    await frame(frozen, "frozen-squeeze-screener");
    await frozen.context().close();
  }
}

async function video() {
  const work = await mkdtemp(join(tmpdir(), "imp-showcase-video-"));
  const page = await newPage();
  const session = await page.context().newCDPSession(page);
  const files = [];
  const timestamps = [];
  let timeOrigin;
  try {
    await command(page);
    await page.evaluate(() => document.fonts.ready);
    const scenes = [
      [0, null],
      [10, () => screener(page)],
      [20, () => workspace(page)],
      [30, async () => { await screener(page); await depth(page); }],
      [41, () => portfolio(page)],
      [51, () => decision(page)],
      [60, () => trace(page)],
    ];
    session.on("Page.screencastFrame", ({ data, metadata, sessionId }) => {
      const path = join(work, `frame-${files.length}.jpg`);
      files.push([path, writeFile(path, data, "base64")]);
      timestamps.push(metadata.timestamp);
      session.send("Page.screencastFrameAck", { sessionId }).catch(() => {});
    });
    await session.send("Page.startScreencast", { format: "jpeg", quality: 92 });
    timeOrigin = performance.now();
    for (const [seconds, action] of scenes) {
      await pause(Math.max(0, timeOrigin + seconds * 1000 - performance.now()));
      if (action) await action();
    }
    await pause(Math.max(0, timeOrigin + 70_000 - performance.now()));
    await session.send("Page.stopScreencast");
    await Promise.all(files.map(([, written]) => written));
    if (files.length < scenes.length || !timestamps.every(Number.isFinite)) {
      throw new Error("Chromium did not record the walkthrough");
    }
    const movie = files.map(([path], index) => {
      const next = timestamps.at(index + 1) ?? timestamps[0] + 70;
      return `file '${path}'\nduration ${Math.max(0.04, next - timestamps[index]).toFixed(3)}`;
    });
    movie.push(`file '${files.at(-1)[0]}'`);
    const timeline = join(work, "timeline.ffconcat");
    await writeFile(timeline, `ffconcat version 1.0\n${movie.join("\n")}\n`);
    const encoded = spawnSync("ffmpeg", [
      "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", timeline,
      "-vf", "fps=24,format=yuv420p", "-c:v", "libx264", "-preset", "medium",
      "-crf", "18", "-movflags", "+faststart", "-an", "-t", "70", join(output, "product-overview.mp4"),
    ], { stdio: "inherit" });
    if (encoded.status !== 0) throw encoded.error || new Error("FFmpeg encoding failed");
    console.log("product-overview");
  } finally {
    await page.context().close();
    await rm(work, { recursive: true, force: true });
  }
}

try {
  if (process.argv.includes("--video-only")) {
    await video();
  } else {
    await screenshots();
    if (record) await video();
  }
} finally {
  await browser.close();
}
