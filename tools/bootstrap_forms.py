#!/usr/bin/env python3
"""One-time: turn the 4 public Paperform pages (saved in research/paperform/*.state.json, taken from the
window._state JSON each public page embeds) into data/forms.json, plus the page template and the banner image.
Field names/labels/options/required flags are copied exactly from Paperform."""
import json, re, sys, pathlib, hashlib, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from sitelib import *

RES = ROOT / "research" / "paperform"
FORMS = [
  # id, paperform slug, new path
  ("contact",      "josh-painter-contact-us",                  "contact.html"),
  ("mortgage-quote","get-free-mortgage-quote-impact-lending",  "mortgage-quote.html"),
  ("home-value",   "josh-painter-home-value",                  "home-value.html"),
  ("join-our-team","josh-painter-join-our-team",               "join-our-team.html"),
]
# machine names for submitted fields (label text is kept exactly as published)
NAMES = {
  "contact": ["interest", "situation", "first_name", "last_name", "email", "phone"],
  "mortgage-quote": ["loan_goal", "first_name", "last_name", "email", "phone"],
  "home-value": ["address", "home_condition", "property_type", "year_built", "working_with_agent", "email", "first_name", "last_name", "phone"],
  "join-our-team": ["email", "full_name", "phone"],
}
PRIVACY = "https://www.impactca.com/privacy-policy/"

def blocks_to_text(b): return b["text"].strip()

def parse(slug):
    d = json.load(open(RES / (slug + ".state.json")))
    cfg, defn = d["configuration"], d["definition"]
    em = defn["entityMap"]; em = em if isinstance(em, list) else list(em.values())
    h1 = h2 = None; paras = []; fields = []; consent = None; consent_link = None; banner = None
    for b in defn["blocks"]:
        if b["type"] == "atomic":
            e = em[b["entityRanges"][0]["key"]]
            if e["type"] == "image" and not banner: banner = e["data"]["url"]
            if e["type"] == "fieldSection":
                for f in e["data"]["fields"]:
                    fields.append(f)
            continue
        t = b["text"].strip()
        if not t: continue
        if b["type"] == "header-one": h1 = t
        elif b["type"] == "header-two": h2 = t
        elif t.startswith("Upon your submission"):
            consent = t
            consent_link = [em[r["key"]]["data"]["url"] for r in b["entityRanges"] if em[r["key"]]["type"] == "LINK"]
        else: paras.append(t)
    return cfg, h1, h2, paras, fields, consent, consent_link, banner

out = {"generated_from": "public Paperform pages fetched 2026-12-15 (window._state)", "forms": []}
banners = set()
for fid, slug, path in FORMS:
    cfg, h1, h2, paras, fields, consent, clink, banner = parse(slug)
    names = NAMES[fid]; assert len(names) == len(fields), (fid, len(names), len(fields))
    fl = []
    for n, f in zip(names, fields):
        t = f["type"]
        item = {"name": n, "label": f["title"].strip(), "required": bool(f.get("required")),
                "help": (f.get("description") or "").strip(), "placeholder": (f.get("placeholder") or "").strip()}
        if t == "choices":
            item["type"] = "checkbox" if f.get("multipleAnswers") else "radio"
            item["options"] = f["options"]; item["allow_other"] = bool(f.get("allowOther"))
        elif t == "yesNo": item["type"] = "radio"; item["options"] = ["Yes", "No"]; item["allow_other"] = False
        elif t == "text": item["type"] = "textarea" if f.get("multiLine") else "text"; item["rows"] = f.get("multiLineRows", 1)
        elif t == "email": item["type"] = "email"
        elif t == "phone": item["type"] = "tel"; item["phone_format"] = f.get("phoneFormat")
        else: raise SystemExit("unhandled paperform field type %r in %s" % (t, fid))
        fl.append(item)
    sub = cfg["submission"]; det = cfg["details"]
    out["forms"].append({
        "id": fid, "path": path, "paperform_slug": slug,
        "page_title": det["title"], "meta_description": det.get("description", "").strip(),
        "h1": h1, "h2": h2, "intro": paras, "button": sub["buttonLabel"],
        "confirmation_title": sub["confirmationTitle"], "confirmation_body": sub["confirmationBody"],
        "consent_text": consent, "privacy_url": PRIVACY, "paperform_privacy_url": (clink or [None])[0],
        "routing": {"email": True, "sierra": fid != "join-our-team"},   # Josh: Join Our Team = email only
        "fields": fl, "paperform_banner": banner})
    banners.add(banner)
