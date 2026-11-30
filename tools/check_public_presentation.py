#!/usr/bin/env python3
"""Check inline local links and image assets on IMP's public documentation pages."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_PAGES = (
    "README.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    ".github/PUBLIC_PRESENTATION.md",
    "docs/README.md",
    "docs/LIMITATIONS.md",
    "docs/getting-started/*.md",
    "docs/history/LAUNCHER-RECONSTRUCTION.md",
    "docs/history/PROJECT_NOTES_INDEX.md",
    "docs/public/*.md",
    "docs/media/*/README.md",
)
FENCED_BLOCK = re.compile(r"^ {0,3}(`{3,}|~{3,}).*?^ {0,3}\1[ \t]*$", re.MULTILINE | re.DOTALL)
INLINE_LINK = re.compile(r"(!?)\[([^\]\n]*)\]\(\s*(?:<([^>\n]+)>|([^\s)]+))(?:\s+\"[^\"\n]*\")?\s*\)")
HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$", re.MULTILINE)


def markdown_content(path: Path) -> str:
    return FENCED_BLOCK.sub("", path.read_text(encoding="utf-8"))


def heading_ids(content: str) -> set[str]:
    ids = set(re.findall(r'\b(?:id|name)="([^"]+)"', content))
    headings: Counter[str] = Counter()
    for match in HEADING.finditer(content):
        text = INLINE_LINK.sub(r"\2", match.group(1)).lower()
        slug = re.sub(r"[^\w\- ]", "", text).replace(" ", "-")
        index = headings[slug]
        while index and f"{slug}-{index}" in ids:
            index += 1
        ids.add(f"{slug}-{index}" if index else slug)
        headings[slug] = index + 1
    return ids


def validate_markdown(root: Path, source: Path) -> list[str]:
    issues = []
    content = markdown_content(source)
    for match in INLINE_LINK.finditer(content):
        image, label, bracketed, bare = match.groups()
        raw = bracketed or bare
        reference = urlsplit(raw)
        location = f"{source.relative_to(root)}: {raw}"
        if image and not label.strip():
            issues.append(f"{location} (missing image description)")
        if reference.scheme or reference.netloc:
            continue
        relative = unquote(reference.path)
        target = (source.parent / relative).resolve() if relative else source
        if not target.is_relative_to(root) or not target.exists():
            issues.append(f"{location} (target missing inside repository)")
        elif reference.fragment and target.suffix.lower() == ".md":
            fragment = unquote(reference.fragment)
            if fragment not in heading_ids(content if target == source else markdown_content(target)):
                issues.append(f"{location} (heading not found)")
    return issues


def main() -> int:
    pages = sorted({page for pattern in PUBLIC_PAGES for page in ROOT.glob(pattern)})
    issues = [issue for page in pages for issue in validate_markdown(ROOT, page)]
    if issues:
        print("\n".join(issues), file=sys.stderr)
        return 1
    print(f"Checked local links and image descriptions in {len(pages)} public Markdown pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
