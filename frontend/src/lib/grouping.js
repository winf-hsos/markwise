// Grouping a list of questions by one of their properties, for the Questions page and the questions to add to
// an exam. A group has a key, a label in the interface's language and its rows in the list's order; groups come
// in an order that makes sense for the property (concepts by name, levels from remember to apply, times from
// short to long) rather than alphabetically.
import { TIME_BUCKETS, bucketLabel, timeBucket } from "./time.js";

const TYPES = ["single", "multiple", "free_text", "labels"];
const LEVELS = ["remember", "understand", "apply"];
const STATUSES = ["draft", "released", "piloted", "retired"];
const USES = ["exam", "both", "quiz", "none"];
const FINDINGS = ["errors", "warnings", "none"];

const useOf = (q) => (q.exam && q.quiz ? "both" : q.exam ? "exam" : q.quiz ? "quiz" : "none");
const findingsOf = (q) => (q.errors > 0 ? "errors" : q.warnings > 0 ? "warnings" : "none");
const ranked = (list) => (key) => (list.includes(key) ? list.indexOf(key) : list.length);

// Each grouping: the key of a question, the label of a key, and the rank of a key (null: by label).
const GROUPINGS = {
  concept: { key: (q) => `${q.pool}|${q.concept}`, label: (k, t, rows) => rows[0].concept_name || t("group.none"), rank: null },
  type: { key: (q) => q.type || "", label: (k, t) => (k ? t(`type.${k}`) : t("group.none")), rank: ranked(TYPES) },
  level: { key: (q) => q.level || "", label: (k, t) => (k ? t(`level.${k}`) : t("group.none")), rank: ranked(LEVELS) },
  status: { key: (q) => q.status || "", label: (k, t) => (k ? t(`status.${k}`) : t("group.none")), rank: ranked(STATUSES) },
  use: { key: useOf, label: (k, t) => (k === "none" ? t("group.noUse") : t(`use.${k}`)), rank: ranked(USES) },
  time: { key: (q) => timeBucket(q.time_seconds), label: (k, t) => bucketLabel(k, t), rank: ranked(TIME_BUCKETS) },
  findings: { key: findingsOf, label: (k, t) => t(`q.findings.${k}`), rank: ranked(FINDINGS) },
  pool: { key: (q) => q.pool, label: (k, t, rows) => rows[0].pool_name || k, rank: null },
  // questions without a vignette come last
  vignette: { key: (q) => (q.vignette ? `${q.pool}|${q.vignette}` : ""),
    label: (k, t, rows) => (k ? rows[0].vignette_title || rows[0].vignette : t("group.noVignette")), rank: (k) => (k ? 0 : 1) },
};

// The groupings a list offers, in the order of its menu; "pool" only where the module has several pools.
export function groupings(names, pools = 1) {
  return ["none", ...names.filter((n) => n in GROUPINGS && (n !== "pool" || pools > 1))];
}

// [{ key, label, rows }] for the rows, or null without a grouping.
export function groupRows(rows, by, t) {
  const grouping = GROUPINGS[by];
  if (!grouping) return null;
  const byKey = new Map();
  for (const row of rows) {
    const k = grouping.key(row);
    if (!byKey.has(k)) byKey.set(k, []);
    byKey.get(k).push(row);
  }
  const groups = [...byKey].map(([key, list]) => ({ key, label: grouping.label(key, t, list), rows: list }));
  return groups.sort((a, b) => (grouping.rank ? grouping.rank(a.key) - grouping.rank(b.key) : 0)
    || a.label.localeCompare(b.label, undefined, { numeric: true }));
}

// The choice of grouping, kept on this computer per list.
export function readGrouping(name, fallback = "none") {
  try {
    const saved = localStorage.getItem(`markwise-group-${name}`);
    return saved && (saved === "none" || saved in GROUPINGS) ? saved : fallback;
  } catch {
    return fallback;
  }
}

export function keepGrouping(name, by) {
  try {
    localStorage.setItem(`markwise-group-${name}`, by);
  } catch {
    /* no storage: the grouping is simply not kept */
  }
}
