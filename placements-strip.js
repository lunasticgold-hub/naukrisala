/* Placements strip + track-record grid.
   Live data comes from Supabase table ns_placements (published rows only,
   anon key, RLS enforced). If the fetch fails, times out or returns no
   rows, rendering falls back to window.NS_PLACEMENTS (placements.js,
   built by tools/build_placements.py from track-record.html) so the
   strip never breaks.
   A company name/logo renders whenever one is saved. The LinkedIn URL is
   optional; when saved, clicking the card opens it in a new tab.
   Strip behaviour: auto-scrolls left on its own AND stays manually
   scrollable (drag / swipe / keyboard). Auto-scroll pauses only while
   the user is actively dragging or right after an arrow tap, then
   resumes. Merely hovering the strip does NOT stop it. */
(function () {
  var SUPABASE_URL = "https://ccibsfsnnyqdazomwrbw.supabase.co";
  var SUPABASE_ANON_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImNjaWJzZnNubnlxZGF6b213cmJ3Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTQ4MzM3NzYsImV4cCI6MjExMDQwOTc3Nn0.bvVwkLeM6lIVLRfmjSeQ6qPY3SBo5mvMOVV7H1KAzvg";
  // company/company_logo are aliased from the public generated columns.
  var COLS = "name,photo_url,track,course,placed_text,jump_text,before_text," +
    "after_text,quote,company:company_public,company_logo:company_logo_public," +
    "linkedin_url,sort_order";

  var sections = document.querySelectorAll('.pl-strip');
  var storiesGrid = document.getElementById('storiesGrid');
  if (!sections.length && !storiesGrid) return;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  // Logo is optional and hides
  // itself if the file is missing, so a bad filename never breaks a card.
  function companyHTML(p, cls) {
    if (!p.company && !p.company_logo) return '';
    var logo = '';
    // A file in assets/logos, or a logo uploaded from the admin panel.
    var uploaded = SUPABASE_URL + '/storage/v1/object/public/site-photos/';
    if (p.company_logo && (p.company_logo.indexOf(uploaded) === 0 ||
        /^[a-z0-9._\/-]+$/i.test(p.company_logo))) {
      var src = p.company_logo.indexOf('/') !== -1
        ? p.company_logo : 'assets/logos/' + p.company_logo;
      logo = '<img class="' + cls + '-logo" src="' + esc(src) + '" alt="" ' +
        'loading="lazy" decoding="async" draggable="false" onerror="this.remove()">';
    }
    return '<p class="' + cls + '">' + logo +
      (p.company ? '<span>' + esc(p.company) + '</span>' : '') + '</p>';
  }

  // Whole-card link, only for real linkedin.com addresses.
  function linkHTML(p) {
    var u = String(p.linkedin || '').trim();
    if (!/^https?:\/\/([a-z0-9-]+\.)*linkedin\.com\//i.test(u)) return '';
    return '<a class="pl-link" href="' + esc(u) + '" target="_blank" ' +
      'rel="noopener nofollow" draggable="false" aria-label="' +
      esc(p.name) + ' on LinkedIn (opens in a new tab)"></a>';
  }

  function injectCSS() {
    if (document.getElementById('pl-company-css')) return;
    var st = document.createElement('style');
    st.id = 'pl-company-css';
    st.textContent =
      '.pl-card,.persona{position:relative}' +
      '.pl-link{position:absolute;inset:0;border-radius:inherit;z-index:1}' +
      '.pl-link:focus-visible{outline:3px solid #3252A4;outline-offset:-3px}' +
      '.pl-company{display:flex;align-items:center;justify-content:center;gap:8px;' +
      'margin:10px 0 0;font-size:13.5px;font-weight:600;color:var(--ink2,#333)}' +
      '.pl-company-logo{height:20px;width:auto;max-width:90px;object-fit:contain}' +
      '.persona-company{display:flex;align-items:center;gap:8px;margin:0 0 10px;' +
      'font-size:14px;font-weight:600;color:var(--ink2,#333)}' +
      '.persona-company-logo{height:22px;width:auto;max-width:110px;object-fit:contain}';
    document.head.appendChild(st);
  }

  function normalizeLive(rows) {
    return rows.map(function (r) {
      return {
        name: r.name, photo: r.photo_url, track: r.track, course: r.course,
        placed: r.placed_text, jump: r.jump_text, before: r.before_text,
        after: r.after_text, quote: r.quote, company: r.company,
        company_logo: r.company_logo, linkedin: r.linkedin_url
      };
    });
  }

  function fetchLive() {
    var url = SUPABASE_URL + '/rest/v1/ns_placements?select=' + COLS +
      '&published=eq.true&order=sort_order.asc,created_at.asc';
    var ctrl = ('AbortController' in window) ? new AbortController() : null;
    var timer = ctrl ? setTimeout(function () { ctrl.abort(); }, 1500) : null;
    return fetch(url, {
      headers: {
        'apikey': SUPABASE_ANON_KEY,
        'Authorization': 'Bearer ' + SUPABASE_ANON_KEY
      },
      signal: ctrl ? ctrl.signal : undefined
    }).then(function (res) {
      if (timer) clearTimeout(timer);
      if (!res.ok) throw new Error('placements fetch ' + res.status);
      return res.json();
    }).then(function (rows) {
      if (!rows || !rows.length) throw new Error('placements empty');
      return normalizeLive(rows);
    });
  }

  function cardHTML(p) {
    return '<article class="pl-card">' +
      '<img class="pl-photo" src="' + esc(p.photo) + '" width="96" height="96" alt="' + esc(p.name) +
      '" loading="lazy" decoding="async" draggable="false">' +
      '<h3 class="pl-name">' + esc(p.name) + '</h3>' +
      (p.after ? '<p class="pl-after">' + esc(p.after) + '</p>' : '') +
      '<p class="pl-meta">' + esc([p.track, p.placed].filter(Boolean).join(' · ')) + '</p>' +
      companyHTML(p, 'pl-company') + linkHTML(p) +
      '</article>';
  }

  function personaHTML(p) {
    var fine = [p.track, p.placed].filter(Boolean).join(' · ');
    return '<div class="persona">' +
      '<img decoding="async" loading="lazy" class="persona-avatar" src="' + esc(p.photo) +
      '" width="56" height="56" alt="' + esc(p.name) + '">' +
      '<h3>' + esc(p.name) + '</h3>' +
      '<p class="fine" style="margin-bottom:10px">' + esc(fine) +
      (p.jump ? ' · <b>' + esc(p.jump) + '</b>' : '') + '</p>' +
      companyHTML(p, 'persona-company') +
      (p.before || p.after
        ? '<p>' + (p.before ? '<b>Before:</b> ' + esc(p.before) : '') +
          (p.before && p.after ? '<br>' : '') +
          (p.after ? '<b>After:</b> ' + esc(p.after) : '') + '</p>' : '') +
      (p.quote
        ? '<p style="margin-top:12px"><em>&ldquo;' + esc(p.quote) + '&rdquo;</em></p>' : '') + linkHTML(p) +
      '</div>';
  }

  function initStrips(data) {
    var reduceMotion = window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    sections.forEach(function (section) {
      var track = section.querySelector('.pl-track');
      if (!track) return;
      // Course pages carry data-course and show only that course's
      // stories (owner order 2026-12-16); homepage has no data-course
      // and stays mixed with all stories.
      var course = section.getAttribute('data-course');
      var mine = course ? data.filter(function (p) { return p.course === course; }) : data;
      if (!mine.length) { section.hidden = true; return; }
      var countEl = section.querySelector('[data-pl-count]');
      if (countEl) countEl.textContent = mine.length;

      var half = mine.map(cardHTML).join('');
      track.innerHTML = half + half;
      var cards = track.querySelectorAll('.pl-card');
      if (!cards.length) return;
      var halfCount = cards.length / 2;
      // Exact width of one set (incl. gaps): distance between the first card
      // of each copy. This is what the loop wraps on, so the seam is invisible.
      var setWidth = cards[halfCount].offsetLeft - cards[0].offsetLeft;
      var speed = parseFloat(section.getAttribute('data-speed')) || 40; // px/s; homepage strip sets data-speed="30"

      var paused = reduceMotion;
      var resumeTimer = null;
      var timer = null;
      var last = 0;
      // Authoritative scroll position (fractional). scrollLeft alone cannot
      // hold sub-pixel steps: adding 0.25px to it rounds back to where it
      // started, so the drift never accumulates. pos keeps the true total
      // and scrollLeft is set from it each tick.
      var pos = 0;
      var fromTick = false;

      // Timer-driven, not rAF: rAF never fires while the tab is hidden or
      // throttled, which left the strip frozen. A 25ms interval keeps the
      // drift alive everywhere; movement is time-based, so a throttled
      // interval just takes bigger steps instead of stalling.
      function tick() {
        if (paused || reduceMotion) return;
        var now = performance.now();
        if (!last) last = now;
        var dt = now - last; last = now;
        if (dt > 250) dt = 250; // tab was hidden/throttled: no big jump
        pos += (dt / 1000) * speed; // slow drift, right to left
        if (pos >= setWidth) pos -= setWidth;
        fromTick = true;
        track.scrollLeft = pos;
      }
      function start() {
        if (reduceMotion || timer) return;
        last = 0;
        pos = track.scrollLeft;
        timer = setInterval(tick, 25);
      }
      function pause(ms) {
        paused = true;
        if (timer) { clearInterval(timer); timer = null; }
        if (resumeTimer) clearTimeout(resumeTimer);
        if (!reduceMotion) {
          // Self-healing: even a pause with no resume (lost pointerup,
          // touchstart without touchend, tab hidden) restarts on its own.
          resumeTimer = setTimeout(function () {
              paused = false; start();
          }, ms || 8000);
        }
      }
      // Keep the loop seamless if the user scrolls manually to an edge.
      // A scroll fired by our own tick is ignored (pos is authoritative);
      // a manual scroll re-syncs pos so the drift resumes from where the
      // user left it.
      track.addEventListener('scroll', function () {
        if (fromTick) { fromTick = false; return; }
        if (track.scrollLeft >= setWidth) track.scrollLeft -= setWidth;
        else if (track.scrollLeft < 0) track.scrollLeft += setWidth;
        pos = track.scrollLeft;
      }, { passive: true });

      // Drag to scroll (mouse). Touch scrolls natively; pause auto-scroll
      // while the finger is down and resume after release.
      var dragging = false, startX = 0, startLeft = 0, moved = 0;
      track.addEventListener('pointerdown', function (e) {
        if (e.pointerType === 'touch') { pause(0); return; }
        dragging = true; moved = 0; startX = e.clientX; startLeft = track.scrollLeft;
        pause(0);
      });
      track.addEventListener('pointermove', function (e) {
        if (!dragging) return;
        if (!e.buttons) { endDrag(); return; }
        var dx = e.clientX - startX;
        moved = Math.max(moved, Math.abs(dx));
        // Capture only once it is a drag: capturing on press would send the
        // click to the track instead of the card link.
        if (moved > 6 && !track.hasPointerCapture(e.pointerId)) {
          try { track.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
        }
        track.scrollLeft = startLeft - dx;
      });
      function endDrag() {
        if (!dragging && !paused) return;
        dragging = false;
        pause(3000);
      }
      track.addEventListener('pointerup', endDrag);
      track.addEventListener('pointercancel', endDrag);
      track.addEventListener('touchstart', function () { pause(0); }, { passive: true });
      track.addEventListener('touchend', function () { pause(3000); });
      track.addEventListener('click', function (e) {
        if (moved > 6) { e.preventDefault(); e.stopPropagation(); moved = 0; }
      }, true);
      // Stop entirely when the tab is hidden; resume shortly after it returns.
      document.addEventListener('visibilitychange', function () {
        if (document.hidden) pause(0); else pause(1500);
      });

      // Previous / next controls (audit fix 17, 18 Dec 2026; pause
      // button removed 18 Dec 2026 on the owner's order).
      // 44px targets; arrows move one card.
      var controls = document.createElement('div');
      controls.className = 'pl-controls';
      controls.innerHTML =
        '<button type="button" class="pl-arrow pl-prev" aria-label="Previous placements">&larr;</button>' +
        '<button type="button" class="pl-arrow pl-next" aria-label="Next placements">&rarr;</button>';
      track.parentNode.insertBefore(controls, track.nextSibling);
      function step(dir) {
        var card = track.querySelector('.pl-card');
        var w = card ? card.offsetWidth + 16 : 276;
        pause(3000);
        track.scrollBy({ left: dir * w, behavior: reduceMotion ? 'auto' : 'smooth' });
        setTimeout(function () { pos = track.scrollLeft; }, 450);
      }
      controls.querySelector('.pl-prev').addEventListener('click', function () { step(-1); });
      controls.querySelector('.pl-next').addEventListener('click', function () { step(1); });

      start();
    });
  }

  function initStories(data, isLive) {
    if (!storiesGrid) return;
    // Static cards already in the page are the fallback; only replace
    // them when live rows actually arrived.
    if (!isLive || !data.length) return;
    storiesGrid.innerHTML = data.map(personaHTML).join('');
    var countEl = document.getElementById('storiesCount');
    if (countEl) countEl.textContent = data.length;
  }

  injectCSS();
  var fallback = window.NS_PLACEMENTS || [];
  fetchLive().then(function (data) {
    initStrips(data);
    initStories(data, true);
  }).catch(function () {
    if (fallback.length) initStrips(fallback);
    initStories(fallback, false);
  });
})();
