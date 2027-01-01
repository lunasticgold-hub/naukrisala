/* NaukriSala native counselling form — shared by blog articles and
   course pages. Activates only when #counsellingForm exists on the page.

   Submit flow: client validation -> POST JSON to the Apps Script web app
   in data-endpoint (the single config point, set in
   tools/counselling.py) -> since 2026-12-18 that endpoint is the SAME
   popup-leads handler as every other lead form (one lead inbox), with
   source "counselling form", page URL, preferred contact and IST time
   recorded -> the script creates exactly ONE Google Form response
   server-side and returns {ok:true} -> branded inline
   confirmation. An opaque or failed response is never treated as
   success: entries are preserved and the submit button (the retry
   action) is re-enabled. Double-clicks are blocked by the `sending`
   flag + a disabled button; retries after a lost response cannot
   duplicate, because the Apps Script dedupes on submissionId.

   Sticky sidebar: .counselling-sticky is added ONLY when the whole
   form fits within the viewport (measured on load + resize); on shorter
   screens the form scrolls with the page so the submit button stays
   reachable. Reflow is pure CSS grid placement of the same node, so
   resizing never loses typed input. */
(function () {
  var form = document.getElementById('counsellingForm');
  if (!form) return;
  var section = document.getElementById('counselling');
  var status = document.getElementById('counsellingStatus');
  var submit = document.getElementById('counsellingSubmit');
  var sending = false;
  var CONSENT_TEXT = 'I agree to be contacted by NaukriSala about career guidance.';
  var RATE_KEY = 'ns-lead-last-submit';

  // Preferred-contact radios + honeypot, injected so the 126 static
  // pages carrying this form need no markup change.
  if (!document.getElementById('cf-pref-phone')) {
    var pref = document.createElement('fieldset');
    pref.className = 'field pref-field';
    pref.innerHTML =
      '<legend>Preferred way to contact (optional)</legend>' +
      '<div class="pref-options">' +
      '<label class="pref-label" for="cf-pref-phone">' +
      '<input id="cf-pref-phone" name="preferredContact" type="radio" value="Phone call"> Phone call</label>' +
      '<label class="pref-label" for="cf-pref-whatsapp">' +
      '<input id="cf-pref-whatsapp" name="preferredContact" type="radio" value="WhatsApp"> WhatsApp</label>' +
      '</div>';
    // Course pages wrap consent in .field-consent inside the grid;
    // blog forms use .consent-field. Insert BEFORE the wrapper, never
    // inside it (audit 1 Jan 2027: checkbox sat beside the pref legend).
    var consentField = form.querySelector('.consent-field, .field-consent');
    if (consentField && consentField.parentNode) {
      consentField.parentNode.insertBefore(pref, consentField);
    } else {
      form.insertBefore(pref, submit);
    }
  }
  if (!document.getElementById('cf-company-website')) {
    var honey = document.createElement('div');
    honey.className = 'cf-honeypot';
    honey.setAttribute('aria-hidden', 'true');
    honey.style.cssText = 'position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden;';
    honey.innerHTML =
      '<label>Company website' +
      '<input id="cf-company-website" name="company_website" type="text" ' +
      'tabindex="-1" autocomplete="off"></label>';
    form.appendChild(honey);
  }
  function rateLimited() {
    try {
      var last = parseInt(localStorage.getItem(RATE_KEY) || '0', 10);
      return last && (Date.now() - last) < 30000;
    } catch (e) { return false; }
  }
  function markSubmitted() {
    try { localStorage.setItem(RATE_KEY, String(Date.now())); } catch (e) {}
  }
  function istNow() {
    try {
      return new Intl.DateTimeFormat('en-IN', {
        timeZone: 'Asia/Kolkata', day: '2-digit', month: 'short',
        year: 'numeric', hour: '2-digit', minute: '2-digit',
        second: '2-digit', hour12: true
      }).format(new Date()) + ' IST';
    } catch (e) { return ''; }
  }

  function showStatus(msg, kind) {
    status.hidden = false;
    status.textContent = msg;
    status.className = 'counselling-status' + (kind ? ' ' + kind : '');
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
  ['cf-name', 'cf-email', 'cf-mobile', 'cf-gradyear', 'cf-role', 'cf-program', 'cf-consent'].forEach(function (id) {
    var el = document.getElementById(id);
    if (el) {
      el.addEventListener('input', function () { clearError(id); });
      el.addEventListener('change', function () { clearError(id); });
    }
  });
  function validate() {
    var ok = true;
    var name = document.getElementById('cf-name').value.replace(/^\s+|\s+$/g, '');
    if (name.length < 2) { setError('cf-name', 'Please enter your full name.'); ok = false; }
    var email = document.getElementById('cf-email').value.replace(/^\s+|\s+$/g, '');
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { setError('cf-email', 'Please enter a valid email address.'); ok = false; }
    var cc = document.getElementById('cf-cc').value;
    var digits = document.getElementById('cf-mobile').value.replace(/\D/g, '');
    if (cc === '+91') {
      if (!/^[6-9]\d{9}$/.test(digits)) { setError('cf-mobile', 'Please enter a valid 10-digit Indian mobile number.'); ok = false; }
    } else if (digits.length < 7 || digits.length > 15) {
      setError('cf-mobile', 'Please enter a valid mobile number.'); ok = false;
    }
    var grad = document.getElementById('cf-gradyear').value;
    if (!grad) { setError('cf-gradyear', 'Please choose your graduation year.'); ok = false; }
    var role = document.getElementById('cf-role').value;
    if (!role) { setError('cf-role', 'Please choose your current role or career stage.'); ok = false; }
    var program = document.getElementById('cf-program').value;
    if (!program) { setError('cf-program', 'Please choose a program of interest.'); ok = false; }
    if (!document.getElementById('cf-consent').checked) { setError('cf-consent', 'Please agree to be contacted so we can follow up.'); ok = false; }
    return ok ? { name: name, email: email, mobile: cc + ' ' + digits, gradYear: grad, role: role, program: program, consent: CONSENT_TEXT } : null;
  }
  function submissionId() {
    try {
      if (window.crypto && crypto.randomUUID) return 'ns-' + crypto.randomUUID();
    } catch (e) {}
    return 'ns-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10);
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
    var honeyEl = document.getElementById('cf-company-website');
    if (honeyEl && honeyEl.value) {
      form.hidden = true;
      showStatus('Thank you. Your request is in. The NaukriSala team will follow up with you by email or phone.', 'success');
      status.focus();
      return;
    }
    if (rateLimited()) {
      showStatus('You just sent a request. Please wait a few seconds before sending another.', 'error');
      return;
    }
    var endpoint = form.getAttribute('data-endpoint') || '';
    if (!endpoint) {
      showStatus('We could not reach the counselling service right now. Your details are still in the form. Please try again in a moment.', 'error');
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
        name: values.name, email: values.email, phone: values.mobile,
        jobTitle: '', gradYear: values.gradYear, workExperience: '',
        currentProfile: values.role, course: values.program,
        pageUrl: window.location.href, source: 'counselling form',
        preferredContact: (form.querySelector('input[name="preferredContact"]:checked') || {}).value || '',
        message: '', submittedAtIst: istNow(),
        submissionId: submissionId()
      })
    };
    if (ctrl) { opts.signal = ctrl.signal; }
    fetch(endpoint, opts).then(function (resp) {
      if (!resp.ok) throw new Error('HTTP ' + resp.status);
      return resp.json();
    }).then(function (data) {
      if (!data || !data.ok) throw new Error('not accepted');
      markSubmitted();
      form.hidden = true;
      showStatus('Thank you. Your request is in. The NaukriSala team will follow up with you by email or phone.', 'success');
      status.focus();
      fitSidebar();
    }).catch(function () {
      showStatus('We could not send your request right now. Your details are still in the form. Press \u201cRequest free counselling\u201d to try again.', 'error');
      sending = false;
      submit.disabled = false;
      submit.textContent = 'Request free counselling';
    }).finally(function () {
      if (timer) clearTimeout(timer);
    });
  });

  /* Sticky sidebar, only when the form fits: the section is a grid item
     whose grid area spans the full article row, so position:sticky (via
     .counselling-sticky) can hold it at top:96px while the reader
     scrolls. When it does not fit, the class stays off and the form
     scrolls with the page. Re-evaluated on resize; the 1280px media
     query in counselling.css gates the sticky rule to the 3-column
     layout, so this only ever applies there. */
  function fitSidebar() {
    if (!section || !section.classList.contains('counselling-sidebar')) return;
    var fits = section.offsetHeight + 112 <= window.innerHeight;
    section.classList.toggle('counselling-sticky', fits);
  }
  window.addEventListener('resize', fitSidebar);
  window.addEventListener('load', fitSidebar);
  fitSidebar();
})();
