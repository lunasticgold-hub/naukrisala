// publisher — private Website Publisher API (Part 1).
// Own API-key authentication: deploy with verify_jwt = false (see
// supabase/config.toml and INSTALL.md). The key is checked here on every
// call: type, hash, expiry, cancellation and rate/usage limits.
// Never logs the key or the Authorization header. No CORS: server-to-server.
import { createClient } from "https://esm.sh/@supabase/supabase-js@2";
import {
  keyTypeFromPrefix, matchRoute, reason, safeEqual, sha256Hex,
  validateBlog, validatePlacement, type Reason,
} from "../_shared/publisher-core.ts";

const env = (n: string) => Deno.env.get(n) ?? "";
const flag = (n: string) => env(n).toLowerCase() === "true"; // default OFF
const sb = () => createClient(env("SUPABASE_URL"), env("SUPABASE_SERVICE_ROLE_KEY"),
  { auth: { persistSession: false } });

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
}
const refused = (reasons: Reason[], status = 422) =>
  json({ status: "refused", reasons }, status);
const err = (code: string, message: string, status: number) =>
  json({ status: "error", reasons: [reason(code, "", message)] }, status);

const TRACKS = ["AML & KYC","ServiceNow","Data Analyst","Software Testing (QA)",
  "Investment Banking Operations","STOM","SAP FICO","Power BI","Workday",
  "Full Stack Python","Full Stack Java","Data Science & AI",
  "Database & Business Intelligence",".NET","Web Development"];
const COURSE_LINKS = ["/course-aml-kyc","/course-servicenow","/course-data-analyst",
  "/course-qa-testing","/course-ib-operations","/course-stom","/course-sap-fico",
  "/course-power-bi","/course-workday","/course-full-stack-python",
  "/course-full-stack-java","/course-data-science-ai","/course-dbi",
  "/course-dotnet","/course-web-development","/jobs","/courses","/fees"];

let postsCache: { at: number; posts: { title: string; slug: string }[] } | null = null;
async function livePosts(): Promise<{ title: string; slug: string }[]> {
  if (postsCache && Date.now() - postsCache.at < 10 * 60_000) return postsCache.posts;
  const url = env("NS_POSTS_JS_URL") || "https://naukrisala.in/posts.js";
  const res = await fetch(url, { signal: AbortSignal.timeout(8000) });
  if (!res.ok) throw new Error("posts_fetch_failed");
  const text = await res.text();
  const posts: { title: string; slug: string }[] = [];
  for (const m of text.matchAll(/"title"\s*:\s*"([^"]+)"[\s\S]{0,400}?"slug"\s*:\s*"([^"]+)"/g))
    posts.push({ title: m[1], slug: m[2] });
  for (const m of text.matchAll(/"slug"\s*:\s*"([^"]+)"[\s\S]{0,400}?"title"\s*:\s*"([^"]+)"/g))
    if (!posts.some((p) => p.slug === m[1])) posts.push({ title: m[2], slug: m[1] });
  postsCache = { at: Date.now(), posts };
  return posts;
}

async function log(db: any, row: Record<string, unknown>) {
  try { await db.from("ns_publish_log").insert(row); } catch { /* log never breaks API */ }
}

