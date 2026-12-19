"""JSON-LD fixes and article schema, applied to every page at build time.

LocalBusiness blocks copied from the templates sometimes contain a literal tab
inside the business name. That character is removed here (and any other
unescaped control character inside a JSON string) so the published HTML is
strict JSON.

BlogPosting, BreadcrumbList, and FAQPage blocks are generated from the page
itself and from data/posts.json. Future posts picked up by tools/add_post.py
inherit them on the next build. Dates and images come only from the page or
from posts.json. FAQ questions and answers are copied from a visible FAQ
heading; pages without one get no FAQPage block.
"""
import html as html_lib
import json
import re
from html.parser import HTMLParser

from sitelib import SITE_URL

LDJSON_RE = re.compile(
    r"(<script\b[^>]*type=[\"']application/ld\+json[\"'][^>]*>)(.*?)(</script>)",
    re.I | re.S,
)
AUTO_RE = re.compile(r"\n?<!-- auto-schema:start -->.*?<!-- auto-schema:end -->\n?", re.S)
LISTING_RE = re.compile(r"^page\d+/index\.html$")
FAQ_HEADING_RE = re.compile(r"\bfaqs?\b", re.I)

# Homepage, paginated blog indexes, form/utility pages, and the 404.
# Redirect stubs are detected from their title and skipped as well.
UTILITY_PAGES = {
    "index.html",
    "404.html",
    "contact.html",
    "home-value.html",
    "mortgage-quote.html",
    "join-our-team.html",
    "thank-you.html",
    "free-strategy-call.html",
}

AUTHOR = {
    "@type": "Person",
    "name": "Josh Painter",
    "url": "https://joshpaintersold.com/",
}
PUBLISHER = {
    "@type": "Organization",
    "name": "Impact Real Estate",
    "url": "https://joshpaintersold.com/",
}


def clean_text(s):
    s = s.replace("\xa0", " ").replace("\u200b", "")
    return re.sub(r"\s+", " ", s).strip()


def is_faq_heading(text):
    t = clean_text(text)
    if not t or len(t) > 180:
        return False
    low = t.lower()
    if "frequently asked question" in low:
        return True
    return FAQ_HEADING_RE.search(t) is not None


def is_redirect(html):
    return "<title>This page has moved</title>" in html


def is_utility(rel):
    return rel in UTILITY_PAGES or LISTING_RE.match(rel or "") is not None


def is_article(rel, html, posts_by_path):
    if is_redirect(html) or is_utility(rel):
        return False
    if 'class="post-title"' in html:
        return True
    return rel in posts_by_path and 'itemprop="articleBody"' in html


def _attr(tag, name):
    m = re.search(r'(?i)\b%s\s*=\s*"([^"]*)"' % re.escape(name), tag, re.S)
    if not m:
        m = re.search(r"(?i)\b%s\s*=\s*'([^']*)'" % re.escape(name), tag, re.S)
    return html_lib.unescape(m.group(1).strip()) if m else ""


def _meta(html, *, name=None, prop=None):
    for m in re.finditer(r"<meta\b[^>]*>", html, re.I | re.S):
        tag = m.group(0)
        if name and _attr(tag, "name").lower() != name.lower():
            continue
        if prop and _attr(tag, "property").lower() != prop.lower():
            continue
        if name or prop:
            return _attr(tag, "content")
    return ""


def page_headline(html):
    m = re.search(r'<h1\b[^>]*class="[^"]*post-title[^"]*"[^>]*>(.*?)</h1>', html, re.S | re.I)
    if not m:
        m = re.search(r"<h1\b[^>]*>(.*?)</h1>", html, re.S | re.I)
    if m:
        text = clean_text(html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(1))))
        if text:
            return text
    m = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
    if not m:
        return ""
    return clean_text(html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(1))))


def canonical_url(html, rel):
    for m in re.finditer(r"<link\b[^>]*>", html, re.I | re.S):
        tag = m.group(0)
        if _attr(tag, "rel").lower() == "canonical":
            href = _attr(tag, "href")
            if href:
                return href
    rel = rel or ""
    if rel == "index.html":
        return SITE_URL + "/"
    return SITE_URL + "/" + rel


def absolute_url(url):
    url = (url or "").strip()
    if not url:
        return ""
    if url.startswith("https://") or url.startswith("http://"):
        return url
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        return SITE_URL + url
    return SITE_URL + "/" + url


def post_image(html, post):
    image = absolute_url(_meta(html, prop="og:image"))
    if image:
        return image
    if post:
        return absolute_url(post.get("thumb") or "")
    return ""


def strip_json_controls(raw):
    """Drop unescaped control characters that make a JSON-LD block invalid.

    Tabs are removed everywhere in the block (the LocalBusiness name contained
    a literal tab). Newlines and carriage returns outside strings are kept so
    the existing pretty-printed blocks stay readable. Inside strings, every
    raw control character is removed rather than escaped, so the business name
    is "Impact Real Estate" with no trailing whitespace.
    """
    out = []
    in_str = False
    esc = False
    for c in raw:
        o = ord(c)
        if in_str:
            if esc:
                out.append(c)
                esc = False
            elif c == "\\":
                out.append(c)
                esc = True
            elif c == '"':
                out.append(c)
                in_str = False
            elif o < 32:
                continue
            else:
                out.append(c)
        else:
            if c == '"':
                in_str = True
                out.append(c)
            elif c == "\t" or (o < 32 and c not in "\n\r"):
                continue
            else:
                out.append(c)
    return "".join(out)


def sanitize_jsonld(html):
    def repl(m):
        return m.group(1) + strip_json_controls(m.group(2)) + m.group(3)

    return LDJSON_RE.sub(repl, html)


