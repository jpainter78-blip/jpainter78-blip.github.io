// Reference Cloudflare Worker for the on-site forms (NOT deployed; see tools/FORMS.md).
// Receives the HTML form POST from joshpaintersold.com, validates it, emails Josh, creates/updates the lead in Sierra
// Interactive, then 303-redirects the visitor to the thank-you page.
//
// Secrets / vars (wrangler secret put ... / wrangler.toml [vars]):
//   SIERRA_API_KEY   secret  Sierra "Sierra-ApiKey" (Sierra: gear icon > Integrations > API; see FORMS.md)
//   RESEND_API_KEY   secret  email provider key (Resend assumed; swap sendEmail() for another provider)
//   NOTIFY_TO        var     address that receives every submission (Josh)
//   MAIL_FROM        var     verified sender, e.g. "Website Forms <forms@joshpaintersold.com>"
//   ALLOWED_ORIGIN   var     https://joshpaintersold.com
//   THANK_YOU_URL    var     https://joshpaintersold.com/thank-you.html
//   SIERRA_ENABLED   var     "true" to call Sierra; anything else = email only (useful while testing)
//   Lead assignment in Sierra (all optional, any combination; Sierra tries them in this order:
//   agentSiteId -> agentUserId -> agentUserEmail; if none match or none are set, Sierra's distribution rules apply):
//   SIERRA_ASSIGN_AGENT_SITE_ID  var  numeric Agent-Site id
//   SIERRA_ASSIGN_AGENT_USER_ID  var  numeric agent (user) id
//   SIERRA_ASSIGN_AGENT_EMAIL    var  the agent's email exactly as stored in Sierra
// Routing per form comes from forms-config.json ("routing": {"email": true, "sierra": true|false}); Josh's decision:
//   Join Our Team = email only; contact / mortgage-quote / home-value = email + Sierra.
import FORMS from "./forms-config.json" with { type: "json" };

const SIERRA = "https://api.sierrainteractivedev.com";
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/;

export function validate(form, get, getAll) {
  const clean = {}, errs = [];
  for (const f of form.fields) {
    let vals = getAll(f.name).map((v) => String(v).trim()).filter(Boolean);
    if (f.type === "checkbox" || f.type === "radio") {
      const ok = new Set([...(f.options || []), ...(f.allow_other ? ["__other__"] : [])]);
      if (vals.some((v) => !ok.has(v))) { errs.push(f.label + ": invalid choice"); continue; }
      if (f.type === "radio" && vals.length > 1) { errs.push(f.label + ": choose one"); continue; }
      if (vals.includes("__other__")) {
        const other = String(get(f.name + "_other") || "").trim().slice(0, 200);
        vals = vals.filter((v) => v !== "__other__"); if (other) vals.push(other); else { errs.push(f.label + ": specify Other"); continue; }
      }
      if (f.required && !vals.length) { errs.push(f.label + " is required"); continue; }
      clean[f.name] = f.type === "checkbox" ? vals : (vals[0] || "");
    } else {
      const s = (vals[0] || "").slice(0, 3000);
      if (f.required && !s) { errs.push(f.label + " is required"); continue; }
      if (s && f.type === "email" && !EMAIL_RE.test(s)) { errs.push(f.label + " is not a valid email"); continue; }
      if (s && f.type === "tel" && !(s.replace(/\D/g, "").length >= 10 && s.replace(/\D/g, "").length <= 15)) { errs.push(f.label + " is not a valid phone"); continue; }
      clean[f.name] = s;
    }
  }
  return { clean, errs };
}

