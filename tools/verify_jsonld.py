#!/usr/bin/env python3
"""Strict JSON-LD check for a built site.

  python3 tools/verify_jsonld.py --out site-output/production

Extracts every <script type="application/ld+json"> block and parses it with
json.loads(..., strict=True). Exits non-zero if any block is invalid, if a
block contains a literal tab or other disallowed control character, or if
BlogPosting / BreadcrumbList / FAQPage blocks disagree with the page and
data/posts.json.
"""
import argparse
import json
import re
import sys
import pathlib
from html.parser import HTMLParser

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sitelib import DATA, SITE_URL
from structured_data import (
    _article_html,
    clean_text,
    extract_faqs,
    is_article,
    is_faq_heading,
    is_redirect,
    is_utility,
)

LDJSON_RE = re.compile(
    r"<script\b[^>]*type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>",
    re.I | re.S,
)


class _Visible(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True, scripting=True)
        self.parts = []
        self.ignore = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in ("script", "style", "noscript"):
            self.ignore += 1
            return
        if tag in ("p", "li", "br", "h1", "h2", "h3", "h4", "div", "tr", "td", "th"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in ("script", "style", "noscript") and self.ignore:
            self.ignore -= 1
            return
        if tag in ("p", "li", "h1", "h2", "h3", "h4", "div", "tr"):
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.ignore:
            self.parts.append(data)

    def text(self):
        return clean_text("".join(self.parts))


def visible_text(html):
    m = re.search(r"<body\b[^>]*>", html, re.I)
    body = html[m.end():] if m else html
    parser = _Visible()
    parser.feed(body)
    parser.close()
    return parser.text()


def walk_types(obj, found):
    if isinstance(obj, list):
        for item in obj:
            walk_types(item, found)
        return
    if not isinstance(obj, dict):
        return
    types = obj.get("@type")
    if isinstance(types, str):
        found.append((types, obj))
    elif isinstance(types, list):
        for t in types:
            if isinstance(t, str):
                found.append((t, obj))
    graph = obj.get("@graph")
    if isinstance(graph, list):
        for item in graph:
            walk_types(item, found)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="site-output/production")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    if not out.is_dir():
        sys.exit("output folder not found: %s" % out)

    posts = json.loads((DATA / "posts.json").read_text(encoding="utf-8"))
    posts_by_path = {p["path"]: p for p in posts}
    files = sorted(p for p in out.rglob("*.html") if p.is_file())

    parse_errors = []
    control_hits = []
    name_errors = []
    schema_errors = []
    counts = {"LocalBusiness": 0, "BlogPosting": 0, "BreadcrumbList": 0, "FAQPage": 0}
    faq_pages = []

    for f in files:
        rel = f.relative_to(out).as_posix()
        html = f.read_text(encoding="utf-8")
        blocks = []
        for i, m in enumerate(LDJSON_RE.finditer(html), 1):
            raw = m.group(1)
            bad = sorted({c for c in raw if ord(c) < 32 and c not in "\n\r"})
            if bad:
                control_hits.append("%s block %d has %s" % (rel, i, ",".join("U+%04X" % ord(c) for c in bad)))
            try:
                blocks.append(json.loads(raw, strict=True))
            except json.JSONDecodeError as e:
                parse_errors.append("%s block %d: %s" % (rel, i, e))
        typed = []
        for block in blocks:
            walk_types(block, typed)
        present = {}
        for t, obj in typed:
            present.setdefault(t, []).append(obj)
        for key in counts:
            if key in present:
                counts[key] += 1

        for obj in present.get("LocalBusiness", []):
            if obj.get("name") != "Impact Real Estate":
                name_errors.append("%s LocalBusiness name=%r" % (rel, obj.get("name")))

        article = is_article(rel, html, posts_by_path)
        redirect = is_redirect(html)
        if article:
            post = posts_by_path.get(rel)
            bp = present.get("BlogPosting") or []
            bc = present.get("BreadcrumbList") or []
            if len(bp) != 1:
                schema_errors.append("%s expected 1 BlogPosting, found %d" % (rel, len(bp)))
            else:
                obj = bp[0]
                url = obj.get("url")
                if not (isinstance(url, str) and url.startswith(SITE_URL + "/")):
                    schema_errors.append("%s BlogPosting url=%r" % (rel, url))
                me = obj.get("mainEntityOfPage")
                me_url = me.get("@id") if isinstance(me, dict) else me
                if me_url != url:
                    schema_errors.append("%s mainEntityOfPage=%r url=%r" % (rel, me, url))
                if not obj.get("headline"):
                    schema_errors.append("%s BlogPosting missing headline" % rel)
                author = obj.get("author") or {}
                publisher = obj.get("publisher") or {}
                if author.get("@type") != "Person" or author.get("name") != "Josh Painter" or author.get("url") != "https://joshpaintersold.com/":
                    schema_errors.append("%s author=%r" % (rel, author))
                if publisher.get("@type") != "Organization" or publisher.get("name") != "Impact Real Estate" or publisher.get("url") != "https://joshpaintersold.com/":
                    schema_errors.append("%s publisher=%r" % (rel, publisher))
                if post:
                    if obj.get("datePublished") != post.get("date"):
                        schema_errors.append("%s datePublished=%r posts.json date=%r" % (rel, obj.get("datePublished"), post.get("date")))
                    if post.get("lastmod"):
                        if obj.get("dateModified") != post.get("lastmod"):
                            schema_errors.append("%s dateModified=%r lastmod=%r" % (rel, obj.get("dateModified"), post.get("lastmod")))
                    elif "dateModified" in obj:
                        schema_errors.append("%s dateModified set without posts.json lastmod" % rel)
                elif obj.get("datePublished") or obj.get("dateModified"):
                    schema_errors.append("%s has dates but no posts.json entry" % rel)
                image = obj.get("image")
                if image is not None and not (isinstance(image, str) and image.startswith("https://")):
                    schema_errors.append("%s image=%r" % (rel, image))
            if len(bc) != 1:
                schema_errors.append("%s expected 1 BreadcrumbList, found %d" % (rel, len(bc)))
            else:
                items = bc[0].get("itemListElement") or []
                if len(items) != 2 or items[0].get("position") != 1 or items[0].get("name") != "Home" or items[0].get("item") != "https://joshpaintersold.com/":
                    schema_errors.append("%s breadcrumb home=%r" % (rel, items[:1]))
                elif items[1].get("position") != 2 or not items[1].get("name") or not str(items[1].get("item", "")).startswith(SITE_URL + "/"):
                    schema_errors.append("%s breadcrumb page=%r" % (rel, items[1]))
        else:
            for kind in ("BlogPosting", "BreadcrumbList", "FAQPage"):
                if kind in present:
                    schema_errors.append("%s should not have %s" % (rel, kind))

        faqs = present.get("FAQPage") or []
        visible_pairs = extract_faqs(html) if not redirect else []
        if redirect and faqs:
            schema_errors.append("%s redirect has FAQPage" % rel)
        if faqs and not visible_pairs:
            schema_errors.append("%s FAQPage but no visible FAQ section" % rel)
        if visible_pairs and not faqs:
            schema_errors.append("%s visible FAQ section but no FAQPage" % rel)
        if faqs:
            if len(faqs) != 1:
                schema_errors.append("%s expected 1 FAQPage, found %d" % (rel, len(faqs)))
            main = faqs[0].get("mainEntity") or []
            if len(main) != len(visible_pairs):
                schema_errors.append("%s FAQ count json=%d visible=%d" % (rel, len(main), len(visible_pairs)))
            text = visible_text(html)
            for n, q in enumerate(main, 1):
                name = q.get("name") or ""
                ans = ((q.get("acceptedAnswer") or {}).get("text")) or ""
                if name not in text:
                    schema_errors.append("%s FAQ Q%d not visible: %r" % (rel, n, name[:120]))
                if ans not in text:
                    schema_errors.append("%s FAQ A%d not visible: %r" % (rel, n, ans[:160]))
            faq_pages.append(rel)

        # Independent heading check: an FAQ h2 followed by an h3 must emit FAQPage.
        if not redirect and not is_utility(rel):
            body = _article_html(html)
            heads = list(re.finditer(r"<h([23])\b([^>]*)>(.*?)</h\1>", body, re.S | re.I))
            expect = False
            for i, h in enumerate(heads):
                if h.group(1) != "2" or "post-subtitle" in h.group(2):
                    continue
                label = clean_text(re.sub(r"<[^>]+>", "", h.group(3)))
                if not is_faq_heading(label):
                    continue
                for nxt in heads[i + 1:]:
                    if nxt.group(1) == "2":
                        break
                    if nxt.group(1) == "3":
                        expect = True
                        break
            if expect and "FAQPage" not in present:
                schema_errors.append("%s independent FAQ heading scan found questions but no FAQPage" % rel)
            if (not expect) and "FAQPage" in present and not visible_pairs:
                schema_errors.append("%s FAQPage without an FAQ heading" % rel)

    print("html files: %d" % len(files))
    print("JSON parse errors: %d" % len(parse_errors))
    for line in parse_errors:
        print("  ", line)
    print("JSON-LD blocks with tab/control characters: %d" % len(control_hits))
    for line in control_hits:
        print("  ", line)
    print("LocalBusiness name errors: %d" % len(name_errors))
    for line in name_errors:
        print("  ", line)
    print("schema errors: %d" % len(schema_errors))
    for line in schema_errors[:40]:
        print("  ", line)
    if len(schema_errors) > 40:
        print("  ... %d more" % (len(schema_errors) - 40))
    print("pages with LocalBusiness: %d" % counts["LocalBusiness"])
    print("pages with BlogPosting: %d" % counts["BlogPosting"])
    print("pages with BreadcrumbList: %d" % counts["BreadcrumbList"])
    print("pages with FAQPage: %d" % counts["FAQPage"])
    print("FAQPage pages:")
    for rel in faq_pages:
        print("  ", rel)

    # Every blog post file in the output must carry BlogPosting.
    missing_posts = [p["path"] for p in posts if not (out / p["path"]).is_file()]
    if missing_posts:
        print("posts missing from output: %d" % len(missing_posts))
        for rel in missing_posts:
            print("  ", rel)

    failed = parse_errors or control_hits or name_errors or schema_errors or missing_posts
    if failed:
        sys.exit(1)
    print("json-ld: OK")


if __name__ == "__main__":
    main()