class _FAQParser(HTMLParser):
    """Pull h3 questions and the text under them from a visible FAQ section."""

    def __init__(self):
        super().__init__(convert_charrefs=True, scripting=True)
        self.faqs = []
        self.in_faq = False
        self.heading = None  # [level, class, parts]
        self.current_q = None
        self.buf = []
        self.ignore = 0
        self.skip = 0  # depth inside a CTA or Watch More box, which is not FAQ text

    def _flush(self):
        if self.current_q is None:
            self.buf = []
            return
        q = clean_text(self.current_q)
        a = clean_text("".join(self.buf))
        self.current_q = None
        self.buf = []
        if q and a:
            self.faqs.append((q, a))

    def _finish_heading(self):
        level, cls, parts = self.heading
        self.heading = None
        text = clean_text("".join(parts))
        if "post-subtitle" in cls:
            return
        if not self.in_faq:
            if level == 2 and is_faq_heading(text):
                self.in_faq = True
            return
        if level <= 2:
            self._flush()
            if level == 2 and is_faq_heading(text):
                return
            self.in_faq = False
            return
        if level == 3:
            self._flush()
            self.current_q = text
            return
        if self.current_q is not None and text:
            self.buf.append(" " + text + " ")

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if self.skip:
            if tag == "div":
                self.skip += 1
            return
        if tag in ("script", "style", "noscript"):
            self.ignore += 1
            return
        if self.ignore:
            return
        if tag == "div":
            cls = " ".join(v or "" for k, v in attrs if k.lower() == "class")
            if "more-posts-container" in cls or "cta-content-box" in cls:
                # Close any open answer. These boxes sit before or after the FAQ
                # and are not questions or answers.
                self._flush()
                self.skip = 1
                return
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            if self.heading:
                self._finish_heading()
            cls = ""
            for k, v in attrs:
                if k.lower() == "class":
                    cls = v or ""
            self.heading = [int(tag[1]), cls, []]
            return
        if self.current_q is not None and tag in ("li", "tr", "br"):
            self.buf.append(" ")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self.skip:
            if tag == "div":
                self.skip -= 1
            return
        if tag in ("script", "style", "noscript") and self.ignore:
            self.ignore -= 1
            return
        if self.ignore:
            return
        if self.heading and tag == "h%d" % self.heading[0]:
            self._finish_heading()
            return
        if self.current_q is not None and tag in ("p", "li", "div", "tr", "blockquote", "h4", "h5", "h6"):
            self.buf.append(" ")

    def handle_startendtag(self, tag, attrs):
        if self.skip or self.ignore:
            return
        if tag.lower() == "br" and self.current_q is not None:
            self.buf.append(" ")

    def handle_data(self, data):
        if self.skip or self.ignore:
            return
        if self.heading is not None:
            self.heading[2].append(data)
            return
        if self.current_q is not None:
            self.buf.append(data)

    def close(self):
        super().close()
        if self.heading:
            self._finish_heading()
        self._flush()


def _article_html(html):
    """Article body only, so the site footer is not read as an answer.

    CTA boxes and the Watch More block stay in the fragment; the parser skips
    those divs. Some posts place a CTA before the FAQ, so the fragment cannot
    stop at the first CTA.
    """
    m = re.search(r'<div\b[^>]*itemprop="articleBody"[^>]*>', html, re.I)
    if not m:
        m = re.search(r"<body\b[^>]*>", html, re.I)
        return html[m.end():] if m else html
    i = m.end()
    depth = 1
    for t in re.finditer(r"<(/?)div\b[^>]*>", html[i:], re.I):
        depth += -1 if t.group(1) else 1
        if depth == 0:
            return html[i:i + t.start()]
    return html[i:]


def extract_faqs(html):
    if is_redirect(html):
        return []
    parser = _FAQParser()
    parser.feed(_article_html(html))
    parser.close()
    return parser.faqs


def _script(obj):
    payload = json.dumps(obj, ensure_ascii=False, indent=2)
    payload = payload.replace("<", "\\u003c")
    return '<script type="application/ld+json">\n%s\n</script>' % payload


def blog_posting(html, rel, post):
    headline = page_headline(html)
    url = canonical_url(html, rel)
    data = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": headline,
    }
    description = clean_text(_meta(html, name="description"))
    if description:
        data["description"] = description
    data["url"] = url
    data["mainEntityOfPage"] = url
    if post and post.get("date"):
        data["datePublished"] = post["date"]
    if post and post.get("lastmod"):
        data["dateModified"] = post["lastmod"]
    data["author"] = AUTHOR
    data["publisher"] = PUBLISHER
    image = post_image(html, post)
    if image:
        data["image"] = image
    return data


def breadcrumb_list(html, rel):
    url = canonical_url(html, rel)
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": 1,
                "name": "Home",
                "item": "https://joshpaintersold.com/",
            },
            {
                "@type": "ListItem",
                "position": 2,
                "name": page_headline(html),
                "item": url,
            },
        ],
    }


def faq_page(pairs):
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            }
            for q, a in pairs
        ],
    }


def apply(html, rel, posts_by_path):
    """Sanitize existing JSON-LD and add article schema when the page is an article."""
    html = AUTO_RE.sub("", html)
    html = sanitize_jsonld(html)
    if not is_article(rel, html, posts_by_path):
        return html
    post = posts_by_path.get(rel)
    blocks = [
        _script(blog_posting(html, rel, post)),
        _script(breadcrumb_list(html, rel)),
    ]
    faqs = extract_faqs(html)
    if faqs:
        blocks.append(_script(faq_page(faqs)))
    chunk = "\n<!-- auto-schema:start -->\n" + "\n".join(blocks) + "\n<!-- auto-schema:end -->\n"
    if "</head>" in html:
        return html.replace("</head>", chunk + "</head>", 1)
    return html + chunk
