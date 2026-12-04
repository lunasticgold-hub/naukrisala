/**
 * NaukriSala course-popup lead handler.
 *
 * Receives the course-page popup's JSON POST, validates all 6 fields
 * server-side, and creates EXACTLY ONE response in the designated
 * Google Form via the Forms service (FormApp). Returns JSON
 * {ok:true} ONLY after the response is recorded. An opaque browser
 * response is never treated as success.
 *
 * Exactly-once safety: the client sends a UUID per submission attempt
 * (submissionId, NOT a form answer). This script checks Script
 * Properties for it before creating a response and stores it after, so
 * a retry after a lost response cannot create a duplicate.
 *
 * DEPLOYMENT (browser, by the site owner — see DEPLOY.md):
 *   script.google.com -> New project -> paste this file -> deploy as
 *   web app (Execute as: Me, Who has access: Anyone) -> copy the
 *   /exec URL into POPUP_ENDPOINT in tools/popup_leads.py.
 *
 * CONFIG: this copy is wired to the popup-leads form created
 * 2026-12-04 ("NaukriSala — Course Popup Leads",
 * formId 1dvB5-XeH_i7d3k-VXIb0G0WxGwCtvHrErYBSbQa8jU0).
 * There is no separate TEST form for this flow: verify with a
 * clearly-marked test submission (phone +91 9876543210, email
 * test-popup-20261204@example.com) so it is identifiable in the
 * response list, and never submit real-looking test data.
 */

// --- config ---
var FORM_ID = '1dvB5-XeH_i7d3k-VXIb0G0WxGwCtvHrErYBSbQa8jU0';

// Questions are looked up by exact title. Do NOT use the Forms API
// questionIds here: they are hex strings (e.g. '6f8763b7') and
// FormApp.getItemById() needs an integer item id — passing one throws
// "Cannot convert '6f8763b7' to int" and no response is created
// (found by the browser test on 2026-12-02). Titles are identical in
// the form, so only FORM_ID would ever change.
var TITLES = {
  name: 'Name',
  email: 'Email',
  phone: 'Phone number',
  jobTitle: 'Job title',
  gradYear: 'Graduation year',
  company: 'Company',
  course: 'Course',
  pageUrl: 'Page URL'
};

// Graduation-year values must match the form's dropdown options
// EXACTLY (the form uses "I am currently a student", no apostrophe).
var GRAD_YEARS = ['I am currently a student', '2026', '2027', '2028',
                  '2029', '2030', 'Before 2026'];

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
    return 'Name is required.';
  if (typeof data.email !== 'string' ||
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email.trim()))
    return 'A valid email address is required.';
  if (typeof data.phone !== 'string' ||
      !/^\+91 [6-9]\d{9}$/.test(data.phone.trim()))
    return 'A valid phone number is required.';
  if (typeof data.jobTitle !== 'string' ||
      data.jobTitle.replace(/^\s+|\s+$/g, '').length < 2)
    return 'Job title is required.';
  if (GRAD_YEARS.indexOf(data.gradYear) === -1)
    return 'Graduation year is not an accepted value.';
  if (typeof data.company !== 'string' ||
      data.company.replace(/^\s+|\s+$/g, '').length < 2)
    return 'Company is required.';
  if (typeof data.course !== 'string' ||
      data.course.replace(/^\s+|\s+$/g, '').length < 2)
    return 'Course is required.';
  if (typeof data.pageUrl !== 'string' ||
      data.pageUrl.indexOf('https://naukrisala.in/') !== 0)
    return 'Page URL is required.';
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
    var phoneItem = itemByTitle(form, TITLES.phone);
    var jobTitleItem = itemByTitle(form, TITLES.jobTitle);
    var gradYearItem = itemByTitle(form, TITLES.gradYear);
    var companyItem = itemByTitle(form, TITLES.company);
    var courseItem = itemByTitle(form, TITLES.course);
    var pageUrlItem = itemByTitle(form, TITLES.pageUrl);
    if (!nameItem || !emailItem || !phoneItem || !jobTitleItem ||
        !gradYearItem || !companyItem || !courseItem || !pageUrlItem) {
      throw new Error('A question is missing from the form.');
    }
    var response = form.createResponse();
    response.withItemResponse(
      nameItem.asTextItem().createResponse(data.name.trim()));
    response.withItemResponse(
      emailItem.asTextItem().createResponse(data.email.trim()));
    response.withItemResponse(
      phoneItem.asTextItem().createResponse(data.phone.trim()));
    response.withItemResponse(
      jobTitleItem.asTextItem().createResponse(data.jobTitle.trim()));
    response.withItemResponse(choiceResponse(gradYearItem, data.gradYear));
    response.withItemResponse(
      companyItem.asTextItem().createResponse(data.company.trim()));
    response.withItemResponse(
      courseItem.asTextItem().createResponse(data.course.trim()));
    response.withItemResponse(
      pageUrlItem.asTextItem().createResponse(data.pageUrl.trim()));
    response.submit();
    props.setProperty(key, new Date().toISOString());
    return jsonOut({ ok: true });
  } catch (err) {
    return fail('Could not record the response: ' + err.message);
  }
}

function doGet() {
  // Health check only — creates no response.
  return jsonOut({ ok: true, service: 'naukrisala-popup-leads',
                   form: FORM_ID });
}
