# joshpaintersold.com — standalone copy (trial build)

A self-contained copy of the Vyral/CloudCannon (Jekyll) blog site, rebuilt as plain static files so it can be hosted anywhere.
Nothing here touches the live site, its DNS, or any account.

## Layout
| Path | What it is |
|---|---|
| `src/pages/` | The pages exactly as published on 2026-12-15 (136 sitemap URLs + 404.html). Posts and static pages are the source of truth. The listing pages (`index.html`, `pageN/index.html`) are kept for reference only; they are rebuilt from `data/posts.json`. |
| `src/static/` | css, js, img, uploads (images + hero video), favicons, manifest, original robots.txt |
| `data/posts.json` | One entry per post, newest first (title, subtitle, excerpt, thumbnail, date, ...). Drives listing pages, Watch More blocks, sitemap, feed |
| `data/site.json`, `data/feed_items.json` | Static pages for the sitemap, and the original RSS items |
| `templates/` | Post / card / listing / feed templates extracted from the live site |
| `tools/` | `add_post.py`, `build.py`, `verify.py`, `serve_preview.py` (+ one-time `bootstrap_*.py`) |
| `site-output/preview` and `site-output/production` | Build results (safe to delete and rebuild; this folder is not named dist/build/out so it survives box rebuilds) |

URL paths are identical to the live site: posts at `/<slug>.html`, listing at `/` and `/pageN/`, plus `/our-big-event`, `/privacy-policy`, `/terms-and-conditions` (extensionless, stored as `<name>.html`).
Requires only Python 3 (no packages).

## Two build targets
* **preview** — every page gets `<meta name="robots" content="noindex, nofollow">` (and googlebot), robots.txt is `Disallow: /`, and GTM / GA4 / Google Ads / both Facebook pixels are removed so test visits don't pollute analytics. The preview server also sends `X-Robots-Tag: noindex`.
* **production** — tracking kept, original robots.txt (`Disallow:` + Sitemap line), real sitemap.xml and feed.xml, and the "Video Blog Website by Vyral Marketing" footer credit and the Vyral copyright meta are removed. Everything else is unchanged for now.

```
python3 tools/build.py --target both          # or preview / production
python3 tools/verify.py --roundtrip           # regenerated listing/Watch More == as published
python3 tools/verify.py --out site-output/production --links   # every sitemap URL has a file; internal links/assets resolve
```

## Add a post
1. Put the body HTML in a file, e.g. `body.html` (the part after the author box and the "Get the Most from Your Next Move" box; headings, paragraphs, lists, images). Do not paste template syntax.
2. Run:
```
python3 tools/add_post.py \
  --title "Conventional Loans in Temecula, CA (2027): ..." \
  --subtitle "One or two sentences. Shown under the title and used for the meta description." \
  --body-file body.html \
  --thumbnail ~/Desktop/thumbnail.png \
  --date 2026-12-17            # optional, default now
  --slug my-post-slug          # optional, default from title; URL becomes /my-post-slug.html
  # optional: --excerpt "card text" --thumb-alt "..." --category "Real Estate"
  # optional: --youtube-id ABC123  (embed at top)  and --use-youtube-image (use the YouTube thumbnail instead)
  # optional: --extra-head-file jsonld.html   (JSON-LD <script> placed just before </head>, never in the body)
```
It writes the post page, copies the thumbnail into `src/static/uploads/`, adds the post to `data/posts.json`, then rebuilds both outputs: homepage cards, `/pageN/` listings (a new page is created automatically when a 6-post page fills up), the 4-card Watch More block on every post, `sitemap.xml` and `feed.xml` (10 newest). Re-running with an existing slug is refused.
3. Open the preview (below), check the new post, then deploy `site-output/production`.

To edit an existing post, edit `src/pages/<slug>.html` directly and rebuild. To remove one, delete its page and its entry in `data/posts.json` (and add a redirect if it ever had traffic).

## Preview locally / publicly
```
python3 tools/serve_preview.py --port 8099     # serves site-output/preview exactly like the live URL rules (/page2 and /page2/, /our-big-event)
```
A temporary public link needs a tunnel (trial used a no-signup SSH tunnel, 60-minute lifetime).

## Hosting: GitHub Pages (preview)

Pushes to `main` run `.github/workflows/deploy.yml`. The workflow uses Python 3 only (the build imports the standard library; nothing to pip-install), runs:

```
python3 tools/build.py --target "$BUILD_TARGET"
```

and deploys `site-output/$BUILD_TARGET` with `actions/configure-pages`, `actions/upload-pages-artifact`, and `actions/deploy-pages`.

