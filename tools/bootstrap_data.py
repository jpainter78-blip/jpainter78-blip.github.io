#!/usr/bin/env python3
"""One-time bootstrap: derive data/posts.json, data/site.json and templates/ from the raw pages in src/.
Re-running overwrites them. Not needed for day-to-day posting."""
import re, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sitelib import *

STATIC_PAGES = ["our-big-event.html", "privacy-policy.html", "terms-and-conditions.html"]
TPL.mkdir(exist_ok=True); DATA.mkdir(exist_ok=True)

def rd(p): return (SRC_PAGES / p).read_text(encoding="utf-8")
def must(c, msg):
    if not c: sys.exit("BOOTSTRAP ASSERT FAILED: " + msg)

# ---- sitemap lastmods
sm = (DATA / "sitemap-live-2026-12-15.xml").read_text()
lastmod = {m.group(1): m.group(2) for m in re.finditer(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", sm)}

# ---- listing: cards in order
CARD_RE = re.compile(r'<div class="row content-container">.*?</ul>\s*</div>', re.S)
cards = []
n = 1
while True:
    f = "index.html" if n == 1 else "page%d/index.html" % n
    if not (SRC_PAGES / f).exists(): break
    cards += CARD_RE.findall(rd(f)); n += 1
LISTING_PAGES = n - 1
card0 = cards[0]

# ---- card template (from first card)
m = re.search(r'<a class="post-link" href="([^"]+)"', card0); p0_url = m.group(1)
p0_title = re.search(r'<a class="post-link"[^>]*>([^<]+)</a>', card0).group(1)
p0_excerpt = re.search(r"<p class='excerpt'>(.*?)</p>", card0, re.S).group(1)
p0_img = re.search(r'<img src="([^"]+)"\s+alt="([^"]*)"\s+class="post-image"', card0, re.S)
t = card0
t = t.replace(p0_url, "{{url}}").replace(p0_excerpt, "{{excerpt}}")
t = t.replace(p0_img.group(1), "{{thumb}}").replace('alt="%s"' % p0_img.group(2), 'alt="{{alt}}"')
t = t.replace(p0_title, "{{title}}")
t = t.replace('aria-label="Read More">Read More</a></p>', 'aria-label="{{read_label}}">{{read_label}}</a></p>')
assert "{{read_label}}" in t
(TPL / "card.html").write_text(t, encoding="utf-8")

# ---- posts.json from cards
feed = (SRC_STATIC / "feed.xml").read_text(encoding="utf-8")
feed_items = {}
for it in re.findall(r"      <item>.*?</item>\n", feed, re.S):
    link = re.search(r"<link>([^<]+)</link>", it).group(1)
    feed_items[link.replace(SITE_URL + "/", "")] = it
posts = []
for c in cards:
    path = re.search(r'<a class="post-link" href="/([^"]+)"', c).group(1)
    title = re.search(r'<a class="post-link"[^>]*>([^<]+)</a>', c).group(1)
    excerpt = re.search(r"<p class='excerpt'>(.*?)</p>", c, re.S).group(1)
    im = re.search(r'<img src="([^"]+)"\s+alt="([^"]*)"\s+class="post-image"', c, re.S)
    page = rd(path)
    sub = re.search(r'<h2 class="post-subtitle"[^>]*>(.*?)</h2>', page, re.S)
    must(sub, "no subtitle in " + path)
    lm = lastmod.get(SITE_URL + "/" + path)
    must(lm, "no sitemap lastmod for " + path)
    posts.append({"path": path, "title": html.unescape(title), "subtitle": html.unescape(sub.group(1).strip()),
                  "excerpt": excerpt, "thumb": im.group(1), "thumb_alt": html.unescape(im.group(2)), "date": lm,
                  "read_label": re.sub(r"<!--.*?-->", "", c, flags=re.S).split('class="readlink"><a')[-1].split(">")[1].split("<")[0].strip()})
    if path in feed_items:
        cats = re.findall(r"<category>([^<]*)</category>", feed_items[path])
        posts[-1]["categories"] = [html.unescape(x) for x in cats]
# order check: listing order must equal date-desc order
dates = [parse_date(p["date"]) for p in posts]
must(dates == sorted(dates, reverse=True), "listing order is not date-descending")
(DATA / "posts.json").write_text(json.dumps(posts, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

# ---- site.json (static pages in sitemap)
static = []
for loc, lm in lastmod.items():
    path = loc.replace(SITE_URL + "/", "")
    if path in ("", ) or re.match(r"page\d+/$", path) or any(p["path"] == path for p in posts): continue
    static.append({"path": path + ".html", "extensionless": True, "lastmod": lm})
must(sorted(s["path"] for s in static) == sorted(STATIC_PAGES), "unexpected static pages: %r" % static)
(DATA / "site.json").write_text(json.dumps({"static_pages": static, "listing_pages_at_bootstrap": LISTING_PAGES}, indent=1) + "\n")
(DATA / "feed_items.json").write_text(json.dumps(feed_items, indent=1, ensure_ascii=False) + "\n")

# ---- listing template (page 2: cards + paginators replaced)
l = rd("page2/index.html")
first = l.index('<div class="row content-container">')
last_end = [m.end() for m in CARD_RE.finditer(l)][-1]
l = l[:first] + "{{cards}}" + l[last_end:]
l, k = re.subn(r'<div class="paginator-links">.*?\n</div>', lambda m: "{{paginator}}", l, flags=re.S)
must(k == 2, "expected 2 paginators, got %d" % k)
must(l.count("https://joshpaintersold.com/page2/") == 3, "page2 url occurrences")
l = l.replace("https://joshpaintersold.com/page2/", "{{url}}")
(TPL / "listing.html").write_text(l, encoding="utf-8")

# ---- paginator svgs
pg = re.search(r'<div class="paginator-links">.*?\n</div>', rd("page5/index.html"), re.S).group(0)
(TPL / "svg_prev.svg").write_text(re.search(r'class="previous-page">(<svg.*?</svg>)', pg, re.S).group(1))
(TPL / "svg_next.svg").write_text(re.search(r'class="next-page"[^>]*>(<svg.*?</svg>)', pg, re.S).group(1))

# ---- watch-more templates + post template, from the newest post
ref = posts[0]
rp = rd(ref["path"])
wm = WATCH_RE.search(rp); must(wm, "no watch-more block in ref post")
wblock = wm.group(0)
lis = re.findall(r"<li>\s*<div class=\"blog-card\">.*?</li>", wblock, re.S)
must(len(lis) == 4, "expected 4 watch cards")
a = wblock.index(lis[0]); b = wblock.index(lis[-1]) + len(lis[-1])
(TPL / "watch_wrap.html").write_text(wblock[:a] + "{{items}}" + wblock[b:], encoding="utf-8")
w0 = lis[0]
wp = [p for p in posts if "/" + p["path"] in w0][0]
w = w0.replace("/" + wp["path"], "{{url}}").replace(wp["thumb"], "{{thumb}}")
w = w.replace('alt="%s"' % esc(wp["thumb_alt"]), 'alt="{{alt}}"').replace(esc(wp["title"]), "{{title}}")
(TPL / "watch_card.html").write_text(w, encoding="utf-8")
must(w.count("{{") >= 5, "watch card placeholders: " + w)

pt = rp
sub_raw = re.search(r'<h2 class="post-subtitle"[^>]*>(.*?)</h2>', pt, re.S).group(1)
pt = pt.replace(sub_raw, "{{subtitle}}")
md = truncate(ref["subtitle"])
pt = pt.replace(esc(md), "{{meta_description}}")
pt = pt.replace(esc(ref["title"]), "{{title}}")
pt = pt.replace(SITE_URL + "/" + ref["path"], "{{url}}")
ta = SITE_URL + ref["thumb"]
pt = pt.replace(ta, "{{thumb_abs}}")
pt = pt.replace(wblock, "{{watch_more}}")
# lead + body inside article
open_tag = 'itemprop="articleBody">'
i = pt.index(open_tag) + len(open_tag)
j = pt.index('<div class="cta-content-box">')
art = pt[i:j]
cm = re.search(r'<div class="cta-box">.*?</div>\s*', art, re.S)
lead_end = art.index('<div class="author-container">')
lead = art[:lead_end]
must(lead.strip() in ("<p> </p>", "<p>\u00a0</p>"), "unexpected lead: %r" % lead)
body = art[cm.end():]
art_t = "\n{{lead}}\n" + art[lead_end:cm.end()] + "{{body}}\n"
pt = pt[:i] + art_t + pt[j:]
pt = pt.replace("</head>", "{{extra_head}}</head>", 1)
for ph in ["{{title}}", "{{subtitle}}", "{{meta_description}}", "{{url}}", "{{thumb_abs}}", "{{lead}}", "{{body}}", "{{watch_more}}", "{{extra_head}}"]:
    must(ph in pt, "missing placeholder " + ph)
(TPL / "post.html").write_text(pt, encoding="utf-8")

# ---- feed templates
head = feed[: feed.index("      <item>")]
head = re.sub(r"<pubDate>[^<]*</pubDate>", "<pubDate>{{now}}</pubDate>", head)
head = re.sub(r"<lastBuildDate>[^<]*</lastBuildDate>", "<lastBuildDate>{{now}}</lastBuildDate>", head)
(TPL / "feed_head.xml").write_text(head, encoding="utf-8")
it0 = list(feed_items.values())[0]
(TPL / "feed_item.xml").write_text(
    "      <item>\n        <title>{{title}}</title>\n        <description>{{description}}</description>\n        <pubDate>{{pubdate}}</pubDate>\n        <link>{{link}}</link>\n        <guid isPermaLink=\"true\">{{link}}</guid>\n{{categories}}      </item>\n", encoding="utf-8")
print("posts", len(posts), "listing pages", LISTING_PAGES, "feed items", len(feed_items), "static", [s["path"] for s in static])
