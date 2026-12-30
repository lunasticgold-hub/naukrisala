/* NaukriSala Admin — vanilla JS + Supabase JS v2.
   The anon key below is public by design (safe behind RLS: anon gets nothing). */
const SUPABASE_URL = "https://ccibsfsnnyqdazomwrbw.supabase.co";
const SUPABASE_ANON_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImNjaWJzZnNubnlxZGF6b213cmJ3Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTQ4MzM3NzYsImV4cCI6MjExMDQwOTc3Nn0.bvVwkLeM6lIVLRfmjSeQ6qPY3SBo5mvMOVV7H1KAzvg";
const PAGES_TOTAL = 122;
const sb = window.supabase ? window.supabase.createClient(SUPABASE_URL, SUPABASE_ANON_KEY) : null;

const $ = (s) => document.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

/* Show/hide password: eye toggle on every password field. */
document.querySelectorAll('input[type="password"]').forEach((input) => {
  const wrap = document.createElement("span");
  wrap.className = "pw-wrap";
  input.parentNode.insertBefore(wrap, input);
  wrap.appendChild(input);
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "pw-toggle";
  btn.textContent = "Show";
  btn.setAttribute("aria-label", "Show password");
  btn.setAttribute("aria-pressed", "false");
  btn.addEventListener("click", () => {
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    btn.textContent = show ? "Hide" : "Show";
    btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
    btn.setAttribute("aria-pressed", String(show));
    input.focus();
  });
  wrap.appendChild(btn);
});

const state = { jobs: [], jobsMeta: {}, posts: [], flags: [], students: [], leads: [], drafts: [], placements: [] };
const loaded = { jobs: false, posts: false, flags: false, students: false, leads: false, drafts: false, placements: false };

/* ---------- edit site registry ----------
   mode: text = plain text node | frag = text between prefix/suffix markup |
   self = element's own text (outerHTML anchor) | child-strong = <strong> inside
   the element (outerHTML anchor) | html = innerHTML (keeps <strong>/<a> until
   edited) | segment = one " · "-separated part of a meta line.
   The worker only applies an edit when old_text matches exactly once in the
   file, so every anchor below was verified against the live files. */
const EDIT_REGISTRY = {
  "index.html": [
    { label: "Hero eyebrow", selector: ".hero-eyebrow", mode: "text" },
    { label: "Hero headline — first line", selector: ".hero-copy h1", mode: "frag", part: "firstText", prefix: "<h1>", suffix: "<br>" },
    { label: "Hero headline — second line", selector: ".hero-copy h1 em", mode: "frag", part: "self", prefix: "<em>", suffix: "</em></h1>" },
    { label: "Hero subtext", selector: ".hero-copy .lede", mode: "html", strongs: ["100% online", "₹15,000"] },
    { label: "Students placed", selector: ".proof-grid .pstat:nth-child(1)", mode: "child-strong" },
    { label: "Average package", selector: ".proof-grid .pstat:nth-child(2)", mode: "child-strong" },
    { label: "Highest package", selector: ".proof-grid .pstat:nth-child(3)", mode: "child-strong" },
    { label: "AI tools", selector: ".proof-grid .pstat:nth-child(4)", mode: "child-strong" },
    { label: "Live class", selector: ".proof-grid .pstat:nth-child(5)", mode: "child-strong" }
  ],
  "fees.html": [
    { label: "Headline — first line", selector: "h1.page-headline", mode: "frag", part: "firstText", prefix: "<h1 class=\"page-headline\">", suffix: " <em>" },
    { label: "Headline — second line", selector: "h1.page-headline em", mode: "frag", part: "self", prefix: "<em>", suffix: "</em></h1>" },
    { label: "Step 1 amount", selector: ".feeflow div.ff-step:nth-of-type(1) .ff-amt", mode: "self" },
    { label: "Step 1 description", selector: ".feeflow div.ff-step:nth-of-type(1) p:not(.ff-amt)", mode: "text" },
    { label: "Step 3 description (after placement)", selector: ".feeflow div.ff-step:nth-of-type(3) p:not(.ff-amt)", mode: "text" },
    { label: "Table — onboarding fee", selector: ".fee-table div.ft-row:nth-of-type(2)", mode: "child-strong" },
    { label: "Table — after offer", selector: ".fee-table div.ft-row:nth-of-type(4)", mode: "child-strong" },
    { label: "Table — if never placed", selector: ".fee-table div.ft-row:nth-of-type(5)", mode: "child-strong" }
  ],
  "course-aml-kyc.html": [
    { label: "Short description", selector: "h1.page-headline + .lede-sm", mode: "self" },
    { label: "Duration", selector: ".course-hero-meta", mode: "segment", index: 0 },
    { label: "Placement range", selector: ".course-hero-meta", mode: "segment", index: 2 }
  ],
  "course-servicenow.html": [
    { label: "Short description", selector: "h1.page-headline + .lede-sm", mode: "self" },
    { label: "Duration", selector: ".course-hero-meta", mode: "segment", index: 0 },
    { label: "Placement range", selector: ".course-hero-meta", mode: "segment", index: 2 }
  ],
  "course-data-science-ai.html": [
    { label: "Short description", selector: "h1.page-headline + .lede-sm", mode: "self" },
    { label: "Duration", selector: ".course-hero-meta", mode: "segment", index: 0 },
    { label: "Placement range", selector: ".course-hero-meta", mode: "segment", index: 2 }
  ],
  "course-stom.html": [
    { label: "Short description", selector: "h1.page-headline + .lede-sm", mode: "self" },
    { label: "Duration", selector: ".course-hero-meta", mode: "segment", index: 0 },
    { label: "Placement range", selector: ".course-hero-meta", mode: "segment", index: 2 }
  ],
  "course-full-stack-python.html": [
    { label: "Short description", selector: "h1.page-headline + .lede-sm", mode: "self" }
  ],
  "track-record.html": [
    { label: "Students placed", selector: ".proof-grid .pstat:nth-child(1)", mode: "child-strong" },
    { label: "Enrolments", selector: ".proof-grid .pstat:nth-child(2)", mode: "child-strong" },
    { label: "Hiring partners", selector: ".proof-grid .pstat:nth-child(3)", mode: "child-strong" },
    { label: "Industry trainers", selector: ".proof-grid .pstat:nth-child(4)", mode: "child-strong" },
    { label: "AI tools", selector: ".proof-grid .pstat:nth-child(5)", mode: "child-strong" },
    { label: "Average package", selector: ".proof-grid .pstat:nth-child(6)", mode: "child-strong" },
    { label: "Median package", selector: ".proof-grid .pstat:nth-child(7)", mode: "child-strong" },
    { label: "Placement rate", selector: ".proof-grid .pstat:nth-child(8)", mode: "child-strong" }
  ],
  "faq.html": [
    { label: "FAQ 1 — How does pay from your salary work?", selector: ".faq-item:nth-child(1) .faq-a p", mode: "html", warnLink: true },
    { label: "FAQ 2 — What if I'm not placed?", selector: ".faq-item:nth-child(2) .faq-a p", mode: "html" },
    { label: "FAQ 3 — Is NaukriSala fully online?", selector: ".faq-item:nth-child(3) .faq-a p", mode: "html", warnLink: true },
    { label: "FAQ 4 — Do I need a coding or IT background?", selector: ".faq-item:nth-child(4) .faq-a p", mode: "html" },
    { label: "FAQ 5 — Are classes live or recorded?", selector: ".faq-item:nth-child(5) .faq-a p", mode: "html" },
    { label: "FAQ 6 — When do demo classes start?", selector: ".faq-item:nth-child(6) .faq-a p", mode: "html", warnLink: true },
    { label: "FAQ 7 — Is the ₹15,000 refundable?", selector: ".faq-item:nth-child(7) .faq-a p", mode: "html" },
    { label: "FAQ 8 — How long is the programme?", selector: ".faq-item:nth-child(8) .faq-a p", mode: "html" },
    { label: "FAQ 9 — How long is each class?", selector: ".faq-item:nth-child(9) .faq-a p", mode: "html" },
    { label: "FAQ 10 — What if I miss a class?", selector: ".faq-item:nth-child(10) .faq-a p", mode: "html" },
    { label: "FAQ 11 — Will you arrange interviews for me?", selector: ".faq-item:nth-child(11) .faq-a p", mode: "html" },
    { label: "FAQ 12 — Will you make my resume and profiles?", selector: ".faq-item:nth-child(12) .faq-a p", mode: "html" },
    { label: "FAQ 13 — What package can I expect?", selector: ".faq-item:nth-child(13) .faq-a p", mode: "html" },
    { label: "FAQ 14 — What is the placement rate?", selector: ".faq-item:nth-child(14) .faq-a p", mode: "html" },
    { label: "FAQ 15 — What do I need to join?", selector: ".faq-item:nth-child(15) .faq-a p", mode: "html" }
  ],
  "how-it-works.html": [
    { label: "Step 1 — Free demo", selector: ".steps .step:nth-child(1) p", mode: "html", strongs: ["7–11 Jan"] },
    { label: "Step 2 — Enroll", selector: ".steps .step:nth-child(2) p", mode: "html" },
    { label: "Step 3 — Learn live", selector: ".steps .step:nth-child(3) p", mode: "html" },
    { label: "Step 4 — Build", selector: ".steps .step:nth-child(4) p", mode: "html" },
    { label: "Step 5 — Get placed", selector: ".steps .step:nth-child(5) p", mode: "html" },
    { label: "Step 6 — Pay from salary", selector: ".steps .step:nth-child(6) p", mode: "html" }
  ]
};

