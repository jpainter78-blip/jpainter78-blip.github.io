#!/usr/bin/env python3
"""Build the static site from src/ + data/ into an output folder.

  python3 tools/build.py --target preview      -> site-output/preview     (noindex, no tracking)
  python3 tools/build.py --target production   -> site-output/production  (tracking kept, real robots/sitemap, Vyral credit removed)
  python3 tools/build.py --target both

Derived at build time: homepage + /pageN/ listing pages, "Watch More" blocks in every post,
sitemap.xml, feed.xml, and JSON-LD (LocalBusiness cleanup, BlogPosting, BreadcrumbList, FAQPage).
"""
import argparse, os, re, shutil, sys, pathlib, datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sitelib import *
import forms as forms_mod
import structured_data

TRACKING_PATTERNS = [
    r"<!-- Facebook Pixel Code -->.*?<!-- End Facebook Pixel Code -->",
    r"<!-- Google tag \(gtag\.js\) -->\s*<script async src=\"https://www\.googletagmanager\.com/gtag/js[^\"]*\"><\/script>\s*<script>.*?<\/script>",
    r"<!-- Google Tag Manager -->\s*<script>.*?<\/script>\s*<!-- End Google Tag Manager -->",
    r"<!-- Google Tag Manager \(noscript\) -->.*?<!-- End Google Tag Manager \(noscript\) -->",
]
LISTING_RE = re.compile(r"^(index\.html|page\d+/index\.html)$")

KIT_RE = re.compile(r'<script src="https://kit\.fontawesome\.com/[a-z0-9]+\.js"[^>]*></script>')
ICON_RE = re.compile(r'<i(\s+class="fa[^"]*")(?![^>]*aria-hidden)([^>]*)>')

PODCAST_RE = re.compile(r'[ \t]*<div class="podcasts">.*?</div>[ \t]*\n?', re.S)
# Apple Podcasts badge/link in the footer: Josh does not want it (the podcast is run by Vyral). Anything linking to
# podcasts.apple.com is removed at build time, so pasted links in future posts are cleaned too.
APPLE_LINK_RE = re.compile(r'<a\b[^>]*href="https?://podcasts\.apple\.com[^"]*"[^>]*>(?:(?!</a>).)*</a>', re.S)
EXCLUDE_STATIC = {"uploads/podcast.webp"}

def strip_podcast(h):
    h = PODCAST_RE.sub("", h)
    return APPLE_LINK_RE.sub("", h)

def common(h):
    """Applied to every page in both targets: self-hosted Font Awesome Free (replaces the Vyral kit), icons hidden from
    screen readers (what the kit did automatically), Paperform links -> on-site forms."""
    h = strip_podcast(h)
    h = KIT_RE.sub('<link rel="stylesheet" href="/vendor/fontawesome/css/all.min.css">', h)
    h = ICON_RE.sub(r'<i\1 aria-hidden="true"\2>', h)
    return forms_mod.rewrite_form_links(h)

def to_preview(h):
    for pat in TRACKING_PATTERNS:
        h = re.sub(pat, "", h, flags=re.S)
    h = re.sub(r'<meta[^>]*name="robots"[^>]*>', '<meta name="robots" content="noindex, nofollow">', h)
    h = re.sub(r'<meta[^>]*name="googlebot"[^>]*>', '<meta name="googlebot" content="noindex, nofollow">', h)
    if 'name="robots" content="noindex, nofollow"' not in h:   # page had no robots meta: add one
        h = h.replace("<head>", '<head>\n<meta name="robots" content="noindex, nofollow">', 1)
    return h

def to_production(h):
    h = re.sub(r'\s*<meta name="copyright" content="Vyral Marketing, Inc\." />', "", h)
    h = re.sub(r'\s*<div class="vyral-container">.*?</div>', "", h, flags=re.S)
    return h

FORM_PAGES = ()

def all_pages(posts):
    """yield (relative output path, html) for every page"""
    post_paths = {p["path"] for p in posts}
    for f in sorted(SRC_PAGES.rglob("*.html")):
        rel = f.relative_to(SRC_PAGES).as_posix()
        if LISTING_RE.match(rel): continue          # derived
        h = f.read_text(encoding="utf-8")
        if rel in post_paths:
            h = replace_watch_more(h, posts, rel)
        yield rel, h
    for n in range(1, total_pages(posts) + 1):
        yield listing_path(n), render_listing(n, posts)
    yield from FORM_PAGES

def build(target, out, now=None):
    now = now or now_utc()
    posts = load_posts(); site = load_site()
    feed_items = json.loads((DATA / "feed_items.json").read_text(encoding="utf-8"))
    if out.exists(): shutil.rmtree(out)
    out.mkdir(parents=True)
    shutil.copytree(SRC_STATIC, out, dirs_exist_ok=True)
    for ex in EXCLUDE_STATIC: (out / ex).unlink(missing_ok=True)
    (out / "robots.txt").unlink(missing_ok=True); (out / "feed.xml").unlink(missing_ok=True)
    if target == "preview":
        (out / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    else:
        shutil.copy(SRC_STATIC / "robots.txt", out / "robots.txt")
    global FORM_PAGES
    FORM_PAGES = list(forms_mod.form_pages(target))
    ep = forms_mod.form_endpoint(target)
    if forms_mod.PLACEHOLDER_MARK in ep or not ep.startswith("https://"):
        print("WARNING: %s build: form endpoint is not an https URL (%s). Set data/config.json form_endpoint or env FORM_ENDPOINT (see tools/FORMS.md)." % (target, ep))
    extensionless = {s["path"] for s in site.get("static_pages", []) if s.get("extensionless")}
    posts_by_path = {p["path"]: p for p in posts}
    n = 0
    for rel, h in all_pages(posts):
        h = common(h)
        h = to_preview(h) if target == "preview" else to_production(h)
        # JSON-LD is derived here so new posts from add_post.py inherit it on the next build.
        h = structured_data.apply(h, rel, posts_by_path)
        dest = out / rel; dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(h, encoding="utf-8"); n += 1
        # GitHub Pages serves /our-big-event from our-big-event/index.html. Keep the .html file too
        # so /our-big-event.html (and the same for privacy and terms) still returns 200.
        if rel in extensionless:
            folder = out / rel[: -len(".html")]
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "index.html").write_text(h, encoding="utf-8")
    (out / "sitemap.xml").write_text(render_sitemap(posts, site, now), encoding="utf-8")
    feed = render_feed(posts, feed_items, now)
    for old, new in forms_mod.LINK_MAP.items():
        feed = feed.replace(old, SITE_URL + new).replace(old.rstrip("/"), SITE_URL + new)
    (out / "feed.xml").write_text(feed, encoding="utf-8")
    print("built %s: %d html pages, %d posts, %d listing pages -> %s" % (target, n, len(posts), total_pages(posts), out))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["preview", "production", "both"], default="both")
    ap.add_argument("--out", help="output dir (default site-output/<target>); only valid with a single target")
    a = ap.parse_args()
    for t in (["preview", "production"] if a.target == "both" else [a.target]):
        build(t, pathlib.Path(a.out) if a.out else ROOT / "site-output" / t)