`BUILD_TARGET` is set at the top of the workflow. It is `preview` for this review build, so the live site is:

https://jpainter78-blip.github.io/

Preview pages send `noindex, nofollow` and `robots.txt` is `Disallow: /`. There is no `CNAME` file and no custom domain.

The Pages site was created with the legacy source (branch `main`, folder `/`). Switching it to GitHub Actions needs a repo admin (Settings → Pages → Build and deployment → Source: **GitHub Actions**). This repo's automation token cannot change that setting. Until it is switched, a push also starts GitHub's branch publisher, and a successful branch publish replaces the Actions deployment. `_config.yml` is intentionally invalid YAML so that branch publisher fails and leaves the Actions preview in place. The Python build does not read `_config.yml`. Delete it after the source is GitHub Actions, then re-run "Deploy GitHub Pages".

GitHub Pages serves `/<slug>.html` at that exact URL (no redirect that strips `.html`). Three extensionless pages (`/our-big-event`, `/privacy-policy`, `/terms-and-conditions`) are also written as `<name>/index.html` so those paths resolve. Listing pages are `/` and `/pageN/`.

### Switch to the production build

Change the single env var in `.github/workflows/deploy.yml`:

```yaml
env:
  BUILD_TARGET: production
```

Commit and push to `main`. Production keeps tracking, the original `robots.txt`, `sitemap.xml`, and `feed.xml`, and removes the Vyral footer credit and Vyral copyright meta. It is indexable. Do this only when the review is done.

`CUSTOM_DOMAIN` in the same `env:` block stays empty until cutover. When it is set, the workflow writes that value into `CNAME` inside the published folder (GitHub Pages reads `CNAME` from the artifact, not from the repo root).

### Add joshpaintersold.com later

Do this only after `BUILD_TARGET` is `production` and the github.io site looks right.

1. In `.github/workflows/deploy.yml` set `CUSTOM_DOMAIN: joshpaintersold.com` (and keep `BUILD_TARGET: production`). Push to `main`. That writes `CNAME` into the deployed site. Do not commit a `CNAME` file before this.
2. In the repo on GitHub: Settings → Pages → Custom domain → `joshpaintersold.com`, and enforce HTTPS once the certificate is issued.
3. In GoDaddy DNS, point the site at GitHub Pages and leave email alone:
   * Apex `A` records: `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153`
   * `www` `CNAME`: `jpainter78-blip.github.io`
   * Leave the MX records (GoDaddy email) and the Google site-verification TXT record as they are.
4. Keep the CloudCannon site up until `https://joshpaintersold.com/` serves this build, then cancel the agency hosting. Re-submit `sitemap.xml` in Search Console.
5. Form thank-you redirects follow `data/config.json` → `thank_you_url`. The production value is already `https://joshpaintersold.com/thank-you.html`. The preview value stays on github.io so review submissions return to the preview thank-you page.

## Forms and icons (no Vyral accounts needed)
* Font Awesome: the Vyral kit (`kit.fontawesome.com/f26bb5781d.js`, which was Font Awesome *Free* 6.7.2) is replaced at build time by the same version self-hosted in `src/static/vendor/fontawesome/` (CSS + woff2; includes Solid, Regular and Brands). Check with `tools/verify.py --out site-output/production --icons`.
* Forms: contact, quote, home value and join-our-team post to [FormSubmit](https://formsubmit.co) at `jpainter78@gmail.com`. Both targets use that endpoint. See `tools/FORMS.md`. The first real submission sends a one-time activation email to that inbox. `tools/worker/` is unused.
* Still external: the Emma newsletter signup (`app.e2ma.net`).

## Removed on request
* Apple Podcasts badge/link (Vyral manages that podcast): the footer block and any `podcasts.apple.com` link are stripped at build time in both targets (`strip_podcast` in tools/build.py), and `uploads/podcast.webp` is not copied to the output.

## Known issues / dependencies on Vyral-controlled accounts (to confirm before cancelling)
* Emma newsletter signup (`app.e2ma.net/app2/audience/signup/2097332/1909678/`) is still an external link; Josh can log in to that account.
* Tracking IDs in the production build: GTM-N9KDSK53, GA4 G-J2Z33B801F, Google Ads AW-679563641, Facebook pixels 909073350302686 and 1231175424965534. Confirm who owns each account.
* `/apple-touch-icon.png` is linked on every page but is a 404 on the live site too (pre-existing).
* Existing posts keep their published HTML. Watch More blocks are regenerated each build (4 newest other posts), the same rule the live site uses.
