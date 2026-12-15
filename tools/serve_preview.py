#!/usr/bin/env python3
"""Tiny local web server for the preview build. Mimics how the live site resolves URLs
(/page2 and /page2/ -> page2/index.html, /our-big-event -> our-big-event.html), supports Range requests
(needed for the hero video) and sends X-Robots-Tag: noindex.
  python3 tools/serve_preview.py [--dir site-output/preview] [--port 8099]

Built forms POST to FormSubmit (data/config.json). POST /_forms/submit is only used when a build
sets FORM_ENDPOINT=/_forms/submit; that path saves JSON under form-submissions/ and redirects to /thank-you.html.
"""
import argparse, os, re, sys, json, time, secrets, datetime, mimetypes, pathlib, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import forms as forms_mod
SUBMISSIONS = pathlib.Path(__file__).resolve().parent.parent / "form-submissions"
MAX_BODY = 64 * 1024

ROOT = pathlib.Path(__file__).resolve().parent.parent
mimetypes.add_type("image/webp", ".webp"); mimetypes.add_type("application/manifest+json", ".webmanifest")

class H(BaseHTTPRequestHandler):
    base = ROOT / "site-output" / "preview"
    server_version = "preview"
    def log_message(self, fmt, *a): pass
    def resolve(self, path):
        p = urllib.parse.unquote(urllib.parse.urlparse(path).path)
        rel = p.lstrip("/")
        cand = [self.base / rel] if rel else []
        if rel.endswith("/") or rel == "": cand = [self.base / rel / "index.html"]
        else: cand += [self.base / (rel + ".html"), self.base / rel / "index.html"]
        for c in cand:
            try: c = c.resolve()
            except Exception: continue
            if self.base.resolve() in c.parents or c == self.base.resolve():
                if c.is_file(): return c
        return None
    def do_POST(self):
        """Local stand-in for the production form endpoint: validates, saves JSON to form-submissions/, redirects to /thank-you.html"""
        if urllib.parse.urlparse(self.path).path != "/_forms/submit": return self.reply(404, "Not found")
        try: n = int(self.headers.get("Content-Length") or 0)
        except ValueError: n = 0
        if n <= 0 or n > MAX_BODY: return self.reply(413, "Submission too large or empty")
        raw = self.rfile.read(n).decode("utf-8", "replace")
        q = urllib.parse.parse_qs(raw, keep_blank_values=True)
        flat = {k: (v if len(v) > 1 else v[0]) for k, v in q.items()}
        one = lambda k: (q.get(k) or [""])[0].strip()
        form = next((f for f in forms_mod.load_forms() if f["id"] == one("form_id")), None)
        if not form: return self.reply(400, "Unknown form")
        spam = bool(one("website"))                                   # honeypot filled
        try: spam = spam or (time.time() * 1000 - float(one("loaded_at")) < 1500)   # submitted faster than a human could
        except ValueError: pass
        if spam:
            sys.stderr.write("spam dropped (%s)\n" % form["id"]); return self.redirect("/thank-you.html")
        clean, errs = forms_mod.validate(form, flat)
        if errs: return self.reply(400, "Please go back and fix: " + "; ".join(errs))
        SUBMISSIONS.mkdir(exist_ok=True)
        now = datetime.datetime.now(datetime.timezone.utc)
        rec = {"received_at": now.isoformat(), "form_id": form["id"], "page_url": one("page_url"),
               "fields": {f["label"]: clean.get(f["name"]) for f in form["fields"]}, "data": clean,
               "user_agent": self.headers.get("User-Agent", "")[:300]}
        fn = SUBMISSIONS / ("%s-%s-%s.json" % (now.strftime("%Y%m%dT%H%M%S"), form["id"], secrets.token_hex(3)))
        fn.write_text(json.dumps(rec, indent=1, ensure_ascii=False))
        self.redirect("/thank-you.html")
    def redirect(self, where):
        self.send_response(303); self.send_header("Location", where); self.send_header("Content-Length", "0"); self.send_header("X-Robots-Tag", "noindex, nofollow"); self.end_headers()
    def reply(self, code, msg):
        body = ("<!doctype html><meta charset=utf-8><title>%s</title><p>%s</p><p><a href='javascript:history.back()'>Go back</a></p>" % (code, msg.replace("<", "&lt;"))).encode()
        self.send_response(code); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_HEAD(self): self.send(False)
    def do_GET(self): self.send(True)
    def send(self, body):
        f = self.resolve(self.path); status = 200
        if f is None:
            f = self.base / "404.html"; status = 404
            if not f.exists(): self.send_error(404); return
        size = f.stat().st_size; start, end = 0, size - 1
        rng = self.headers.get("Range")
        if rng and status == 200:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m.group(1): start = int(m.group(1))
                if m.group(2): end = min(int(m.group(2)), size - 1)
                if not m.group(1) and m.group(2): start = max(0, size - int(m.group(2))); end = size - 1
                if start > end: self.send_response(416); self.send_header("Content-Range", "bytes */%d" % size); self.end_headers(); return
                status = 206
        ctype = mimetypes.guess_type(str(f))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/xml", "application/json"): ctype += "; charset=utf-8"
        self.send_response(status)
        self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes"); self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("Cache-Control", "no-cache")
        if status == 206: self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.end_headers()
        if body:
            try:
                with open(f, "rb") as fh:
                    fh.seek(start); left = end - start + 1
                    while left > 0:
                        chunk = fh.read(min(65536, left))
                        if not chunk: break
                        self.wfile.write(chunk); left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError): pass

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dir"); ap.add_argument("--port", type=int, default=8099)
    a = ap.parse_args()
    if a.dir: H.base = pathlib.Path(a.dir).resolve()
    print("serving", H.base, "on", a.port, flush=True)
    ThreadingHTTPServer(("0.0.0.0", a.port), H).serve_forever()