Deno.serve(async (req: Request) => {
  const url = new URL(req.url);
  const path = url.pathname.replace(/^.*\/publisher/, "") || "/";
  const route = matchRoute(req.method, path);
  const db = sb();

  // --- API key check (every call) ---
  const auth = req.headers.get("Authorization") ?? "";
  const key = auth.startsWith("Bearer ") ? auth.slice(7).trim() : "";
  const claimedType = keyTypeFromPrefix(key);
  if (!key || !claimedType)
    return err("invalid_key", "A valid publisher API key is required.", 401);
  const hash = await sha256Hex(key);
  const { data: keyRow } = await db.from("ns_api_keys").select("*")
    .eq("key_hash", hash).maybeSingle();
  if (!keyRow || !safeEqual(String(keyRow.key_hash), hash) || keyRow.key_type !== claimedType)
    return err("invalid_key", "A valid publisher API key is required.", 401);
  if (keyRow.cancelled_at)
    return err("key_cancelled", "This API key has been cancelled.", 401);
  if (new Date(keyRow.expires_at).getTime() <= Date.now())
    return err("key_expired", "This API key has expired. Create a new one in the admin panel.", 401);

  // Rate + usage limits from the audit log.
  const now = Date.now();
  const { count: lastMinute } = await db.from("ns_publish_log")
    .select("id", { count: "exact", head: true }).eq("api_key_id", keyRow.id)
    .gte("created_at", new Date(now - 60_000).toISOString());
  const { count: today } = await db.from("ns_publish_log")
    .select("id", { count: "exact", head: true }).eq("api_key_id", keyRow.id)
    .gte("created_at", new Date(now - 86_400_000).toISOString());
  if ((lastMinute ?? 0) >= keyRow.rate_limit_per_minute ||
      (today ?? 0) >= keyRow.daily_limit)
    return err("rate_limited", "API limit reached. Wait and try again later.", 429);
  await db.from("ns_api_keys").update({ last_used_at: new Date().toISOString() })
    .eq("id", keyRow.id);

  if (!route) {
    await log(db, { api_key_id: keyRow.id, action: path, result: "refused",
      reasons: [reason("call_not_allowed", "", "This call does not exist for publisher keys.")] });
    return err("call_not_allowed",
      "This call is not available. Publisher keys can only publish; they cannot read leads, payments or other private data.", 403);
  }
  if (route.keyType !== "either" && route.keyType !== keyRow.key_type) {
    await log(db, { api_key_id: keyRow.id, action: route.name, result: "refused",
      reasons: [reason("wrong_key_type", "", "This key type cannot use this call.")] });
    return err("wrong_key_type", "This key type cannot use this call.", 403);
  }

  let body: Record<string, any> = {};
  if (req.method === "POST" && !(req.headers.get("content-type") ?? "").includes("multipart")) {
    try { body = await req.json(); } catch { return err("invalid_json", "Request body must be JSON.", 400); }
  }
  const requestId = String(body.request_id ?? url.searchParams.get("request_id") ?? "");
  const uuidRe = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

  // Duplicate protection: same request_id returns the first answer.
  if (req.method === "POST") {
    if (!uuidRe.test(requestId))
      return refused([reason("request_id_required", "request_id",
        "Every sending call needs a unique request_id (UUID).")], 400);
    const { data: prior } = await db.from("ns_publish_log")
      .select("result,reasons,item_id").eq("request_id", requestId).maybeSingle();
    if (prior) {
      const { data: item } = prior.item_id
        ? await db.from("ns_publish_items").select("*").eq("id", prior.item_id).maybeSingle()
        : { data: null };
      if (item?.response) return json({ ...item.response, duplicate: true });
      if (prior.result === "refused") return refused(prior.reasons as Reason[]);
      return json({ status: "duplicate", item_id: prior.item_id });
    }
  }
  const finish = async (action: string, result: string, reasons: Reason[],
    itemId: string | null, response: Response) => {
    await log(db, { request_id: uuidRe.test(requestId) ? requestId : null,
      api_key_id: keyRow.id, item_id: itemId, action, result, reasons });
    return response;
  };

  try {
    if (route.name === "health") {
      return finish("health", "ok", [], null, json({
        status: "ok", key_type: keyRow.key_type, last_four: keyRow.last_four,
        expires_at: keyRow.expires_at,
        blogs_enabled: flag("NS_BLOG_PUBLISHING_ENABLED"),
        placements_enabled: flag("NS_PLACEMENT_PUBLISHING_ENABLED"),
        limits: {
          per_minute_remaining: Math.max(0, keyRow.rate_limit_per_minute - (lastMinute ?? 0)),
          daily_remaining: Math.max(0, keyRow.daily_limit - (today ?? 0)),
        },
      }));
    }

    if (route.name === "context") {
      const posts = await livePosts();
      let facts: unknown = [];
      try { facts = JSON.parse(env("NS_APPROVED_COURSE_FACTS_JSON") || "[]"); } catch { facts = []; }
      return finish("context", "ok", [], null, json({
        status: "ok", tracks: TRACKS,
        live_posts: posts.map((p) => ({ title: p.title, slug: p.slug, url: `/blog/${p.slug}` })),
        allowed_internal_links: [...COURSE_LINKS, ...posts.map((p) => `/blog/${p.slug}`)],
        approved_course_facts: facts,
      }));
    }

    if (route.name === "media") {
      let bytes: Uint8Array, contentType = "", filename = "photo";
      if ((req.headers.get("content-type") ?? "").includes("multipart")) {
        const form = await req.formData();
        const file = form.get("file") as File | null;
        if (!file) return refused([reason("file_missing", "file", "Attach the photo file.")], 400);
        bytes = new Uint8Array(await file.arrayBuffer());
        contentType = file.type; filename = file.name || filename;
      } else {
        contentType = String(body.content_type ?? ""); filename = String(body.filename ?? filename);
        try { bytes = Uint8Array.from(atob(String(body.data_base64 ?? "")), (c) => c.charCodeAt(0)); }
        catch { return refused([reason("file_invalid", "data_base64", "Photo data could not be read.")], 400); }
      }
      const ext: Record<string, string> = { "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp" };
      if (!ext[contentType])
        return finish("media", "refused", [], null, refused([reason("photo_type", "file",
          "Photo must be JPG, PNG or WebP.")]));
      if (bytes.length === 0 || bytes.length > 5 * 1024 * 1024)
        return finish("media", "refused", [], null, refused([reason("photo_size", "file",
          "Photo must be under 5 MB.")]));
      const pathInBucket = `publisher/${crypto.randomUUID()}.${ext[contentType]}`;
      const { error: upErr } = await db.storage.from("site-photos")
        .upload(pathInBucket, bytes, { contentType, upsert: false });
      if (upErr) return err("upload_failed", "Photo upload failed. Try again.", 502);
      const publicUrl = `${env("SUPABASE_URL")}/storage/v1/object/public/site-photos/${pathInBucket}`;
      const response = { status: "uploaded", media_id: "", url: publicUrl };
      const { data: item, error } = await db.from("ns_publish_items").insert({
        request_id: requestId, crm_item_id: body.crm_item_id ?? null, item_type: "media",
        api_key_id: keyRow.id, status: "uploaded",
        payload: { path: pathInBucket, filename }, response,
      }).select("id").single();
      if (error) return err("save_failed", "Could not save the photo record.", 500);
      response.media_id = item.id;
      await db.from("ns_publish_items").update({ response }).eq("id", item.id);
      return finish("media", "ok", [], item.id, json(response, 201));
    }

    if (route.name === "blogs") {
      const posts = await livePosts().catch(() => null);
      if (!posts) return err("context_unavailable",
        "Live posts could not be checked, so nothing was published. Try again later.", 503);
      const allowed = [...COURSE_LINKS, ...posts.map((p) => `/blog/${p.slug}`)];
      const { reasons, warnings, cleanHtml } = validateBlog(body, posts, allowed);
      if (!flag("NS_BLOG_PUBLISHING_ENABLED"))
        reasons.unshift(reason("feature_disabled", "",
          "Blog publishing is switched off on the website. Nothing was published."));
      if (reasons.length)
        return finish("blogs", "refused", reasons, null, refused(reasons));
      const payload = { ...body, body_html: cleanHtml };
      delete payload.request_id;
      const response = { status: "approved", item_id: "", slug: body.slug,
        live_url: null, warnings };
      const { data: item, error } = await db.from("ns_publish_items").insert({
        request_id: requestId, crm_item_id: body.crm_item_id, item_type: "blog",
        api_key_id: keyRow.id, status: "approved", payload, response,
        external_id: body.slug,
      }).select("id").single();
      if (error) return err("save_failed", "Could not save the blog. It may already exist.", 409);
      response.item_id = item.id;
      await db.from("ns_publish_items").update({ response }).eq("id", item.id);
      return finish("blogs", "ok", [], item.id, json(response, 201));
    }

    if (route.name === "placements") {
      const reasons = validatePlacement(body);
      if (!flag("NS_PLACEMENT_PUBLISHING_ENABLED"))
        reasons.unshift(reason("feature_disabled", "",
          "Placement publishing is switched off on the website. Nothing was published."));
      let media: any = null;
      if (body.media_id && uuidRe.test(String(body.media_id))) {
        const { data } = await db.from("ns_publish_items").select("*")
          .eq("id", body.media_id).eq("item_type", "media").maybeSingle();
        media = data;
        if (!media) reasons.push(reason("photo_not_found", "media_id",
          "That photo was not uploaded through POST /media."));
        else if (media.api_key_id !== keyRow.id)
          reasons.push(reason("photo_not_owned", "media_id",
            "A key can only use photos it uploaded itself."));
      }
      if (reasons.length)
        return finish("placements", "refused", reasons, null, refused(reasons));
      const { data: dup } = await db.from("ns_placements").select("id")
        .eq("name", String(body.name).trim()).eq("quote", String(body.review).trim())
        .limit(1);
      if (dup?.length)
        return finish("placements", "refused", [], null, refused([reason(
          "already_posted", "name", "This student and review are already on the website.")]));
      const { data: minRow } = await db.from("ns_placements")
        .select("sort_order").order("sort_order", { ascending: true }).limit(1).maybeSingle();
      const { data: placed, error: pErr } = await db.from("ns_placements").insert({
        name: String(body.name).trim(), quote: String(body.review).trim(),
        photo_url: media.response.url, track: body.course ?? null,
        course: body.course ?? null, placed_text: body.role_after ?? null,
        company: body.company ?? null, published: true,
        sort_order: (minRow?.sort_order ?? 0) - 1,
      }).select("id").single();
      if (pErr) return err("save_failed", "Could not save the placement.", 500);
      const response = { status: "live", item_id: "", placement_id: placed.id,
        live_url: "https://naukrisala.in/track-record" };
      const { data: item, error } = await db.from("ns_publish_items").insert({
        request_id: requestId, crm_item_id: body.crm_item_id ?? null,
        item_type: "placement", api_key_id: keyRow.id, status: "live",
        payload: { name: body.name, course: body.course ?? null,
          role_after: body.role_after ?? null, company: body.company ?? null,
          media_id: body.media_id, confirmation: body.confirmation },
        response, live_url: response.live_url, external_id: String(placed.id),
      }).select("id").single();
      if (error) return err("save_failed", "Placement saved but its record failed. Check the admin panel.", 500);
      response.item_id = item.id;
      await db.from("ns_publish_items").update({ response }).eq("id", item.id);
      return finish("placements", "ok", [], item.id, json(response, 201));
    }

    if (route.name === "item" || route.name === "unpublish") {
      const { data: item } = await db.from("ns_publish_items").select("*")
        .eq("id", route.id).maybeSingle();
      if (!item) return err("not_found", "Item not found.", 404);
      if (item.api_key_id !== keyRow.id)
        return finish(route.name, "refused", [], item.id, err("not_owned",
          "A key can only see or change items it published itself.", 403));
      if (route.name === "item")
        return finish("item", "ok", [], item.id, json({
          status: item.status, item_id: item.id, item_type: item.item_type,
          live_url: item.live_url, crm_item_id: item.crm_item_id,
          created_at: item.created_at, updated_at: item.updated_at }));
      if (item.item_type === "placement" && item.external_id) {
        await db.from("ns_placements").update({ published: false })
          .eq("id", item.external_id);
        const { data: media } = await db.from("ns_publish_items").select("payload")
          .eq("id", item.payload?.media_id ?? "").maybeSingle();
        if (media?.payload?.path)
          await db.storage.from("site-photos").remove([media.payload.path]);
      }
      await db.from("ns_publish_items").update({
        status: "unpublished", live_url: null,
        unpublished_at: new Date().toISOString(), updated_at: new Date().toISOString(),
      }).eq("id", item.id);
      return finish("unpublish", "ok", [], item.id,
        json({ status: "unpublished", item_id: item.id }));
    }

    if (route.name === "build_next") {
      const { data: item } = await db.from("ns_publish_items").select("*")
        .eq("item_type", "blog").eq("status", "approved")
        .order("created_at", { ascending: true }).limit(1).maybeSingle();
      if (!item) return finish("build_next", "ok", [], null,
        json({ status: "empty", item: null }));
      await db.from("ns_publish_items").update({ status: "building",
        updated_at: new Date().toISOString() }).eq("id", item.id);
      return finish("build_next", "ok", [], item.id,
        json({ status: "ok", item: { id: item.id, ...item.payload } }));
    }

    if (route.name === "build_result") {
      const { data: item } = await db.from("ns_publish_items").select("*")
        .eq("id", route.id).eq("item_type", "blog").maybeSingle();
      if (!item) return err("not_found", "Blog item not found.", 404);
      const okBuild = body.status === "built" || body.status === "live";
      const liveUrl = okBuild ? `https://naukrisala.in/blog/${item.external_id}` : null;
      await db.from("ns_publish_items").update({
        status: okBuild ? "live" : "failed", live_url: liveUrl,
        payload: { ...item.payload, build_error: okBuild ? null : String(body.reason ?? "Build failed") },
        updated_at: new Date().toISOString(),
      }).eq("id", item.id);
      return finish("build_result", okBuild ? "ok" : "error", [], item.id,
        json({ status: okBuild ? "live" : "failed", item_id: item.id, live_url: liveUrl }));
    }
    return err("call_not_allowed", "This call is not available.", 403);
  } catch {
    return err("server_error", "Something went wrong. Nothing was published. Try again later.", 500);
  }
});
