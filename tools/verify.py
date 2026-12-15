#!/usr/bin/env python3
"""Sanity checks. Run after build:  python3 tools/verify.py [--roundtrip] [--out site-output/preview] [--target preview]
 --roundtrip : regenerated listing pages + Watch More blocks must match the pages as they were published (src/pages)
 otherwise   : every URL in data/sitemap-live-2026-12-15.xml (or the built sitemap) must map to a file in the output
"""
import argparse, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sitelib import *

def roundtrip():
    posts = load_posts(); bad = 0
    for n in range(1, total_pages(posts) + 1):
        src = (SRC_PAGES / listing_path(n)).read_text(encoding="utf-8")
        new = render_listing(n, posts)
        if compact(src) != compact(new):
            bad += 1; print("LISTING MISMATCH", listing_path(n))
            a, b = compact(src), compact(new)
            i = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
            print("  src:", a[max(0, i-80):i+120]); print("  new:", b[max(0, i-80):i+120])
    for p in posts:
        src = (SRC_PAGES / p["path"]).read_text(encoding="utf-8")
        new = replace_watch_more(src, posts, p["path"])
        if compact(src) != compact(new):
            bad += 1; print("WATCHMORE MISMATCH", p["path"])
    print("roundtrip:", "OK" if not bad else "%d mismatches" % bad)
    return bad == 0

def url_map(out, sitemap_xml):
    miss = 0
    urls = re.findall(r"<loc>([^<]+)</loc>", sitemap_xml)
    for u in urls:
        p = u.replace(SITE_URL, "")
        if p in ("", "/"): f = out / "index.html"
        elif p.endswith("/"): f = out / p.lstrip("/") / "index.html"
        elif p.endswith(".html"): f = out / p.lstrip("/")
        else: f = out / (p.lstrip("/") + ".html")
        if not f.exists(): miss += 1; print("MISSING", u, "->", f)
    print("url->file: %d urls checked, %d missing" % (len(urls), miss))
    return miss == 0

def resolve(out, u):
    u = u.split("#")[0].split("?")[0]
    if u.startswith(SITE_URL): u = u[len(SITE_URL):]
    if not u.startswith("/") or u.startswith("//"): return True
    import urllib.parse; u = urllib.parse.unquote(u)
    if u in ("", "/"): return (out / "index.html").exists()
    f = out / u.lstrip("/")
    return f.is_file() or (f.with_name(f.name + ".html")).is_file() or (f / "index.html").is_file()

def links(out):
    bad = {}; ext = {}
    for f in out.rglob("*.html"):
        h = f.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'(?:src|href)="([^"]+)"', h):
            u = m.group(1)
            if u.startswith(("mailto:", "tel:", "javascript:", "data:")): continue
            if re.match(r"https?://", u) and not u.startswith(SITE_URL):
                host = re.match(r"https?://([^/]+)", u).group(1); ext[host] = ext.get(host, 0) + 1; continue
            if not resolve(out, u): bad.setdefault(u, set()).add(f.relative_to(out).as_posix())
    print("broken internal links/assets: %d distinct" % len(bad))
    for u, fs in sorted(bad.items())[:25]: print("  ", u, "<-", sorted(fs)[:2], "(%d pages)" % len(fs))
    print("external hosts:", dict(sorted(ext.items(), key=lambda x: -x[1])))
    return not bad

def icons(out):
    """Every Font Awesome class used on the site must exist in the self-hosted free CSS and have a glyph in the font."""
    css = (out / "vendor/fontawesome/css/all.min.css").read_text()
    defined = {}
    for m in re.finditer(r'((?:\.fa-[a-z0-9-]+(?::{1,2}before)?,?)+)\{([^}]*)\}', css):
        sel, body = m.group(1), m.group(2)
        c = re.search(r'(?:content|--fa):\s*"?\\?"?\\?([0-9a-fA-F]{2,6})"?', body) or re.search(r'content:\s*"\\([0-9a-f]+)"', body)
        for cls in re.findall(r'\.(fa-[a-z0-9-]+)', sel):
            if c: defined[cls] = c.group(1)
            else: defined.setdefault(cls, None)
    used = {}
    for f in out.rglob("*.html"):
        for m in re.finditer(r'<i\s[^>]*class="([^"]*\bfa[^"]*)"', f.read_text(encoding="utf-8", errors="replace")):
            for tok in m.group(1).split():
                if tok.startswith("fa"): used.setdefault(tok, set()).add(f.name)
    utility = {"fa", "fa-solid", "fa-regular", "fa-brands", "fa-light", "fa-thin", "fa-duotone", "fa-sharp", "fas", "far", "fab"}
    try:
        from fontTools.ttLib import TTFont
        ttf = out / "vendor/fontawesome/webfonts/fa-solid-900.ttf"   # optional; woff2 needs the brotli module
        cmap = TTFont(str(ttf if ttf.exists() else out / "vendor/fontawesome/webfonts/fa-solid-900.woff2")).getBestCmap()
    except Exception as e:
        cmap = None; print("  (fontTools unavailable: glyph check skipped: %s)" % e)
    bad = 0
    for tok, pages in sorted(used.items()):
        if tok in utility:
            kind = "style"; ok = tok in ("fa", "fa-solid", "fas") or (tok in css) ; note = "style class"
            if tok in ("fa-light", "fa-thin", "fa-duotone", "fa-sharp"): ok = False; note = "PRO-ONLY style"
        elif tok in ("fa-2x", "fa-1x", "fa-3x"): ok = (".%s" % tok) in css; note = "size"
        else:
            cp = defined.get(tok); ok = cp is not None and (cmap is None or int(cp, 16) in cmap); note = "U+%s %s" % (cp, ("glyph present in font" if cmap is not None else "CSS rule found (glyph not checked)") if ok else "MISSING")
        print("  %-14s %-4s %s (%d pages)" % (tok, "OK" if ok else "FAIL", note, len(pages))); bad += (not ok)
    print("icons: %d classes used, %d failing" % (len(used), bad)); return bad == 0

def no_third_party(out):
    pats = ["kit.fontawesome.com", "paperform.co", "paperform.com", "cloudcannon", "cloudvent"]
    hits = {p: [] for p in pats}
    for f in out.rglob("*"):
        if f.is_file() and f.suffix.lower() in (".html", ".xml", ".css", ".js", ".json", ".txt", ".webmanifest"):
            t = f.read_text(encoding="utf-8", errors="replace")
            for p in pats:
                if p in t: hits[p].append(f.relative_to(out).as_posix())
    for p, l in hits.items(): print("  %-22s %s" % (p, "none" if not l else "FOUND in %d files, e.g. %s" % (len(l), l[:3])))
    return not any(hits.values())

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--roundtrip", action="store_true"); ap.add_argument("--out"); ap.add_argument("--sitemap"); ap.add_argument("--links", action="store_true"); ap.add_argument("--icons", action="store_true"); ap.add_argument("--deps", action="store_true")
    a = ap.parse_args(); ok = True
    if a.roundtrip: ok = roundtrip()
    if a.out:
        out = pathlib.Path(a.out)
        ok &= url_map(out, pathlib.Path(a.sitemap).read_text() if a.sitemap else (out / "sitemap.xml").read_text())
    if a.icons and a.out: ok &= icons(pathlib.Path(a.out))
    if a.deps and a.out: ok &= no_third_party(pathlib.Path(a.out))
    if a.links and a.out: ok &= links(pathlib.Path(a.out))
    sys.exit(0 if ok else 1)
