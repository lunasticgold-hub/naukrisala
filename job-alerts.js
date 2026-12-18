/* Job-alert signup (SEO Phase 9): name, WhatsApp number, track, consent.
   Mounts into every [data-job-alerts] element. Saves to Supabase table
   ns_job_alerts when configured in job-alerts-config.js; otherwise shows an
   honest fallback with a WhatsApp link. Never fakes a success state. */
(function () {
  var TRACKS = [
    ["aml-kyc", "AML & KYC Analyst"], ["data-science-ai", "Data Science & AI Engineering"],
    ["data-analyst", "Data Analyst"], ["power-bi", "Power BI Developer"],
    ["python-fullstack", "Full Stack Python"], ["java-fullstack", "Full Stack Java Developer"],
    ["web-dev", "Web Development"], ["dotnet", ".NET Developer"],
    ["servicenow", "ServiceNow Developer"], ["workday", "Workday Consultant"],
    ["sap-fico", "SAP FICO (S/4HANA Finance)"], ["dbi", "Database & Business Intelligence"],
    ["ib-operations", "Investment Banking Operations"],
    ["qa-testing", "Software Testing (QA)"], ["stom", "STOM: Service Transition & Ops"],
    ["android", "Android App Developer"], ["general", "General"]
  ];
  function mount(el) {
    var preset = el.getAttribute("data-track") || "aml-kyc";
    var options = TRACKS.map(function (t) {
      return '<option value="' + t[0] + '"' + (t[0] === preset ? " selected" : "") + ">" + t[1] + "</option>";
    }).join("");
    el.innerHTML =
      '<form class="job-alerts-form" novalidate>' +
      "<h2>Get job alerts on WhatsApp</h2>" +
      "<p>Tell us your track and we will send matching new openings on WhatsApp. No spam, stop anytime by replying STOP.</p>" +
      '<label>Full name <input name="name" required autocomplete="name" placeholder="Your full name"></label>' +
      '<label>WhatsApp number <input name="whatsapp" required inputmode="tel" autocomplete="tel" placeholder="98765 43210"></label>' +
      '<label>Track of interest <select name="track">' + options + "</select></label>" +
      '<label class="job-alerts-consent"><input type="checkbox" name="consent" required> I agree to receive job alerts from NaukriSala on WhatsApp. See our <a href="/privacy">privacy policy</a>.</label>' +
      '<button type="submit" class="job-cta">Send me job alerts</button>' +
      '<p class="job-alerts-status" role="status" aria-live="polite"></p></form>';
    var form = el.querySelector("form");
    var status = el.querySelector(".job-alerts-status");
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var name = form.name.value.trim();
      var phone = form.whatsapp.value.replace(/[^0-9]/g, "").replace(/^91(?=[0-9]{10}$)/, "");
      var track = form.track.value;
      if (!name) { status.textContent = "Please enter your name."; return; }
      if (!/^[6-9][0-9]{9}$/.test(phone)) { status.textContent = "Please enter a valid 10-digit WhatsApp number."; return; }
      if (!form.consent.checked) { status.textContent = "Please tick the consent box so we can message you."; return; }
      var cfg = window.NS_JOB_ALERTS || {};
      if (!cfg.supabaseUrl || !cfg.supabaseAnonKey) {
        var text = encodeURIComponent("Hi NaukriSala, I am " + name + ". Please send me job alerts for " +
          form.track.options[form.track.selectedIndex].text + " on WhatsApp " + phone + ".");
        status.innerHTML = 'Alerts signup is not switched on yet. ' +
          '<a href="https://wa.me/918120694235?text=' + text + '" target="_blank" rel="noopener">Tap here to ask on WhatsApp instead</a> and we will add you manually.';
        return;
      }
      status.textContent = "Saving...";
      fetch(cfg.supabaseUrl.replace(/\/$/, "") + "/rest/v1/ns_job_alerts", {
        method: "POST",
        headers: { "apikey": cfg.supabaseAnonKey, "Authorization": "Bearer " + cfg.supabaseAnonKey,
                   "Content-Type": "application/json", "Prefer": "return=minimal" },
        body: JSON.stringify({ name: name, whatsapp: phone, track: track, consent: true,
                               source: location.pathname })
      }).then(function (r) {
        if (r.ok) { status.textContent = "Done. Job alerts for your track will come on WhatsApp."; form.reset(); }
        else { status.textContent = "Could not save just now. Please try again, or message us on WhatsApp at 81206 94235."; }
      }).catch(function () {
        status.textContent = "Could not save just now. Please check your connection and try again.";
      });
    });
  }
  document.querySelectorAll("[data-job-alerts]").forEach(mount);

  /* Jobs board popup (18 Dec 2026): NO timed auto-open. The booking
     popup (popup-leads.js) is the intent-triggered popup on this page;
     job alerts open only when the visitor taps a "Get job alerts"
     button ([data-open-job-alerts]). Close button / click-outside /
     Escape dismiss. Only runs where #jobAlertsPopup exists
     (jobs.html); job and city pages keep the inline form. */
  var overlay = document.getElementById("jobAlertsPopup");
  if (overlay) {
    var KEY = "ns-job-alerts-popup";
    var seen = function () { try { return sessionStorage.getItem(KEY) === "1"; } catch (e) { return false; } };
    var lastFocus = null;
    var closePopup = function () {
      overlay.hidden = true;
      document.body.style.overflow = "";
      if (lastFocus && lastFocus.focus) lastFocus.focus();
    };
    var openPopup = function (opener) {
      lastFocus = opener || document.activeElement;
      overlay.hidden = false;
      document.body.style.overflow = "hidden";
      try { sessionStorage.setItem(KEY, "1"); } catch (e) {}
      var first = overlay.querySelector('input[name="name"]');
      if (first) first.focus();
    };
    document.querySelectorAll("[data-open-job-alerts]").forEach(function (btn) {
      btn.addEventListener("click", function () { openPopup(btn); });
    });
    var closeBtn = document.getElementById("jobAlertsPopupClose");
    if (closeBtn) closeBtn.addEventListener("click", closePopup);
    overlay.addEventListener("click", function (e) { if (e.target === overlay) closePopup(); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !overlay.hidden) closePopup();
    });
  }
})();
