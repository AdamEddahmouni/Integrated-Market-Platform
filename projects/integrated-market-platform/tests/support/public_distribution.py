"""Skip helper for checks that need material the public distribution does not publish.

See docs/LIMITATIONS.md at the repository root. A test decorated here keeps its assertions; it runs in full on a
tree that contains the unpublished helper.
"""

from __future__ import annotations

import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def requires_publication(path: Path, *, subject: str):
    """Skip unless the unpublished ``path`` is present; ``subject`` says what it enables."""

    shown = Path(path).resolve().relative_to(PROJECT_ROOT).as_posix()
    return unittest.skipUnless(
        Path(path).is_file(),
        f"public-distribution: {shown} is not published (docs/LIMITATIONS.md); {subject}",
    )
