/* Canonical jobs-board deep links — the ONE shared mapping for every
   template that links to the board (course pages, course cards, the
   Skill Gap planner, the board itself).
   - Track slugs are jobs.json `course` values; labels are `course_label`.
     Never invent a slug: the board validates every arrival against the
     live jobs.json data, and tools/check_cta_links.py verifies every
     inventoried jobs link against this file and the live filter values.
   - URLs are stable, shareable, real hrefs: jobs?track=aml-kyc,
     jobs?track=aml-kyc&city=Bengaluru, jobs?city=Bengaluru, jobs?q=…
     Copying a link, opening a new tab, or refreshing preserves the
     selection; the board initialises from the URL before first render.
   - Defaults are omitted (unfiltered board is plain `jobs`). */
(function (global) {
  'use strict';

  /* 17 live tracks (jobs.json, 2026-11-30 snapshot of labels; the board
     uses the live course_label at runtime, so a label change needs no
     edit here — only a new slug does). */
  var TRACKS = {
    'aml-kyc': 'AML & KYC Analyst',
    'data-science-ai': 'Data Science & AI Engineering',
    'servicenow': 'ServiceNow Developer',
    'stom': 'STOM — Service Transition & Ops',
    'python-fullstack': 'Full Stack Python',
    'java-fullstack': 'Full Stack Java Developer',
    'qa-testing': 'Software Testing (QA)',
    'data-analyst': 'Data Analyst',
    'power-bi': 'Power BI Developer',
    'dbi': 'Database & Business Intelligence',
    'workday': 'Workday Consultant',
    'ib-operations': 'Investment Banking Operations',
    'sap-fico': 'SAP FICO (S/4HANA Finance)',
    'web-dev': 'Web Development',
    'dotnet': '.NET Developer',
    'android': 'Android App Developer',
    'general': 'General'
  };

  /* Forgiving aliases for hand-typed or legacy slugs. Normalised on
     arrival, never invented as destinations: our own links always use
     the canonical slug. */
  var TRACK_ALIASES = {
    'aml': 'aml-kyc',
    'kyc': 'aml-kyc',
    'full-stack-python': 'python-fullstack',
    'full-stack-java': 'java-fullstack',
    'data-science': 'data-science-ai',
    'qa': 'qa-testing',
    'testing': 'qa-testing',
    'service-now': 'servicenow'
  };

  var SORTS = ['new', 'old', 'company'];
  var TYPES = ['Full-time', 'Part-time', 'Contract'];
  var AGES = [0, 1, 7, 30];

  function normTrack(v) {
    if (v == null) return null;
    var s = String(v).trim().toLowerCase();
    if (!s || s === 'all') return null;
    if (TRACKS[s]) return s;
    if (TRACK_ALIASES[s]) return TRACK_ALIASES[s];
    return null;
  }

  function normType(v) {
    if (v == null) return null;
    var s = String(v).trim().toLowerCase();
    for (var i = 0; i < TYPES.length; i++) {
      if (TYPES[i].toLowerCase() === s) return TYPES[i];
    }
    return null;
  }

  function normAge(v) {
    var n = parseInt(v, 10);
    return AGES.indexOf(n) !== -1 ? n : 0;
  }

  function normSort(v) {
    var s = String(v == null ? '' : v).trim().toLowerCase();
    return SORTS.indexOf(s) !== -1 ? s : 'new';
  }

  /* params: {track, city, q, type, age, sort, page} — any may be null.
     Returns '' when nothing is selected (plain `jobs`). */
  function buildQuery(params) {
    var p = params || {};
    var out = [];
    var t = normTrack(p.track);
    if (t) out.push('track=' + encodeURIComponent(t));
    if (p.city != null && String(p.city).trim() !== '') {
      out.push('city=' + encodeURIComponent(String(p.city).trim()));
    }
    if (p.q != null && String(p.q).trim() !== '') {
      out.push('q=' + encodeURIComponent(String(p.q).trim()));
    }
    var ty = normType(p.type);
    if (ty) out.push('type=' + encodeURIComponent(ty));
    var a = normAge(p.age);
    if (a) out.push('age=' + a);
    var s = normSort(p.sort);
    if (s !== 'new') out.push('sort=' + s);
    var pg = parseInt(p.page, 10);
    if (Number.isFinite(pg) && pg > 1) out.push('page=' + pg);
    return out.length ? '?' + out.join('&') : '';
  }

  /* Full board URL. base is the path from the linking page: 'jobs' at
     the root, '../jobs' from blog/ and authors/. Defaults to 'jobs'. */
  function buildJobsUrl(params, base) {
    return (base || 'jobs') + buildQuery(params);
  }

  /* Parse a query string (with or without the leading '?'). Values are
     normalised but NOT validated against live data here — the board does
     that against jobs.json (unknown track/city are dropped). */
  function parseJobsUrl(search) {
    var qs = new URLSearchParams(String(search || '').replace(/^\?/, ''));
    var raw = {
      track: qs.get('track'),
      city: qs.get('city'),
      q: qs.get('q'),
      type: qs.get('type'),
      age: qs.get('age'),
      sort: qs.get('sort'),
      page: qs.get('page')
    };
    var parsed = {
      track: normTrack(raw.track),
      city: raw.city != null ? String(raw.city).trim() : '',
      q: raw.q != null ? String(raw.q).trim() : '',
      type: normType(raw.type) || 'all',
      age: normAge(raw.age),
      sort: normSort(raw.sort),
      page: Math.max(1, parseInt(raw.page, 10) || 1)
    };
    parsed.contextual = Boolean(
      parsed.track || parsed.city || parsed.q ||
      parsed.type !== 'all' || parsed.age !== 0 ||
      parsed.sort !== 'new' || parsed.page > 1);
    return parsed;
  }

  global.NSJobsLinks = {
    TRACKS: TRACKS,
    TRACK_ALIASES: TRACK_ALIASES,
    SORTS: SORTS,
    TYPES: TYPES,
    AGES: AGES,
    normTrack: normTrack,
    buildQuery: buildQuery,
    buildJobsUrl: buildJobsUrl,
    parseJobsUrl: parseJobsUrl
  };
})(typeof window !== 'undefined' ? window : this);
