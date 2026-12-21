// The exam the pages Exams, Scans and Results work on, per module: opening an exam on the Exams page chooses it,
// and so does the choice at the top of Scans and Results. Kept with the rest of what the pages remember, so that it
// survives a restart.

import { recall, remember } from "./viewstate.svelte.js";

const chosen = $state({});

// The exam chosen for a module, or "" when none has been chosen yet; an exam opened on the Exams page before this
// choice existed counts as chosen.
export function chosenExam(module) {
  if (!module) return "";
  if (!(module in chosen)) return recall("flow", module).exam ?? recall("exams", module).open ?? "";
  return chosen[module];
}

export function chooseExam(module, path) {
  if (!module) return;
  chosen[module] = path ?? "";
  remember("flow", module, { exam: path ?? "" });
}
