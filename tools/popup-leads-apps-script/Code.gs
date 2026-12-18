/**
 * NaukriSala course-popup lead handler.
 *
 * Receives the course-page popup's JSON POST, validates it
 * server-side, and creates EXACTLY ONE response in the designated
 * Google Form via the Forms service (FormApp). Returns JSON
 * {ok:true} ONLY after the response is recorded. An opaque browser
 * response is never treated as success.
 *
 * 2026-12-18 (audit fix #5): the popup form was cut to full name,
 * mobile number and course of interest, plus optional email and a
 * consent checkbox. Email, job title, graduation year, total work
 * experience and current profile are therefore OPTIONAL here (and
 * optional questions in the form): absent/empty is recorded as an
 * empty answer, a present email must still be well-formed. Name,
 * phone, course and page URL remain required.
 *
 * 2026-12-18 (chat-button lead modes): payload may also carry
 * source ("chat button: call back" / "chat button: chat" /
 * "book demo button" / "contact page"), preferredContact
 * ("Phone call" / "WhatsApp" / empty), message (contact page)
 * and submittedAtIst. All optional and backward compatible: the
 * live site's older payloads keep working, and if a question is
 * missing from the form that answer is skipped, not an error.
 * Matching form questions added 2026-12-18: Source, Preferred
 * contact method, Message, Submitted at (IST).
 *
 * Exactly-once safety: the client sends a UUID per submission attempt
 * (submissionId, NOT a form answer). This script checks Script
 * Properties for it before creating a response and stores it after, so
 * a retry after a lost response cannot create a duplicate.
 *
 * DEPLOYMENT (browser, by the site owner - see DEPLOY.md):
 *   script.google.com -> New project -> paste this file -> deploy as
 *   web app (Execute as: Me, Who has access: Anyone) -> copy the
 *   /exec URL into POPUP_ENDPOINT in tools/popup_leads.py.
 *
 * CONFIG: this copy is wired to the popup-leads form created
 * 2026-12-04 ("NaukriSala - Course Popup Leads",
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
// FormApp.getItemById() needs an integer item id - passing one throws
// "Cannot convert '6f8763b7' to int" and no response is created
// (found by the browser test on 2026-12-02). Titles are identical in
// the form, so only FORM_ID would ever change.
var TITLES = {
  name: 'Name',
  email: 'Email',
  phone: 'Phone number',
  jobTitle: 'Job title',
  gradYear: 'Graduation year',
  workExperience: 'Total work experience',
  currentProfile: 'Current profile',
  course: 'Course',
  pageUrl: 'Page URL',
  source: 'Source',
  preferredContact: 'Preferred contact method',
  message: 'Message',
  submittedAtIst: 'Submitted at (IST)'
};

var SOURCES = ['chat button: call back', 'chat button: chat',
               'book demo button', 'contact page', 'counselling form'];
var PREFERENCES = ['', 'Phone call', 'WhatsApp'];

// Graduation year is a free-text answer since 2026-12-08 (the
// visitor types the year); it is no longer a dropdown, so there is
// no accepted-values list.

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
  // Email is optional since 2026-12-18; if supplied it must be valid.
  if (data.email != null && typeof data.email !== 'string')
    return 'A valid email address is required.';
  if (typeof data.email === 'string' && (data.email || '').trim() &&
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test((data.email || '').trim()))
    return 'A valid email address is required.';
  // Indian numbers keep the strict 6-9 rule; the counselling form
  // also accepts international country codes.
  if (typeof data.phone !== 'string' ||
      !(/^(\+91 [6-9]\d{9}|\+(?!91 )\d{1,3} \d{7,15})$/.test(data.phone.trim())))
    return 'A valid phone number is required.';
  // Removed from the form 2026-12-18; optional if a client sends them.
  var optional = ['jobTitle', 'gradYear', 'workExperience', 'currentProfile'];
  for (var i = 0; i < optional.length; i++) {
    if (data[optional[i]] != null && typeof data[optional[i]] !== 'string')
      return 'Invalid ' + optional[i] + '.';
  }
  if (typeof data.course !== 'string' ||
      data.course.replace(/^\s+|\s+$/g, '').length < 2)
    return 'Course is required.';
  if (typeof data.pageUrl !== 'string' ||
      data.pageUrl.indexOf('https://naukrisala.in/') !== 0)
    return 'Page URL is required.';
  // Optional since 2026-12-18; validated only when present.
  if (data.source != null &&
      SOURCES.indexOf(data.source) === -1)
    return 'Invalid source.';
  if (data.preferredContact != null &&
      PREFERENCES.indexOf(data.preferredContact) === -1)
    return 'Invalid preferred contact method.';
  if (data.message != null &&
      (typeof data.message !== 'string' || data.message.length > 2000))
    return 'Invalid message.';
  if (data.submittedAtIst != null &&
      (typeof data.submittedAtIst !== 'string' ||
       data.submittedAtIst.length > 64))
    return 'Invalid submitted time.';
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
    var workExperienceItem = itemByTitle(form, TITLES.workExperience);
    var currentProfileItem = itemByTitle(form, TITLES.currentProfile);
    var courseItem = itemByTitle(form, TITLES.course);
    var pageUrlItem = itemByTitle(form, TITLES.pageUrl);
    if (!nameItem || !emailItem || !phoneItem || !jobTitleItem ||
        !gradYearItem || !workExperienceItem || !currentProfileItem ||
        !courseItem || !pageUrlItem) {
      throw new Error('A question is missing from the form.');
    }
    var response = form.createResponse();
    response.withItemResponse(
      nameItem.asTextItem().createResponse(data.name.trim()));
    response.withItemResponse(
      emailItem.asTextItem().createResponse((data.email || '').trim()));
    response.withItemResponse(
      phoneItem.asTextItem().createResponse(data.phone.trim()));
    response.withItemResponse(
      jobTitleItem.asTextItem().createResponse((data.jobTitle || '').trim()));
    response.withItemResponse(
      gradYearItem.asTextItem().createResponse((data.gradYear || '').trim()));
    response.withItemResponse(
      workExperienceItem.asTextItem().createResponse((data.workExperience || '').trim()));
    response.withItemResponse(
      currentProfileItem.asTextItem().createResponse((data.currentProfile || '').trim()));
    response.withItemResponse(
      courseItem.asTextItem().createResponse(data.course.trim()));
    response.withItemResponse(
      pageUrlItem.asTextItem().createResponse(data.pageUrl.trim()));
    // Optional answers (2026-12-18): recorded when the question
    // exists in the form, skipped silently if it does not, so an
    // older form or older client never breaks the submission.
    var optionalAnswers = [
      [TITLES.source, data.source],
      [TITLES.preferredContact, data.preferredContact],
      [TITLES.message, data.message],
      [TITLES.submittedAtIst, data.submittedAtIst]
    ];
    for (var oi = 0; oi < optionalAnswers.length; oi++) {
      var optItem = itemByTitle(form, optionalAnswers[oi][0]);
      if (optItem) {
        var optValue = (optionalAnswers[oi][1] || '').trim();
        // Message is a paragraph-text question; the rest are text.
        var optResponse = (optItem.getType() === FormApp.ItemType.PARAGRAPH_TEXT)
          ? optItem.asParagraphTextItem().createResponse(optValue)
          : optItem.asTextItem().createResponse(optValue);
        response.withItemResponse(optResponse);
      }
    }
    response.submit();
    props.setProperty(key, new Date().toISOString());
    return jsonOut({ ok: true });
  } catch (err) {
    return fail('Could not record the response: ' + err.message);
  }
}

function doGet() {
  // Health check only - creates no response.
  return jsonOut({ ok: true, service: 'naukrisala-popup-leads',
                   form: FORM_ID });
}
