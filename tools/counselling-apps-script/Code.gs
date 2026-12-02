/**
 * NaukriSala career-counselling submission handler.
 *
 * Receives the native form's JSON POST, validates all 7 fields
 * server-side, and creates EXACTLY ONE response in the designated
 * Google Form via the Forms service (FormApp). Returns JSON
 * {ok:true} ONLY after the response is recorded — the blog shows its
 * branded confirmation only on that signal. An opaque browser response
 * is never treated as success.
 *
 * Exactly-once safety: the client sends a UUID per submission attempt
 * (submissionId, NOT a form answer). This script checks Script
 * Properties for it before creating a response and stores it after, so
 * a retry after a lost response cannot create a duplicate.
 *
 * DEPLOYMENT (browser, by the site owner — see DEPLOY.md):
 *   script.google.com -> New project -> paste this file -> deploy as
 *   web app (Execute as: Me, Who has access: Anyone) -> copy the
 *   /exec URL into COUNSELLING_ENDPOINT in tools/counselling.py.
 *
 * CONFIG: this copy is wired to the TEST form. To switch to
 * production, change FORM_ID + QUESTION_IDS to the production values
 * (see ~/workspace/naukrisala-counselling-form/form-details.md) and
 * deploy a NEW version of the same web app — never submit test data
 * to the production form (the Forms API cannot delete responses).
 */

// --- config: TEST form (wired first; see DEPLOY.md) ---
var FORM_ID = '1V7rL7PvE4DnTgyoSqi8CiEo4BDUnAH6NB3VcXBOat-I';
var QUESTION_IDS = {
  name: '6f8763b7',
  email: '1de2774e',
  mobile: '34971c7f',
  gradYear: '61af8de3',
  role: '40723cd8',
  program: '1eec95d8',
  consent: '48d6c28a'
};
// --- production values (use ONLY after the TEST verification passes) ---
// var FORM_ID = '1pqz_kOn0YvdmX34PASup2CAKnoK4rybPbDzsC9tbuuI';
// var QUESTION_IDS = {
//   name: '3b5f1171', email: '15f5c066', mobile: '2ce786ce',
//   gradYear: '587175dc', role: '3752bc77', program: '2bf09b1b',
//   consent: '0f9a2394'
// };

var CONSENT_TEXT = 'I agree to be contacted by NaukriSala about career guidance.';
var GRAD_YEARS = ["I'm currently a student", '2026', '2027', '2028',
                  '2029', '2030', 'Before 2026'];
var ROLES = ['Student', 'Fresher', 'Working professional', 'Career switcher'];
var PROGRAMS = [
  'AML & KYC Analyst', 'ServiceNow Developer',
  'Data Science & AI Engineering', 'STOM — Service Transition & Ops',
  'Power BI Developer', 'Data Analyst', 'Workday Consultant',
  'Full Stack Python', 'Full Stack Java Developer',
  'Software Testing (QA)', 'Investment Banking Operations',
  'SAP FICO (S/4HANA Finance)', 'Web Development',
  '.NET Developer', 'Database & Business Intelligence',
  "I'm not sure yet"
];

function jsonOut(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function fail(message) {
  return jsonOut({ ok: false, error: message });
}

function validate(data) {
  if (!data || typeof data !== 'object') return 'Request body must be JSON.';
  if (typeof data.name !== 'string' ||
      data.name.replace(/^\s+|\s+$/g, '').length < 2)
    return 'Full name is required.';
  if (typeof data.email !== 'string' ||
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email.trim()))
    return 'A valid email address is required.';
  if (typeof data.mobile !== 'string' ||
      !/^\+91 [6-9]\d{9}$/.test(data.mobile.trim()) &&
      !/^\+[1-9]\d{0,3} \d{7,15}$/.test(data.mobile.trim()))
    return 'A valid mobile number is required.';
  if (GRAD_YEARS.indexOf(data.gradYear) === -1)
    return 'Graduation year is not an accepted value.';
  if (ROLES.indexOf(data.role) === -1)
    return 'Current role is not an accepted value.';
  if (PROGRAMS.indexOf(data.program) === -1)
    return 'Program of interest is not an accepted value.';
  if (data.consent !== CONSENT_TEXT)
    return 'Contact consent is required.';
  if (typeof data.submissionId !== 'string' ||
      data.submissionId.length < 3 || data.submissionId.length > 128)
    return 'Missing submission id.';
  return null;
}

function doPost(e) {
  var data;
  try {
    data = JSON.parse(e.postData.contents);
  } catch (err) {
    return fail('Request body must be JSON.');
  }
  var problem = validate(data);
  if (problem) return fail(problem);

  var key = 'sub:' + data.submissionId;
  var props = PropertiesService.getScriptProperties();
  if (props.getProperty(key)) {
    // Already recorded (retry after a lost response): confirm without
    // creating a second response.
    return jsonOut({ ok: true, duplicate: true });
  }
  try {
    var form = FormApp.openById(FORM_ID);
    var response = form.createResponse();
    response.withItemResponse(
      form.getItemById(QUESTION_IDS.name).asTextItem()
        .createResponse(data.name.trim()));
    response.withItemResponse(
      form.getItemById(QUESTION_IDS.email).asTextItem()
        .createResponse(data.email.trim()));
    response.withItemResponse(
      form.getItemById(QUESTION_IDS.mobile).asTextItem()
        .createResponse(data.mobile.trim()));
    response.withItemResponse(
      form.getItemById(QUESTION_IDS.gradYear).asChoiceItem()
        .createResponse(data.gradYear));
    response.withItemResponse(
      form.getItemById(QUESTION_IDS.role).asChoiceItem()
        .createResponse(data.role));
    response.withItemResponse(
      form.getItemById(QUESTION_IDS.program).asChoiceItem()
        .createResponse(data.program));
    response.withItemResponse(
      form.getItemById(QUESTION_IDS.consent).asCheckboxItem()
        .createResponse([CONSENT_TEXT]));
    response.submit();
    props.setProperty(key, new Date().toISOString());
    return jsonOut({ ok: true });
  } catch (err) {
    return fail('Could not record the response: ' + err.message);
  }
}

function doGet() {
  // Health check only — creates no response.
  return jsonOut({ ok: true, service: 'naukrisala-counselling',
                   form: FORM_ID });
}
