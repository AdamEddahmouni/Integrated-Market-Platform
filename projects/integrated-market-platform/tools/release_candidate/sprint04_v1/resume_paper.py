"""Separate, fail-closed Paper resume. Readiness only unless --activate and acknowledgement.

  resume_paper.py --config <isolated-release.json> [--activate --acknowledgement ARM_PAPER_ONLY_AUTOMATION]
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
        from tools.release_candidate.sprint04_v1.binding import resume_main
        return resume_main(argv)
    except Exception as exc:
        print(json.dumps({'outcome': 'REFUSED', 'reason': f'{type(exc).__name__}:{exc}'}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
