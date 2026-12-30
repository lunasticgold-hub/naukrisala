// Local tests for publisher core logic. Run: node --test tests/
// Covers brief tests 4,5,6(route),8,9,10,11,12 at logic level.
// Database/live tests (1,2,3,7,13,14,15,16) need a Supabase project:
// see REPORT.md, marked Not run there.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  keyTypeFromPrefix, matchRoute, sanitizeHtml, validateBlog, validatePlacement,
} from "../supabase/functions/_shared/publisher-core.ts";

const goodBlog = () => {
  const kw = "kyc documents list";
  const filler = Array.from({ length: 60 }, (_, i) =>
    `<p>Paragraph ${i} explains bank checks in simple words for freshers who want clear steps and honest guidance about forms, proofs and branch visits in India today.</p>`).join("");
  return {
    crm_item_id: "b_1", title: "KYC Documents List: What Banks Check and Why",
    slug: "kyc-documents-list-what-banks-check",
    meta_description: "KYC documents list explained in simple words: what banks check, why they ask, and how freshers can keep every proof ready before opening an account.",
    track: "AML & KYC", primary_keyword: kw,
    related_keywords: ["kyc proof", "bank account documents", "identity proof"],
    excerpt: "What banks check and why.", image_hook: "What banks really check",
    image_alt: "Checklist of KYC documents on a desk",
    body_html: `<p>The ${kw} is short: identity proof, address proof and a photo. Banks check these to know who you are.</p>
      <h2>Using the ${kw} at a branch</h2>${filler}
      <h2>Checklist</h2><ul><li>Identity proof</li><li>Address proof</li></ul>
      <p>For example, imagine a fresher carrying every proof in one folder.</p>`,
    internal_links: ["/course-aml-kyc", "/jobs", "/courses"],
    sources: [], ai_assisted: true,
    approval: { mode: "admin", version: 1, approved_at: "2026-12-26T12:00:00Z" },
  };
};
const allowed = ["/course-aml-kyc", "/jobs", "/courses"];

test("key prefixes map to types; unknown rejected", () => {
  assert.equal(keyTypeFromPrefix("nspub_abc"), "crm");
  assert.equal(keyTypeFromPrefix("nsbld_abc"), "builder");
  assert.equal(keyTypeFromPrefix("nope_abc"), null);
});
test("CRM key cannot use builder calls and vice versa (route table)", () => {
  assert.equal(matchRoute("GET", "/builds/next").keyType, "builder");
  assert.equal(matchRoute("POST", "/blogs").keyType, "crm");
  assert.equal(matchRoute("POST", "/placements").keyType, "crm");
});
test("leads/payments calls do not exist for publisher keys", () => {
  assert.equal(matchRoute("GET", "/leads"), null);
  assert.equal(matchRoute("GET", "/payments"), null);
  assert.equal(matchRoute("GET", "/ns_leads"), null);
});
test("script, frames, styles, event handlers removed", () => {
  const out = sanitizeHtml(
    `<p onclick="x()">Hi</p><script>alert(1)</script><iframe src="https://x"></iframe>` +
    `<style>p{}</style><a href="javascript:alert(1)">bad</a>` +
    `<a href="https://example.com" onclick="y()">good</a><img src=x onerror=alert(1)>`);
  assert.ok(!/script|iframe|style|onclick|onerror|javascript:/i.test(out), out);
  assert.ok(out.includes('href="https://example.com"'));
});
test("good blog passes refuse rules", () => {
  const { reasons } = validateBlog(goodBlog(), [], allowed);
  assert.deepEqual(reasons, []);
});
test("blog refusals return all reasons with code/field/message", () => {
  const b = goodBlog();
  b.title = "Short"; b.slug = "Bad Slug 2026"; b.internal_links = ["/nope"];
  b.body_html = "<h1>X</h1><p>Guaranteed job — apply now. Salary is 500000 rupees.</p>";
  const { reasons } = validateBlog(b, [{ title: "Short", slug: "x" }], allowed);
  assert.ok(reasons.length >= 5, JSON.stringify(reasons));
  for (const r of reasons) assert.ok(r.code && r.field !== undefined && r.message);
});
test("number without source refused; with opened source passes that rule", () => {
  const b = goodBlog();
  b.body_html += "<p>The rule changed in 2024.</p>";
  assert.ok(validateBlog(b, [], allowed).reasons.some((r) => r.code === "source_missing"));
  b.sources = [{ claim: "Rule changed in 2024", url: "https://rbi.org.in",
    opened_at: "2026-12-26T10:00:00Z" }];
  assert.ok(!validateBlog(b, [], allowed).reasons.some((r) => r.code === "source_missing"));
});
test("placement mandatory: name, review, photo, confirmation", () => {
  const base = { name: "Asha", review: "Great course.", media_id: "m1",
    confirmation: { batch_id: "pb_1", confirmed_at: "2026-12-26T12:00:00Z" } };
  assert.deepEqual(validatePlacement(base), []);
  assert.ok(validatePlacement({ ...base, confirmation: null })
    .some((r) => r.code === "confirmation_missing"));
  assert.ok(validatePlacement({ ...base, media_id: "" })
    .some((r) => r.code === "photo_missing"));
  assert.ok(validatePlacement({ ...base, review: "" })
    .some((r) => r.code === "review_missing"));
  assert.ok(validatePlacement({ ...base, name: "Placeholder student" })
    .some((r) => r.code === "placeholder_entry"));
  // Optional course/role/company may be null.
  assert.deepEqual(validatePlacement({ ...base, course: null, role_after: null, company: null }), []);
});
