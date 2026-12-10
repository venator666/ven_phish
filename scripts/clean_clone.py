#!/usr/bin/env python3
"""Bersihkan clone: buang widget/aset rusak & ganti cart dengan tombol Order now.

Dipakai mirror_site.py, atau langsung:
    python scripts/clean_clone.py [root] [--only substring]
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from bs4 import BeautifulSoup

ICON_RE = re.compile(r"(?:^|\s)(mgp-icon-[\w-]+|ic-char|ib-circle)(?:\s|$)")
KEEP_ICONS = {
    "mgp-icon-search", "mgp-icon-bars", "mgp-icon-times",
    "mgp-icon-phone", "mgp-icon-envelope", "mgp-icon-user",
}
DROP_SELECTORS = (
    "script[src*='chattergo']",
    "iframe[src*='chattergo']",
    "#chatterGo",
    "#minicart",
    "#header-cart",
    ".skip-cart",
    ".minicart-wrapper",
    ".block-minicart",
    ".mini-cart-heading",
    "style.cps-order-style",
)
CART_SELECTORS = (
    "button.tocart",
    "a.tocart",
    "button#product-addtocart-button",
    "a#product-addtocart-button",
)
MARKERS = (
    "chattergo", "pagebuilder-slider", "minicart", "header-cart", "action tocart",
    "add to cart", "towishlist", "tocompare", "pesan sekarang", "cps-order-btn",
    "mgp-icon-",
)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def _product_slug(container, soup) -> str:
    """Slug dari link produk / h1 di dalam container, fallback <title>."""
    for scope in (container, soup):
        if scope is None:
            continue
        link = scope.select_one("a.product-item-link[href], a.product-item-photo[href]")
        if link:
            href = link.get("href", "").split("?")[0]
            slug = _slug(href.rsplit("/", 1)[-1].replace(".html", "") or href)
            if slug:
                return slug
        heading = scope.find("h1")
        if heading is not None:
            slug = _slug(heading.get_text(" ", strip=True))
            if slug:
                return slug
    title = soup.title.get_text(strip=True) if soup.title else ""
    return _slug(title)


def _item_container(el):
    """Container produk terdekat (li/div product-item) untuk satu tombol cart."""
    return el.find_parent(class_=re.compile(r"product-item|product-info|item product|product-actions"))


def _order_anchor(soup, slug: str, soft: bool) -> str:
    href = f"/order/start?product={slug}" if slug else "/order/start"
    anchor = soup.new_tag("a", href=href)
    anchor["class"] = ["cps-order-btn", "cps-order-btn--soft"] if soft else ["cps-order-btn", "cps-order-btn--inline"]
    anchor.string = "Order now"
    return str(anchor)


def _clean_icon(tag) -> bool:
    """True kalau tag ikon kosong dan bukan ikon fungsional."""
    if tag.name not in ("span", "i", "div") or tag.find(True) or tag.get_text(strip=True):
        return False
    classes = tag.get("class") or []
    if not any(ICON_RE.search(c) for c in classes):
        return False
    return not (set(classes) & KEEP_ICONS)


def clean_html(text: str) -> str:
    lowered = text.lower()
    if not any(marker in lowered for marker in MARKERS):
        return text
    soup = BeautifulSoup(text, "lxml")

    for selector in DROP_SELECTORS:
        for tag in soup.select(selector):
            tag.decompose()

    # slider hero: buang slider dan pembungkus row-full-width-inner
    for slider in soup.select(".pagebuilder-slider"):
        target = slider.find_parent(class_=re.compile(r"\brow-full-width-inner\b"))
        if target is None:
            target = slider.find_parent(attrs={"data-content-type": "row"}) or slider
        target.decompose()

    # buang row-full-width-inner yang tersisa (sisa slider)
    for row in soup.select(".row-full-width-inner"):
        if not row.get_text(strip=True) and not row.find(["img", "a", "button", "input", "video", "iframe"]):
            row.decompose()

    # chattergo: sisa host / script embed
    for tag in soup.find_all(id=re.compile("chatterGo", re.I)):
        tag.decompose()
    for tag in soup.find_all(src=re.compile("chattergo", re.I)):
        tag.decompose()
    # script inline chattergo (AI concierge) sudah tidak punya target DOM
    for script in soup.find_all("script"):
        if script.string and re.search(r"chattergo", script.string, re.I):
            script.decompose()

    # user-menu & mini-cart marker (asset rusak) + pembungkus .item
    for marker in soup.select("#user-menu-marker-regular, #user-menu-marker, #mini-cart-marker-regular, #mini-cart-marker"):
        item = marker.find_parent(class_=re.compile(r"\bitem\b")) or marker.parent
        if item is not None:
            item.decompose()

    # wishlist / compare
    for tag in soup.select("a.towishlist, button.towishlist, a.tocompare, button.tocompare"):
        tag.decompose()

    # cart -> Order now (slug diambil sebelum tombol diganti)
    for tag in soup.select(", ".join(CART_SELECTORS)):
        container = _item_container(tag)
        slug = _product_slug(container, soup)
        soft = tag.get("id") != "product-addtocart-button"
        tag.replace_with(BeautifulSoup(_order_anchor(soup, slug, soft), "lxml"))

    # ikon rusak (font ikon tidak terunduh) termasuk btn-close mgp-icon
    for tag in soup.find_all(["span", "i", "div"]):
        if _clean_icon(tag):
            tag.decompose()

    # chattergo link di footer -> teks biasa
    for tag in soup.find_all("a", id=re.compile("chattergo", re.I)):
        tag.replace_with(tag.get_text(" ", strip=True))

    # CTA lama: label, style, dan slug yang salah
    for style in soup.select("style.cps-order-style"):
        style.decompose()
    for anchor in soup.select("a.cps-order-btn"):
        anchor.string = "Order now"
        href = anchor.get("href", "")
        if "product=" in href:
            slug = _product_slug(_item_container(anchor), soup)
            if slug:
                anchor["href"] = re.sub(r"product=[^&\"]*", f"product={slug}", href)

    html = str(soup)
    # bersihkan sisa fragment setelah anchor Order now (mis. ?product=...">Pesan Sekarang</input>)
    html = re.sub(r"(</a>)\?product=[^<]*", r"\1", html, flags=re.I)
    # ganti sisa teks "Pesan Sekarang" yang tertinggal
    html = re.sub(r"Pesan\s+Sekarang", "Order now", html, flags=re.I)
    # teks instruksi cart lama masih disebut di halaman cara bayar
    html = re.sub(r"<h4([^>]*)>\s*Add to Cart\s*</h4>", r"<h4\1>Order now</h4>", html, flags=re.I)
    return html


import os
from concurrent.futures import ThreadPoolExecutor


def _clean_one(path_str: str) -> tuple[str, bool]:
    path = Path(path_str)
    old = path.read_text(encoding="utf-8", errors="ignore")
    new = clean_html(old)
    if new != old:
        path.write_text(new, encoding="utf-8")
        return path_str, True
    return path_str, False


def clean_tree(root: Path, only: str | None = None, progress: Path | None = None) -> tuple[int, int]:
    files = sorted(root.rglob("*.html"))
    if only:
        files = [p for p in files if only in p.as_posix()]
    scanned = changed = 0
    total = len(files)
    workers = min(8, (os.cpu_count() or 4))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i, (_, was_changed) in enumerate(pool.map(_clean_one, [str(p) for p in files], chunksize=4), 1):
            scanned += 1
            if was_changed:
                changed += 1
            if progress is not None and i % 100 == 0:
                progress.write_text(f"{i} {changed} {files[i-1]}", encoding="utf-8")
    if progress is not None:
        progress.write_text(f"DONE {scanned} {changed}", encoding="utf-8")
    return scanned, changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bersihkan clone HTML")
    parser.add_argument("root", nargs="?", default="static/clone")
    parser.add_argument("--only", default=None, help="batasi ke path yang mengandung substring ini")
    args = parser.parse_args(argv)
    scanned, changed = clean_tree(Path(args.root), args.only, Path("clean.progress"))
    print(f"[clean] {scanned} halaman dipindai, {changed} diubah")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