/* ---------- auth ---------- */
async function init() {
  if (!sb) {
    $("#loginErr").hidden = false;
    $("#loginErr").textContent = "Could not load the sign-in service. Check your connection and reload.";
    return;
  }
  const { data: { session } } = await sb.auth.getSession();
  const hash = window.location.hash || "";
  // Invite landing (brand-new account, no password yet): the user must set
  // a password now or they cannot log back in later.
  if (hash.includes("type=invite")) {
    $("#setPassBox").hidden = false;
    return;
  }
  // Recovery landing (existing account): the link already signed the user
  // in, so go straight to the app — do NOT trap an authenticated user on
  // the login view. The set-password form is only needed when there is no
  // session yet; password changes inside the app use the Password button.
  if (hash.includes("access_token")) {
    if (session) {
      history.replaceState(null, "", window.location.pathname);
      showApp(session.user);
      return;
    }
    $("#setPassBox").hidden = false;
    return;
  }
  if (session) {
    history.replaceState(null, "", window.location.pathname);
    showApp(session.user);
  }
}

function showApp(user) {
  $("#view-login").hidden = true;
  $("#view-app").hidden = false;
  window.scrollTo(0, 0);
  $("#headUser").textContent = user.email || "";
  loadOverview();
}

$("#loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const err = $("#loginErr");
  err.hidden = true;
  const { data, error } = await sb.auth.signInWithPassword({
    email: $("#loginEmail").value.trim(),
    password: $("#loginPass").value,
  });
  if (error) { err.hidden = false; err.textContent = error.message; return; }
  showApp(data.user);
});

$("#setPassForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const err = $("#setPassErr");
  err.hidden = true;
  const p1 = $("#setPass1").value, p2 = $("#setPass2").value;
  if (p1 !== p2) { err.hidden = false; err.textContent = "Passwords do not match."; return; }
  const { data, error } = await sb.auth.updateUser({ password: p1 });
  if (error) { err.hidden = false; err.textContent = error.message; return; }
  history.replaceState(null, "", window.location.pathname);
  showApp(data.user);
});

$("#logoutBtn").addEventListener("click", async () => {
  await sb.auth.signOut();
  window.location.reload();
});

$("#changePassBtn").addEventListener("click", () => {
  $("#passBox").hidden = !$("#passBox").hidden;
});
$("#passForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const p1 = $("#newPass1").value, p2 = $("#newPass2").value;
  const msg = $("#passMsg");
  msg.hidden = true;
  if (p1 !== p2) { msg.hidden = false; msg.textContent = "Passwords do not match."; return; }
  const { error } = await sb.auth.updateUser({ password: p1 });
  msg.hidden = false;
  msg.textContent = error ? error.message : "Password saved.";
  if (!error) { $("#newPass1").value = ""; $("#newPass2").value = ""; }
});

/* ---------- tabs ---------- */
$("#tabs").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-tab]");
  if (!btn) return;
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b === btn));
  document.querySelectorAll(".tabpane").forEach((p) => { p.hidden = true; });
  const pane = $("#tab-" + btn.dataset.tab);
  pane.hidden = false;
  if (btn.dataset.tab === "jobs") { loadJobs(); loadFlags(); }
  if (btn.dataset.tab === "blog") { loadPosts(); loadDrafts(); }
  if (btn.dataset.tab === "editsite") { loadEditSite(); loadEditStatus(); }
  if (btn.dataset.tab === "placements") loadPlacements();
  if (btn.dataset.tab === "students") loadStudents();
  if (btn.dataset.tab === "leads") loadLeads();
  if (btn.dataset.tab === "apikeys") loadApiKeys();
});

