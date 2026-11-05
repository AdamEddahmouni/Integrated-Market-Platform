"""Isolated deploy-chain successor. Uses the existing Sprint 04 controller and installer.

  deploy_chain.py --config <isolated-release.json> [--recover]

No production defaults, scheduler changes, Paper pause, re-arm or automatic resume.
"""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


def main(argv=None):
    try:
        from tools.release_candidate.sprint04_v1.package import verify_runtime
        problems = verify_runtime(Path(__file__).resolve().parents[3])
        if problems:
            raise RuntimeError('TOOLCHAIN:' + ','.join(problems))
        from tools.release_candidate.sprint04_v1.binding import deploy_main
        return deploy_main(argv)
    except Exception as exc:
        print(json.dumps({'outcome': 'REFUSED', 'reason': f'{type(exc).__name__}:{exc}'}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
