"""On-site forms (replacing the four Paperform forms): page rendering + shared validation."""
import json, os, re, html
from sitelib import *

PLACEHOLDER_MARK = "REPLACE-WITH-WORKER-URL"
DEFAULT_SUBJECT = "New website lead - joshpaintersold.com"
PREVIEW_ORIGIN = "https://jpainter78-blip.github.io"
# old Paperform address -> new on-site page (applied to every page at build time)
LINK_MAP = {
    "https://josh-painter-contact-us.paperform.co/": "/contact.html",
    "https://get-free-mortgage-quote-impact-lending.paperform.co/": "/mortgage-quote.html",
    "https://josh-painter-home-value.paperform.co/": "/home-value.html",
    "https://josh-painter-join-our-team.paperform.co/": "/join-our-team.html",
}

def load_forms():
    return json.loads((DATA / "forms.json").read_text(encoding="utf-8"))["forms"]

def load_config():
    return json.loads((DATA / "config.json").read_text(encoding="utf-8"))

def form_endpoint(target):
    return os.environ.get("FORM_ENDPOINT") or load_config()["form_endpoint"][target]

def form_subject(form):
    base = load_config().get("form_subject") or DEFAULT_SUBJECT
    title = (form.get("page_title") or form["id"]).split("|")[0].strip()
    return "%s — %s" % (base, title)

def thank_you_url(target):
    cfg = load_config()
    urls = cfg.get("thank_you_url") or {}
    if urls.get(target):
        return urls[target]
    if target == "production":
        return SITE_URL + "/thank-you.html"
    return PREVIEW_ORIGIN + "/thank-you.html"

def rewrite_form_links(h):
    for old, new in LINK_MAP.items():
        h = h.replace(old, new).replace(old.rstrip("/"), new)
    return h

def _attr(s): return html.escape(s, quote=True)

def _field_html(f, idx):
    n, label = f["name"], html.escape(f["label"])
    req = f["required"]; rq = ' required aria-required="true"' if req else ""
    star = ' <span class="pf-req" aria-hidden="true">*</span>' if req else ""
    help_ = '<p class="pf-help" id="%s-help">%s</p>' % (n, html.escape(f["help"])) if f.get("help") else ""
    desc = ' aria-describedby="%s-help"' % n if f.get("help") else ""
    out = ['<div class="pf-field pf-step" data-name="%s" data-type="%s" data-required="%s">' % (n, f["type"], "1" if req else "0")]
    t = f["type"]
    if t in ("checkbox", "radio"):
        out.append('<fieldset class="pf-choices"%s><legend>%s%s</legend>%s' % (desc, label, star, help_))
        for i, o in enumerate(f["options"]):
            out.append('<label class="pf-choice"><input type="%s" name="%s" value="%s"%s> <span>%s</span></label>' % (
                t, n, _attr(o), (rq if t == "radio" and i == 0 else ""), html.escape(o)))
        if f.get("allow_other"):
            out.append('<label class="pf-choice pf-other"><input type="%s" name="%s" value="__other__"> <span>Other</span> '
                       '<input type="text" class="pf-other-text" name="%s_other" maxlength="200" aria-label="Other (please specify)" placeholder="Other"></label>' % (t, n, n))
        out.append("</fieldset>")
    else:
        out.append('<label for="f-%s">%s%s</label>%s' % (n, label, star, help_))
        ph = ' placeholder="%s"' % _attr(f["placeholder"]) if f.get("placeholder") else ""
        if t == "textarea":
            out.append('<textarea id="f-%s" name="%s" rows="%d" maxlength="3000"%s%s%s></textarea>' % (n, n, max(3, int(f.get("rows") or 3)), rq, ph, desc))
        elif t == "email":
            out.append('<input id="f-%s" type="email" name="%s" maxlength="200" autocomplete="email"%s%s%s>' % (n, n, rq, ph, desc))
        elif t == "tel":
            out.append('<input id="f-%s" type="tel" name="%s" maxlength="30" autocomplete="tel" inputmode="tel" pattern="[0-9()+.\\- ]{10,20}" title="US phone number, e.g. (951) 555-0123" placeholder="(555) 555-5555"%s%s>' % (n, n, rq, desc))
        else:
            ac = {"first_name": "given-name", "last_name": "family-name", "full_name": "name", "address": "street-address"}.get(n, "off")
            out.append('<input id="f-%s" type="text" name="%s" maxlength="300" autocomplete="%s"%s%s%s>' % (n, n, ac, rq, ph, desc))
    out.append("</div>")
    return "".join(out)

