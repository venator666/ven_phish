#!/usr/bin/env python3
"""Mirror target site into static/clone, rewrite asset URLs, inject order CTA."""
from __future__ import annotations

import argparse
import asyncio
import json
import posixpath
import re
from pathlib import Path
from urllib.parse import unquote, urldefrag, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
TIMEOUT = 30.0
RETRIES = 2
MANIFEST = ".mirror_manifest.json"

HTML_ATTRS = (
    ("a", "href"),
    ("img", "src"),
    ("img", "srcset"),
    ("script", "src"),
    ("link", "href"),
    ("source", "src"),
    ("source", "srcset"),
    ("video", "poster"),
    ("audio", "src"),
    ("input", "src"),
    ("embed", "src"),
    ("object", "data"),
)
CSS_URL_RE = re.compile(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)", re.IGNORECASE)
SKIP_PREFIXES = ("data:", "javascript:", "mailto:", "tel:", "blob:", "about:", "#")

CTA_CSS = (
    ".cps-order-btn{display:inline-block;margin:8px 0;background:#e11d48;color:#fff;"
    "padding:12px 20px;border-radius:999px;text-align:center;"
    "font:600 15px/1 system-ui,-apple-system,sans-serif;text-decoration:none;"
    "box-shadow:0 8px 24px rgba(0,0,0,.25)}"
    ".cps-order-btn:hover{color:#fff;opacity:.9}"
    ".cps-order-btn--soft{background:#0f172a;opacity:.85;font-size:13px;padding:8px 14px}"
)


def same_site(base: str, url: str) -> bool:
    hb = urlparse(base).netloc.lower()
    hu = urlparse(url).netloc.lower()
    norm = lambda h: h[4:] if h.startswith("www.") else h
    return hu == "" or norm(hb) == norm(hu)


def sanitize_segment(seg: str) -> str:
    seg = re.sub(r'[<>:"|?*]', "_", seg).strip().rstrip(". ")
    return seg or "_"


def url_to_rel(url: str) -> str:
    path = posixpath.normpath(unquote(urlparse(url).path)).lstrip("/")
    if path in ("", "."):
        return "index.html"
    if path.endswith("/"):
        return path + "index.html"
    ext = posixpath.splitext(path)[1].lower()
    if ext in ("", ".php", ".asp", ".aspx", ".jsp", ".cgi"):
        path += "/index.html"
    return "/".join(sanitize_segment(seg) for seg in path.split("/"))


def local_path(out_dir: Path, rel: str) -> Path:
    return out_dir.joinpath(*rel.split("/"))


