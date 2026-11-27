#!/usr/bin/env python3
"""One repeatable launcher for the isolated product demonstration.

    python tools/demo_session12/serve_demo_api.py --mode replay --port 8791
    python tools/demo_session12/serve_demo_api.py --mode paper  --port 8792

Both modes use durable state under E:\\IMP\\Closeout\\stock-paper-20261125\\
product-demo-final\\state, an outbound-network guard, and the frozen candidate
source read-only. No Live/broker gate is ever enabled.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from demo_config import APP, PROJECTS, bootstrap, install_network_guard, paths_for


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("replay", "paper"), required=True)
    parser.add_argument("--port", default=None)
    parser.add_argument("--ui-origin", default=None)
    parser.add_argument("--keep-state", action="store_true", help="reuse the durable state directory")
    parser.add_argument("--current-projection", action="store_true",
                        help="admit current-market projection routes in this isolated backend; inputs remain controlled fixtures")
    parser.add_argument("--launch-session", default=None,
                        help="unique launcher session token used for process-ownership verification")
    args = parser.parse_args()

    default_port = "8791" if args.mode == "replay" else "8792"
    port = args.port or default_port
    paths = bootstrap(args.mode, fresh=not args.keep_state, ui_origin=args.ui_origin,
                      current_projection=args.current_projection, session=args.launch_session)
    guard = install_network_guard()

    from controlled_market import install as install_market

    market = install_market()

    spec = importlib.util.spec_from_file_location("imp_demo_ui_api", APP / "tools/ui1/run_ui_api.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    module.COLLECTION_ROOT = PROJECTS

    print(json.dumps({"status": "DEMO_API_STARTING", "mode": args.mode, "port": port,
                      "launch_session": args.launch_session, "network_guard": guard,
                      "state_dir": str(paths["state"]), "market": market}, indent=2), flush=True)
    sys.argv = [str(APP / "tools/ui1/run_ui_api.py"), "--serve", "--host", "127.0.0.1", "--port", port]
    import os

    os.chdir(APP)
    return int(module.main() or 0)


if __name__ == "__main__":
    raise SystemExit(main())