/* ---------- overview ---------- */
async function loadOverview() {
  const jobsP = loadJobsData();
  const postsP = loadPostsData();
  const [students, leads, drafts] = await Promise.all([
    sb.from("ns_students").select("id", { count: "exact", head: true }),
    sb.from("ns_leads").select("id", { count: "exact", head: true }),
    sb.from("ns_blog_drafts").select("id", { count: "exact", head: true }).eq("status", "pending"),
  ]);
  const jobs = await jobsP;
  const posts = await postsP;
  const aml = jobs.filter((j) => j.course === "aml-kyc").length;
  const cards = [
    ["Live jobs", jobs.length.toLocaleString("en-IN")],
    ["AML & KYC jobs", aml.toLocaleString("en-IN")],
    ["Blog posts", posts.length],
    ["Site pages", PAGES_TOTAL],
    ["Students", students.count ?? 0],
    ["Leads", leads.count ?? 0],
    ["Pending drafts", drafts.count ?? 0],
  ];
  $("#statCards").innerHTML = cards.map(([l, v]) =>
    `<div class="stat"><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join("");
  const f = state.jobsMeta.fetched_at;
  $("#refreshNote").textContent = f
    ? `Board data as of ${f} (nightly refresh). Job hides apply after tonight's refresh.`
    : "";
}

async function loadJobsData() {
  if (state.jobs.length) return state.jobs;
  const res = await fetch("jobs.json");
  const d = await res.json();
  state.jobs = d.jobs || [];
  state.jobsMeta = { fetched_at: d.fetched_at, total: d.total };
  return state.jobs;
}

function loadPostsData() {
  if (state.posts.length) return Promise.resolve(state.posts);
  return new Promise((resolve) => {
    const s = document.createElement("script");
    s.src = "posts.js?cb=" + Date.now();
    s.onload = () => {
      state.posts = (typeof NS_POSTS !== "undefined") ? NS_POSTS : [];
      resolve(state.posts);
    };
    s.onerror = () => resolve([]);
    document.head.appendChild(s);
  });
}

/* ---------- jobs ---------- */
async function loadJobs() {
  await loadJobsData();
  if (!loaded.jobs) {
    const courses = [...new Map(state.jobs.map((j) => [j.course, j.course_label || j.course])).entries()];
    $("#jobCourse").innerHTML = '<option value="">All courses</option>' +
      courses.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join("");
    loaded.jobs = true;
  }
  renderJobs();
}

function renderJobs() {
  const q = ($("#jobSearch").value || "").toLowerCase();
  const c = $("#jobCourse").value;
  const flagged = new Set(state.flags.map((f) => f.job_id));
  const rows = state.jobs.filter((j) =>
    (!c || j.course === c) &&
    (!q || (j.title + " " + (j.company || "")).toLowerCase().includes(q)));
  $("#jobCount").textContent = rows.length.toLocaleString("en-IN") + " matching jobs (showing first 50)";
  $("#jobList").innerHTML = rows.slice(0, 50).map((j) => {
    const isFlagged = flagged.has(j.id);
    return `<div class="row"><h3>${esc(j.title)}</h3>
      <p>${esc(j.company || "")} · ${esc(j.location || "")}</p>
      <div class="meta"><span class="pill">${esc(j.course_label || j.course)}</span> ${esc(j.contract || "")}</div>
      <div class="actions">
        <a class="btn btn-ghost btn-sm" href="${esc(j.url || "#")}" target="_blank" rel="noopener">View listing</a>
        ${isFlagged
          ? `<button class="btn btn-ghost btn-sm" disabled>Hidden ✓</button>`
          : `<button class="btn btn-danger btn-sm" data-hide="${esc(j.id)}" type="button">Hide job</button>`}
      </div></div>`;
  }).join("") || '<p class="empty">No jobs match.</p>';
}

$("#jobSearch").addEventListener("input", renderJobs);
$("#jobCourse").addEventListener("change", renderJobs);
$("#jobList").addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-hide]");
  if (!btn) return;
  btn.disabled = true;
  const { error } = await sb.from("ns_job_flags").insert({ job_id: btn.dataset.hide, action: "hide" });
  if (error) { alert("Could not hide: " + error.message); btn.disabled = false; return; }
  await loadFlags();
  renderJobs();
});

async function loadFlags() {
  const { data, error } = await sb.from("ns_job_flags").select("*").order("created_at", { ascending: false });
  if (error) { $("#flagList").innerHTML = '<p class="empty">Could not load hidden jobs.</p>'; return; }
  state.flags = data || [];
  loaded.flags = true;
  $("#flagCount").textContent = `(${state.flags.length})`;
  $("#flagList").innerHTML = state.flags.map((f) => {
    const job = state.jobs.find((j) => j.id === f.job_id);
    return `<div class="row"><h3>${job ? esc(job.title) : esc(f.job_id)}</h3>
      <p>${job ? esc((job.company || "") + " · " + (job.location || "")) : "No longer on the board"}</p>
      <div class="actions"><button class="btn btn-ghost btn-sm" data-unflag="${esc(f.job_id)}" type="button">Un-hide</button></div></div>`;
  }).join("") || '<p class="empty">No hidden jobs.</p>';
}

$("#flagList").addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-unflag]");
  if (!btn) return;
  btn.disabled = true;
  const { error } = await sb.from("ns_job_flags").delete().eq("job_id", btn.dataset.unflag);
  if (error) { alert("Could not un-hide: " + error.message); btn.disabled = false; return; }
  await loadFlags();
  renderJobs();
});

/* ---------- blog ---------- */
async function loadPosts() {
  await loadPostsData();
  renderBlog();
}

function renderBlog() {
  const q = ($("#blogSearch").value || "").toLowerCase();
  const rows = state.posts.filter((p) => !q || (p.title + " " + (p.track || "")).toLowerCase().includes(q));
  $("#blogCount").textContent = rows.length + " live posts";
  $("#blogList").innerHTML = rows.slice(0, 50).map((p) =>
    `<div class="row"><h3>${esc(p.title)}</h3>
      <p>${esc(p.excerpt || "")}</p>
      <div class="meta"><span class="pill">${esc(p.track || "")}</span> /blog/${esc(p.slug)}</div></div>`
  ).join("") || '<p class="empty">No posts match.</p>';
}

$("#blogSearch").addEventListener("input", renderBlog);

function slugify(t) {
  return t.toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80);
}
$("#dTitle").addEventListener("input", () => {
  if (!$("#dSlug").dataset.touched) $("#dSlug").value = slugify($("#dTitle").value);
});
$("#dSlug").addEventListener("input", () => { $("#dSlug").dataset.touched = "1"; });

$("#draftForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("#draftMsg");
  msg.hidden = true;
  const { error } = await sb.from("ns_blog_drafts").insert({
    title: $("#dTitle").value.trim(),
    slug: $("#dSlug").value.trim(),
    track: $("#dTrack").value,
    excerpt: $("#dExcerpt").value.trim(),
    body: $("#dBody").value.trim(),
    status: "pending",
  });
  if (error) { msg.hidden = false; msg.textContent = "Could not save: " + error.message; return; }
  msg.hidden = false;
  msg.textContent = "Draft saved. It is not live until published.";
  e.target.reset();
  $("#dSlug").dataset.touched = "";
  loadDrafts();
});

async function loadDrafts() {
  const { data, error } = await sb.from("ns_blog_drafts").select("*").order("created_at", { ascending: false });
  if (error) { $("#draftList").innerHTML = '<p class="empty">Could not load drafts.</p>'; return; }
  state.drafts = data || [];
  loaded.drafts = true;
  $("#draftCount").textContent = `(${state.drafts.length})`;
  const PILL = { pending: "amber", approved: "", published: "green", failed: "red" };
  $("#draftList").innerHTML = state.drafts.map((d) =>
    `<div class="row"><h3>${esc(d.title)}</h3>
      <p>${esc(d.excerpt || "")}</p>
      <div class="meta"><span class="pill ${PILL[d.status] || ""}">${esc(d.status)}</span> ${esc(d.track || "")} · /blog/${esc(d.slug)}</div>
      ${d.status === "failed" && d.error ? `<p class="err">${esc(d.error)}</p>` : ""}
      <div class="actions">
        ${d.status === "pending" ? `<button class="btn btn-primary btn-sm" data-publish-draft="${esc(d.id)}" type="button">Publish</button>` : ""}
        ${d.status === "approved" ? `<span class="muted">Publishing soon — goes live within a few minutes.</span>` : ""}
        <button class="btn btn-ghost btn-sm" data-del-draft="${esc(d.id)}" type="button">Delete draft</button>
      </div></div>`
  ).join("") || '<p class="empty">No pending drafts.</p>';
}

$("#draftList").addEventListener("click", async (e) => {
  const pubBtn = e.target.closest("[data-publish-draft]");
  if (pubBtn) {
    pubBtn.disabled = true;
    const { error } = await sb.from("ns_blog_drafts").update({ status: "approved" }).eq("id", pubBtn.dataset.publishDraft);
    if (error) { alert("Could not publish: " + error.message); pubBtn.disabled = false; return; }
    loadDrafts();
    return;
  }
  const btn = e.target.closest("[data-del-draft]");
  if (!btn || !confirm("Delete this draft?")) return;
  await sb.from("ns_blog_drafts").delete().eq("id", btn.dataset.delDraft);
  loadDrafts();
});

/* ---------- edit site ---------- */
let editDoc = null;      // parsed live page
let editRaw = "";        // raw live page text (for the uniqueness pre-check)
let editPage = "index.html";

