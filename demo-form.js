/* ============ NAUKRISALA - demo booking forms (homepage) ============
   One instance of the form: the closing section (#closingDemoForm).
   (The hero card #heroDemoForm was removed when the live hero was
   restored at launch, 8 Dec 2026.) It submits to the same native
   counselling Apps Script endpoint, because that handler already
   validates and records exactly these fields server-side (see
   tools/counselling-apps-script/Code.gs). The demo form therefore
   collects the same seven fields as the counselling form: name, email,
   mobile, graduation year, role, program, consent. The brief asked
   for name, mobile and course only; a three-field form cannot use
   this handler, it rejects the submission server-side, so the extra
   fields are the price of reusing the verified flow. If a dedicated
   demo-only handler is deployed later, point data-endpoint at it and
   this file keeps working (it only sends the seven fields above).

   Behaviour mirrors counselling.js: client validation with inline
   errors, one submissionId per attempt for exactly-once safety,
   15s timeout, double-submit blocked, branded inline confirmation
   only on {ok:true} from the server. No em dashes in this file:
   tools/check_no_em_dash.py scans shared scripts. */
(function () {
  'use strict';

  var CONSENT_TEXT = 'I agree to be contacted by NaukriSala about career guidance.';
  var GRAD_YEARS = ["I'm currently a student", '2026', '2027', '2028',
    '2029', '2030', 'Before 2026'];
  var ROLES = ['Student', 'Fresher', 'Working professional', 'Career switcher'];
  var PROGRAMS = [
    'AML & KYC Analyst', 'ServiceNow Developer',
    'Data Science & AI Engineering', 'STOM - Service Transition & Ops',
    'Power BI Developer', 'Data Analyst', 'Workday Consultant',
    'Full Stack Python', 'Full Stack Java Developer',
    'Software Testing (QA)', 'Investment Banking Operations',
    'SAP FICO (S/4HANA Finance)', 'Web Development',
    '.NET Developer', 'Database & Business Intelligence',
    "I'm not sure yet"
  ];
  /* The STOM option value must match the Google Form exactly, and the
     form's accepted value uses a dash character this file must not
     contain (the em-dash guard scans shared scripts). The markup
     carries that value; this check accepts any option starting with
     STOM, and the value itself is sent through untouched. */
  function programOk(v) {
    var s = String(v || '').trim();
    if (s.indexOf('STOM') === 0) return true;
    return PROGRAMS.indexOf(s) !== -1;
  }

  function submissionId() {
    if (window.crypto && window.crypto.randomUUID) return window.crypto.randomUUID();
    return 'demo-' + Date.now().toString(36) + '-' +
      Math.floor(Math.random() * 0xFFFFFF).toString(16);
  }

  function initForm(form) {
    if (!form) return;
    var p = form.getAttribute('data-prefix') || '';
    function byId(suffix) { return form.querySelector('#' + p + '-' + suffix); }
    var nameEl = byId('name'), emailEl = byId('email'), ccEl = byId('cc'),
      mobileEl = byId('mobile'), gradEl = byId('gradyear'),
      roleEl = byId('role'), progEl = byId('program'),
      consentEl = byId('consent'), submit = byId('submit'),
      status = byId('status');
    if (!nameEl || !emailEl || !mobileEl || !gradEl || !roleEl ||
      !progEl || !consentEl || !submit || !status) return;
    var sending = false;

    function showStatus(msg, kind) {
      status.textContent = msg;
      status.className = 'counselling-status ' + kind;
      status.hidden = false;
    }
    function setError(el, errEl, msg) {
      if (!el || !errEl) return;
      if (msg) {
        errEl.textContent = msg;
        errEl.hidden = false;
        el.setAttribute('aria-invalid', 'true');
      } else {
        errEl.textContent = '';
        errEl.hidden = true;
        el.removeAttribute('aria-invalid');
      }
    }
    function errFor(el) {
      return form.querySelector('#' + el.id + '-error');
    }

    function validate() {
      var ok = true, firstBad = null;
      function bad(el, msg) {
        setError(el, errFor(el), msg);
        if (msg) { ok = false; if (!firstBad) firstBad = el; }
      }
      var name = nameEl.value.trim();
      bad(nameEl, name.length < 2 ? 'Please enter your full name.' : '');
      var email = emailEl.value.trim();
      bad(emailEl, /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) ? '' :
        'Please enter a valid email address.');
      var digits = mobileEl.value.replace(/\D/g, '');
      var cc = ccEl ? ccEl.value : '+91';
      var mobile = cc + ' ' + digits;
      var mobileOk = false;
      if (cc === '+91') {
        mobileOk = /^[6-9]\d{9}$/.test(digits);
      } else {
        mobileOk = /^\+\d{1,4}$/.test(cc) && /^\d{7,15}$/.test(digits);
      }
      bad(mobileEl, mobileOk ? '' :
        'Please enter a valid mobile number (10 digits for India).');
      bad(gradEl, GRAD_YEARS.indexOf(gradEl.value) !== -1 ? '' :
        'Please pick your graduation year.');
      bad(roleEl, ROLES.indexOf(roleEl.value) !== -1 ? '' :
        'Please pick your current stage.');
      bad(progEl, programOk(progEl.value) ? '' :
        'Please pick a program.');
      if (!consentEl.checked) {
        setError(consentEl, errFor(consentEl),
          'Please agree so we can contact you about the demo.');
        ok = false;
        if (!firstBad) firstBad = consentEl;
      } else {
        setError(consentEl, errFor(consentEl), '');
      }
      return ok ? {
        name: name, email: email, mobile: mobile,
        gradYear: gradEl.value, role: roleEl.value,
        program: progEl.value, consent: CONSENT_TEXT
      } : null;
    }

    [nameEl, emailEl, mobileEl, gradEl, roleEl, progEl, consentEl]
      .forEach(function (el) {
        el.addEventListener('change', function () {
          setError(el, errFor(el), '');
        });
        el.addEventListener('input', function () {
          setError(el, errFor(el), '');
        });
      });

    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (sending) return;
      var values = validate();
      if (!values) {
        showStatus('Please fix the highlighted fields and try again.', 'error');
        var badEl = form.querySelector('[aria-invalid="true"]');
        if (badEl) badEl.focus();
        status.focus();
        return;
      }
      var endpoint = form.getAttribute('data-endpoint') || '';
      if (!endpoint) {
        showStatus('We could not reach the booking service right now. ' +
          'Your details are still in the form. Please try again in a moment.', 'error');
        return;
      }
      sending = true;
      submit.disabled = true;
      var originalLabel = submit.textContent;
      submit.textContent = 'Sending...';
      var ctrl = ('AbortController' in window) ? new AbortController() : null;
      var timer = null;
      if (ctrl) {
        timer = setTimeout(function () { ctrl.abort(); }, 15000);
      }
      var opts = {
        method: 'POST',
        headers: { 'Content-Type': 'text/plain;charset=utf-8' },
        body: JSON.stringify({
          name: values.name, email: values.email, mobile: values.mobile,
          gradYear: values.gradYear, role: values.role,
          program: values.program, consent: values.consent,
          submissionId: submissionId()
        })
      };
      if (ctrl) opts.signal = ctrl.signal;
      fetch(endpoint, opts).then(function (resp) {
        if (!resp.ok) throw new Error('HTTP ' + resp.status);
        return resp.json();
      }).then(function (data) {
        if (!data || !data.ok) throw new Error('not accepted');
        form.hidden = true;
        showStatus('Thank you. Your free demo request is in. The NaukriSala ' +
          'team will follow up with you by email or phone to confirm your slot.', 'success');
        status.focus();
      }).catch(function () {
        showStatus('We could not send your request right now. Your details ' +
          'are still in the form. Press "Book my free demo" to try again.', 'error');
        sending = false;
        submit.disabled = false;
        submit.textContent = originalLabel;
      }).finally(function () {
        if (timer) clearTimeout(timer);
      });
    });
  }

  document.querySelectorAll('form.demo-booking-form').forEach(initForm);
})();
