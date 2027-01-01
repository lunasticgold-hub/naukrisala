/* Lead-capture popup (2026-12-04, v4 2026-12-05, short form
 * 2026-12-18, chat-button lead modes 2026-12-18).
 *
 * ONE popup, ONE form, ONE destination for every lead route:
 *   - "Book free demo" buttons (mode "demo", the original heading,
 *     no contact preference pre-selected, source "book demo button")
 *   - Floating "Call me back" (mode "callback", heading "Request a
 *     call back", Phone call pre-selected, source
 *     "chat button: call back")
 *   - Floating "Chat with us" (mode "chat", heading "Chat with an
 *     advisor", WhatsApp pre-selected, source "chat button: chat")
 * The floating buttons no longer open WhatsApp or the dialer; they
 * collect the visitor's details here instead (owner order
 * 2026-12-18). The phone number stays as plain text in the bottom
 * bar and footer.
 *
 * Pages with static popup markup (homepage, course pages, jobs)
 * load this file directly and keep the existing auto-open rules:
 * at most once per session, after 15 seconds (timed auto-open
 * restored on owner's order 2026-12-18), or sooner on desktop exit
 * intent / 60% scroll on touch devices, never after dismissal.
 * Auto-open uses demo mode.
 *
 * Pages WITHOUT static markup get the same popup injected by this
 * file when contact-float.js lazy-loads it on a floating-button
 * tap. Injected popups never auto-open. The preference radios and
 * the honeypot field are injected into the form by JS on every
 * page, so the static markup in tools/popup_leads.py stays valid
 * without editing every generated page; the generator template
 * carries the same fields for future regenerations.
 *
 * Submit flow: client validation -> POST JSON to the Apps Script
 * web app (data-endpoint on static markup; ENDPOINT below for
 * injected markup, keep the two in sync with POPUP_ENDPOINT in
 * tools/popup_leads.py) -> the script creates exactly ONE Google
 * Form response server-side and returns {ok:true} -> thank-you
 * panel inside the popup. Payload adds source, preferredContact,
 * pageUrl and submittedAtIst (IST). An opaque or failed response
 * is never treated as success: entries are preserved, the exact
 * failure message is shown and the submit button is re-enabled.
 * Double-clicks are blocked by the `sending` flag + a disabled
 * button; retries after a lost response cannot duplicate, because
 * the Apps Script dedupes on submissionId. A filled honeypot is
 * silently dropped (thank-you shown, nothing sent). Repeat
 * submits within 30 seconds in the same browser are blocked.
 * No PII is ever put in a URL, an analytics event, or a log.
 *
 * Dialog behaviour: role="dialog" aria-modal="true" labelled by
 * the heading; Escape closes; Tab focus is trapped inside while
 * open; closing returns focus to the element that opened it (the
 * floating button for chat modes). Touch devices do not autofocus
 * a field; focus goes to the heading instead. On success focus
 * moves to the thank-you close button.
 */