function decodeEntities(s) {
  return s.replace(/&amp;/g, "&").replace(/&rsquo;/g, "’").replace(/&lsquo;/g, "‘")
    .replace(/&ldquo;/g, "“").replace(/&rdquo;/g, "”").replace(/&quot;/g, "\"")
    .replace(/&mdash;/g, "—").replace(/&ndash;/g, "–").replace(/&middot;/g, "·")
    .replace(/&nbsp;/g, " ").replace(/&#8217;/g, "’").replace(/&#8220;/g, "“")
    .replace(/&#8221;/g, "”").replace(/&#8212;/g, "—").replace(/&#183;/g, "·");
}
function countIn(hay, needle) {
  if (!needle) return 0;
  let n = 0, i = 0;
  while ((i = hay.indexOf(needle, i)) !== -1) { n++; i += needle.length; }
  return n;
}
function anchorCount(oldText) {
  const raw = countIn(editRaw, oldText);
  if (raw === 1) return 1;
  return countIn(decodeEntities(editRaw), decodeEntities(oldText));
}

function fieldValue(el, f) {
  if (f.mode === "frag") {
    if (f.part === "firstText") return (el.firstChild ? el.firstChild.textContent : "").trim();
    return el.textContent.trim();
  }
  if (f.mode === "child-strong") return el.querySelector("strong").textContent.trim();
  if (f.mode === "segment") return el.textContent.trim().split("·").map((s) => s.trim())[f.index];
  return el.textContent.trim();
}
function fieldOldText(el, f) {
  const v = fieldValue(el, f);
  if (f.mode === "frag") return f.prefix + v + f.suffix;
  if (f.mode === "self" || f.mode === "child-strong") return el.outerHTML;
  if (f.mode === "html") return el.innerHTML;
  if (f.mode === "segment") {
    const segs = el.textContent.trim().split("·").map((s) => s.trim());
    return segs[f.index + 1] !== undefined ? segs[f.index] + " · " + segs[f.index + 1] : segs[f.index];
  }
  return v;
}
function fieldNewText(el, f, input) {
  const v = input.trim();
  if (f.mode === "frag") return f.prefix + v + f.suffix;
  if (f.mode === "self") return el.outerHTML.replace(el.textContent.trim(), v);
  if (f.mode === "child-strong") return el.outerHTML.replace(el.querySelector("strong").textContent.trim(), v);
  if (f.mode === "html") {
    let out = esc(v);
    for (const phrase of (f.strongs || [])) {
      if (out.includes(phrase)) out = out.replace(phrase, "<strong>" + phrase + "</strong>");
    }
    return out;
  }
  if (f.mode === "segment") {
    const segs = el.textContent.trim().split("·").map((s) => s.trim());
    return segs[f.index + 1] !== undefined ? v + " · " + segs[f.index + 1] : v;
  }
  return v;
}

async function loadEditSite() {
  editPage = $("#editPage").value;
  const box = $("#editFields");
  box.innerHTML = '<p class="muted">Loading the live page…</p>';
  try {
    const res = await fetch(editPage + "?cb=" + Date.now());
    editRaw = await res.text();
    editDoc = new DOMParser().parseFromString(editRaw, "text/html");
  } catch (err) {
    box.innerHTML = '<p class="err">Could not load the live page. Check your connection and reopen this tab.</p>';
    return;
  }
  const fields = EDIT_REGISTRY[editPage] || [];
  box.innerHTML = fields.map((f, i) => {
    const el = editDoc.querySelector(f.selector);
    if (!el) return `<div class="row"><h3>${esc(f.label)}</h3><p class="err">This text was not found on the live page — the page may have changed.</p></div>`;
    const val = fieldValue(el, f);
    const oldText = fieldOldText(el, f);
    const n = anchorCount(oldText);
    const isLong = val.length > 80;
    return `<div class="row edit-field"><h3>${esc(f.label)}</h3>
      <p class="cur-val">Now: ${esc(val)}</p>
      ${f.warnLink ? '<p class="warn">This answer contains a link — editing it will remove the link.</p>' : ""}
      ${n !== 1 ? '<p class="warn">This text could not be matched exactly on the live page — saving may fail at publish time.</p>' : ""}
      ${isLong
        ? `<textarea rows="3" data-field-input="${i}">${esc(val)}</textarea>`
        : `<input type="text" data-field-input="${i}" value="${esc(val)}">`}
      <div class="actions"><button class="btn btn-primary btn-sm" data-save-field="${i}" type="button">Save change</button>
      <span class="ok-msg" data-field-msg="${i}" hidden></span></div></div>`;
  }).join("");
}

$("#editPage").addEventListener("change", loadEditSite);

$("#editFields").addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-save-field]");
  if (!btn) return;
  const i = Number(btn.dataset.saveField);
  const f = (EDIT_REGISTRY[editPage] || [])[i];
  if (!f) return;
  const el = editDoc.querySelector(f.selector);
  if (!el) { alert("This text is no longer on the live page. Reload the tab and try again."); return; }
  const input = document.querySelector(`[data-field-input="${i}"]`);
  const newVal = input.value.trim();
  const oldVal = fieldValue(el, f);
  const msg = document.querySelector(`[data-field-msg="${i}"]`);
  msg.hidden = true;
  if (!newVal) { msg.hidden = false; msg.textContent = "Nothing to save — the field is empty."; return; }
  if (newVal === oldVal) { msg.hidden = false; msg.textContent = "No change — same as the live text."; return; }
  btn.disabled = true;
  const { error } = await sb.from("ns_site_edits").insert({
    page: editPage,
    label: f.label,
    selector: f.selector,
    old_text: fieldOldText(el, f),
    new_text: fieldNewText(el, f, newVal),
    status: "pending",
  });
  btn.disabled = false;
  msg.hidden = false;
  if (error) { msg.textContent = "Could not save: " + error.message; return; }
  msg.textContent = "Saved — goes live within a few minutes.";
  loadEditStatus();
});

async function loadEditStatus() {
  const { data, error } = await sb.from("ns_site_edits").select("*").order("created_at", { ascending: false }).limit(20);
  if (error) { $("#editList").innerHTML = '<p class="empty">Could not load recent edits.</p>'; return; }
  const rows = data || [];
  $("#editCount").textContent = `(${rows.length})`;
  const PILL = { pending: "amber", applied: "green", failed: "red" };
  $("#editList").innerHTML = rows.map((r) =>
    `<div class="row"><h3>${esc(r.label)}</h3>
      <p>${esc(r.page)}</p>
      <div class="meta"><span class="pill ${PILL[r.status] || ""}">${esc(r.status)}</span>
      ${r.applied_at ? " · live " + esc(new Date(r.applied_at).toLocaleString("en-IN")) : ""}
      ${r.status === "pending" ? " · publishing soon" : ""}</div>
      ${r.status === "failed" && r.error ? `<p class="err">${esc(r.error)}</p>` : ""}</div>`
  ).join("") || '<p class="empty">No edits yet — save your first change above.</p>';
}

/* ---------- students ---------- */

/* ---------- students ---------- */
async function loadStudents() {
  const { data, error } = await sb.from("ns_students").select("*").order("created_at", { ascending: false }).limit(200);
  if (error) { $("#studentList").innerHTML = '<p class="empty">Could not load students.</p>'; return; }
  state.students = data || [];
  loaded.students = true;
  renderStudents();
}

