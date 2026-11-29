"""Run every IST 495 example in order and print each one's output and runtime.

Usage (from projects/integrated-market-platform):
    python examples/ist495/run_all.py            # all eight
    python examples/ist495/run_all.py 3 4        # only examples 3 and 4

Each example runs in its own Python process, so a failure in one does not hide the others.
Exit code 0 means every selected example finished without an error.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXAMPLES = sorted(HERE.glob("ex0*.py"))


def main(argv: list[str]) -> int:
    wanted = {int(a) for a in argv if a.isdigit()}
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    failures = []
    for path in EXAMPLES:
        number = int(path.name[2:4])
        if wanted and number not in wanted:
            continue
        start = time.perf_counter()
        result = subprocess.run([sys.executable, "-B", str(path)], cwd=HERE.parents[1], env=env)
        elapsed = time.perf_counter() - start
        status = "OK" if result.returncode == 0 else f"FAILED (exit {result.returncode})"
        print(f"\n[{path.name}: {status}, {elapsed:.1f} s]", flush=True)
        if result.returncode:
            failures.append(path.name)
    print("\nAll examples passed." if not failures else f"\nFailed: {', '.join(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