(function () {
  if (window.__nsPopupInit) return;
  window.__nsPopupInit = true;

  // Keep in sync with POPUP_ENDPOINT in tools/popup_leads.py.
  var ENDPOINT = 'https://script.google.com/macros/s/AKfycbxi_19gil99GmgX1uL3GlLpClVKBgzSP97sNABsPQd3GAXn-2F-HwrPcXOVV4ZbSTY2/exec';
  var WA_URL = 'https://wa.me/918120694235?text=' +
    encodeURIComponent('Hi NaukriSala! I have a question.');
  var FAILURE_MSG = 'Sorry, something went wrong. Please try again or call 81206 94235';
  var RATE_LIMIT_MS = 30000;
  var RATE_KEY = 'ns-lead-last-submit';

  var MODES = {
    demo: {
      heading: 'Book your free demo, 7\u201311 Jan',
      submit: 'Book my demo',
      source: 'book demo button',
      preference: ''
    },
    generic: {
      heading: null, // keep the markup heading
      submit: 'REQUEST A CALL',
      source: 'book demo button',
      preference: ''
    },
    callback: {
      heading: 'Request a call back',
      submit: 'Request a call back',
      source: 'chat button: call back',
      preference: 'Phone call'
    },
    chat: {
      heading: 'Chat with an advisor',
      submit: 'Start chat',
      source: 'chat button: chat',
      preference: 'WhatsApp'
    }
  };

  // Course options for injected markup, AML & KYC first. Keep in
  // sync with POPUP_COURSES in tools/popup_leads.py.
  var COURSES = [
    'AML & KYC Analyst', 'ServiceNow Developer',
    'Data Science & AI Engineering', 'STOM: Service Transition & Ops',
    'Power BI Developer', 'Data Analyst', 'Workday Consultant',
    'Full Stack Python', 'Full Stack Java Developer',
    'Software Testing (QA)', 'Investment Banking Operations',
    'SAP FICO (S/4HANA Finance)', 'Web Development',
    '.NET Developer', 'Database & Business Intelligence'
  ];

  var overlay = document.getElementById('popupLeads');
  var staticMarkup = !!overlay;
  if (!overlay) {
    var options = '';
    for (var ci = 0; ci < COURSES.length; ci++) {
      options += '<option value="' + COURSES[ci] + '">' + COURSES[ci] + '</option>';
    }
    var holder = document.createElement('div');
    holder.innerHTML =
      '<div class="popup-leads-overlay" id="popupLeads" hidden role="dialog" ' +
      'aria-modal="true" aria-labelledby="popupLeadsTitle" data-endpoint="' + ENDPOINT + '">' +
      '<div class="popup-leads-modal">' +
      '<button type="button" class="popup-leads-close" id="popupLeadsClose" aria-label="Close">&times;</button>' +
      '<div class="popup-leads-right">' +
      '<h2 class="popup-leads-heading" id="popupLeadsTitle" tabindex="-1">Find the Right Course for You</h2>' +
      '<h3 class="popup-leads-form-title">Talk to Our Advisor</h3>' +
      '<p class="popup-leads-status" id="popupLeadsStatus" role="status" aria-live="polite" tabindex="-1" hidden></p>' +
      '<form class="popup-leads-form" id="popupLeadsForm" novalidate>' +
      '<div class="field"><label for="pl-name">Full name <span class="required-mark" aria-hidden="true">*</span></label>' +
      '<input id="pl-name" name="name" type="text" required autocomplete="name" aria-describedby="pl-name-error" placeholder="Your full name">' +
      '<p class="field-error" id="pl-name-error" hidden></p></div>' +
      '<div class="field"><label for="pl-phone">Mobile number <span class="required-mark" aria-hidden="true">*</span></label>' +
      '<div class="phone-row"><span class="phone-cc" aria-hidden="true">+91</span>' +
      '<input id="pl-phone" name="phone" type="tel" inputmode="numeric" required autocomplete="tel-national" aria-describedby="pl-phone-error" placeholder="98765 43210"></div>' +
      '<p class="field-error" id="pl-phone-error" hidden></p></div>' +
      '<div class="field"><label for="pl-course">Course of interest <span class="required-mark" aria-hidden="true">*</span></label>' +
      '<select id="pl-course" name="course" required aria-describedby="pl-course-error">' + options + '</select>' +
      '<p class="field-error" id="pl-course-error" hidden></p></div>' +
      '<div class="field"><label for="pl-email">Email (optional)</label>' +
      '<input id="pl-email" name="email" type="email" autocomplete="email" aria-describedby="pl-email-error" placeholder="you@example.com">' +
      '<p class="field-error" id="pl-email-error" hidden></p></div>' +
      '<div class="field consent-field"><label class="consent-label" for="pl-consent">' +
      '<input id="pl-consent" name="consent" type="checkbox" required aria-describedby="pl-consent-error">' +
      '<span>I agree to be contacted by NaukriSala via call, email, WhatsApp or SMS, and I accept the ' +
      '<a href="terms">Terms of Service</a> and <a href="privacy">Privacy Policy</a>. ' +
      '<span class="required-mark" aria-hidden="true">*</span></span></label>' +
      '<p class="field-error" id="pl-consent-error" hidden></p></div>' +
      '<button type="submit" class="btn btn-primary popup-leads-submit" id="popupLeadsSubmit">REQUEST A CALL ' +
      '<span class="arr" aria-hidden="true">&rarr;</span></button>' +
      '</form>' +
      '<div class="popup-leads-success" id="popupLeadsSuccess" hidden></div>' +
      '</div></div></div>';
    overlay = holder.firstChild;
    document.body.appendChild(overlay);
  }

  var form = document.getElementById('popupLeadsForm');
  var status = document.getElementById('popupLeadsStatus');
  var submit = document.getElementById('popupLeadsSubmit');
  var success = document.getElementById('popupLeadsSuccess');
  var closeBtn = document.getElementById('popupLeadsClose');
  var heading = document.getElementById('popupLeadsTitle');
  var courseSelect = document.getElementById('pl-course');
  if (!form || !status || !submit || !closeBtn) return;
  var defaultHeading = heading ? heading.textContent : '';
  var currentMode = 'demo';

  // Inject the contact-preference radios and the honeypot into the
  // form (before the consent field) unless the markup already has
  // them (future regenerated pages).
  if (!document.getElementById('pl-pref-phone')) {
    var pref = document.createElement('fieldset');
    pref.className = 'field pref-field';
    pref.innerHTML =
      '<legend>Preferred way to contact (optional)</legend>' +
      '<div class="pref-options">' +
      '<label class="pref-label" for="pl-pref-phone">' +
      '<input id="pl-pref-phone" name="preferredContact" type="radio" value="Phone call"> Phone call</label>' +
      '<label class="pref-label" for="pl-pref-whatsapp">' +
      '<input id="pl-pref-whatsapp" name="preferredContact" type="radio" value="WhatsApp"> WhatsApp</label>' +
      '</div>';
    var consentField = form.querySelector('.consent-field');
    form.insertBefore(pref, consentField || submit);
  }
  if (!document.getElementById('pl-company-website')) {
    var honey = document.createElement('div');
    honey.className = 'pl-honeypot';
    honey.setAttribute('aria-hidden', 'true');
    honey.innerHTML =
      '<label>Company website' +
      '<input id="pl-company-website" name="company_website" type="text" ' +
      'tabindex="-1" autocomplete="off"></label>';
    form.appendChild(honey);
  }

  // Thank-you panel content (replaces the form on success). Built
  // by JS so static and injected markup behave identically.
  if (success && !document.getElementById('popupLeadsSuccessClose')) {
    success.innerHTML =
      '<p class="popup-leads-success-title" id="popupLeadsSuccessTitle"></p>' +
      '<p class="popup-leads-success-text">' +
      '<a class="popup-leads-success-wa" href="' + WA_URL + '" ' +
      'target="_blank" rel="noopener">Prefer to message us now? Open WhatsApp</a></p>' +
      '<button type="button" class="btn btn-primary popup-leads-success-close" ' +
      'id="popupLeadsSuccessClose">Done</button>';
  }
  var successTitle = document.getElementById('popupLeadsSuccessTitle');
  var successClose = document.getElementById('popupLeadsSuccessClose');
  // Static markup ships an older success title without an id; give
  // it one and add the WhatsApp link if it is missing.
  if (success && !successTitle) {
    successTitle = success.querySelector('.popup-leads-success-title');
    if (successTitle) successTitle.id = 'popupLeadsSuccessTitle';
    var successText = success.querySelector('.popup-leads-success-text');
    if (successText && !success.querySelector('.popup-leads-success-wa')) {
      successText.innerHTML =
        '<a class="popup-leads-success-wa" href="' + WA_URL + '" ' +
        'target="_blank" rel="noopener">Prefer to message us now? Open WhatsApp</a>';
    }
  }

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

  function setPreference(value) {
    var radios = form.querySelectorAll('input[name="preferredContact"]');
    for (var r = 0; r < radios.length; r++) {
      radios[r].checked = radios[r].value === value;
    }
  }
  function getPreference() {
    var checked = form.querySelector('input[name="preferredContact"]:checked');
    return checked ? checked.value : '';
  }

  function applyMode(mode) {
    currentMode = MODES[mode] ? mode : 'demo';
    var cfg = MODES[currentMode];
    if (heading) heading.textContent = cfg.heading || defaultHeading;
    submit.innerHTML = cfg.submit +
      (currentMode === 'demo' || currentMode === 'generic'
        ? ' <span class="arr" aria-hidden="true">&rarr;</span>' : '');
    submit.disabled = false;
    setPreference(cfg.preference);
    // Always reopen on the form, never on a stale thank-you.
    form.hidden = false;
    if (success) success.hidden = true;
    status.hidden = true;
  }

  function openPopup(opener, mode) {
    applyMode(mode || 'demo');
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

  // Public entry point for contact-float.js.
  window.NSPopupLeads = {
    open: function (mode, opener) { openPopup(opener, mode); }
  };

  // Auto-open, once per session, never after dismissal, and only
  // on pages that ship static popup markup: timed auto-open after
  // 15 seconds (restored on owner's order 2026-12-18), or sooner
  // on exit intent (desktop) / 60% scroll (touch devices),
  // whichever comes first. Auto-open is demo mode.
  if (staticMarkup && !seen()) {
    setTimeout(function () {
      if (!seen() && overlay.hidden) openPopup(null, 'generic');
    }, 15000);
    if (isTouch()) {
      var onScroll = function () {
        var doc = document.documentElement;
        var past = (window.scrollY || window.pageYOffset || 0) + window.innerHeight;
        if (past >= doc.scrollHeight * MOBILE_SCROLL_FRACTION) {
          window.removeEventListener('scroll', onScroll);
          if (!seen() && overlay.hidden) openPopup(null, 'generic');
        }
      };
      window.addEventListener('scroll', onScroll, { passive: true });
    } else {
      var onMouseOut = function (e) {
        if (!e.relatedTarget && e.clientY <= 0) {
          document.removeEventListener('mouseout', onMouseOut);
          if (!seen() && overlay.hidden) openPopup(null, 'generic');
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
    openPopup(link, 'demo');
  });
  function openFromDemoHash() {
    if (overlay.getAttribute('data-trigger') !== 'home') return;
    if (window.location.hash !== '#demo') return;
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
    openPopup(null, 'demo');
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
    // Focus trap: keep Tab / Shift+Tab inside the dialog. The
    // honeypot is never focusable.
    var focusables = overlay.querySelectorAll(
      'button:not([disabled]), input:not([disabled]), select:not([disabled]), ' +
      'a[href], [tabindex="-1"]');
    var visible = [];
    for (var i = 0; i < focusables.length; i++) {
      if (focusables[i].id === 'pl-company-website') continue;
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
    if (phoneRaw.length === 12 && phoneRaw.indexOf('91') === 0) {
      phoneRaw = phoneRaw.slice(2);
    }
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
    return ok ? {
      name: name, phone: '+91 ' + phoneRaw, course: course,
      email: email, preferredContact: getPreference()
    } : null;
  }

  function submissionId() {
    try {
      if (window.crypto && crypto.randomUUID) return 'ns-popup-' + crypto.randomUUID();
    } catch (e) {}
    return 'ns-popup-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10);
  }

  function submittedAtIst() {
    try {
      return new Intl.DateTimeFormat('en-IN', {
        timeZone: 'Asia/Kolkata', day: '2-digit', month: 'short',
        year: 'numeric', hour: 'numeric', minute: '2-digit',
        second: '2-digit', hour12: true
      }).format(new Date()) + ' IST';
    } catch (e) {
      return new Date().toISOString();
    }
  }

  function rateLimited() {
    try {
      var last = parseInt(localStorage.getItem(RATE_KEY) || '0', 10);
      return last && (Date.now() - last) < RATE_LIMIT_MS;
    } catch (e) { return false; }
  }
  function markSubmitted() {
    try { localStorage.setItem(RATE_KEY, String(Date.now())); } catch (e) {}
  }

  function showThankYou(name, preference) {
    var first = (name || '').split(/\s+/)[0];
    var channel = preference === 'WhatsApp' ? 'on WhatsApp'
      : preference === 'Phone call' ? 'by phone'
      : 'on the number you shared';
    if (successTitle) {
      successTitle.textContent = (first ? 'Thanks, ' + first + '. ' : 'Thanks. ') +
        'An advisor will contact you ' + channel + '.';
    }
    form.hidden = true;
    status.hidden = true;
    if (success) success.hidden = false;
    if (successClose) successClose.focus();
  }

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (sending) return;
    // Honeypot filled: a bot. Show the thank-you, send nothing.
    var honey = document.getElementById('pl-company-website');
    if (honey && honey.value) {
      showThankYou(val('pl-name'), getPreference());
      return;
    }
    var values = validate();
    if (!values) {
      showStatus('Please fix the highlighted fields and try again.', 'error');
      var bad = form.querySelector('[aria-invalid="true"]');
      if (bad) { bad.focus(); }
      return;
    }
    if (rateLimited()) {
      showStatus('You have just sent a request. Please wait a few seconds before sending another.', 'error');
      return;
    }
    var endpoint = overlay.getAttribute('data-endpoint') || ENDPOINT;
    sending = true;
    submit.disabled = true;
    var submitLabel = submit.innerHTML;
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
        source: MODES[currentMode].source,
        preferredContact: values.preferredContact,
        message: '',
        submittedAtIst: submittedAtIst(),
        pageUrl: window.location.href, submissionId: submissionId()
      })
    };
    if (ctrl) { opts.signal = ctrl.signal; }
    fetch(endpoint, opts).then(function (resp) {
      if (!resp.ok) throw new Error('HTTP ' + resp.status);
      return resp.json();
    }).then(function (data) {
      if (!data || !data.ok) throw new Error('not accepted');
      markSubmitted();
      showThankYou(values.name, values.preferredContact);
      // Clear personal fields so a reopened popup starts fresh;
      // the course choice stays.
      ['pl-name', 'pl-phone', 'pl-email'].forEach(function (id) {
        var el = document.getElementById(id);
        if (el) el.value = '';
      });
      var consentEl = document.getElementById('pl-consent');
      if (consentEl) consentEl.checked = false;
    }).catch(function () {
      // Keep everything the visitor typed; never show thank-you.
      showStatus(FAILURE_MSG, 'error');
      submit.disabled = false;
      submit.innerHTML = submitLabel;
    }).finally(function () {
      sending = false;
      if (timer) clearTimeout(timer);
    });
  });
})();