function renderStudents() {
  const q = ($("#studentSearch").value || "").toLowerCase();
  const rows = state.students.filter((s) =>
    !q || ((s.name || "") + " " + (s.phone || "") + " " + (s.course || "") + " " + (s.batch || "")).toLowerCase().includes(q));
  $("#studentCount").textContent = rows.length + " students";
  $("#studentList").innerHTML = rows.map((s) => {
    const placed = s.placement_status === "placed";
    return `<div class="row"><h3>${esc(s.name)}</h3>
      <p>${esc(s.course || "")} · ${esc(s.batch || "")} · ${esc(s.phone || "")}</p>
      <div class="meta">
        <span class="pill ${placed ? "green" : "amber"}">${esc(s.placement_status || "")}</span>
        Fee: ${esc(s.fee_status || "")} · Success fee: ${esc(s.success_fee_status || "")}
        ${placed && s.placed_company ? ` · ${esc(s.placed_company)}${s.package_lpa ? " · ₹" + esc(s.package_lpa) + " LPA" : ""}` : ""}
      </div>
      <div class="actions">
        <button class="btn btn-ghost btn-sm" data-edit-student="${esc(s.id)}" type="button">Edit</button>
        <button class="btn btn-danger btn-sm" data-del-student="${esc(s.id)}" type="button">Delete</button>
      </div></div>`;
  }).join("") || '<p class="empty">No students yet — add your first one above.</p>';
}

$("#studentSearch").addEventListener("input", renderStudents);

function studentPayload() {
  return {
    name: $("#sName").value.trim(),
    phone: $("#sPhone").value.trim() || null,
    email: $("#sEmail").value.trim() || null,
    course: $("#sCourse").value,
    batch: $("#sBatch").value.trim() || null,
    enrolled_on: $("#sEnrolled").value || null,
    fee_status: $("#sFee").value,
    success_fee_status: $("#sSuccessFee").value,
    placement_status: $("#sPlacement").value,
    placed_company: $("#sCompany").value.trim() || null,
    package_lpa: $("#sPackage").value ? Number($("#sPackage").value) : null,
    notes: $("#sNotes").value.trim() || null,
  };
}

$("#studentForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("#studentMsg");
  msg.hidden = true;
  const id = $("#sId").value;
  const { error } = id
    ? await sb.from("ns_students").update(studentPayload()).eq("id", id)
    : await sb.from("ns_students").insert(studentPayload());
  if (error) { msg.hidden = false; msg.textContent = "Could not save: " + error.message; return; }
  msg.hidden = false;
  msg.textContent = "Student saved.";
  resetStudentForm();
  loadStudents();
});

function resetStudentForm() {
  $("#studentForm").reset();
  $("#sId").value = "";
  $("#studentFormTitle").textContent = "Add student";
}
$("#studentReset").addEventListener("click", resetStudentForm);

$("#studentList").addEventListener("click", async (e) => {
  const editBtn = e.target.closest("[data-edit-student]");
  const delBtn = e.target.closest("[data-del-student]");
  if (editBtn) {
    const s = state.students.find((x) => x.id === editBtn.dataset.editStudent);
    if (!s) return;
    $("#sId").value = s.id;
    $("#sName").value = s.name || "";
    $("#sPhone").value = s.phone || "";
    $("#sEmail").value = s.email || "";
    $("#sCourse").value = s.course || "AML & KYC Analyst";
    $("#sBatch").value = s.batch || "";
    $("#sEnrolled").value = s.enrolled_on || "";
    $("#sFee").value = s.fee_status || "pending";
    $("#sSuccessFee").value = s.success_fee_status || "pending";
    $("#sPlacement").value = s.placement_status || "in-training";
    $("#sCompany").value = s.placed_company || "";
    $("#sPackage").value = s.package_lpa ?? "";
    $("#sNotes").value = s.notes || "";
    $("#studentFormTitle").textContent = "Edit student";
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  if (delBtn) {
    if (!confirm("Delete this student? This cannot be undone.")) return;
    const { error } = await sb.from("ns_students").delete().eq("id", delBtn.dataset.delStudent);
    if (error) { alert("Could not delete: " + error.message); return; }
    loadStudents();
  }
});

/* ---------- leads ---------- */
async function loadLeads() {
  const { data, error } = await sb.from("ns_leads").select("*").order("created_at", { ascending: false }).limit(200);
  if (error) { $("#leadList").innerHTML = '<p class="empty">Could not load leads.</p>'; return; }
  state.leads = data || [];
  loaded.leads = true;
  renderLeads();
}

const LEAD_PILL = { new: "", contacted: "amber", "demo-booked": "amber", enrolled: "green", lost: "red" };

function renderLeads() {
  const q = ($("#leadSearch").value || "").toLowerCase();
  const st = $("#leadStatusFilter").value;
  const rows = state.leads.filter((l) =>
    (!st || l.status === st) &&
    (!q || ((l.name || "") + " " + (l.phone || "") + " " + (l.course_interest || "")).toLowerCase().includes(q)));
  $("#leadCount").textContent = rows.length + " leads";
  $("#leadList").innerHTML = rows.map((l) =>
    `<div class="row"><h3>${esc(l.name)}</h3>
      <p>${esc(l.course_interest || "")} · ${esc(l.phone || "")} · ${esc(l.email || "")}</p>
      <div class="meta"><span class="pill ${LEAD_PILL[l.status] || ""}">${esc(l.status || "")}</span> via ${esc(l.source || "")}</div>
      <div class="actions">
        <button class="btn btn-ghost btn-sm" data-edit-lead="${esc(l.id)}" type="button">Edit</button>
        <button class="btn btn-danger btn-sm" data-del-lead="${esc(l.id)}" type="button">Delete</button>
      </div></div>`
  ).join("") || '<p class="empty">No leads yet — add your first one above.</p>';
}

$("#leadSearch").addEventListener("input", renderLeads);
$("#leadStatusFilter").addEventListener("change", renderLeads);

function leadPayload() {
  return {
    name: $("#lName").value.trim(),
    phone: $("#lPhone").value.trim() || null,
    email: $("#lEmail").value.trim() || null,
    course_interest: $("#lCourse").value,
    source: $("#lSource").value,
    status: $("#lStatus").value,
    notes: $("#lNotes").value.trim() || null,
  };
}

$("#leadForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("#leadMsg");
  msg.hidden = true;
  const id = $("#lId").value;
  const { error } = id
    ? await sb.from("ns_leads").update(leadPayload()).eq("id", id)
    : await sb.from("ns_leads").insert(leadPayload());
  if (error) { msg.hidden = false; msg.textContent = "Could not save: " + error.message; return; }
  msg.hidden = false;
  msg.textContent = "Lead saved.";
  resetLeadForm();
  loadLeads();
});

function resetLeadForm() {
  $("#leadForm").reset();
  $("#lId").value = "";
  $("#leadFormTitle").textContent = "Add lead";
}
$("#leadReset").addEventListener("click", resetLeadForm);

