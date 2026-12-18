/* Lead-capture popup (2026-12-04, v4 2026-12-05).
 *
 * Single white panel, 7 fields (2026-12-08: graduation year is now
 * a short answer the visitor types; "Total work experience" and
 * "Current profile" added as required short answers).
 * Triggers, once per session (sessionStorage):
 *   - course pages (default): ~4 seconds after the page opens.
 *   - homepage (data-trigger="home" on the overlay): 30 seconds on
 *     the page OR scrolled past ~50%, whichever comes first.
 * Close button, click-outside, and Escape dismiss. The markup is
 * only included on course pages + the homepage.
 * Explicit Book demo links (#demo) always open it, even if the
 * automatic popup was already seen or dismissed this session.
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
 *
 * Course and page URL are auto-captured: course from the overlay's
 * data-course attribute (set per page by the generator; "Homepage"
 * on the homepage), page URL from location.href. No PII is ever put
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
  if (!form || !status || !submit || !closeBtn) return;

  var SESSION_KEY = 'ns-popup-leads';
  var DELAY_MS = 4000;
  var HOME_DELAY_MS = 30000;
  var HOME_SCROLL_FRACTION = 0.5;
  var sending = false;
  var lastFocus = null;

  function seen() {
    try { return sessionStorage.getItem(SESSION_KEY) === '1'; } catch (e) { return false; }
  }
  function markSeen() {
    try { sessionStorage.setItem(SESSION_KEY, '1'); } catch (e) {}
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

  function openPopup(force) {
    if (!force && seen()) return;
    lastFocus = document.activeElement;
    overlay.hidden = false;
    document.body.style.overflow = 'hidden';
    markSeen();
    var first = document.getElementById('pl-name');
    if (first) first.focus();
  }
  function closePopup() {
    overlay.hidden = true;
    document.body.style.overflow = '';
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  if (!seen()) {
    if (overlay.getAttribute('data-trigger') === 'home') {
      // Homepage: 30s on the page OR scrolled past ~50%,
      // whichever comes first. Either path cancels the other.
      var homeTimer = setTimeout(openPopup, HOME_DELAY_MS);
      var onHomeScroll = function () {
        var doc = document.documentElement;
        var past = (window.scrollY || window.pageYOffset || 0) + window.innerHeight;
        if (past >= doc.scrollHeight * HOME_SCROLL_FRACTION) {
          clearTimeout(homeTimer);
          window.removeEventListener('scroll', onHomeScroll);
          openPopup();
        }
      };
      window.addEventListener('scroll', onHomeScroll, { passive: true });
    } else {
      setTimeout(openPopup, DELAY_MS);
    }
  }
  document.addEventListener('click', function (e) {
    var link = e.target && e.target.closest ? e.target.closest('a[href]') : null;
    if (!link) return;
    var href = link.getAttribute('href') || '';
    if (href !== '#demo' && href !== './#demo' && href !== '/#demo') return;
    // On course pages, let ./#demo navigate home; the homepage then
    // opens the popup from the hash. On the homepage, open in place.
    if (overlay.getAttribute('data-trigger') !== 'home') return;
    e.preventDefault();
    openPopup(true);
  });
  function openFromDemoHash() {
    if (overlay.getAttribute('data-trigger') !== 'home') return;
    if (window.location.hash !== '#demo') return;
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
    openPopup(true);
  }
  window.addEventListener('hashchange', openFromDemoHash);
  openFromDemoHash();
  closeBtn.addEventListener('click', closePopup);
  if (successClose) successClose.addEventListener('click', closePopup);
  overlay.addEventListener('click', function (e) {
    if (e.target === overlay) closePopup();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && !overlay.hidden) closePopup();
  });

  function val(id) {
    var el = document.getElementById(id);
    return el ? el.value.replace(/^\s+|\s+$/g, '') : '';
  }

  function validate() {
    var ok = true;
    var name = val('pl-name');
    var email = val('pl-email');
    var phoneRaw = val('pl-phone').replace(/[^0-9]/g, '');
    var job = val('pl-job');
    var grad = val('pl-gradyear');
    var workExp = val('pl-workexp');
    var profile = val('pl-profile');
    ['pl-name', 'pl-email', 'pl-phone', 'pl-job', 'pl-gradyear', 'pl-workexp', 'pl-profile'].forEach(clearError);
    if (name.length < 2) { setError('pl-name', 'Please enter your name.'); ok = false; }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { setError('pl-email', 'Please enter a valid email address.'); ok = false; }
    if (!/^[6-9]\d{9}$/.test(phoneRaw)) { setError('pl-phone', 'Please enter a valid 10-digit mobile number.'); ok = false; }
    if (job.length < 2) { setError('pl-job', 'Please enter your job title.'); ok = false; }
    if (grad.length < 2) { setError('pl-gradyear', 'Please enter your graduation year.'); ok = false; }
    if (workExp.length < 2) { setError('pl-workexp', 'Please enter your total work experience.'); ok = false; }
    if (profile.length < 2) { setError('pl-profile', 'Please enter your current profile.'); ok = false; }
    return ok ? { name: name, email: email, phone: '+91 ' + phoneRaw, jobTitle: job, gradYear: grad, workExperience: workExp, currentProfile: profile } : null;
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
    var course = overlay.getAttribute('data-course') || '';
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
        jobTitle: values.jobTitle, gradYear: values.gradYear,
        workExperience: values.workExperience,
        currentProfile: values.currentProfile,
        course: course,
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
