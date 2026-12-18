/* Lead-capture popup (2026-12-04, v4 2026-12-05, short form 2026-12-18).
 *
 * Single white panel. Since the closing homepage demo form was
 * removed (2026-12-18) this popup is the only demo-booking route,
 * so the form asks three required fields (full name, mobile number,
 * course of interest) plus optional email and a required consent
 * checkbox. The questions removed from the form (job title,
 * graduation year, total work experience, current profile) are sent
 * empty; the Apps Script handler and Google Form treat them, and
 * email, as optional. Field names and the endpoint are unchanged.
 *
 * Triggers:
 *   - Any "Book free demo" link (#demo) opens it in place, always,
 *     even after an earlier dismissal this session. Arrivals on the
 *     homepage via /#demo (from pages without the popup) open it too.
 *   - Auto-open at most once per session: after 15 seconds (timed
 *     auto-open restored on owner's order 2026-12-18), or sooner on
 *     desktop exit intent / 60% scroll on touch devices. Dismissing it
 *     (close button, click outside, Escape) stops any further
 *     auto-open this session.
 *
 * Dialog behaviour: role="dialog" aria-modal="true" labelled by the
 * heading; Escape closes; Tab focus is trapped inside while open;
 * closing returns focus to the element that opened it. Touch
 * devices do not autofocus a field (no keyboard pop-up); focus goes
 * to the heading instead.
 *
 * Submit flow: client validation -> POST JSON to the Apps Script web
 * app in data-endpoint (the single config point, set in
 * tools/popup_leads.py) -> the script creates exactly ONE Google
 * Form response server-side and returns {ok:true} -> branded inline
 * confirmation. An opaque or failed response is never treated as
 * success: entries are preserved and the submit button (the retry
 * action) is re-enabled. Double-clicks are blocked by the `sending`
 * flag + a disabled button; retries after a lost response cannot
 * duplicate, because the Apps Script dedupes on submissionId.
 * Page URL is auto-captured from location.href. No PII is ever put
 * in a URL, an analytics event, or a log.
 */