$("#leadList").addEventListener("click", async (e) => {
  const editBtn = e.target.closest("[data-edit-lead]");
  const delBtn = e.target.closest("[data-del-lead]");
  if (editBtn) {
    const l = state.leads.find((x) => x.id === editBtn.dataset.editLead);
    if (!l) return;
    $("#lId").value = l.id;
    $("#lName").value = l.name || "";
    $("#lPhone").value = l.phone || "";
    $("#lEmail").value = l.email || "";
    $("#lCourse").value = l.course_interest || "AML & KYC Analyst";
    $("#lSource").value = l.source || "demo form";
    $("#lStatus").value = l.status || "new";
    $("#lNotes").value = l.notes || "";
    $("#leadFormTitle").textContent = "Edit lead";
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  if (delBtn) {
    if (!confirm("Delete this lead? This cannot be undone.")) return;
    const { error } = await sb.from("ns_leads").delete().eq("id", delBtn.dataset.delLead);
    if (error) { alert("Could not delete: " + error.message); return; }
    loadLeads();
  }
});

/* ---------- placements ---------- */
/* Photo upload: the chosen image is cropped to a small square in the browser
   (which also strips location data), stored in the public "site-photos"
   bucket on save, and its URL is saved on the placement. */
const PHOTO_BUCKET = "site-photos";
const PHOTO_URL_PREFIX = `${SUPABASE_URL}/storage/v1/object/public/${PHOTO_BUCKET}/`;
const PHOTO_SIZE = 480;
const PHOTO_HINT = $("#pPhotoHint").textContent;
let photoBlob = null;
let photoBlobUrl = "";
let photoPick = 0;

function showPhoto(src) {
  const img = $("#pPhotoThumb");
  img.hidden = !src;
  if (src) img.src = src; else img.removeAttribute("src");
}
function clearPickedPhoto() {
  photoPick++;
  photoBlob = null;
  if (photoBlobUrl) URL.revokeObjectURL(photoBlobUrl);
  photoBlobUrl = "";
  $("#pPhotoFile").value = "";
  $("#pPhotoHint").textContent = PHOTO_HINT;
}
/* iPhone HEIC photos open natively in Safari only; elsewhere a converter
   is loaded the first time one is chosen. */
const HEIC_LIB = "https://cdn.jsdelivr.net/npm/heic2any@0.0.4/dist/heic2any.min.js";
function loadHeicLib() {
  if (window.heic2any) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = HEIC_LIB;
    s.onload = resolve;
    s.onerror = () => reject(new Error("converter unavailable"));
    document.head.appendChild(s);
  });
}
async function preparePhoto(file, render = squarePhoto) {
  try { return await render(file); } catch (err) {
    await loadHeicLib();
    const out = await window.heic2any({ blob: file, toType: "image/jpeg", quality: 0.92 });
    return render(Array.isArray(out) ? out[0] : out);
  }
}
async function squarePhoto(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    const side = Math.min(img.naturalWidth, img.naturalHeight);
    if (!side) throw new Error("no image");
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = PHOTO_SIZE;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, PHOTO_SIZE, PHOTO_SIZE);
    // Portrait photos: crop from nearer the top so faces are not cut off.
    ctx.drawImage(img, (img.naturalWidth - side) / 2, (img.naturalHeight - side) / 4,
      side, side, 0, 0, PHOTO_SIZE, PHOTO_SIZE);
    const blob = await new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.88));
    if (!blob) throw new Error("no image");
    return blob;
  } finally { URL.revokeObjectURL(url); }
}
/* Removes an uploaded photo no placement uses any more. Photos that ship
   with the site (assets/reviews/...) are never touched. */
async function removeUnusedPhoto(url) {
  if (!url || !url.startsWith(PHOTO_URL_PREFIX)) return;
  for (const col of ["photo_url", "company_logo"]) {
    const { data, error } = await sb.from("ns_placements").select("id").eq(col, url).limit(1);
    if (error || data.length) return;
  }
  await sb.storage.from(PHOTO_BUCKET).remove([url.slice(PHOTO_URL_PREFIX.length)]);
}
$("#pPhotoFile").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) { clearPickedPhoto(); showPhoto($("#pPhoto").value); return; }
  const pick = ++photoPick;
  photoBlob = null;
  $("#pPhotoHint").textContent = "Preparing photo…";
  try {
    const blob = await preparePhoto(file);
    if (pick !== photoPick) return;
    if (photoBlobUrl) URL.revokeObjectURL(photoBlobUrl);
    photoBlob = blob;
    photoBlobUrl = URL.createObjectURL(blob);
    showPhoto(photoBlobUrl);
    $("#pPhotoHint").textContent = "Photo ready. It uploads when you save the placement.";
  } catch (err) {
    if (pick !== photoPick) return;
    clearPickedPhoto();
    showPhoto($("#pPhoto").value);
    $("#pPhotoHint").textContent = "That file could not be opened as a photo. It may be damaged, so please try another.";
  }
});

/* Company logo upload: same storage, but the whole logo is kept (never
   cropped) and saved as PNG so a transparent background stays transparent. */
const LOGO_HINT = $("#pLogoHint").textContent;
let logoBlob = null;
let logoBlobUrl = "";
let logoPick = 0;
const logoSrc = (v) => (!v || v.includes("/") ? v || "" : "assets/logos/" + v);

function showLogo(src) {
  const img = $("#pLogoThumb");
  img.hidden = !src;
  if (src) img.src = src; else img.removeAttribute("src");
  $("#pLogoRemove").hidden = !src;
}
function clearPickedLogo() {
  logoPick++;
  logoBlob = null;
  if (logoBlobUrl) URL.revokeObjectURL(logoBlobUrl);
  logoBlobUrl = "";
  $("#pLogoFile").value = "";
  $("#pLogoHint").textContent = LOGO_HINT;
}
async function fitLogo(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    if (!img.naturalWidth || !img.naturalHeight) throw new Error("no image");
    const scale = Math.min(1, 480 / img.naturalWidth, 200 / img.naturalHeight);
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
    canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((done) => canvas.toBlob(done, "image/png"));
    if (!blob) throw new Error("no image");
    return blob;
  } finally { URL.revokeObjectURL(url); }
}
$("#pLogoFile").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) { clearPickedLogo(); showLogo(logoSrc($("#pLogo").value)); return; }
  const pick = ++logoPick;
  logoBlob = null;
  $("#pLogoHint").textContent = "Preparing logo…";
  try {
    const blob = await preparePhoto(file, fitLogo);
    if (pick !== logoPick) return;
    if (logoBlobUrl) URL.revokeObjectURL(logoBlobUrl);
    logoBlob = blob;
    logoBlobUrl = URL.createObjectURL(blob);
    showLogo(logoBlobUrl);
    $("#pLogoHint").textContent = "Logo ready. It uploads when you save the placement.";
  } catch (err) {
    if (pick !== logoPick) return;
    clearPickedLogo();
    showLogo(logoSrc($("#pLogo").value));
    $("#pLogoHint").textContent = "That file could not be opened as an image. It may be damaged, so please try another.";
  }
});
$("#pLogoRemove").addEventListener("click", () => {
  clearPickedLogo();
  $("#pLogo").value = "";
  showLogo("");
});

/* Uploads one prepared image; returns its storage path or throws. */
async function uploadImage(blob, folder) {
  // Some phones return PNG even when JPEG is asked for, so go by the
  // type actually produced.
  const type = blob.type || "image/jpeg";
  const ext = { "image/png": "png", "image/webp": "webp" }[type] || "jpg";
  const path = `${folder}/${Date.now()}-${Math.random().toString(36).slice(2, 10)}.${ext}`;
  const { error } = await sb.storage.from(PHOTO_BUCKET)
    .upload(path, blob, { contentType: type, cacheControl: "31536000" });
  if (error) throw error;
  return path;
}

async function loadPlacements() {
  const { data, error } = await sb.from("ns_placements").select("*")
    .order("sort_order", { ascending: true }).order("created_at", { ascending: true }).limit(300);
  if (error) { $("#placementList").innerHTML = '<p class="empty">Could not load placements.</p>'; return; }
  state.placements = data || [];
  loaded.placements = true;
  renderPlacements();
}

