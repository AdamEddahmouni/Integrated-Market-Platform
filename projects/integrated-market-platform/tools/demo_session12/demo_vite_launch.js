// Thin, verifiable Vite entry point for the isolated product demonstration.
// It carries the launcher's unique session token in its command line so the
// stop script can prove process ownership before terminating anything.
const args = process.argv.slice(2);
const tokenIndex = args.indexOf('--launch-session');
if (tokenIndex < 0 || !args[tokenIndex + 1]) {
  console.error('IMP_DEMO_LAUNCHER: missing --launch-session token');
  process.exit(2);
}
const token = args[tokenIndex + 1];
const expected = process.env.IMP_DEMO_LAUNCH_SESSION;
if (expected && expected !== token) {
  console.error('IMP_DEMO_LAUNCHER: session token does not match launcher environment');
  process.exit(2);
}
args.splice(tokenIndex, 2);

const binIndex = args.indexOf('--vite-bin');
if (binIndex < 0 || !args[binIndex + 1]) {
  console.error('IMP_DEMO_LAUNCHER: missing --vite-bin path');
  process.exit(2);
}
const viteBin = args[binIndex + 1];
args.splice(binIndex, 2);

process.argv = [process.argv[0], viteBin, ...args];
// Modern Vite ships an ESM entry point with top-level await; require() cannot
// load it. Dynamic import keeps the session token in this process's command
// line while starting Vite in-process. ESM needs a file:// URL on Windows.
const { pathToFileURL } = require('node:url');
import(pathToFileURL(viteBin).href).catch((error) => {
  console.error('IMP_DEMO_LAUNCHER: vite failed to start', error);
  process.exit(1);
});
