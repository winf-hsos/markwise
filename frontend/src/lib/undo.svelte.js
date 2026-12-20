import { untrack } from "svelte";
import { call, onUndoState } from "./api.js";
import { t, errorText } from "./i18n.svelte.js";
import { app, showToast, refreshWorkspace } from "./state.svelte.js";
import { refreshQuestions } from "./questions.svelte.js";

// Ctrl+Z and Ctrl+Y: the core keeps what each change did to the files (see markwise.undo) and says, with every
// change, what can be undone and redone now. After a step back or forward, `epoch` counts up, so that pages and
// sheets that hold what they read themselves read it again; the questions are read again for every page.

export const history = $state({ undo: null, redo: null, epoch: 0, files: [], moves: [], busy: false });

onUndoState((state) => {
  history.undo = state?.undo ?? null;
  history.redo = state?.redo ?? null;
});

export async function step(direction) {
  if (history.busy || !history[direction]) return null;
  history.busy = true;
  try {
    const answer = await call(direction);
    history.undo = answer.state.undo;
    history.redo = answer.state.redo;
    if (!answer.label) return null;
    history.files = answer.files;
    history.moves = answer.moves;
    history.epoch += 1;
    return answer;
  } catch (err) {
    history.undo = history.redo = null; // the core dropped the history
    throw err;
  } finally {
    history.busy = false;
  }
}

// Whether a step touched a file: the pages ask, for example, whether the exam they show moved.
export const touched = (path) => history.files.some((f) => f === path || f.startsWith(path.replace(/[\\/]+$/, "") + "\\")
  || f.startsWith(path.replace(/[\\/]+$/, "") + "/"));

// Where a folder is after the last step, if the step moved it.
export function movedTo(path) {
  const norm = (p) => p.replace(/[\\/]+$/, "").toLowerCase();
  for (const [from, to] of history.moves) {
    if (norm(from) === norm(path)) return to;
    if (norm(to) === norm(path)) return from;
  }
  return null;
}

// One step back or forward, as Ctrl+Z, Ctrl+Y and the buttons in the top bar ask for it: with a short message
// naming the change, and the questions read again (the workspace too, if a module or pool file changed).
export async function undoOrRedo(direction) {
  if (!history[direction]) {
    showToast(t(direction === "undo" ? "undo.nothing" : "redo.nothing"));
    return;
  }
  try {
    const answer = await step(direction);
    if (!answer) return;
    showToast(t(direction === "undo" ? "undo.done" : "redo.done", { what: undoLabel(answer.label) }));
    if (answer.files.some((f) => /[\\/](module|pool)\.toml$/i.test(f))) refreshWorkspace();
    else refreshQuestions(app.settings?.current_module);
  } catch (err) {
    showToast(errorText(err), 6000);
  }
}

export function undoLabel(label) {
  const key = `undo.what.${label}`;
  const text = t(key);
  return text === key ? t("undo.what.other") : text;
}

// For a page or sheet that holds what it read: read it again after every step back or forward. Called while the
// component starts.
export function afterUndo(reload) {
  let seen = history.epoch;
  $effect(() => {
    const now = history.epoch;
    if (now === seen) return;
    seen = now;
    untrack(reload);
  });
}
