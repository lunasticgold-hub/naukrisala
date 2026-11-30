/* AI Tools hero motion — ai-tools.html only.
   Progressive enhancement: without JS every row shows its final state.
   Reduced motion: this file does nothing (final state stays, hover/focus
   colour changes still work via CSS). No library, no external requests. */
(function () {
  'use strict';

  var section = document.getElementById('tools');
  if (!section) return;
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

  var rows = Array.prototype.slice.call(section.querySelectorAll('.td-row[data-demo]'));
  if (!rows.length) return;

  var timers = [];
  var rafIds = [];
  var io = null;

  function later(fn, ms) {
    var id = setTimeout(fn, ms);
    timers.push(id);
    return id;
  }
  function raf(fn) {
    var id = requestAnimationFrame(fn);
    rafIds.push(id);
    return id;
  }
  function clearAll() {
    timers.forEach(clearTimeout);
    timers = [];
    rafIds.forEach(cancelAnimationFrame);
    rafIds = [];
  }
  window.addEventListener('pagehide', function () {
    clearAll();
    if (io) io.disconnect();
  });

  /* ---- helpers ---- */
  function on(el, cls) { if (el) el.classList.add(cls); }
  function off(el, cls) { if (el) el.classList.remove(cls); }
  function q(row, sel) { return row.querySelector(sel); }
  function qa(row, sel) { return Array.prototype.slice.call(row.querySelectorAll(sel)); }

  /* Smooth count 0 -> target over `dur` ms (ease-out, no bounce). */
  function countUp(el, target, dur) {
    if (!el) return;
    var start = null;
    function step(ts) {
      if (start === null) start = ts;
      var p = Math.min((ts - start) / dur, 1);
      var eased = 1 - (1 - p) * (1 - p);
      el.textContent = String(Math.round(target * eased));
      if (p < 1) raf(step);
      else el.textContent = String(target);
    }
    raf(step);
  }

  /* Split the Socrates question into word-groups (once, at init). The full
     text stays in the HTML, so no-JS and screen readers see it unchanged. */
  (function splitQuestion() {
    var row = section.querySelector('.td-row[data-demo="socrates"]');
    if (!row) return;
    var qEl = q(row, '[data-q]');
    if (!qEl) return;
    var words = qEl.textContent.trim().split(/\s+/);
    if (words.length < 3) return;
    var groups = [words.slice(0, 5).join(' '), words.slice(5, 8).join(' '), words.slice(8).join(' ')]
      .filter(function (g) { return g.length > 0; });
    qEl.textContent = '';
    groups.forEach(function (g, i) {
      var sp = document.createElement('span');
      sp.className = 'td-qg';
      sp.setAttribute('data-qg', '');
      sp.textContent = g;
      qEl.appendChild(sp);
      if (i < groups.length - 1) qEl.appendChild(document.createTextNode(' '));
    });
  })();

  /* ---- reset a row to its demo start state (instant, no transitions) ---- */
  function resetRow(row) {
    row.classList.add('td-reset', 'td-playing');
    qa(row, '.td-on').forEach(function (el) { el.classList.remove('td-on'); });
    off(q(row, '[data-edd]'), 'td-pulse');
    off(q(row, '[data-em]'), 'td-em-on');
    off(q(row, '[data-chipgroup]'), 'td-group-em');
    var caret = q(row, '.td-caret');
    if (caret) caret.remove();
    var num = q(row, '[data-count]');
    if (num) num.textContent = '0';
    var timer = q(row, '[data-timer]');
    if (timer) timer.textContent = '24:16';
    var edd = q(row, '[data-edd]');
    if (edd) { edd.textContent = 'EDD'; edd.classList.remove('add'); }
    var bar = q(row, '[data-bar]');
    if (bar) bar.classList.add('td-bar-zero');
    void row.offsetWidth; // force reflow so the reset applies instantly
    row.classList.remove('td-reset');
  }

  /* ---- the four demonstrations ---- */
  function demoApply(row) {
    var num = q(row, '[data-count]');
    var word = q(row, '[data-word]');
    var chips = qa(row, '[data-chip]');
    var edd = q(row, '[data-edd]');
    countUp(num, 50, 700);
    later(function () { on(word, 'td-on'); }, 750);
    chips.slice(0, 3).forEach(function (chip, i) {
      later(function () { on(chip, 'td-on'); }, 950 + i * 120);
    });
    later(function () { on(edd, 'td-on'); }, 1350); // neutral "EDD" first
    later(function () {
      edd.textContent = '+ EDD added';
      edd.classList.add('add');
      edd.classList.add('td-pulse');
    }, 1600);
    later(function () { finish(row); }, 2100);
  }

  function demoEvaluator(row) {
    var num = q(row, '[data-count]');
    var bar = q(row, '[data-bar]');
    var verdict = qa(row, '[data-reveal]')[0];
    var fix = qa(row, '[data-reveal]')[1];
    var em = q(row, '[data-em]');
    countUp(num, 72, 700);
    later(function () { off(bar, 'td-bar-zero'); }, 50); // bar fills with the count
    later(function () { on(verdict, 'td-on'); }, 800);
    later(function () { on(fix, 'td-on'); }, 1050);
    later(function () { on(em, 'td-em-on'); }, 1300);
    later(function () { off(em, 'td-em-on'); }, 1900);
    later(function () { finish(row); }, 2000);
  }

  function demoSocrates(row) {
    var meta = q(row, '[data-fade]');
    var timer = q(row, '[data-timer]');
    var groups = qa(row, '[data-qg]');
    var qEl = q(row, '[data-q]');
    later(function () { on(meta, 'td-on'); }, 100);
    later(function () { if (timer) timer.textContent = '24:15'; }, 1100);
    later(function () { if (timer) timer.textContent = '24:14'; }, 2100);
    var caret = document.createElement('span');
    caret.className = 'td-caret';
    caret.setAttribute('aria-hidden', 'true');
    groups.forEach(function (g, i) {
      later(function () {
        on(g, 'td-on');
        if (i === 0 && qEl) qEl.appendChild(caret);
      }, 350 + i * 220);
    });
    later(function () { if (caret.parentNode) caret.remove(); }, 350 + groups.length * 220 + 150);
    later(function () { finish(row); }, 2400);
  }

  function demoSkillgap(row) {
    var num = q(row, '[data-count]');
    var bar = q(row, '[data-bar]');
    var count = q(row, '[data-reveal]');
    var ticks = qa(row, '.td-ticks i.on');
    var chips = qa(row, '[data-chip]');
    var group = q(row, '[data-chipgroup]');
    countUp(num, 70, 700);
    later(function () { off(bar, 'td-bar-zero'); }, 50);
    later(function () { on(count, 'td-on'); }, 800);
    ticks.forEach(function (t, i) {
      later(function () { on(t, 'td-on'); }, 1000 + i * 60);
    });
    chips.forEach(function (chip, i) {
      later(function () { on(chip, 'td-on'); }, 1450 + i * 120);
    });
    later(function () { on(group, 'td-group-em'); }, 1850);
    later(function () { finish(row); }, 2150);
  }

  var demos = {
    apply: demoApply,
    evaluator: demoEvaluator,
    socrates: demoSocrates,
    skillgap: demoSkillgap
  };

  function finish(row) {
    row.classList.remove('td-playing');
    qa(row, '.td-on').forEach(function (el) { el.classList.remove('td-on'); });
    off(q(row, '[data-edd]'), 'td-pulse');
    row._running = false;
  }

  function playDemo(row) {
    if (row._running) return;
    row._running = true;
    resetRow(row);
    var fn = demos[row.getAttribute('data-demo')];
    if (fn) fn(row);
    else finish(row);
  }

  function playAll(baseDelay) {
    rows.forEach(function (row, i) {
      later(function () { playDemo(row); }, baseDelay + i * 110);
    });
  }

  /* ---- entrance: only hide rows after JS has loaded, and only if the
     rows are below the fold (no flash when they are already in view) ---- */
  var list = section.querySelector('.td-list');
  function listInView() {
    if (!list) return true;
    var r = list.getBoundingClientRect();
    return r.top < window.innerHeight && r.bottom > 0;
  }

  if (!('IntersectionObserver' in window)) {
    playAll(100);
  } else if (listInView()) {
    playAll(100); // already visible: skip the entrance, run the demos
  } else {
    section.classList.add('td-prepped');
    io = new IntersectionObserver(function (entries) {
      if (!entries[0].isIntersecting) return;
      io.disconnect();
      io = null;
      rows.forEach(function (r) { r.classList.add('td-in'); });
      playAll(450);
    }, { threshold: 0.15, rootMargin: '0px 0px -70px 0px' });
    io.observe(list);
  }

  /* ---- replay: hover or keyboard focus replays only that row's demo,
     debounced so rapid pointer movement cannot restart it constantly ---- */
  rows.forEach(function (row) {
    function maybeReplay() {
      if (row._running) return;
      var now = Date.now();
      if (row._lastReplay && now - row._lastReplay < 900) return;
      row._lastReplay = now;
      playDemo(row);
    }
    row.addEventListener('mouseenter', maybeReplay);
    row.addEventListener('focusin', maybeReplay);
  });
})();