(function () {
  var overlay = document.getElementById('popupLeads');
  if (!overlay) return;
  var form = document.getElementById('popupLeadsForm');
  var status = document.getElementById('popupLeadsStatus');
  var submit = document.getElementById('popupLeadsSubmit');
  var success = document.getElementById('popupLeadsSuccess');
  var closeBtn = document.getElementById('popupLeadsClose');
  var successClose = document.getElementById('popupLeadsSuccessClose');
  var heading = document.getElementById('popupLeadsTitle');
  var courseSelect = document.getElementById('pl-course');
  if (!form || !status || !submit || !closeBtn) return;

  var SESSION_KEY = 'ns-popup-leads';
  var MOBILE_SCROLL_FRACTION = 0.6;
  var sending = false;
  var lastFocus = null;

  function seen() {
    try { return sessionStorage.getItem(SESSION_KEY) === '1'; } catch (e) { return false; }
  }
  function markSeen() {
    try { sessionStorage.setItem(SESSION_KEY, '1'); } catch (e) {}
  }
  function isTouch() {
    return !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
  }

  // Preselect the page's course: data-course is a display name on
  // the homepage/AML page and a slug on other course pages.
  if (courseSelect) {
    var pageCourse = overlay.getAttribute('data-course') || '';
    for (var i = 0; i < courseSelect.options.length; i++) {
      var opt = courseSelect.options[i];
      if (opt.value === pageCourse || opt.getAttribute('data-slug') === pageCourse) {
        courseSelect.selectedIndex = i;
        break;
      }
    }
  }

  function showStatus(msg, kind) {
    status.hidden = false;
    status.textContent = msg;
    status.className = 'popup-leads-status' + (kind ? ' ' + kind : '');
  }
  function setError(id, msg) {
    var err = document.getElementById(id + '-error');
    var input = document.getElementById(id);
    if (err) { err.hidden = false; err.textContent = msg; }
    if (input) { input.setAttribute('aria-invalid', 'true'); }
  }
  function clearError(id) {
    var err = document.getElementById(id + '-error');
    var input = document.getElementById(id);
    if (err) { err.hidden = true; err.textContent = ''; }
    if (input) { input.removeAttribute('aria-invalid'); }
  }

  function openPopup(opener) {
    lastFocus = opener || document.activeElement;
    overlay.hidden = false;
    document.body.style.overflow = 'hidden';
    markSeen();
    if (isTouch()) {
      if (heading) heading.focus();
    } else {
      var first = document.getElementById('pl-name');
      if (first) first.focus();
    }
  }
  function closePopup() {
    overlay.hidden = true;
    document.body.style.overflow = '';
    markSeen();
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  // Auto-open, once per session, never after dismissal: timed
  // auto-open after 15 seconds (restored on owner's order
  // 2026-12-18), or sooner on exit intent (desktop) / 60% scroll
  // (touch devices), whichever comes first.
  if (!seen()) {
    setTimeout(function () {
      if (!seen() && overlay.hidden) openPopup(null);
    }, 15000);
    if (isTouch()) {
      var onScroll = function () {
        var doc = document.documentElement;
        var past = (window.scrollY || window.pageYOffset || 0) + window.innerHeight;
        if (past >= doc.scrollHeight * MOBILE_SCROLL_FRACTION) {
          window.removeEventListener('scroll', onScroll);
          if (!seen() && overlay.hidden) openPopup(null);
        }
      };
      window.addEventListener('scroll', onScroll, { passive: true });
    } else {
      var onMouseOut = function (e) {
        if (!e.relatedTarget && e.clientY <= 0) {
          document.removeEventListener('mouseout', onMouseOut);
          if (!seen() && overlay.hidden) openPopup(null);
        }
      };
      document.addEventListener('mouseout', onMouseOut);
    }
  }

  // Every "Book free demo" link opens the form in place, on the
  // homepage and on course pages alike.
  document.addEventListener('click', function (e) {
    var link = e.target && e.target.closest ? e.target.closest('a[href]') : null;
    if (!link) return;
    var href = link.getAttribute('href') || '';
    if (href !== '#demo' && href !== './#demo' && href !== '/#demo') return;
    e.preventDefault();
    openPopup(link);
  });
  function openFromDemoHash() {
    if (overlay.getAttribute('data-trigger') !== 'home') return;
    if (window.location.hash !== '#demo') return;
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
    openPopup(null);
  }
  window.addEventListener('hashchange', openFromDemoHash);
  openFromDemoHash();

  closeBtn.addEventListener('click', closePopup);
  if (successClose) successClose.addEventListener('click', closePopup);
  overlay.addEventListener('click', function (e) {
    if (e.target === overlay) closePopup();
  });
  document.addEventListener('keydown', function (e) {
    if (overlay.hidden) return;
    if (e.key === 'Escape') { closePopup(); return; }
    if (e.key !== 'Tab') return;
    // Focus trap: keep Tab / Shift+Tab inside the dialog.
    var focusables = overlay.querySelectorAll(
      'button:not([disabled]), input:not([disabled]), select:not([disabled]), ' +
      'a[href], [tabindex="-1"]');
    var visible = [];
    for (var i = 0; i < focusables.length; i++) {
      if (focusables[i].offsetParent !== null || focusables[i] === heading) {
        visible.push(focusables[i]);
      }
    }
    if (!visible.length) return;
    var firstEl = visible[0];
    var lastEl = visible[visible.length - 1];
    if (e.shiftKey && document.activeElement === firstEl) {
      e.preventDefault();
      lastEl.focus();
    } else if (!e.shiftKey && document.activeElement === lastEl) {
      e.preventDefault();
      firstEl.focus();
    }
  });

  function val(id) {
    var el = document.getElementById(id);
    return el ? el.value.replace(/^\s+|\s+$/g, '') : '';
  }

  function validate() {
    var ok = true;
    var name = val('pl-name');
    var phoneRaw = val('pl-phone').replace(/[^0-9]/g, '');
    var course = courseSelect ? courseSelect.value : '';
    var email = val('pl-email');
    var consentEl = document.getElementById('pl-consent');
    var consent = !!(consentEl && consentEl.checked);
    ['pl-name', 'pl-phone', 'pl-course', 'pl-email', 'pl-consent'].forEach(clearError);
    if (name.length < 2) { setError('pl-name', 'Please enter your full name.'); ok = false; }
    if (!/^[6-9]\d{9}$/.test(phoneRaw)) { setError('pl-phone', 'Please enter a valid 10-digit mobile number.'); ok = false; }
    if (!course) { setError('pl-course', 'Please choose a course.'); ok = false; }
    if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { setError('pl-email', 'Please enter a valid email address, or leave it blank.'); ok = false; }
    if (!consent) { setError('pl-consent', 'Please tick the box so we can contact you.'); ok = false; }
    return ok ? { name: name, phone: '+91 ' + phoneRaw, course: course, email: email } : null;
  }

  function submissionId() {
    try {
      if (window.crypto && crypto.randomUUID) return 'ns-popup-' + crypto.randomUUID();
    } catch (e) {}
    return 'ns-popup-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10);
  }

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (sending) return;
    var values = validate();
    if (!values) {
      showStatus('Please fix the highlighted fields and try again.', 'error');
      var bad = form.querySelector('[aria-invalid="true"]');
      if (bad) { bad.focus(); }
      return;
    }
    var endpoint = overlay.getAttribute('data-endpoint') || '';
    if (!endpoint) {
      showStatus('We could not reach the advisor service right now. Your details are still in the form. Please try again in a moment.', 'error');
      return;
    }
    sending = true;
    submit.disabled = true;
    submit.textContent = 'Sending\u2026';
    var ctrl = ('AbortController' in window) ? new AbortController() : null;
    var timer = null;
    if (ctrl) { timer = setTimeout(function () { ctrl.abort(); }, 15000); }
    var opts = {
      method: 'POST',
      headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body: JSON.stringify({
        name: values.name, email: values.email, phone: values.phone,
        jobTitle: '', gradYear: '', workExperience: '',
        currentProfile: '',
        course: values.course,
        pageUrl: window.location.href, submissionId: submissionId()
      })
    };
    if (ctrl) { opts.signal = ctrl.signal; }
    fetch(endpoint, opts).then(function (resp) {
      if (!resp.ok) throw new Error('HTTP ' + resp.status);
      return resp.json();
    }).then(function (data) {
      if (!data || !data.ok) throw new Error('not accepted');
      form.hidden = true;
      status.hidden = true;
      success.hidden = false;
      if (successClose) successClose.focus();
    }).catch(function () {
      showStatus('We could not send your request right now. Your details are still in the form. Please try again.', 'error');
      submit.disabled = false;
      submit.innerHTML = 'REQUEST A CALL <span class="arr" aria-hidden="true">&rarr;</span>';
    }).finally(function () {
      sending = false;
      if (timer) clearTimeout(timer);
    });
  });
})();
