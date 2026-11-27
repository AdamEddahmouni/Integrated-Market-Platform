// Isolated Vite cache per UI port for the product demonstration. Sharing a
// cache between two dev servers produces "Outdated Optimize Dep" 504s.
// The launcher sets IMP_DEMO_VITE_CACHE_DIR to the durable package root; the
// fallback keeps the cache inside the invoking worktree, never in a shared
// operational worktree or a hardcoded machine-specific absolute path.
import base from "../../ui/vite.config";

const port = process.env.IMP_E2E_UI_PORT ?? "5181";
const cacheRoot = process.env.IMP_DEMO_VITE_CACHE_DIR;

export default {
  ...base,
  cacheDir: cacheRoot ? `${cacheRoot}/vite-cache-${port}` : `.vite-demo-cache-${port}`,
};
