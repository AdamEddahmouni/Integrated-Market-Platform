/**
 * Serves the built Screener bundle for the browser gate and proxies API paths to the fixture server, so the page runs the
 * exact code that ships while no backend is involved.
 */
import { createServer, request as httpRequest } from "node:http";
import { readFileSync } from "node:fs";
import { extname } from "node:path";

const API_PATHS = ["/screener", "/context", "/state", "/replay", "/auth", "/capabilities", "/instruments", "/subscriptions",
  "/market-state", "/provider", "/control", "/symbols", "/captures", "/discover", "/workspace", "/assistant", "/research",
  "/explain", "/inspect", "/paper", "/operator", "/accounts", "/security", "/attention", "/opportunities", "/intelligence",
  "/canary", "/evaluation", "/explore"];
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml",
  ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2", ".map": "application/json" };
const DIST = new URL("../../dist/", import.meta.url);

export function createAppServer(stubPort) {
  return createServer((req, res) => {
    const url = new URL(req.url, "http://127.0.0.1");
    const wantsHtml = (req.headers.accept ?? "").includes("text/html");
    const isApi = API_PATHS.some((prefix) => url.pathname === prefix || url.pathname.startsWith(`${prefix}/`));
    if (isApi && !(wantsHtml && req.method === "GET")) {
      const proxied = httpRequest({ host: "127.0.0.1", port: stubPort, path: req.url, method: req.method,
        headers: { ...req.headers, host: `127.0.0.1:${stubPort}` } },
        (upstream) => { res.writeHead(upstream.statusCode ?? 502, upstream.headers); upstream.pipe(res); });
      proxied.on("error", () => { res.writeHead(502); res.end("{}"); });
      req.pipe(proxied);
      return;
    }
    const path = url.pathname === "/" ? "/index.html" : url.pathname;
    try {
      const file = readFileSync(new URL(`.${path}`, DIST));
      res.writeHead(200, { "Content-Type": TYPES[extname(path)] ?? "application/octet-stream" });
      res.end(file);
    } catch {
      try {
        res.writeHead(200, { "Content-Type": "text/html" });
        res.end(readFileSync(new URL("./index.html", DIST)));
      } catch {
        res.writeHead(500, { "Content-Type": "text/plain" });
        res.end("No built bundle: run `npm run build` before the browser gate.");
      }
    }
  });
}
