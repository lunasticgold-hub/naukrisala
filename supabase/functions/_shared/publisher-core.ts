// Pure validation/sanitisation logic for the publisher Edge Function.
// No secrets, no network, no database: unit-testable with `node --test`.
export type Reason = { code: string; field: string; message: string };
export const reason = (code: string, field: string, message: string): Reason => ({ code, field, message });

export const KEY_TYPES: Record<string, string> = { nspub_: "crm", nsbld_: "builder" };
export function keyTypeFromPrefix(key: string): string | null {
  for (const [prefix, type] of Object.entries(KEY_TYPES)) if (key.startsWith(prefix)) return type;
  return null;
}
export function safeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}
export async function sha256Hex(text: string): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, "0")).join("");
}

// ---------- HTML sanitisation (strict allow-list) ----------
const ALLOWED_TAGS = new Set(["p","h2","h3","ul","ol","li","strong","em","a","table","thead","tbody","tr","th","td","blockquote","br","code","pre"]);
const DROP_WITH_CONTENT = new Set(["script","style","iframe","object","embed","form","noscript","svg","math","template","title","head"]);
function escAttr(v: string): string {
  return v.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
export function isSafeUrl(url: string): boolean {
  const u = url.trim();
  if (/^\/[a-z0-9\-_/]*$/i.test(u)) return true; // site-relative internal link
  try { const p = new URL(u); return p.protocol === "http:" || p.protocol === "https:"; }
  catch { return false; }
}
export function sanitizeHtml(html: string): string {
  let out = "";
  let dropDepth = 0;
  const tokenRe = /<!--[\s\S]*?-->|<\/?([a-zA-Z][a-zA-Z0-9-]*)((?:\s+[^<>]*?)?)\/?>|[^<]+|</g;
  let m: RegExpExecArray | null;
  while ((m = tokenRe.exec(html)) !== null) {
    const tok = m[0];
    if (tok.startsWith("<!--")) continue;
    if (!m[1]) { if (!dropDepth) out += tok; continue; }
    const tag = m[1].toLowerCase();
    const closing = tok.startsWith("</");
    if (DROP_WITH_CONTENT.has(tag)) {
      if (!closing && !tok.endsWith("/>")) dropDepth++;
      else if (closing && dropDepth) dropDepth--;
      continue;
    }
    if (dropDepth) continue;
    if (!ALLOWED_TAGS.has(tag)) continue; // strip tag, keep text
    if (closing) { if (tag !== "br") out += `</${tag}>`; continue; }
    if (tag === "br") { out += "<br>"; continue; }
    if (tag === "a") {
      const hrefMatch = (m[2] || "").match(/\bhref\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/i);
      const href = hrefMatch ? (hrefMatch[1] ?? hrefMatch[2] ?? hrefMatch[3] ?? "") : "";
      if (href && isSafeUrl(href)) {
        const rel = href.startsWith("/") ? "" : ' rel="noopener noreferrer"';
        out += `<a href="${escAttr(href.trim())}"${rel}>`;
      } else out += "<a>";
      continue;
    }
    out += `<${tag}>`;
  }
  return out.trim();
}
export function stripTags(html: string): string {
  return sanitizeHtml(html).replace(/<[^>]+>/g, " ")
    .replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/\s+/g, " ").trim();
}
const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9 ]+/g, " ").replace(/\s+/g, " ").trim();
function countOccurrences(hay: string, needle: string): number {
  if (!needle) return 0;
  let n = 0, i = 0;
  while ((i = hay.indexOf(needle, i)) !== -1) { n++; i += needle.length; }
  return n;
}

