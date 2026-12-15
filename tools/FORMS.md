# On-site forms (replacing Vyral's Paperform forms)

Josh's four Paperform forms lived in Vyral's Paperform account. They are rebuilt as ordinary pages on the site and posted to **one configurable endpoint**.
No call to Sierra, no email, and no lead has been made by this work.

## The forms (fields copied exactly from the public Paperform pages, fetched 2026-12-15)
| New page | Old Paperform | Button | Fields (label - type - required) |
|---|---|---|---|
| `/contact.html` | josh-painter-contact-us | Schedule a Call | Which of the following applies to you? - checkboxes (Buying a Home / Selling a Home / Need Financing) - yes; Are there any specifics you'd like to share about your situation? - long text - yes; First Name - yes; Last Name - yes; Email - yes; Phone (US) - yes |
| `/mortgage-quote.html` | get-free-mortgage-quote-impact-lending | Submit | Are you buying, refinancing, or both? - checkboxes (Buying / Refinancing / Both, Refinancing & Buying) - yes; First Name; Last Name; Email; Phone - all yes |
| `/home-value.html` | josh-painter-home-value | Get Estimate | Enter your full address (help text "Please include your City and Province.") - yes; What is the condition of your home? - one of (Needs nothing / Needs a little work / Needs significant work / Tear down); What type of property is this? - one of (Single-family home / Condominium / Townhouse / Vacant lot / Mobile home / Other: free text); Roughly, when was your home built? - one of (2000 or later / 1990s / 1980s / 1970s / 1960s / Before 1960); Are you currently working with a real estate agent? - Yes/No; Email (placeholder "Where should we send your estimate?"); First Name; Last Name; Phone - all required |
| `/join-our-team.html` | josh-painter-join-our-team | Join Our Team | Email; Full Name; Phone - all required |
| `/thank-you.html` | confirmation screen | | "Success!" / "You'll get an email with next steps shortly." (same text on all four Paperform forms) |

Every form ends with: "Upon your submission, you agree to our Privacy Policy and that we may contact you." (link: https://www.impactca.com/privacy-policy/).
Behaviour kept from Paperform: each question appears after the previous one is answered (without JavaScript everything shows at once). The page chrome is the site's own header/footer.
All definitions live in `data/forms.json` (generated once by `tools/bootstrap_forms.py`; edit that file to change a field, then rebuild).

Links: at build time every Paperform URL in every page (including post bodies and the feed) is rewritten to the new page (`LINK_MAP` in `tools/forms.py`), so existing buttons keep working and new posts that still paste a Paperform link get fixed automatically.
Form pages are `noindex, follow` and are not in sitemap.xml (they are tools, not content).

## Things to know / decide
* The Join Our Team Paperform's privacy link pointed at *successwithmarcus.com*, apparently a copy/paste leftover. The new form uses the Impact privacy policy like the other three.
* The home-value help text says "City and Province" (copied exactly). For a California-only form "City and State" is probably better.
* The site's own `/privacy-policy` and `/terms-and-conditions` pages are still a generic template ("ABC LIMITED"); the forms link to impactca.com's real policy instead. Worth replacing the site's copies.
* Banner image on the forms is Josh's own image from Paperform, re-hosted at `/uploads/impact-form-banner.webp`.

## Where submissions go (FormSubmit)

GitHub Pages cannot run a form backend. Every form is a plain HTML `POST` (the page script in `src/static/js/forms.js` only reveals questions and checks required fields; it does not `fetch`). Both build targets post to the same inbox.

`data/config.json`:

| Key | preview | production |
|---|---|---|
| `form_endpoint` | `https://formsubmit.co/jpainter78@gmail.com` | `https://formsubmit.co/jpainter78@gmail.com` |
| `thank_you_url` (`_next`) | `https://jpainter78-blip.github.io/thank-you.html` | `https://joshpaintersold.com/thank-you.html` |

`form_subject` is `New website lead - joshpaintersold.com`. Each form appends its page title, for example `New website lead - joshpaintersold.com — Contact Us`.

Hidden fields written into every form by `tools/forms.py`:

| Field | Value |
|---|---|
| `_subject` | subject above |
| `_template` | `table` (FormSubmit emails the answers as a table) |
| `_next` | the thank-you URL for that build target (absolute; FormSubmit requires a full URL) |
| `_honey` | empty FormSubmit honeypot (bots that fill it are dropped) |
| `form_id`, `page_url` | which form and which page, included in the email |
| `website` | extra empty honeypot (also used by the optional local preview handler) |

Override the endpoint for a single build with `FORM_ENDPOINT=https://formsubmit.co/jpainter78@gmail.com`. The AJAX URL (`https://formsubmit.co/ajax/jpainter78@gmail.com`) is not used, because the forms do not submit with JavaScript.

**First submission:** FormSubmit sends a one-time activation email to **jpainter78@gmail.com**. Until that link is clicked, submissions are not delivered. After activation, each lead arrives at that Gmail address and the visitor is redirected to the thank-you page. Submit one real test from each form after activating, then ignore or delete those test emails.

Spam: FormSubmit's `_honey` field, plus the empty `website` field. There is no Cloudflare Worker and no Resend account. `tools/worker/` is unused leftover from an earlier plan and is not part of the deploy.

### Local preview server
`tools/serve_preview.py` still accepts `POST /_forms/submit` and saves JSON under `form-submissions/` (gitignored). The built pages do not post there; they post to FormSubmit. To exercise the local handler, build with `FORM_ENDPOINT=/_forms/submit`.