function renderPlacements() {
  const q = ($("#placementSearch").value || "").toLowerCase();
  const rows = state.placements.filter((p) =>
    !q || ((p.name || "") + " " + (p.track || "") + " " + (p.company || "")).toLowerCase().includes(q));
  const live = state.placements.filter((p) => p.published).length;
  $("#placementCount").textContent = `${rows.length} placements (${live} published)`;
  $("#placementList").innerHTML = rows.map((p) => {
    const companyNote = p.company
      ? `<span class="pill green">Company: ${esc(p.company)}</span>`
      : `<span class="pill">No company</span>`;
    return `<div class="row"><h3>${esc(p.name)}</h3>
      <p>${esc(p.track || "")} · ${esc(p.placed_text || "")} · ${esc(p.after_text || "")}</p>
      <div class="meta">
        <span class="pill ${p.published ? "green" : "red"}">${p.published ? "published" : "unpublished"}</span>
        ${companyNote}
        ${p.course ? ` · course: ${esc(p.course)}` : " · homepage only"}
        · order ${esc(p.sort_order)}
      </div>
      <div class="actions">
        <button class="btn btn-ghost btn-sm" data-preview-placement="${esc(p.id)}" type="button">Preview</button>
        <button class="btn btn-ghost btn-sm" data-edit-placement="${esc(p.id)}" type="button">Edit</button>
        <button class="btn btn-ghost btn-sm" data-toggle-placement="${esc(p.id)}" type="button">${p.published ? "Unpublish" : "Publish"}</button>
        <button class="btn btn-danger btn-sm" data-del-placement="${esc(p.id)}" type="button">Delete</button>
      </div></div>`;
  }).join("") || '<p class="empty">No placements yet — add your first one above.</p>';
}

$("#placementSearch").addEventListener("input", renderPlacements);

/* Placement preview: both live looks, homepage strip card and track
   record card, markup copied from placements-strip.js. */
function previewCompanyHTML(p, cls) {
  if (!p.company && !p.company_logo) return "";
  const logo = p.company_logo
    ? `<img class="${cls}-logo" src="${esc(logoSrc(p.company_logo))}" alt="" onerror="this.remove()">`
    : "";
  return `<p class="${cls}">${logo}${p.company ? `<span>${esc(p.company)}</span>` : ""}</p>`;
}
function previewCardHTML(p) {
  const strip = `<article class="pl-card">` +
    `<img class="pl-photo" src="${esc(p.photo_url || "")}" width="96" height="96" alt="${esc(p.name || "")}">` +
    `<h3 class="pl-name">${esc(p.name || "")}</h3>` +
    (p.after_text ? `<p class="pl-after">${esc(p.after_text)}</p>` : "") +
    `<p class="pl-meta">${esc([p.track, p.placed_text].filter(Boolean).join(" · "))}</p>` +
    previewCompanyHTML(p, "pl-company") + `</article>`;
  const fine = [p.track, p.placed_text].filter(Boolean).join(" · ");
  const persona = `<div class="persona">` +
    `<img class="persona-avatar" src="${esc(p.photo_url || "")}" width="56" height="56" alt="${esc(p.name || "")}">` +
    `<h3>${esc(p.name || "")}</h3>` +
    `<p class="fine" style="margin-bottom:10px">${esc(fine)}` +
    (p.jump_text ? ` · <b>${esc(p.jump_text)}</b>` : "") + `</p>` +
    previewCompanyHTML(p, "persona-company") +
    (p.before_text || p.after_text
      ? `<p>${p.before_text ? `<b>Before:</b> ${esc(p.before_text)}` : ""}` +
        (p.before_text && p.after_text ? "<br>" : "") +
        (p.after_text ? `<b>After:</b> ${esc(p.after_text)}` : "") + `</p>` : "") +
    (p.quote ? `<p style="margin-top:12px"><em>&ldquo;${esc(p.quote)}&rdquo;</em></p>` : "") +
    `</div>`;
  return `<p class="preview-where">Homepage and course page strip</p>` +
    `<div class="pv-strip">${strip}</div>` +
    `<p class="preview-where">Track record page</p>${persona}`;
}
function openPreview(p) {
  $("#previewCard").innerHTML = previewCardHTML(p);
  $("#previewNote").textContent = !p.published
    ? "Unpublished: this card is not on the website."
    : "";
  $("#previewOverlay").hidden = false;
  $("#previewClose").focus();
}
function closePreview() { $("#previewOverlay").hidden = true; }
$("#previewClose").addEventListener("click", closePreview);
$("#previewOverlay").addEventListener("click", (e) => {
  if (e.target === e.currentTarget) closePreview();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("#previewOverlay").hidden) closePreview();
});
$("#placementPreviewBtn").addEventListener("click", () => openPreview({ ...placementPayload(), photo_url: photoBlobUrl || $("#pPhoto").value, company_logo: logoBlobUrl || $("#pLogo").value }));


function placementPayload() {
  return {
    name: $("#pName").value.trim(),
    photo_url: $("#pPhoto").value.trim() || null,
    track: $("#pTrack").value.trim() || null,
    course: $("#pCourse").value || null,
    placed_text: $("#pPlaced").value.trim() || null,
    jump_text: $("#pJump").value.trim() || null,
    before_text: $("#pBefore").value.trim() || null,
    after_text: $("#pAfter").value.trim() || null,
    quote: $("#pQuote").value.trim() || null,
    company: $("#pCompany").value.trim() || null,
    company_logo: $("#pLogo").value.trim() || null,
    linkedin_url: $("#pLinkedin").value.trim() || null,
    published: $("#pPublished").checked,
    sort_order: $("#pSort").value ? Number($("#pSort").value) : 0,
  };
}

$("#placementForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = $("#placementMsg");
  msg.hidden = true;
  const payload = placementPayload();
  if (payload.linkedin_url && !/^https?:\/\/([a-z]+\.)?linkedin\.com\//i.test(payload.linkedin_url)) {
    msg.hidden = false;
    msg.textContent = "The LinkedIn link must be a full LinkedIn URL, e.g. https://www.linkedin.com/in/name. Fix it or clear the field.";
    return;
  }
  if ($("#pPhotoFile").files.length && !photoBlob) {
    msg.hidden = false;
    msg.textContent = "The photo is still being prepared. Try again in a moment.";
    return;
  }
  if ($("#pLogoFile").files.length && !logoBlob) {
    msg.hidden = false;
    msg.textContent = "The logo is still being prepared. Try again in a moment.";
    return;
  }
  if (payload.published && !photoBlob && !payload.photo_url) {
    msg.hidden = false;
    msg.textContent = "Add a photo before publishing, or untick Published to save it for later.";
    return;
  }
  const id = $("#pId").value;
  const old = id ? state.placements.find((x) => x.id === id) : null;
  const saveBtn = e.target.querySelector('button[type="submit"]');
  saveBtn.disabled = true;
  try {
    const paths = [];
    const undo = () => (paths.length ? sb.storage.from(PHOTO_BUCKET).remove(paths) : null);
    if (photoBlob || logoBlob) { msg.hidden = false; msg.textContent = "Uploading…"; }
    try {
      if (photoBlob) {
        paths.push(await uploadImage(photoBlob, "placements"));
        payload.photo_url = PHOTO_URL_PREFIX + paths[paths.length - 1];
      }
      if (logoBlob) {
        paths.push(await uploadImage(logoBlob, "placements/logos"));
        payload.company_logo = PHOTO_URL_PREFIX + paths[paths.length - 1];
      }
    } catch (err) {
      await undo();
      msg.textContent = "Could not upload the image: " + err.message;
      return;
    }
    const { error } = id
      ? await sb.from("ns_placements").update(payload).eq("id", id)
      : await sb.from("ns_placements").insert(payload);
    if (error) {
      await undo();
      msg.hidden = false;
      msg.textContent = "Could not save: " + error.message;
      return;
    }
    if (old && old.photo_url !== payload.photo_url) await removeUnusedPhoto(old.photo_url);
    if (old && old.company_logo !== payload.company_logo) await removeUnusedPhoto(old.company_logo);
  } finally { saveBtn.disabled = false; }
  msg.hidden = false;
  msg.textContent = payload.published
    ? "Placement saved and live on the website."
    : "Placement saved as unpublished (not on the website).";
  resetPlacementForm();
  loadPlacements();
});