// ---------- Blog SEO refuse rules (PRD table) ----------
export type BlogInput = Record<string, any>;
export function validateBlog(b: BlogInput, existing: { title: string; slug: string }[],
  allowedLinks: string[]): { reasons: Reason[]; warnings: Reason[]; cleanHtml: string } {
  const reasons: Reason[] = [], warnings: Reason[] = [];
  const req = (field: string) => {
    if (b[field] === undefined || b[field] === null || String(b[field]).trim() === "")
      reasons.push(reason("field_required", field, `${field} is required.`));
  };
  ["crm_item_id","title","slug","meta_description","track","primary_keyword","excerpt",
   "image_hook","image_alt","body_html"].forEach(req);
  const title = String(b.title ?? ""), slug = String(b.slug ?? ""),
    desc = String(b.meta_description ?? ""), kw = norm(String(b.primary_keyword ?? ""));
  const cleanHtml = sanitizeHtml(String(b.body_html ?? ""));
  const text = stripTags(String(b.body_html ?? ""));
  const textNorm = norm(text);
  const first100 = norm(text.split(/\s+/).slice(0, 100).join(" "));
  const words = text ? text.split(/\s+/).length : 0;

  // Search intent + main keyword placement
  if (kw && !first100.includes(kw))
    reasons.push(reason("intent_not_answered_early", "body_html",
      "The first 100 words must answer the reader's question and use the main keyword naturally."));
  if (kw && !norm(title).includes(kw))
    reasons.push(reason("keyword_missing_title", "title", "The main keyword must be in the title."));
  if (kw && !norm(desc).includes(kw))
    reasons.push(reason("keyword_missing_description", "meta_description",
      "The main keyword must be in the description."));
  if (kw && !slug.replace(/-/g, " ").includes(kw))
    reasons.push(reason("keyword_missing_slug", "slug", "The main keyword must be in the web address."));
  const h2s = [...cleanHtml.matchAll(/<h2>([\s\S]*?)<\/h2>/gi)].map((x) => norm(stripTags(x[1])));
  if (kw && !h2s.some((h) => h.includes(kw)))
    reasons.push(reason("keyword_missing_h2", "body_html", "The main keyword must be in one H2 heading."));
  // Repetition
  const kwCount = countOccurrences(textNorm, kw);
  if (kw && words > 0 && kwCount / Math.max(words, 1) > 0.03)
    reasons.push(reason("keyword_repetition", "body_html",
      "The main keyword is repeated too often. Write naturally, not for ranking."));
  if (/(?:\b\w+\b(?:\s*,\s*\b\w+\b){5,})/.test(text) && kwCount > 4)
    reasons.push(reason("keyword_list", "body_html", "Repeated keyword lists are not allowed."));
  // Title / description (length = warn, repeat = refuse)
  if (title && (title.length < 50 || title.length > 60))
    warnings.push(reason("title_length", "title", "Title should usually be 50 to 60 characters."));
  if (desc && (desc.length < 140 || desc.length > 155))
    warnings.push(reason("description_length", "meta_description",
      "Description should usually be 140 to 155 characters."));
  const titleNorm = norm(title);
  if (existing.some((p) => norm(p.title) === titleNorm))
    reasons.push(reason("title_repeated", "title", "A live post already uses this title."));
  if (existing.some((p) => norm(p.title).includes(titleNorm) || titleNorm.includes(norm(p.title))))
    reasons.push(reason("similar_content", "title", "This is too close to a live post."));
  if (existing.some((p) => p.slug === slug))
    reasons.push(reason("slug_repeated", "slug", "A live post already uses this web address."));
  // Web address
  if (slug && !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug))
    reasons.push(reason("slug_format", "slug", "Web address must be lowercase words joined by hyphens."));
  if (/(?:19|20)\d{2}/.test(slug))
    reasons.push(reason("slug_has_date", "slug", "Web address must not contain a date."));
  // Headings: one H1 (the title), H2 then H3 in order, no H1 in body
  if (/<h1[\s>]/i.test(String(b.body_html ?? "")))
    reasons.push(reason("extra_h1", "body_html", "The article body must not contain an H1. The title is the H1."));
  const headingOrder = [...cleanHtml.matchAll(/<(h2|h3)>/gi)].map((x) => x[1].toLowerCase());
  if (headingOrder[0] === "h3" || h2s.length === 0)
    reasons.push(reason("heading_order", "body_html", "Use H2 headings first, then H3 under them."));
  // Length warn
  if (words && (words < 900 || words > 1600))
    warnings.push(reason("length", "body_html", "Articles are usually 900 to 1,600 words."));
  // Original value
  if (!/<table>/i.test(cleanHtml) && !/checklist|for example|worked example|step 1/i.test(text))
    reasons.push(reason("original_value_missing", "body_html",
      "Add one worked example, checklist or table."));
  // Internal links
  const links: string[] = Array.isArray(b.internal_links) ? b.internal_links.map(String) : [];
  if (links.length < 3 || links.length > 5)
    reasons.push(reason("internal_links_count", "internal_links", "Add 3 to 5 internal links."));
  for (const l of links)
    if (!allowedLinks.includes(l))
      reasons.push(reason("internal_link_not_allowed", "internal_links",
        `Internal link ${l} is not in the allowed list from /context.`));
  // Sources for numbers, rules, dates
  const sources = Array.isArray(b.sources) ? b.sources : [];
  const hasClaim = /\b\d[\d,]*\s*(%|lpa|rupees?|₹|days?|months?|years?)\b|\b(19|20)\d{2}\b|\b(section|regulation|law|penalty|tax)\b/i.test(text);
  if (hasClaim && sources.length === 0)
    reasons.push(reason("source_missing", "sources",
      "A number, rule or date in the article has no opened official source."));
  sources.forEach((s: any, i: number) => {
    if (!s || !isSafeUrl(String(s.url ?? "")) || !String(s.url).startsWith("https://"))
      reasons.push(reason("source_url_invalid", `sources[${i}].url`, "Each source needs a working https link."));
    if (!s || !s.opened_at || Number.isNaN(Date.parse(String(s.opened_at))))
      reasons.push(reason("source_not_opened", `sources[${i}].opened_at`,
        "Each source must record when it was opened."));
    if (!s || !String(s.claim ?? "").trim())
      reasons.push(reason("source_claim_missing", `sources[${i}].claim`,
        "Each source must say which claim it supports."));
  });
  // Image / structured data / technical (builder renders; inputs must exist)
  if (b.image_hook && (String(b.image_hook).trim().split(/\s+/).length < 3 ||
      String(b.image_hook).trim().split(/\s+/).length > 7))
    reasons.push(reason("image_hook_length", "image_hook", "Image hook should be 3 to 7 words."));
  if (b.ai_assisted !== true)
    reasons.push(reason("ai_disclosure_missing", "ai_assisted",
      "The post must honestly say it was written with AI help."));
  const ap = b.approval || {};
  if (!["admin", "automatic"].includes(String(ap.mode)) || !ap.version || !ap.approved_at ||
      Number.isNaN(Date.parse(String(ap.approved_at))))
    reasons.push(reason("approval_missing", "approval",
      "Approval mode, version and time are required before publishing."));
  // Style
  if (/—|–/.test(title + " " + text))
    reasons.push(reason("em_dash", "body_html", "Do not use em dashes. Use commas or full stops."));
  if (/\b(guaranteed job|100% placement|assured salary|job guarantee)\b/i.test(text))
    reasons.push(reason("job_promise", "body_html", "Never promise a job, salary or placement."));
  // Related keywords warn
  const rel = Array.isArray(b.related_keywords) ? b.related_keywords : [];
  if (rel.length < 3 || rel.length > 6)
    warnings.push(reason("related_keywords_count", "related_keywords",
      "Use 3 to 6 related keywords, once or twice each."));
  return { reasons, warnings, cleanHtml };
}