// ---- mapping of answers -> Sierra lead -------------------------------------------------------------------------
export function leadType(formId, d) {
  if (formId === "home-value") return 2;                                   // seller
  if (formId === "contact") { const i = d.interest || []; const b = i.includes("Buying a Home") || i.includes("Need Financing"), s = i.includes("Selling a Home"); return b && s ? 3 : s ? 2 : 1; }
  return 1;                                                                // quote form: buyer/refi (Sierra's default is Buyer)
}
export function noteText(form, d) {
  return "Website form: " + form.title + " (joshpaintersold.com)\n" + form.fields.map((f) => {
    const v = d[f.name]; return f.label + ": " + (Array.isArray(v) ? v.join(", ") : v || "");
  }).join("\n");
}
export function assignTo(env) {
  const a = {};
  if (env.SIERRA_ASSIGN_AGENT_SITE_ID) a.agentSiteId = Number(env.SIERRA_ASSIGN_AGENT_SITE_ID);
  if (env.SIERRA_ASSIGN_AGENT_USER_ID) a.agentUserId = Number(env.SIERRA_ASSIGN_AGENT_USER_ID);
  if (env.SIERRA_ASSIGN_AGENT_EMAIL) a.agentUserEmail = String(env.SIERRA_ASSIGN_AGENT_EMAIL);
  return Object.keys(a).length ? a : null;
}
export function sierraPayload(form, d, env) {
  const [first, ...rest] = (d.full_name ? String(d.full_name).split(" ") : [d.first_name || ""]);
  const pw = Array.from(crypto.getRandomValues(new Uint8Array(18)), (b) => "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"[b % 54]).join("");
  const body = {
    firstName: first, lastName: d.last_name || rest.join(" "), email: d.email, phone: d.phone,
    password: pw,                                  // required by POST /leads; random, never shown to the lead
    sendRegistrationEmail: false, leadType: leadType(form.id, d), sourceType: "SierraApi",
    source: "joshpaintersold.com - " + form.title, note: noteText(form, d), shortSummary: form.title,
    tags: ["Website Form", form.title],
  };
  if (d.address) body.streetAddress = d.address;
  const a = assignTo(env); if (a) body.assignTo = a;
  return body;
}
async function sierra(env, form, d) {
  const h = { "Content-Type": "application/json", "Sierra-ApiKey": env.SIERRA_API_KEY, "Sierra-OriginatingSystemName": "joshpaintersold-forms" };
  // POST /leads: duplicate-email behaviour is not described in the docs we read, so look the lead up first.
  const found = await fetch(SIERRA + "/leads/find?leadStatus=AllExceptDeleted&email=" + encodeURIComponent(d.email), { headers: h });
  const fj = await found.json().catch(() => ({}));
  const existing = fj && fj.success && fj.data && fj.data.leads && fj.data.leads[0];
  if (existing) {   // add the new inquiry as a note on the existing lead (agent is notified)
    const id = existing.id || existing.leadId || encodeURIComponent(d.email);
    const r = await fetch(SIERRA + "/leads/" + id + "/note", { method: "POST", headers: h, body: JSON.stringify({ message: noteText(form, d), shouldNotify: true }) });
    if (!r.ok) throw new Error("Sierra note failed " + r.status);
    return "note-added";
  }
  const r = await fetch(SIERRA + "/leads", { method: "POST", headers: h, body: JSON.stringify(sierraPayload(form, d, env)) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || !j.success) throw new Error("Sierra create failed " + r.status + " " + (j.errorMessage || ""));
  return "created:" + (j.data && j.data.leadId);
}
async function sendEmail(env, form, d) {
  const text = noteText(form, d) + "\n\nReply to this email to reach the lead directly.";
  const r = await fetch("https://api.resend.com/emails", {
    method: "POST", headers: { Authorization: "Bearer " + env.RESEND_API_KEY, "Content-Type": "application/json" },
    body: JSON.stringify({ from: env.MAIL_FROM, to: [env.NOTIFY_TO], reply_to: d.email, subject: "New website lead: " + form.title + " - " + (d.full_name || ((d.first_name || "") + " " + (d.last_name || ""))), text }),
  });
  if (!r.ok) throw new Error("email failed " + r.status);
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname !== "/submit" || req.method !== "POST") return new Response("Not found", { status: 404 });
    const origin = req.headers.get("Origin") || "";
    if (origin && origin !== env.ALLOWED_ORIGIN) return new Response("Forbidden", { status: 403 });
    if (Number(req.headers.get("Content-Length") || 0) > 65536) return new Response("Too large", { status: 413 });
    const fd = await req.formData();
    const get = (k) => (fd.get(k) == null ? "" : String(fd.get(k))), getAll = (k) => fd.getAll(k).map(String);
    const form = FORMS.find((f) => f.id === get("form_id"));
    if (!form) return new Response("Unknown form", { status: 400 });
    const thanks = () => Response.redirect(env.THANK_YOU_URL, 303);
    if (get("website").trim()) return thanks();                                   // honeypot filled: pretend success
    const t = Number(get("loaded_at")); if (t && Date.now() - t < 1500) return thanks();   // faster than a human
    const { clean, errs } = validate(form, get, getAll);
    if (errs.length) return new Response("Please go back and fix: " + errs.join("; "), { status: 400 });
    const jobs = [sendEmail(env, form, clean)];
    if (env.SIERRA_ENABLED === "true" && form.routing && form.routing.sierra) jobs.push(sierra(env, form, clean));   // join-our-team: email only
    const res = await Promise.allSettled(jobs);
    res.filter((r) => r.status === "rejected").forEach((r) => console.error("form job failed:", String(r.reason)));
    if (res.every((r) => r.status === "rejected")) return new Response("Sorry, something went wrong. Please call 951-265-3524.", { status: 502 });
    return thanks();
  },
};
