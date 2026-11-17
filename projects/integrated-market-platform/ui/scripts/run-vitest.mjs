import react from "@vitejs/plugin-react";
import { parseCLI, startVitest } from "vitest/node";

const { filter, options } = parseCLI(["vitest", ...process.argv.slice(2)]);

const vitest = await startVitest("test", filter, {
  // The suite has 214 jsdom files; letting every one run at once starves the
  // lazy chunks and turns ordinary route loads into 5 s test timeouts.
  maxWorkers: 4,
  testTimeout: 15_000,
  ...options,
  config: false,
  root: process.cwd(),
  run: true,
  globals: true,
  environment: "jsdom",
  setupFiles: ["./src/test/setup.ts"],
  css: true,
  plugins: [react()],
});

await vitest?.exit();
