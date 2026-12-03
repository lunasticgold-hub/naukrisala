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
 * production, change FORM_ID to the production value (see
 * ~/workspace/naukrisala-counselling-form/form-details.md) and deploy
 * a NEW version of the same web app — never submit test data to the
 * production form (the Forms API cannot delete responses).
 */

// --- config: TEST form (wired first; see DEPLOY.md) ---
var FORM_ID = '1V7rL7PvE4DnTgyoSqi8CiEo4BDUnAH6NB3VcXBOat-I';
// --- production value (use ONLY after the TEST verification passes) ---
// var FORM_ID = '1pqz_kOn0YvdmX34PASup2CAKnoK4rybPbDzsC9tbuuI';

// Questions are looked up by exact title. Do NOT use the Forms API
// questionIds here: they are hex strings (e.g. '6f8763b7') and
// FormApp.getItemById() needs an integer item id — passing one throws
// "Cannot convert '6f8763b7' to int" and no response is created
// (found by the browser test on 2026-12-02). Titles are identical in
// the TEST and production forms, so only FORM_ID switches.
var TITLES = {
  name: 'Full name',
  email: 'Email address',
  mobile: 'Mobile number',
  gradYear: 'Graduation year',
  role: 'Current role or career stage',
  program: 'Program of interest',
  consent: 'Contact consent'
};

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

function itemByTitle(form, title) {
  var items = form.getItems();
  for (var i = 0; i < items.length; i++) {
    if (items[i].getTitle() === title) return items[i];
  }
  return null;
}

// Build the response for a dropdown/radio question. There is NO
// asChoiceItem() in FormApp — dropdowns are ListItems, radios are
// MultipleChoiceItems. (Using asChoiceItem threw
// "gradYearItem.asChoiceItem is not a function" on 2026-12-02.)
function choiceResponse(item, value) {
  var type = item.getType();
  if (type === FormApp.ItemType.LIST)
    return item.asListItem().createResponse(value);
  if (type === FormApp.ItemType.MULTIPLE_CHOICE)
    return item.asMultipleChoiceItem().createResponse(value);
  throw new Error('Question is not a choice question.');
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
    var nameItem = itemByTitle(form, TITLES.name);
    var emailItem = itemByTitle(form, TITLES.email);
    var mobileItem = itemByTitle(form, TITLES.mobile);
    var gradYearItem = itemByTitle(form, TITLES.gradYear);
    var roleItem = itemByTitle(form, TITLES.role);
    var programItem = itemByTitle(form, TITLES.program);
    var consentItem = itemByTitle(form, TITLES.consent);
    if (!nameItem || !emailItem || !mobileItem || !gradYearItem ||
        !roleItem || !programItem || !consentItem) {
      throw new Error('A question is missing from the form.');
    }
    var response = form.createResponse();
    response.withItemResponse(
      nameItem.asTextItem().createResponse(data.name.trim()));
    response.withItemResponse(
      emailItem.asTextItem().createResponse(data.email.trim()));
    response.withItemResponse(
      mobileItem.asTextItem().createResponse(data.mobile.trim()));
    response.withItemResponse(choiceResponse(gradYearItem, data.gradYear));
    response.withItemResponse(choiceResponse(roleItem, data.role));
    response.withItemResponse(choiceResponse(programItem, data.program));
    response.withItemResponse(
      consentItem.asCheckboxItem().createResponse([CONSENT_TEXT]));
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
