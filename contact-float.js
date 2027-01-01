/* Contact float - "Chat with us" + "Call me back" cluster.
   Replaces the Maya assistant widget (removed 2026-11-20, on
   Abhigyan's order).

   Since 2026-12-18 (owner order) BOTH options open the same
   lead-capture booking popup (popup-leads.js) instead of opening
   WhatsApp or the phone dialer, so the visitor's details are
   collected and an advisor contacts them:
     - "Call me back"  -> popup heading "Request a call back",
       Phone call pre-selected, source "chat button: call back".
     - "Chat with us"  -> popup heading "Chat with an advisor",
       WhatsApp pre-selected, source "chat button: chat".
   No wa.me or tel: hrefs here. The number 81206 94235 stays as
   plain text in the bottom bar and footer for people who want to
   call directly.

   Pages that ship static popup markup already load popup-leads.js;
   on other pages this file lazy-loads popup-leads.css/.js (same
   directory as this script) on first tap, and popup-leads.js
   injects the same popup there without auto-open. Rows are real
   <button>s: Tab + Enter/Space work, Escape closes the popup and
   focus returns to the row that opened it. */
(function () {
  var ASSET_VERSION = '20270101a';
  var CHAT_SVG = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"/></svg>';
  var PHONE_SVG = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M6.62 10.79c1.44 2.83 3.76 5.14 6.59 6.59l2.2-2.2c.27-.27.67-.36 1.02-.24 1.12.37 2.33.57 3.57.57.55 0 1 .45 1 1V20c0 .55-.45 1-1 1-9.39 0-17-7.61-17-17 0-.55.45-1 1-1h3.5c.55 0 1 .45 1 1 0 1.25.2 2.45.57 3.57.11.35.03.74-.25 1.02l-2.2 2.2z"/></svg>';
  var X_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>';

  // Directory this script was loaded from ('' at site root, '../'
  // in subfolders), so lazy-loaded popup assets resolve anywhere.
  var base = '';
  var current = document.currentScript;
  if (current && current.getAttribute('src')) {
    var src = current.getAttribute('src').split('?')[0];
    base = src.slice(0, src.lastIndexOf('/') + 1);
  }

  var wrap = document.createElement('div');
  wrap.className = 'cf-cluster cf-collapsed';
  wrap.id = 'cfCluster';
  wrap.innerHTML =
    '<button class="cf-row" type="button" data-cf-mode="chat" aria-haspopup="dialog" aria-label="Chat with us">' +
      '<span class="cf-label">Chat with us</span><span class="cf-btn">' + CHAT_SVG + '</span></button>' +
    '<button class="cf-row" type="button" data-cf-mode="callback" aria-haspopup="dialog" aria-label="Call me back">' +
      '<span class="cf-label">Call me back</span><span class="cf-btn">' + PHONE_SVG + '</span></button>' +
    '<button class="cf-close" type="button" aria-label="Hide contact buttons">' + X_SVG + '</button>' +
    '<button class="cf-reopen" type="button" aria-label="Show contact buttons">' + CHAT_SVG + '</button>';
  document.body.appendChild(wrap);
  wrap.querySelector('.cf-close').addEventListener('click', function () { wrap.classList.add('cf-collapsed'); });
  wrap.querySelector('.cf-reopen').addEventListener('click', function () { wrap.classList.remove('cf-collapsed'); });

  var loading = null;
  function ensurePopup() {
    if (window.NSPopupLeads) return Promise.resolve();
    if (loading) return loading;
    loading = new Promise(function (resolve, reject) {
      if (!document.querySelector('link[href*="popup-leads.css"]')) {
        var css = document.createElement('link');
        css.rel = 'stylesheet';
        css.href = base + 'popup-leads.css?v=' + ASSET_VERSION;
        document.head.appendChild(css);
      }
      var js = document.createElement('script');
      js.src = base + 'popup-leads.js?v=' + ASSET_VERSION;
      js.onload = function () { resolve(); };
      js.onerror = function () { loading = null; reject(new Error('popup load failed')); };
      document.body.appendChild(js);
    });
    return loading;
  }


  // Mobile remediation (1 Jan 2027): on phones the sticky bar and the
  // chat cluster stay hidden until the visitor scrolls past the first
  // screen, so they never cover the headline or course chips. Desktop
  // behaviour is unchanged. Lead capture routes are untouched.
  (function () {
    var bar = document.getElementById('stickyCta');
    function update() {
      var phone = window.matchMedia && window.matchMedia('(max-width: 680px)').matches;
      var past = (window.scrollY || window.pageYOffset || 0) > window.innerHeight * 0.9;
      var show = !phone || past;
      if (bar) bar.classList.toggle('ns-bar-show', show);
      wrap.classList.toggle('cf-scroll-hidden', !show);
    }
    window.addEventListener('scroll', update, { passive: true });
    window.addEventListener('resize', update);
    update();
  })();
  var rows = wrap.querySelectorAll('.cf-row');
  for (var i = 0; i < rows.length; i++) {
    rows[i].addEventListener('click', function () {
      var row = this;
      var mode = row.getAttribute('data-cf-mode');
      ensurePopup().then(function () {
        if (window.NSPopupLeads) window.NSPopupLeads.open(mode, row);
      }).catch(function () {
        // Popup assets failed to load: fall back to the demo
        // booking route on the homepage rather than a dead tap.
        window.location.href = base + '#demo';
      });
    });
  }

  /* Hide while scrolling down, return on scroll up or when scrolling
     stops (audit fix 8, 18 Dec 2026): keeps the floating layers off
     the reading area on phones. */
  var lastY = window.scrollY || 0;
  var stopTimer = null;
  window.addEventListener('scroll', function () {
    var y = window.scrollY || 0;
    if (y > lastY + 4 && y > 120) {
      wrap.classList.add('cf-scroll-hidden');
    } else if (y < lastY - 4) {
      wrap.classList.remove('cf-scroll-hidden');
    }
    lastY = y;
    if (stopTimer) clearTimeout(stopTimer);
    stopTimer = setTimeout(function () {
      wrap.classList.remove('cf-scroll-hidden');
    }, 900);
  }, { passive: true });
})();