(DATA / "forms.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print("forms:", [(f["id"], len(f["fields"])) for f in out["forms"]])

# ---- collisions with existing pages
existing = {p.relative_to(SRC_PAGES).as_posix() for p in SRC_PAGES.rglob("*.html")} | {"thank-you.html"}
for f in out["forms"]:
    assert f["path"] not in existing, "collision: " + f["path"]
assert "thank-you.html" not in {p.relative_to(SRC_PAGES).as_posix() for p in SRC_PAGES.rglob("*.html")}

# ---- banner (Josh's own image, hosted on Paperform's S3 for Vyral's account -> self-host)
from PIL import Image
import io
dest = SRC_STATIC / "uploads" / "impact-form-banner.webp"
if not dest.exists():
    blobs = {}
    for b in sorted(x for x in banners if x):
        blobs[b] = urllib.request.urlopen(urllib.request.Request(b, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
    digests = {hashlib.md5(v).hexdigest() for v in blobs.values()}
    print("banner variants:", len(blobs), "distinct images:", len(digests))
    im = Image.open(io.BytesIO(next(iter(blobs.values())))).convert("RGB")
    im.save(dest, "WEBP", quality=82)
    print("banner saved", dest.stat().st_size, "bytes")

# ---- form page template from the privacy-policy page chrome (nav/footer/head)
h = (SRC_PAGES / "privacy-policy.html").read_text(encoding="utf-8")
h = re.sub(r"<title>.*?</title>", "<title>{{page_title}}</title>", h, flags=re.S)
h = re.sub(r'<meta name="description"\s+content="[^"]*">', '<meta name="description" content="{{meta_description}}">', h)
h = re.sub(r'(<meta property="og:description" content=")[^"]*', r"\1{{meta_description}}", h)
h = re.sub(r'(<meta name="twitter:description" content=")[^"]*', r"\1{{meta_description}}", h)
h = h.replace('content="Privacy Policy"', 'content="{{page_title}}"')
h = h.replace("https://joshpaintersold.com/privacy-policy", "{{url}}")
h = h.replace('<meta content="index, follow" name="robots">', '<meta content="noindex, follow" name="robots">')
h = h.replace('<meta content="index, follow" name="googlebot">', '<meta content="noindex, follow" name="googlebot">')
h = h.replace('<link rel="stylesheet" href="/css/main.css?v=1797265764">', '<link rel="stylesheet" href="/css/main.css?v=1797265764">\n  <link rel="stylesheet" href="/css/forms.css">')
h = h.replace('<script src="/js/script.js" type="text/javascript" defer></script>', '<script src="/js/script.js" type="text/javascript" defer></script>\n  <script src="/js/forms.js" type="text/javascript" defer></script>')
a = h.index('<div class="row policy-container"'); a = h.index(">", a) + 1
b = h.index("</main>"); b = h.rindex("</div>", 0, b)
h = h[:a] + "\n{{content}}\n\t\t\t\t" + h[b:]
h = h.replace('<div class="row policy-container" data-cms-content-wrapper="/_layouts/policy.html">', '<div class="row pf-container">')
for ph in ["{{page_title}}", "{{meta_description}}", "{{url}}", "{{content}}"]:
    assert ph in h, ph
for must in ["forms.css", "forms.js", "noindex, follow"]:
    assert must in h, must
(TPL / "form_page.html").write_text(h, encoding="utf-8")
print("template ok")
