"""Shared helpers for the joshpaintersold.com static site project (Jekyll output, hand-maintained).

Source of truth:
  src/pages/    HTML pages exactly as published (posts, static pages, listing pages kept for reference)
  src/static/   css/js/img/uploads and misc root files
  data/posts.json   ordered metadata for every blog post (newest first)
  templates/    post / card / listing / feed templates extracted from the live site
Everything else (listing pages /pageN/, homepage cards, "Watch More" blocks, sitemap.xml, feed.xml)
is DERIVED at build time from data/posts.json.
"""
import os, re, json, html, pathlib, datetime, email.utils

ROOT = pathlib.Path(os.environ.get("SITE_ROOT") or pathlib.Path(__file__).resolve().parent.parent)
SITE_URL = "https://joshpaintersold.com"
PER_PAGE = 6
FEED_ITEMS = 10
SRC_PAGES = ROOT / "src" / "pages"
SRC_STATIC = ROOT / "src" / "static"
DATA = ROOT / "data"
TPL = ROOT / "templates"

def esc(s):
    s = re.sub(r"&(?!(?:[A-Za-z]+|#\d+|#x[0-9A-Fa-f]+);)", "&amp;", s)   # don't double-escape existing entities
    return s.replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

def truncate(s, n=160):
    return s if len(s) <= n else s[: n - 3] + "..."

def compact(s):
    """Normalise HTML for comparison: drop comments, collapse whitespace."""
    s = re.sub(r"<svg.*?</svg>", "<SVG/>", s, flags=re.S)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = s.replace("&amp;", "&")     # raw & and &amp; are equivalent in HTML text/attributes
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"> <", "><", s)
    return s.strip()

def tpl(name):
    return (TPL / name).read_text(encoding="utf-8")

def fill(template, **kw):
    out = template
    for k, v in kw.items():
        out = out.replace("{{" + k + "}}", v)
    return out