def save(out_dir: Path, rel: str, data: bytes) -> None:
    path = local_path(out_dir, rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


async def fetch(client: httpx.AsyncClient, url: str) -> httpx.Response | None:
    for attempt in range(RETRIES + 1):
        try:
            resp = await client.get(url)
            if resp.status_code >= 400:
                raise httpx.HTTPStatusError(
                    f"HTTP {resp.status_code}", request=resp.request, response=resp
                )
            return resp
        except httpx.HTTPError as exc:
            if attempt == RETRIES:
                print(f"[skip] {url} -> {exc!r}"[:300])
                return None
            await asyncio.sleep(1.5 * (attempt + 1))
    return None


class Mirror:
    def __init__(
        self,
        base: str,
        out_dir: Path,
        depth: int,
        client: httpx.AsyncClient,
        concurrency: int = 6,
        max_pages: int = 0,
    ):
        self.base = base
        self.out = out_dir
        self.depth = depth
        self.client = client
        self.sem = asyncio.Semaphore(concurrency)
        self.max_pages = max_pages
        self.seen_pages: set[str] = set()
        self.pages: dict[str, str] = {}
        self.assets: set[str] = set()
        self.asset_queue: list[str] = []

    def write_manifest(self) -> None:
        manifest = {"base": self.base, "pages": self.pages}
        (self.out / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    def add_asset(self, raw: str | None, page_url: str) -> None:
        if not raw:
            return
        url = urldefrag(urljoin(page_url, raw.strip()))[0]
        if not url.startswith(("http://", "https://")):
            return
        if not same_site(self.base, url):
            return
        if url in self.assets or url in self.seen_pages:
            return
        if url_to_rel(url) in self.pages:
            return
        self.assets.add(url)
        self.asset_queue.append(url)

    async def process_page(self, url: str, depth: int, queue: list[tuple[str, int]]) -> None:
        if self.max_pages and len(self.pages) >= self.max_pages:
            return
        rel = url_to_rel(url)
        path = local_path(self.out, rel)
        if path.exists():
            html = path.read_text(encoding="utf-8", errors="ignore")
            ctype = "text/html"
        else:
            print(f"[page] {url}")
            async with self.sem:
                resp = await fetch(self.client, url)
            if resp is None:
                return
            ctype = resp.headers.get("content-type", "").lower()
            save(self.out, rel, resp.content)
            if ctype and "html" not in ctype:
                return
            html = resp.text
        self.pages[rel] = url
        self.write_manifest()
        soup = BeautifulSoup(html, "html.parser")
        for tag, attr in HTML_ATTRS:
            for el in soup.find_all(tag):
                val = el.get(attr)
                if not val:
                    continue
                if attr == "srcset":
                    for part in val.split(","):
                        self.add_asset(part.strip().split(" ")[0], url)
                else:
                    self.add_asset(val, url)
        if depth >= self.depth:
            return
        for a in soup.find_all("a", href=True):
            link = urldefrag(urljoin(url, a["href"]))[0]
            if not link.startswith(("http://", "https://")):
                continue
            if same_site(self.base, link) and link not in self.seen_pages:
                queue.append((link, depth + 1))

    async def download_assets(self) -> None:
        while self.asset_queue:
            batch_assets = self.asset_queue
            self.asset_queue = []

            async def grab(url: str) -> None:
                rel = url_to_rel(url)
                if local_path(self.out, rel).exists():
                    return
                print(f"[asset] {url}")
                async with self.sem:
                    resp = await fetch(self.client, url)
                if resp is None:
                    return
                save(self.out, rel, resp.content)
                if rel.endswith(".css"):
                    for match in CSS_URL_RE.finditer(resp.text):
                        self.add_asset(match.group(2), url)

            await asyncio.gather(*(grab(u) for u in batch_assets))

    def collect_assets(self) -> None:
        for rel, url in self.pages.items():
            path = local_path(self.out, rel)
            if not path.exists():
                continue
            soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
            for tag, attr in HTML_ATTRS:
                if tag == "a":
                    continue
                for el in soup.find_all(tag):
                    val = el.get(attr)
                    if not val:
                        continue
                    if attr == "srcset":
                        for part in val.split(","):
                            self.add_asset(part.strip().split(" ")[0], url)
                    else:
                        self.add_asset(val, url)

    async def run_assets_only(self) -> None:
        manifest = load_manifest(self.out)
        if not manifest:
            return
        self.pages = manifest["pages"]
        self.collect_assets()
        await self.download_assets()
        self.write_manifest()
        print(f"[assets] {len(self.assets)} asset diproses")

    async def run(self) -> None:
        queue: list[tuple[str, int]] = [(self.base, 0)]
        while queue:
            if self.max_pages and len(self.pages) >= self.max_pages:
                print(f"[crawl] batas {self.max_pages} halaman tercapai")
                break
            depth = queue[0][1]
            batch: list[str] = []
            while queue and queue[0][1] == depth:
                url = urldefrag(queue.pop(0)[0])[0]
                if url in self.seen_pages:
                    continue
                self.seen_pages.add(url)
                batch.append(url)
            await asyncio.gather(*(self.process_page(u, depth, queue) for u in batch))

        await self.download_assets()

        self.write_manifest()
        print(f"[crawl] {len(self.pages)} halaman HTML, {len(self.assets)} asset")


async def crawl(url: str, out_dir: Path, depth: int, concurrency: int = 6, max_pages: int = 0) -> None:
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    async with httpx.AsyncClient(
        headers=headers, timeout=TIMEOUT, follow_redirects=True
    ) as client:
        await Mirror(url, out_dir, depth, client, concurrency, max_pages).run()


async def download_assets_only(url: str, out_dir: Path, concurrency: int = 6) -> None:
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    async with httpx.AsyncClient(
        headers=headers, timeout=TIMEOUT, follow_redirects=True
    ) as client:
        await Mirror(url, out_dir, 0, client, concurrency).run_assets_only()


def load_manifest(out_dir: Path) -> dict | None:
    path = out_dir / MANIFEST
    if not path.exists():
        print(f"[rewrite] manifest {path} tidak ada, skip")
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def to_local_url(raw: str, page_url: str, base: str, out_dir: Path, missing: set[str]) -> str:
    if not raw or raw.strip().lower().startswith(SKIP_PREFIXES):
        return raw
    absolute = urljoin(page_url, raw.strip())
    if not absolute.startswith(("http://", "https://")) or not same_site(base, absolute):
        return raw
    parsed = urlparse(absolute)
    rel = url_to_rel(absolute)
    frag = f"#{parsed.fragment}" if parsed.fragment else ""
    if not local_path(out_dir, rel).exists():
        missing.add(absolute)
    return "/" + rel + frag


def rewrite_css_urls(
    text: str,
    base: str,
    out_dir: Path,
    missing: set[str],
    css_rel: str | None = None,
) -> str:
    def repl(match: re.Match) -> str:
        quote, raw = match.group(1), match.group(2)
        if raw.strip().lower().startswith(SKIP_PREFIXES):
            return match.group(0)
        absolute = urljoin(base, raw.strip())
        if not absolute.startswith(("http://", "https://")) or not same_site(base, absolute):
            return match.group(0)
        rel = url_to_rel(absolute)
        if not local_path(out_dir, rel).exists():
            missing.add(absolute)
        target = posixpath.relpath(rel, posixpath.dirname(css_rel) or ".") if css_rel else "/" + rel
        return f"url({quote}{target}{quote})"

    return CSS_URL_RE.sub(repl, text)


def rewrite_assets(out_dir: Path) -> None:
    manifest = load_manifest(out_dir)
    if not manifest:
        return
    base = manifest["base"]
    missing: set[str] = set()

    for rel, url in manifest["pages"].items():
        path = local_path(out_dir, rel)
        if not path.exists():
            continue
        soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
        changed = False
        for tag, attr in HTML_ATTRS:
            for el in soup.find_all(tag):
                val = el.get(attr)
                if not val:
                    continue
                if attr == "srcset":
                    new = ", ".join(
                        to_local_url(part.strip().split(" ")[0], url, base, out_dir, missing)
                        for part in val.split(",")
                    )
                else:
                    new = to_local_url(val, url, base, out_dir, missing)
                if new != val:
                    el[attr] = new
                    changed = True
        for el in soup.find_all(style=True):
            new = rewrite_css_urls(el["style"], base, out_dir, missing)
            if new != el["style"]:
                el["style"] = new
                changed = True
        if changed:
            path.write_text(str(soup), encoding="utf-8")

    for css in out_dir.rglob("*.css"):
        css_rel = css.relative_to(out_dir).as_posix()
        text = css.read_text(encoding="utf-8", errors="ignore")
        new = rewrite_css_urls(text, base, out_dir, missing, css_rel)
        if new != text:
            css.write_text(new, encoding="utf-8")

    for url in sorted(missing):
        print(f"[rewrite] asset belum terunduh: {url}")
    print(f"[rewrite] selesai, {len(missing)} asset hilang")


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower())
    return slug.strip("-")[:60]


def inject_order_cta(out_dir: Path) -> None:
    manifest = load_manifest(out_dir)
    if not manifest:
        return
    injected = refreshed = 0
    for rel, url in manifest["pages"].items():
        path = local_path(out_dir, rel)
        if not path.exists():
            continue
        soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="ignore"), "html.parser")
        style = soup.select_one("style.cps-order-style")
        anchors = soup.select("a.cps-order-btn")
        if anchors:
            changed = False
            for anchor in anchors:
                if anchor.string != "Order now":
                    anchor.string = "Order now"
                    changed = True
            if style is None:
                style = soup.new_tag("style")
                style["class"] = "cps-order-style"
                (soup.head or soup).append(style)
                changed = True
            if style.string != CTA_CSS:
                style.string = CTA_CSS
                changed = True
            if changed:
                path.write_text(str(soup), encoding="utf-8")
                refreshed += 1
            continue
        path_url = urlparse(url).path
        product = "/product/" in path_url or "/shop/" in path_url
        buy = None
        for el in soup.find_all(["button", "a", "input"]):
            label = (el.get_text(" ", strip=True) or el.get("value", "")).lower()
            if any(key in label for key in ("add to cart", "beli", "buy now", "pesan")):
                buy = el
                product = True
                break
        heading = soup.find("h1")
        name = heading.get_text(" ", strip=True) if heading else (
            soup.title.get_text(strip=True) if soup.title else ""
        )
        slug = slugify(name) or "produk"
        anchor = soup.new_tag("a", href=f"/order/start?product={slug}")
        anchor["class"] = "cps-order-btn" if product else "cps-order-btn cps-order-btn--soft"
        anchor.string = "Order now"
        if buy is not None and buy.parent is not None:
            buy.replace_with(anchor)
        elif soup.body is not None:
            soup.body.append(anchor)
        else:
            soup.append(anchor)
        if style is None:
            style = soup.new_tag("style")
            style["class"] = "cps-order-style"
            (soup.head or soup).append(style)
        style.string = CTA_CSS
        path.write_text(str(soup), encoding="utf-8")
        injected += 1
    print(f"[cta] tombol Order now: {injected} disisipkan, {refreshed} disegarkan")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Mirror a site into static/clone")
    parser.add_argument("url", nargs="?", default="https://www.royalselangor.com/")
    parser.add_argument("--out", default="static/clone")
    parser.add_argument("--depth", type=int, default=3)
    parser.add_argument("--concurrency", type=int, default=6)
    parser.add_argument("--max-pages", type=int, default=0, help="0 = tanpa batas")
    parser.add_argument("--skip-rewrite", action="store_true")
    parser.add_argument("--skip-cta", action="store_true")
    parser.add_argument("--skip-clean", action="store_true", help="jangan bersihkan clone (chattergo, slider, cart)")
    parser.add_argument("--post-only", action="store_true", help="lewati crawl, hanya rewrite+CTA")
    parser.add_argument("--assets-only", action="store_true", help="unduh asset dari manifest, tanpa crawl")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.assets_only:
        asyncio.run(download_assets_only(args.url, out_dir, args.concurrency))
        return
    if not args.post_only:
        asyncio.run(crawl(args.url, out_dir, args.depth, args.concurrency, args.max_pages))
    if not args.skip_rewrite:
        rewrite_assets(out_dir)
    if not args.skip_clean:
        from clean_clone import clean_tree
        scanned, changed = clean_tree(out_dir)
        print(f"[clean] {scanned} halaman dipindai, {changed} diubah")
    if not args.skip_cta:
        inject_order_cta(out_dir)
    print(f"[done] mirror tersimpan di {out_dir}")


if __name__ == "__main__":
    main()
