// Isolated Vite cache per UI port for the product demonstration. Sharing a
// cache between two dev servers produces "Outdated Optimize Dep" 504s.
import base from "../../ui/vite.config";

const port = process.env.IMP_E2E_UI_PORT ?? "5181";

export default {
  ...base,
  cacheDir: `E:/IMP/Closeout/stock-paper-20261125/product-demo-final/vite-cache-${port}`,
};