# ---------- data ----------
def parse_date(s):
    """ISO date or datetime. A date-only value is midnight UTC so it sorts with offset datetimes."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        s = s + "T00:00:00+00:00"
    dt = datetime.datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt

def load_posts():
    posts = json.loads((DATA / "posts.json").read_text(encoding="utf-8"))
    posts.sort(key=lambda p: parse_date(p["date"]), reverse=True)   # newest first (stable)
    return posts

def save_posts(posts):
    posts.sort(key=lambda p: parse_date(p["date"]), reverse=True)
    (DATA / "posts.json").write_text(json.dumps(posts, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

def load_site():
    return json.loads((DATA / "site.json").read_text(encoding="utf-8"))

def post_url(p):
    return SITE_URL + "/" + p["path"]

# ---------- renderers ----------
def render_card(p):
    return fill(tpl("card.html"), url="/" + p["path"], title=esc(p["title"]), excerpt=p["excerpt"],
                thumb=p["thumb"], alt=esc(p.get("thumb_alt") or p["title"]),
                read_label=p.get("read_label", "Read More"))

def render_watch_card(p):
    return fill(tpl("watch_card.html"), url="/" + p["path"], title=esc(p["title"]), thumb=p["thumb"],
                alt=esc(p.get("thumb_alt") or p["title"]))

def render_watch_more(posts, self_path=None, n=4):
    others = [p for p in posts if p["path"] != self_path][:n]
    pre, post_ = tpl("watch_wrap.html").split("{{items}}")
    return pre + "".join(render_watch_card(p) for p in others) + post_

WATCH_RE = re.compile(r'<div class="more-posts-container">.*?</ul>\s*</div>(?=\s*</div>\s*</article>)', re.S)

def replace_watch_more(page_html, posts, self_path):
    new = render_watch_more(posts, self_path)
    return WATCH_RE.sub(lambda m: new, page_html, count=1)

def page_href(n):
    return "/" if n == 1 else "/page%d" % n

def render_paginator(c, total):
    svg_prev, svg_next = tpl("svg_prev.svg").strip(), tpl("svg_next.svg").strip()
    start = max(1, min(c - 2, total - 4)); end = min(total, start + 4)
    o = ['<div class="paginator-links">\n']
    o.append('  <a href="/" class="first-page"></a>\n' if c > 1 else '  <span class="first-page"></span>\n')
    o.append('  <a href="%s" class="previous-page">%s</a>\n' % (page_href(c - 1), svg_prev) if c > 1
             else '  <span class="previous-page">%s</span>\n' % svg_prev)
    if start > 1: o.append('  <span class="start-ellipsis"></span>\n')
    o.append('  <span class="numbers">\n')
    for i, n in enumerate(range(start, end + 1)):
        o.append('    <span class="number current">%d</span>\n' % n if n == c else '    <a class="number" href="%s">%d</a>\n' % (page_href(n), n))
        if n != end: o.append('    <span class="seperator"></span>\n')
    o.append('  </span>\n')
    if end < total: o.append('  <span class="end-ellipsis"></span>\n')
    o.append('  <a href="%s" class="next-page" target="_self">%s\n</a>\n' % (page_href(c + 1), svg_next) if c < total
             else '  <span class="next-page">%s\n</span>\n' % svg_next)
    o.append('  <a href="%s" class="last-page" target="_self" ></a>\n' % page_href(total) if c < total
             else '  <span class="last-page"></span>\n')
    o.append('</div>')
    return "".join(o)

def total_pages(posts):
    return max(1, -(-len(posts) // PER_PAGE))

def listing_path(n):
    return "index.html" if n == 1 else "page%d/index.html" % n

# Page 1 is the homepage and keeps its own title, heading, tagline, and description.
# Later listing pages put the page number in the title, heading, tagline, and description
# so a rebuild stays correct when new posts shift which articles appear on each page.
HOMEPAGE_TITLE = "Josh Painter: Best Real Estate Agent and Lender in Southern California"
HOMEPAGE_HEADING = "Temecula Real Estate Agent and Mortgage Broker: Josh Painter"
HOMEPAGE_TAGLINE = "Get the Most from Your Next Move"
HOMEPAGE_DESCRIPTION = (
    "Josh Painter is a Temecula real estate agent and mortgage broker with Impact Real Estate "
    "and Impact Lending. Get help buying, selling, or refinancing your home."
)
HOMEPAGE_BIO_EXTRA = (
    ' Learn more about why buyers and sellers choose Josh Painter as their '
    '<a href="/best-real-estate-agent-in-temecula-ca-josh-painter.html" '
    'style="color:#ffffff;text-decoration:underline">'
    "Best Real Estate Agent and Realtor in Temecula, CA</a>."
)
LISTING_TITLE = "Blog Page %d | Josh Painter"
LISTING_HEADING = "Blog, Page %d"
LISTING_TAGLINE = "Get the Most from Your Next Move"
LISTING_DESCRIPTION = (
    "Page %d of the Josh Painter blog, with earlier articles on Temecula real estate, "
    "buying and selling a home, mortgages and refinancing."
)

def render_listing(n, posts):
    total = total_pages(posts)
    cards = "\n".join(render_card(p) for p in posts[(n - 1) * PER_PAGE: n * PER_PAGE])
    pag = render_paginator(n, total)
    url = SITE_URL + ("/" if n == 1 else "/page%d/" % n)
    if n == 1:
        title = HOMEPAGE_TITLE
        heading, tagline, meta, bio_extra = HOMEPAGE_HEADING, HOMEPAGE_TAGLINE, HOMEPAGE_DESCRIPTION, HOMEPAGE_BIO_EXTRA
    else:
        title = LISTING_TITLE % n
        heading = LISTING_HEADING % n
        tagline = LISTING_TAGLINE
        meta = LISTING_DESCRIPTION % n
        bio_extra = ""
    return fill(tpl("listing.html"), cards=cards, paginator=pag, url=url, page_title=title,
                hero_heading=heading, hero_tagline=tagline, meta_description=meta, bio_extra=bio_extra)

def post_search_description(p):
    """Meta, Open Graph, and Twitter description.

    An explicit meta_description is used as written, so an approved description
    survives a later render. Otherwise the subtitle is cut at 160 characters.
    The visible subtitle under the title is unchanged either way.
    """
    custom = (p.get("meta_description") or "").strip()
    if custom:
        return custom
    return truncate(p.get("subtitle") or "")

def render_post(p, body, lead="<p>\u00a0</p>", extra_head=""):
    return fill(tpl("post.html"), title=esc(p["title"]), subtitle=esc(p["subtitle"]),
                meta_description=esc(post_search_description(p)), url=post_url(p),
                thumb_abs=thumb_abs(p), lead=lead, body=body, watch_more="{{watch_more}}", extra_head=extra_head)

def thumb_abs(p):
    t = p["thumb"]
    return t if t.startswith("http") else SITE_URL + t

# ---------- feed / sitemap ----------
def rfc822(d):
    return email.utils.format_datetime(parse_date(d).astimezone(datetime.timezone.utc), usegmt=False).replace("-0000", "+0000")

def now_utc():
    return datetime.datetime.now(datetime.timezone.utc)

def render_feed(posts, feed_items, now=None):
    now = now or now_utc()
    head = tpl("feed_head.xml"); item_t = tpl("feed_item.xml")
    items = []
    for p in posts[:FEED_ITEMS]:
        if p["path"] in feed_items:
            items.append(feed_items[p["path"]])
        else:
            items.append(fill(item_t, title=esc(p["title"]), description=esc(p["feed_content"]) if p.get("feed_content") else "",
                              pubdate=rfc822(p["date"]), link=post_url(p),
                              categories="".join("        <category>%s</category>\n" % esc(c) for c in p.get("categories", []))))
    return fill(head, now=rfc822(now.isoformat())) + "".join(items) + "  </channel>\n</rss>\n"

def render_sitemap(posts, site, now=None):
    now = now or now_utc()
    stamp = now.strftime("%Y-%m-%dT%H:%M:%S+00:00")
    rows = [(SITE_URL + "/" + s["path"].replace(".html", "") if s.get("extensionless") else SITE_URL + "/" + s["path"], s["lastmod"]) for s in site["static_pages"] if s.get("sitemap", True)]
    rows += [(post_url(p), p.get("lastmod") or p["date"]) for p in sorted(posts, key=lambda p: parse_date(p["date"]))]
    total = total_pages(posts)
    rows += [(SITE_URL + ("/" if n == 1 else "/page%d/" % n), stamp) for n in range(1, total + 1)]
    out = ['<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="http://www.sitemaps.org/schemas/sitemap/0.9 http://www.sitemaps.org/schemas/sitemap/0.9/sitemap.xsd" xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n']
    for loc, lm in rows:
        out.append("<url>\n<loc>%s</loc>\n<lastmod>%s</lastmod>\n</url>\n" % (loc, lm))
    out.append("</urlset>\n")
    return "".join(out)
