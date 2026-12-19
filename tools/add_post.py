#!/usr/bin/env python3
"""Add a blog post in the same layout as the existing posts, then rebuild the site.

Example:
  python3 tools/add_post.py --title "My Post Title" --subtitle "One-sentence summary shown under the title and in the listing." \
      --body-file my-post-body.html --thumbnail ~/Desktop/my-thumb.png --slug my-post-title --date 2026-12-17

What it does
  1. writes src/pages/<slug>.html   (post page from templates/post.html)
  2. copies the thumbnail to src/static/uploads/
  3. adds the post to data/posts.json  (newest first)
  4. rebuilds BOTH outputs (site-output/preview and site-output/production): homepage cards, /pageN/ listing pages
     (+ a new /pageN/ if needed), "Watch More" block on every post, sitemap.xml and feed.xml.
Slug rule (matches the existing site): lower-case words joined by hyphens, URL is /<slug>.html
"""
import argparse, re, sys, shutil, pathlib, datetime, subprocess
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sitelib import *

def slugify(t):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", t.lower())).strip("-")

def youtube_block(vid):
    return ('<div class="youtube-container">\n    <iframe title="Youtube video" loading="lazy" class="youtube" width="560" height="315" '
            'src="https://www.youtube.com/embed/%s?rel=0" frameborder="0" allowfullscreen=""></iframe>\n</div>\n' % vid)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--title", required=True)
    ap.add_argument("--subtitle", required=True, help="shown under the title; also the meta description (cut at 160 chars)")
    ap.add_argument("--excerpt", help="text on the blog listing card (default: the subtitle)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--body-file", help="file with the post body as HTML (everything between the contact box and the closing links)")
    g.add_argument("--body-html", help="body HTML as a string")
    ap.add_argument("--thumbnail", help="path to the thumbnail image file (png/jpg/webp)")
    ap.add_argument("--thumb-alt", help="alt text for the thumbnail (default: the title)")
    ap.add_argument("--date", help="YYYY-MM-DD or full ISO datetime (default: now)")
    ap.add_argument("--slug", help="URL slug (default: made from the title)")
    ap.add_argument("--category", action="append", default=[], help="RSS category (repeatable)")
    ap.add_argument("--youtube-id", help="optional YouTube video id to embed at the top of the post")
    ap.add_argument("--use-youtube-image", action="store_true", help="use the YouTube thumbnail instead of --thumbnail (needs --youtube-id)")
    ap.add_argument("--extra-head-file", help="optional file whose contents go just before </head>. BlogPosting, BreadcrumbList, and FAQPage JSON-LD are added at build time from the page and data/posts.json; do not duplicate those blocks here.")
    ap.add_argument("--no-build", action="store_true")
    a = ap.parse_args()

    slug = a.slug or slugify(a.title)
    path = slug + ".html"
    if (SRC_PAGES / path).exists(): sys.exit("A page named %s already exists. Pick a different --slug." % path)
    body = pathlib.Path(a.body_file).read_text(encoding="utf-8") if a.body_file else a.body_html
    for bad in ("{{", "{%"):
        if bad in body: sys.exit("Body contains %r - template syntax is not allowed in the body." % bad)
    if a.date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.date): date = a.date + "T07:00:00+00:00"
    elif a.date: date = parse_date(a.date).isoformat()
    else: date = now_utc().strftime("%Y-%m-%dT%H:%M:%S+00:00")

    if a.use_youtube_image:
        if not a.youtube_id: sys.exit("--use-youtube-image needs --youtube-id")
        thumb = "https://img.youtube.com/vi/%s/maxresdefault.jpg" % a.youtube_id; read_label = "Watch More"
    else:
        if not a.thumbnail: sys.exit("--thumbnail is required (or use --youtube-id with --use-youtube-image)")
        src = pathlib.Path(a.thumbnail).expanduser()
        if not src.is_file(): sys.exit("thumbnail not found: %s" % src)
        dest = SRC_STATIC / "uploads" / src.name
        if dest.exists() and dest.read_bytes() != src.read_bytes(): sys.exit("A different file named %s is already in uploads/. Rename your thumbnail." % src.name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists(): shutil.copy(src, dest)
        thumb = "/uploads/" + src.name; read_label = "Read More"

    post = {"path": path, "title": a.title, "subtitle": a.subtitle, "excerpt": a.excerpt or a.subtitle,
            "thumb": thumb, "thumb_alt": a.thumb_alt or a.title, "date": date, "read_label": read_label, "categories": a.category}
    posts = load_posts()
    posts.append(post); posts.sort(key=lambda p: parse_date(p["date"]), reverse=True)

    extra = pathlib.Path(a.extra_head_file).read_text(encoding="utf-8") if a.extra_head_file else ""
    lead = (youtube_block(a.youtube_id) if a.youtube_id else "<p>\u00a0</p>")
    page = render_post(post, body, lead, extra).replace("{{watch_more}}", render_watch_more(posts, path))
    (SRC_PAGES / path).write_text(page, encoding="utf-8")
    # feed description = the article HTML (everything in the article except the Watch More block)
    i = page.index('itemprop="articleBody">') + len('itemprop="articleBody">'); j = page.index('<div class="more-posts-container">')
    post["feed_content"] = page[i:j].strip() + "\n"
    save_posts(posts)
    print("added %s  (date %s, position %d of %d)" % (path, date, [p["path"] for p in posts].index(path) + 1, len(posts)))
    if not a.no_build:
        for t in ("preview", "production"):
            subprocess.check_call([sys.executable, str(pathlib.Path(__file__).resolve().parent / "build.py"), "--target", t,
                                   "--out", str(ROOT / "site-output" / t)])
    print("URL once published: %s/%s" % (SITE_URL, path))

main()