def render_form_content(form, endpoint, target):
    p = ['<div class="pf-banner"><img src="/uploads/impact-form-banner.webp" alt="Impact Real Estate &amp; Lending - Josh Painter" width="1280" height="500"></div>']
    p.append('<div class="pf-head"><h1>%s</h1><h2>%s</h2>%s</div>' % (html.escape(form["h1"]), html.escape(form["h2"]),
             "".join("<p>%s</p>" % html.escape(t) for t in form["intro"])))
    # Plain HTML POST (forms.js does not submit via fetch). FormSubmit's non-AJAX endpoint emails the inbox.
    p.append('<form class="pf-form" method="post" action="%s" data-form-id="%s">' % (_attr(endpoint), form["id"]))
    p.append('<input type="hidden" name="_subject" value="%s">' % _attr(form_subject(form)))
    p.append('<input type="hidden" name="_template" value="table">')
    p.append('<input type="hidden" name="_next" value="%s">' % _attr(thank_you_url(target)))
    p.append('<input type="text" name="_honey" style="display:none" tabindex="-1" autocomplete="off" aria-hidden="true">')
    p.append('<input type="hidden" name="form_id" value="%s"><input type="hidden" name="page_url" value="%s/%s">' % (form["id"], SITE_URL, form["path"]))
    p.append('<input type="hidden" name="loaded_at" value="">')
    p.append('<div class="pf-hp" aria-hidden="true"><label>Leave this field empty <input type="text" name="website" tabindex="-1" autocomplete="off"></label></div>')
    for i, f in enumerate(form["fields"]): p.append(_field_html(f, i))
    consent = html.escape(form["consent_text"])
    consent = consent.replace("Privacy Policy", '<a href="%s" target="_blank" rel="noopener">Privacy Policy</a>' % _attr(form["privacy_url"]), 1)
    p.append('<div class="pf-submit-row"><p class="pf-consent">%s</p><button type="submit" class="pf-submit">%s</button></div>' % (consent, html.escape(form["button"])))
    p.append('<p class="pf-error" role="alert" hidden></p></form>')
    return "\n".join(p)

def render_form_page(form, target):
    return fill(tpl("form_page.html"), page_title=html.escape(form["page_title"]), meta_description=_attr(form["meta_description"]),
                url=SITE_URL + "/" + form["path"], content=render_form_content(form, form_endpoint(target), target))

def render_thank_you(form_like=None):
    c = load_forms()[0]
    body = ('<div class="pf-banner"><img src="/uploads/impact-form-banner.webp" alt="Impact Real Estate &amp; Lending - Josh Painter" width="1280" height="500"></div>'
            '<div class="pf-head pf-thanks"><h1>%s</h1><p>%s</p><p><a class="pf-home" href="/">Back to the blog</a></p></div>' % (html.escape(c["confirmation_title"]), html.escape(c["confirmation_body"])))
    h = fill(tpl("form_page.html"), page_title="Thank you | Josh Painter", meta_description="Thanks for reaching out to Josh Painter.",
             url=SITE_URL + "/thank-you.html", content=body)
    return h

def form_pages(target):
    for f in load_forms():
        yield f["path"], render_form_page(f, target)
    yield "thank-you.html", render_thank_you()

# ---------- validation shared by the preview handler (and mirrored in the Worker) ----------
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
def validate(form, data):
    """data: dict name -> str | list[str]. Returns (cleaned, errors)."""
    clean, errs = {}, []
    for f in form["fields"]:
        n = f["name"]; v = data.get(n)
        vals = v if isinstance(v, list) else ([v] if v not in (None, "") else [])
        vals = [str(x).strip() for x in vals if str(x).strip()]
        if f["type"] in ("checkbox", "radio"):
            ok_opts = set(f["options"]) | ({"__other__"} if f.get("allow_other") else set())
            bad = [x for x in vals if x not in ok_opts]
            if bad: errs.append("%s: invalid choice" % f["label"]); continue
            if f["type"] == "radio" and len(vals) > 1: errs.append("%s: choose one" % f["label"]); continue
            if "__other__" in vals:
                other = str(data.get(n + "_other") or "").strip()[:200]
                vals = [x for x in vals if x != "__other__"] + ([other] if other else [])
                if not other: errs.append("%s: please specify Other" % f["label"]); continue
            if f["required"] and not vals: errs.append("%s is required" % f["label"]); continue
            clean[n] = vals if f["type"] == "checkbox" else (vals[0] if vals else "")
        else:
            s = vals[0][:3000] if vals else ""
            if f["required"] and not s: errs.append("%s is required" % f["label"]); continue
            if s and f["type"] == "email" and not EMAIL_RE.match(s): errs.append("%s is not a valid email" % f["label"]); continue
            if s and f["type"] == "tel" and not (10 <= len(re.sub(r"\D", "", s)) <= 15): errs.append("%s is not a valid phone number" % f["label"]); continue
            clean[n] = s
    return clean, errs
