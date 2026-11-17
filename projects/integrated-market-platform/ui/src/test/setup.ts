import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// Lazy route/panel chunks can take over a second to compile when the full suite
// runs every file in parallel on a cold transform cache. Wait for the real UI
// instead of failing on Testing Library's 1 s default.
configure({ asyncUtilTimeout: 3_000 });

// Clocks that follow the machine's time zone are tested on one fixed zone, whatever machine runs the suite.
vi.stubEnv("TZ", "UTC");

afterEach(() => {
  cleanup();
});
