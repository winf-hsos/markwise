// What the interface knows about the core: version, settings, opened modules and pools.

import { call } from "./api.js";
import { t, ui } from "./i18n.svelte.js";
import { refreshAllQuestions } from "./questions.svelte.js";

export const app = $state({
  loaded: false,
  error: null,
  info: null,
  settings: null,
  workspace: { modules: [], pools: [] },
  llm: null, // { enabled, model, has_key }
  update: null, // { current, latest, newer, error, program_folder } from the last look at GitHub
  updateChecking: false,
  updateOpen: false,
});

export async function load() {
  try {
    const [info, settings, workspace] = await Promise.all([call("info"), call("get_settings"), call("workspace")]);
    app.info = info;
    app.settings = settings;
    app.workspace = workspace;
    ui.lang = settings.language;
    app.error = null;
    loadLlm();
    reportUpdate();
    if (settings.check_updates !== false) checkUpdate();
  } catch (err) {
    app.error = err.message;
  }
  app.loaded = true;
}

// How the update that ended in this start went, said once.
async function reportUpdate() {
  try {
    const report = await call("update_report");
    if (report) showToast(report.ok ? t("update.done", { version: report.to }) : t("update.failed", { version: report.from || app.info.version }), 8000);
  } catch {
    // nothing to say
  }
}

// Whether GitHub has a newer Markwise; in the background at start, or at once from the settings.
export async function checkUpdate(force = false) {
  app.updateChecking = true;
  try {
    app.update = await call("check_update", force);
  } catch {
    app.update = null;
  } finally {
    app.updateChecking = false;
  }
  return app.update;
}

// Whether help from the language model can be offered: switched on, a key stored, a model chosen.
export async function loadLlm() {
  try {
    app.llm = await call("llm_status");
  } catch {
    app.llm = null;
  }
}

export const llmReady = () => Boolean(app.llm?.enabled && app.llm?.has_key && app.llm?.model);

export async function updateSettings(changes) {
  app.settings = await call("update_settings", changes);
  ui.lang = app.settings.language;
}

export async function refreshWorkspace() {
  app.workspace = await call("workspace");
  app.settings = await call("get_settings");
  refreshAllQuestions(); // a pool may have come, gone or changed its languages
}

export async function setCurrentModule(path) {
  app.settings = await call("set_current_module", path);
}

// What one page asks of another when it sends the person there, for example the Concepts page opening the
// question list filtered to a concept. The receiving page takes it and clears it.
export const pending = $state({ questionsFilter: null, newQuestion: null, vignette: null, openQuestion: null });

// A short message at the bottom of the window that answers what the person just did.
export const toast = $state({ text: "", visible: false });
let toastTimer = null;

export function showToast(text, ms = 2600) {
  toast.text = text;
  toast.visible = true;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (toast.visible = false), ms);
}
