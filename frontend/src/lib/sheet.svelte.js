import { call } from "./api.js";

// What the question sheet keeps across pages and visits: whether the details below a question are open (on this
// computer, the same on the Questions page and in the exam), the language the questions are shown in on the
// Questions page (one for all of them, null for the interface's), and the name Markwise notes on releases.
const DETAILS = "markwise-question-details";
const LANGUAGE = "markwise-question-language";

function readLanguage() {
  try {
    return localStorage.getItem(LANGUAGE) || null;
  } catch {
    return null;
  }
}

function readDetails() {
  try {
    return localStorage.getItem(DETAILS) === "open";
  } catch {
    return false;
  }
}

export const sheet = $state({ details: readDetails(), lang: readLanguage(), me: "" });

export function setQuestionLanguage(code) {
  sheet.lang = code;
  try {
    localStorage.setItem(LANGUAGE, code);
  } catch {
    /* no storage: the choice holds until Markwise is closed */
  }
}

export function setDetails(open) {
  sheet.details = open;
  try {
    localStorage.setItem(DETAILS, open ? "open" : "closed");
  } catch {
    /* no storage: the choice is simply not kept */
  }
}

call("whoami").then((name) => (sheet.me = name)).catch(() => {});
