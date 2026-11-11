#!/usr/bin/env node
/**
 * Screener browser gate (SUX-37).
 *
 * Runs the built bundle against a fixture API in an installed Chromium over CDP, checks the responsive contract at
 * 2560, 1920, 1600, 1440, 1366, 1280, 1024, 720 and 375, verifies the coarse-pointer targets, the handset sheet's
 * dismissal and persistence, and runs axe (WCAG A/AA) on the Screener surface at 1440 and 375.
 *
 * Run with `npm run check:browser` (builds first) or `node scripts/check-screener-browser.mjs` after a build.
 * Set SCREENER_BROWSER to a Chromium executable when the default locations have none.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { findBrowser, launchBrowser, openPage, removeProfile, stopBrowser } from "./screener-browser/cdp.mjs";
import { createStubServer } from "./screener-browser/fixture.mjs";
import { createAppServer } from "./screener-browser/server.mjs";

const WIDTHS = [2560, 1920, 1600, 1440, 1366, 1280, 1024, 720, 375];
const NARROW_MAX = 1024;
const HEIGHT = 900;
const OUT = new URL("../.screener-browser/", import.meta.url);
const AXE_SOURCE = new URL("../node_modules/axe-core/axe.min.js", import.meta.url);
const WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const results = [];
const record = (name, passed, detail) => {
  results.push({ name, passed: Boolean(passed), detail });
  console.log(`${passed ? "PASS" : "FAIL"} ${name}${passed ? "" : ` ${JSON.stringify(detail)}`}`);
};

const MEASURE = String.raw`(() => {
  const q = (selector) => document.querySelector(selector);
  const toolbar = q('.screener-toolbar');
  const controls = [...document.querySelectorAll('.screener-toolbar button, .screener-toolbar select')];
  const grid = q('.screener-grid');
  const rail = q('.screener-rail');
  const strip = q('.ai-strip');
  const rect = (element) => element ? element.getBoundingClientRect() : null;
  const railRect = rect(rail);
  return {
    cssWidth: innerWidth,
    cssHeight: innerHeight,
    horizontalScroll: document.scrollingElement.scrollWidth > innerWidth,
    scrollWidth: document.scrollingElement.scrollWidth,
    coarse: matchMedia('(pointer: coarse)').matches,
    touchPoints: navigator.maxTouchPoints,
    toolbarHeight: toolbar ? Math.round(toolbar.getBoundingClientRect().height) : null,
    toolbarOffsetHeight: toolbar ? toolbar.offsetHeight : null,
    controlsOutside: controls.filter((control) => control.getBoundingClientRect().right > innerWidth + 0.5).length,
    smallControls: controls.filter((control) => control.getBoundingClientRect().height < 43.5)
      .map((control) => ({ tag: control.tagName, label: (control.textContent || control.getAttribute('aria-label') || '').trim().slice(0, 24),
        height: Math.round(control.getBoundingClientRect().height) })),
    gridPresent: Boolean(grid),
    gridScrollsInternally: grid ? grid.scrollWidth > grid.clientWidth : null,
    rowHeight: q('.screener-row') ? Math.round(q('.screener-row').getBoundingClientRect().height) : null,
    railPresent: Boolean(rail),
    railOverlay: rail ? rail.classList.contains('overlay') : null,
    railPosition: rail ? getComputedStyle(rail).position : null,
    railRect: railRect ? { top: Math.round(railRect.top), bottom: Math.round(railRect.bottom), width: Math.round(railRect.width) } : null,
    railAtViewportBottom: railRect ? Math.abs(railRect.bottom - innerHeight) <= 1 : null,
    backdrop: Boolean(q('.screener-rail-backdrop')),
    aiStripVisible: strip ? strip.getBoundingClientRect().width > 0 && strip.getBoundingClientRect().height > 0 : false,
    aiStripText: strip ? strip.textContent.trim().slice(0, 160) : null,
    railTab: q('.screener-rail-tabs button[aria-selected=true]') ? q('.screener-rail-tabs button[aria-selected=true]').textContent.trim() : null,
    storedRailTab: localStorage.getItem('imp.screener.railTab')
  };
})()`;

async function main() {
  if (typeof WebSocket !== "function") {
    throw new Error(`The gate needs Node 22+ for the global WebSocket (running ${process.version}).`);
  }
  try {
    readFileSync(new URL("../dist/index.html", import.meta.url));
  } catch {
    throw new Error("No built bundle at ui/dist. Run `npm run build` (or `npm run check:browser`).");
  }
  if (!existsSync(AXE_SOURCE)) throw new Error("axe-core is missing. Run `npm ci` in ui.");

  mkdirSync(OUT, { recursive: true });
  const stub = createStubServer();
  const stubPort = await new Promise((resolve) => stub.listen(0, "127.0.0.1", () => resolve(stub.address().port)));
  const appServer = createAppServer(stubPort);
  const appPort = await new Promise((resolve) => appServer.listen(0, "127.0.0.1", () => resolve(appServer.address().port)));
  const base = `http://127.0.0.1:${appPort}`;

  const browser = await launchBrowser(findBrowser());
  const page = await openPage(browser.port, `${base}/screener`);
  const evaluate = async (expression) => {
    const response = await page.send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (response.exceptionDetails) throw new Error(response.exceptionDetails.text ?? "evaluation failed");
    return response.result.value;
  };
  const waitFor = async (expression, timeout = 20000) => {
    const start = Date.now();
    while (Date.now() - start < timeout) {
      if (await evaluate(expression)) return true;
      await sleep(200);
    }
    return false;
  };
  const device = async (width, mobile, touch) => {
    await page.send("Emulation.setDeviceMetricsOverride", { width, height: HEIGHT, deviceScaleFactor: 2, mobile });
    await page.send("Emulation.setTouchEmulationEnabled", { enabled: touch, maxTouchPoints: touch ? 5 : 1 });
    await page.send("Emulation.setEmulatedMedia", { features: touch ? [{ name: "pointer", value: "coarse" }, { name: "hover", value: "none" }] : [] });
  };
  const screenshot = (name) => page.send("Page.captureScreenshot", { format: "png" })
    .then(({ data }) => writeFileSync(new URL(name, OUT), Buffer.from(data, "base64")))
    .catch(() => undefined);
  const load = async () => {
    await page.send("Page.navigate", { url: `${base}/screener` });
    const ready = await waitFor("Boolean(document.querySelector('.screener-row'))");
    await sleep(400);
    return ready;
  };
  const axe = async (label) => {
    await evaluate(readFileSync(AXE_SOURCE, "utf8"));
    const violations = await evaluate(`axe.run(document.querySelector('.screener-page'), {
      runOnly: { type: 'tag', values: ${JSON.stringify(WCAG_TAGS)} }, resultTypes: ['violations']
    }).then((report) => report.violations.map((violation) => ({ id: violation.id, impact: violation.impact,
      help: violation.help, nodes: violation.nodes.length, targets: violation.nodes.slice(0, 3).map((node) => node.target.join(' ')) })))`);
    record(`axe ${label}`, violations.length === 0, violations);
  };

  try {
    for (const width of WIDTHS) {
      const touch = width === 375;
      await device(width, touch, touch);
      if (!(await load())) {
        record(`${width} loads`, false, "rows never rendered");
        await screenshot(`${width}-failure.png`);
        continue;
      }
      const metrics = await evaluate(MEASURE);
      const layout = metrics.cssWidth === width && !metrics.horizontalScroll && metrics.controlsOutside === 0
        && metrics.toolbarOffsetHeight >= 38 && metrics.gridPresent;
      const narrowScroll = width > NARROW_MAX || metrics.gridScrollsInternally === true;
      record(`${width} layout`, layout && narrowScroll, metrics);
      if (width > 375) record(`${width} fine-pointer density`, metrics.coarse === false && metrics.rowHeight === 34,
        { coarse: metrics.coarse, rowHeight: metrics.rowHeight });
      if (width === 720) record("720 toolbar wraps", metrics.toolbarOffsetHeight > 38, { toolbarOffsetHeight: metrics.toolbarOffsetHeight });
      if (width === 1440) await axe("1440");
      if (!layout) await screenshot(`${width}-failure.png`);
    }

    // 375 with a coarse pointer: touch targets, the sheet, its dismissal and the chosen presentation.
    await device(375, true, true);
    if (!(await load())) throw new Error("375 did not render");
    const small = await evaluate(MEASURE);
    record("375 coarse targets", small.coarse === true && small.touchPoints >= 1 && small.rowHeight === 44
      && small.smallControls.length === 0, { coarse: small.coarse, touchPoints: small.touchPoints, rowHeight: small.rowHeight,
      smallControls: small.smallControls });
    record("375 AI progress visible", small.aiStripVisible === true && /Running/.test(small.aiStripText ?? ""), small.aiStripText);
    await axe("375");

    await evaluate("document.querySelector('.screener-row').dispatchEvent(new MouseEvent('click', { bubbles: true }))");
    await sleep(900);
    const opened = await evaluate(MEASURE);
    record("375 sheet", opened.railOverlay === true && opened.railPosition === "fixed" && opened.railAtViewportBottom === true
      && opened.railRect?.width === 375 && opened.backdrop === true && !opened.horizontalScroll, opened);
    if (!opened.railPresent) await screenshot("375-sheet-failure.png");

    await evaluate("document.querySelector('.screener-preview-close').focus()");
    await page.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
    await page.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
    await sleep(700);
    const closed = await evaluate(MEASURE);
    const focus = await evaluate("document.activeElement ? document.activeElement.className : null");
    record("375 Escape closes sheet", !closed.railPresent && String(focus).includes("screener-grid"), { focus, railPresent: closed.railPresent });

    await evaluate("document.querySelector('.screener-row').dispatchEvent(new MouseEvent('click', { bubbles: true }))");
    await sleep(800);
    await evaluate("[...document.querySelectorAll('.screener-rail-tabs button')].find((button) => button.textContent.trim() === 'AI')?.click()");
    await sleep(500);
    const chosen = await evaluate(MEASURE);
    await page.send("Page.reload", {});
    await waitFor("Boolean(document.querySelector('.screener-row'))");
    await sleep(700);
    const restored = await evaluate(MEASURE);
    record("375 presentation persists", chosen.railTab === "AI" && restored.railPresent === true && restored.railTab === "AI"
      && restored.storedRailTab === "ai", { chosen: chosen.railTab, restored: restored.railTab, stored: restored.storedRailTab,
      railAfterReload: restored.railPresent });

    const pageErrors = page.events.filter((event) => event.method === "Runtime.exceptionThrown");
    record("no uncaught page errors", pageErrors.length === 0,
      pageErrors.slice(0, 3).map((event) => event.params?.exceptionDetails?.text));
  } finally {
    page.close();
    await stopBrowser(browser.child);
    removeProfile(browser.profile);
    stub.close();
    appServer.close();
    const report = { browser: process.env.SCREENER_BROWSER ?? "auto-discovered", widths: WIDTHS, axe: { tags: WCAG_TAGS, widths: [1440, 375] },
      passed: results.filter((entry) => entry.passed).length, failed: results.filter((entry) => !entry.passed).length, results };
    writeFileSync(new URL("report.json", OUT), JSON.stringify(report, null, 2));
    console.log(`\nScreener browser gate: ${report.passed} passed, ${report.failed} failed. Report: ui/.screener-browser/report.json`);
    if (report.failed > 0) process.exitCode = 1;
  }
}

main().catch((error) => {
  console.error(`Screener browser gate could not run: ${error.message}`);
  process.exitCode = 1;
});
