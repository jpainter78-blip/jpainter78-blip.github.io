#!/usr/bin/env python3
"""One-time bootstrap: pull the raw (un-rewritten) HTML and assets of the live site
into src/. Run only to refresh the source from the live site (polite: 0.3s delay)."""
import re, sys, time, urllib.request, urllib.parse, pathlib, collections
ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://joshpaintersold.com"
UA = {"User-Agent": "Mozilla/5.0 (site-backup; joshpaintersold.com owner)"}

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read(), r.headers.get("content-type", "")

def page_path(url):
    p = urllib.parse.urlparse(url).path
    if p in ("", "/"): return "index.html"
    if p.endswith("/"): return p.lstrip("/") + "index.html"
    if p.endswith(".html"): return p.lstrip("/")
    return p.lstrip("/") + ".html"   # extensionless pages (host serves them without .html)

def main():
    urls = [u.strip() for u in open(ROOT/"../site-mirror/urls.txt") if u.strip()]
    pages = ROOT/"src/pages"; static = ROOT/"src/static"
    assets = collections.OrderedDict()
    for u in urls:
        data, ct = get(u)
        dest = pages/page_path(u); dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data); time.sleep(0.3)
        html = data.decode("utf-8", "replace")
        for m in re.finditer(r'''(?:src|href|content|poster|data-src)=["']([^"']+)["']''', html):
            v = m.group(1)
            if v.startswith(SITE): v = v[len(SITE):]
            if not v.startswith("/") or v.startswith("//"): continue
            v = v.split("#")[0].split("?")[0]
            if v.endswith(".html") or v.endswith("/") or v == "" : continue
            if re.search(r"\.(png|jpe?g|webp|gif|svg|css|js|mp4|ico|json|webmanifest|woff2?|ttf|eot|xml|txt)$", v, re.I):
                assets[v] = 1
    for extra in ["/robots.txt","/feed.xml","/favicon.ico","/site.webmanifest","/manifest.json","/safari-pinned-tab.svg","/apple-touch-icon.png"]:
        assets[extra] = 1
    # css url() refs
    i = 0
    queue = list(assets)
    for a in queue:
        dest = static/a.lstrip("/")
        if dest.exists(): continue
        try: data, ct = get(SITE + urllib.parse.quote(a, safe="/%"))
        except Exception as e: print("ASSET FAIL", a, e); continue
        if "text/html" in ct and not a.endswith(".html"): print("ASSET IS HTML (skip)", a); continue
        dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(data); time.sleep(0.15)
        if a.endswith(".css"):
            for m in re.finditer(r"url\(['\"]?([^)'\"]+)", data.decode("utf-8","replace")):
                v = m.group(1)
                if v.startswith("/") and not v.startswith("//") and v not in assets:
                    assets[v] = 1; queue.append(v)
    print("pages", len(urls), "assets", len(assets))
main()