// ---------- Placement validation ----------
export function validatePlacement(p: Record<string, any>): Reason[] {
  const reasons: Reason[] = [];
  const name = String(p.name ?? "").trim(), review = String(p.review ?? "").trim();
  if (!name) reasons.push(reason("name_missing", "name", "Student name is required."));
  if (!review) reasons.push(reason("review_missing", "review", "Student review is required."));
  if (!String(p.media_id ?? "").trim())
    reasons.push(reason("photo_missing", "media_id", "Student photo is required. Upload it with POST /media first."));
  const c = p.confirmation || {};
  if (!String(c.batch_id ?? "").trim() || !c.confirmed_at ||
      Number.isNaN(Date.parse(String(c.confirmed_at))))
    reasons.push(reason("confirmation_missing", "confirmation",
      "Batch confirmation (batch_id and confirmed_at) is required. The tick must be saved before posting."));
  if (/\b(placeholder|sample|dummy|test student)\b/i.test(name + " " + review))
    reasons.push(reason("placeholder_entry", "name",
      "Placeholder, sample or dummy entries cannot be posted."));
  return reasons;
}

// ---------- Route permissions ----------
export const ROUTES: { method: string; pattern: RegExp; keyType: string; name: string }[] = [
  { method: "GET", pattern: /^\/health$/, keyType: "either", name: "health" },
  { method: "GET", pattern: /^\/context$/, keyType: "crm", name: "context" },
  { method: "POST", pattern: /^\/media$/, keyType: "crm", name: "media" },
  { method: "POST", pattern: /^\/blogs$/, keyType: "crm", name: "blogs" },
  { method: "POST", pattern: /^\/placements$/, keyType: "crm", name: "placements" },
  { method: "GET", pattern: /^\/items\/([0-9a-f-]{36})$/i, keyType: "crm", name: "item" },
  { method: "POST", pattern: /^\/items\/([0-9a-f-]{36})\/unpublish$/i, keyType: "crm", name: "unpublish" },
  { method: "GET", pattern: /^\/builds\/next$/, keyType: "builder", name: "build_next" },
  { method: "POST", pattern: /^\/builds\/([0-9a-f-]{36})\/result$/i, keyType: "builder", name: "build_result" },
];
export function matchRoute(method: string, path: string) {
  for (const r of ROUTES) {
    const m = path.match(r.pattern);
    if (m && r.method === method) return { ...r, id: m[1] || null };
  }
  return null;
}