function resetPlacementForm() {
  $("#placementForm").reset();
  $("#pPhoto").value = "";
  clearPickedPhoto();
  showPhoto("");
  $("#pLogo").value = "";
  clearPickedLogo();
  showLogo("");
  $("#pId").value = "";
  $("#pPublished").checked = true;
  $("#placementFormTitle").textContent = "Add placement";
}
$("#placementReset").addEventListener("click", resetPlacementForm);

$("#placementList").addEventListener("click", async (e) => {
  const previewBtn = e.target.closest("[data-preview-placement]");
  if (previewBtn) {
    const p = state.placements.find((x) => x.id === previewBtn.dataset.previewPlacement);
    if (p) openPreview(p);
    return;
  }
  const editBtn = e.target.closest("[data-edit-placement]");
  const toggleBtn = e.target.closest("[data-toggle-placement]");
  const delBtn = e.target.closest("[data-del-placement]");
  if (editBtn) {
    const p = state.placements.find((x) => x.id === editBtn.dataset.editPlacement);
    if (!p) return;
    $("#pId").value = p.id;
    $("#pName").value = p.name || "";
    clearPickedPhoto();
    $("#pPhoto").value = p.photo_url || "";
    showPhoto(p.photo_url);
    $("#pTrack").value = p.track || "";
    $("#pCourse").value = p.course || "";
    $("#pPlaced").value = p.placed_text || "";
    $("#pJump").value = p.jump_text || "";
    $("#pBefore").value = p.before_text || "";
    $("#pAfter").value = p.after_text || "";
    $("#pQuote").value = p.quote || "";
    $("#pCompany").value = p.company || "";
    clearPickedLogo();
    $("#pLogo").value = p.company_logo || "";
    showLogo(logoSrc(p.company_logo));
    $("#pLinkedin").value = p.linkedin_url || "";
    $("#pSort").value = p.sort_order ?? "";
    $("#pPublished").checked = !!p.published;
    $("#placementFormTitle").textContent = "Edit placement";
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  if (toggleBtn) {
    const p = state.placements.find((x) => x.id === toggleBtn.dataset.togglePlacement);
    if (!p) return;
    toggleBtn.disabled = true;
    const { error } = await sb.from("ns_placements").update({ published: !p.published }).eq("id", p.id);
    if (error) { alert("Could not update: " + error.message); toggleBtn.disabled = false; return; }
    loadPlacements();
  }
  if (delBtn) {
    if (!confirm("Delete this placement? It will come off the website. This cannot be undone.")) return;
    const gone = state.placements.find((x) => x.id === delBtn.dataset.delPlacement);
    const { error } = await sb.from("ns_placements").delete().eq("id", delBtn.dataset.delPlacement);
    if (error) { alert("Could not delete: " + error.message); return; }
    if (gone) {
      await removeUnusedPhoto(gone.photo_url);
      await removeUnusedPhoto(gone.company_logo);
    }
    loadPlacements();
  }
});

/* ---------- links ---------- */
const LINKS = [
  ["Publisher sample guide", "PDF guide", "https://naukrisala.in/guides/naukrisala-publisher-sample-guide.pdf"],
  ["Content calendar (60-post plan)", "Google Sheet", "https://docs.google.com/spreadsheets/d/1HhZbQz_-6Zk4Ayura7CByiXC93aNw9DBz7lN5J_GDWk"],
  ["SEO tracker", "Google Sheet", "https://docs.google.com/spreadsheets/d/1a_0aVufzUa50ionxYshEoKNDGgKYV-u5GXwyWYlmsdI"],
  ["Search Console", "naukrisala.in property", "https://search.google.com/search-console"],
  ["Demo form (home page)", "Bookings arrive on WhatsApp", "https://naukrisala.in/#demo"],
  ["Canva brand kit", "Logo, colours, fonts", "https://www.canva.com/brand/kAHZarNI84M"],
  ["Live site", "naukrisala.in", "https://naukrisala.in"],
  ["Jobs board", "naukrisala.in/jobs", "https://naukrisala.in/jobs"],
];
$("#linkList").innerHTML = LINKS.map(([t, s, u]) =>
  `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}<span>${esc(s)} ↗</span></a>`).join("");

init();

/* ---------- publisher API keys ---------- */
/* The full key exists only in this browser tab, once, at creation.
   The database stores only its SHA-256 hash and last four characters. */
async function sha256Hex(text) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, "0")).join("");
}
function newApiKey(prefix) {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  const body = btoa(String.fromCharCode(...bytes))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return prefix + body;
}
async function loadApiKeys() {
  const { data, error } = await sb.from("ns_api_keys")
    .select("id,key_type,label,last_four,expires_at,cancelled_at,last_used_at,created_at")
    .order("created_at", { ascending: false });
  const list = $("#apiKeyList");
  if (error) { list.innerHTML = '<p class="empty">Could not load API keys. Are you listed as an admin?</p>'; return; }
  $("#apiKeyCount").textContent = (data || []).length + " keys";
  list.innerHTML = (data || []).map((k) => `
    <div class="row"><h3>${esc(k.key_type === "crm" ? "CRM key" : "Blog builder key")}
      ····${esc(k.last_four)}</h3>
      <p>${esc(k.label || "")}</p>
      <div class="meta">Expires ${esc(String(k.expires_at).slice(0, 10))} ·
        Last used ${k.last_used_at ? esc(String(k.last_used_at).slice(0, 10)) : "never"} ·
        ${k.cancelled_at ? "Cancelled" : "Active"}</div>
      ${k.cancelled_at ? "" : `<div class="actions">
        <button class="btn btn-ghost btn-sm" data-cancel-key="${esc(k.id)}" type="button">Cancel key</button></div>`}
    </div>`).join("") || '<p class="empty">No API keys yet.</p>';
}
$("#apiKeyForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const type = $("#akType").value;
  const key = newApiKey(type === "crm" ? "nspub_" : "nsbld_");
  const msg = $("#apiKeyMsg"); msg.hidden = true;
  const { data: userData } = await sb.auth.getUser();
  const { error } = await sb.from("ns_api_keys").insert({
    key_type: type, label: $("#akLabel").value.trim() || null,
    key_hash: await sha256Hex(key), last_four: key.slice(-4),
    created_by: userData?.user?.id || null,
  });
  if (error) { msg.hidden = false; msg.textContent = "Could not create key: " + error.message; return; }
  $("#apiKeyOnce").hidden = false;
  $("#apiKeyOnceValue").value = key;
  e.target.reset();
  loadApiKeys();
});
$("#apiKeyCopy").addEventListener("click", async () => {
  await navigator.clipboard.writeText($("#apiKeyOnceValue").value);
  $("#apiKeyMsg").hidden = false;
  $("#apiKeyMsg").textContent = "Copied. Paste it into Vercel or GitHub secrets now.";
});
$("#apiKeyList").addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-cancel-key]");
  if (!btn || !confirm("Cancel this key? It stops working at once.")) return;
  const { error } = await sb.from("ns_api_keys")
    .update({ cancelled_at: new Date().toISOString() }).eq("id", btn.dataset.cancelKey);
  if (error) { alert("Could not cancel: " + error.message); return; }
  loadApiKeys();
});
