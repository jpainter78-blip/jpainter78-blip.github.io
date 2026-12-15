// Offline test: runs the Worker with fetch() stubbed. Makes no network calls.
import worker, { sierraPayload, assignTo } from "./forms-worker.js";
import assert from "node:assert";
const calls = [];
globalThis.fetch = async (u, o = {}) => {
  calls.push({ u: String(u), method: o.method || "GET", body: o.body ? JSON.parse(o.body) : null, headers: o.headers });
  if (String(u).includes("/leads/find")) return new Response(JSON.stringify({ success: true, data: { totalRecords: 0, leads: [] } }), { status: 200 });
  if (String(u).endsWith("/leads")) return new Response(JSON.stringify({ success: true, data: { leadId: 1 } }), { status: 200 });
  return new Response("{}", { status: 200 });
};
const env = { SIERRA_API_KEY: "TEST", RESEND_API_KEY: "TEST", NOTIFY_TO: "josh@example.com", MAIL_FROM: "f@example.com", ALLOWED_ORIGIN: "https://joshpaintersold.com", THANK_YOU_URL: "https://joshpaintersold.com/thank-you.html", SIERRA_ENABLED: "true", SIERRA_ASSIGN_AGENT_EMAIL: "josh@example.com", SIERRA_ASSIGN_AGENT_USER_ID: "234567" };
const post = (fields, headers = {}) => { const b = new URLSearchParams(); for (const [k, v] of fields) b.append(k, v); return new Request("https://w.example/submit", { method: "POST", body: b, headers: { "Content-Type": "application/x-www-form-urlencoded", ...headers } }); };
const base = [["form_id", "contact"], ["loaded_at", "1000"], ["website", ""], ["interest", "Selling a Home"], ["situation", "x"], ["first_name", "A"], ["last_name", "B"], ["email", "a@b.co"], ["phone", "9515550100"]];
let r = await worker.fetch(post(base, { Origin: "https://joshpaintersold.com" }), env);
assert.equal(r.status, 303); assert.equal(r.headers.get("Location"), env.THANK_YOU_URL);
const create = calls.find((c) => c.method === "POST" && c.u.endsWith("/leads")); assert.ok(create, "lead create call"); assert.equal(create.body.leadType, 2); assert.equal(create.body.email, "a@b.co"); assert.ok(create.body.password.length >= 16); assert.equal(create.headers["Sierra-ApiKey"], "TEST");
assert.deepEqual(create.body.assignTo, { agentUserId: 234567, agentUserEmail: "josh@example.com" }, "assignment from config");
assert.ok(calls.some((c) => c.u.includes("resend.com")), "email call");
calls.length = 0;
r = await worker.fetch(post([...base.filter((x) => x[0] !== "website"), ["website", "spam"]]), env); assert.equal(r.status, 303); assert.equal(calls.length, 0, "honeypot must not call APIs");
r = await worker.fetch(post(base.filter((x) => x[0] !== "email")), env); assert.equal(r.status, 400);
r = await worker.fetch(post(base, { Origin: "https://evil.example" }), env); assert.equal(r.status, 403);
// Join Our Team: email only, never Sierra
calls.length = 0;
r = await worker.fetch(post([["form_id", "join-our-team"], ["loaded_at", "1000"], ["website", ""], ["email", "a@b.co"], ["full_name", "A B"], ["phone", "9515550100"]]), env);
assert.equal(r.status, 303); assert.ok(calls.some((c) => c.u.includes("resend.com")), "join form emails Josh"); assert.ok(!calls.some((c) => c.u.includes("sierra")), "join form must NOT call Sierra");
// no assignment configured -> no assignTo (Sierra distribution rules apply)
assert.equal(assignTo({}), null);
console.log("worker offline tests: OK");
