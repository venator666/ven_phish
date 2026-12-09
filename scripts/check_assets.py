#!/usr/bin/env python3
"""Report which /static/... references in the mirrored clone are missing on disk."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

ATTR_RE = re.compile(r'(?:href|src|srcset|data-src|data-original)=(["\'])(.*?)\1', re.I | re.S)
ROOT_ASSET_RE = re.compile(r"""(?:https?:)?//[^"'\s)]*?(/(?:static|media)/[^"'\s)]+)""")
ROOT_ASSET_PREFIXES = ("/static/", "/media/")


def clean_ref(url: str) -> str:
    """Normalize a URL reference to a bare root-relative path."""
    path = urlparse(url.replace("&amp;", "&")).path
    return unquote(path)


def iter_refs(text: str) -> set[str]:
    refs: set[str] = set()
    for _, value in ATTR_RE.findall(text):
        for part in value.split(","):
            url = part.strip().split(" ")[0]
            if not url:
                continue
            path = clean_ref(url)
            if path.startswith(ROOT_ASSET_PREFIXES):
                refs.add(path)
    for path in ROOT_ASSET_RE.findall(text):
        path = clean_ref(path)
        if path.startswith(ROOT_ASSET_PREFIXES):
            refs.add(path)
    return refs


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    clone = Path(argv[0] if argv else "static/clone")
    limit = int(argv[1]) if len(argv) > 1 else 0
    manifest_path = clone / ".mirror_manifest.json"
    if not manifest_path.exists():
        print(f"manifest tidak ada: {manifest_path}")
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pages = list(manifest["pages"])
    if limit:
        pages = pages[:limit]

    refs: set[str] = set()
    for i, rel in enumerate(pages, 1):
        path = clone / rel
        if not path.exists():
            continue
        refs |= iter_refs(path.read_text(encoding="utf-8", errors="ignore"))
        if i % 200 == 0:
            print(f"... {i}/{len(pages)} halaman dipindai")

    missing = [r for r in sorted(refs) if not (clone / r.lstrip("/")).exists()]
    lines = [
        f"halaman dipindai: {len(pages)}",
        f"ref aset root:    {len(refs)}",
        f"hilang:           {len(missing)}",
    ]
    lines += [f"  - {r}" for r in missing[:60]]
    if len(missing) > 60:
        lines.append(f"  ... dan {len(missing) - 60} lagi")
    report = "\n".join(lines)
    print(report)
    Path(__file__).parent.joinpath("missing_assets_report.txt").write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
