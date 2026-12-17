<script>
  import { tick, untrack } from "svelte";
  import { flip } from "svelte/animate";
  import Icon from "../components/Icon.svelte";
  import { inline } from "../lib/inline.js";
  import MultiSelect from "../components/MultiSelect.svelte";
  import NewExamDialog from "../components/NewExamDialog.svelte";
  import PrintExamDialog from "../components/PrintExamDialog.svelte";
  import ParticipantsDialog from "../components/ParticipantsDialog.svelte";
  import ScanReview from "../components/ScanReview.svelte";
  import { ask } from "../lib/confirm.svelte.js";
  import { call } from "../lib/api.js";
  import { errorText, findingText, t, tn } from "../lib/i18n.svelte.js";
  import { formatDate, formatTime, formatTotal } from "../lib/time.js";
  import { app, showToast } from "../lib/state.svelte.js";
  import { recall, remember } from "../lib/viewstate.svelte.js";
  import { ensureQuestions, questionsOf, refreshQuestions } from "../lib/questions.svelte.js";
  import QuestionSheet from "../components/QuestionSheet.svelte";
  import ExamItem from "../components/ExamItem.svelte";
  import TimePick from "../components/TimePick.svelte";
  import TagPick from "../components/TagPick.svelte";
  import ConceptPick from "../components/ConceptPick.svelte";
  import Dialog from "../components/Dialog.svelte";
  import QuestionPreview from "../components/QuestionPreview.svelte";
  import ContextMenu from "../components/ContextMenu.svelte";
  import GroupHead from "../components/GroupHead.svelte";
  import { groupRows, groupings, keepGrouping, readGrouping } from "../lib/grouping.js";
  import { sheet } from "../lib/sheet.svelte.js";

  // The exams of the current module, and putting one together by hand: its questions in order, with points.
  const modulePath = $derived(app.settings?.current_module || "");

  let exams = $state([]);
  let loading = $state(false);
  let current = $state(null); // the exam being put together, as get_exam answers
  // Every question of the module's pools, as rows of the question list, from memory (lib/questions.svelte.js).
  const store = $derived(questionsOf(modulePath));
  const pools = $derived(store.pools);
  const questions = $derived(store.questions);
  let editing = $state(null); // the question opened from the exam, changed in place as on the Questions page
  let editSaving = $state(0);
  let scanning = $state(false); // the scans of the open exam instead of its questions
  let newOpen = $state(false);
  let printOpen = $state(false);
  let participantsOpen = $state(false);
  // A frozen exam reads its questions from its own folder and cannot be changed; only printing stays open.
  const locked = $derived(Boolean(current?.frozen));
  function guard() {
    if (locked) showToast(t("err.exam_frozen"));
    return locked;
  }

  $effect(() => {
    modulePath;
    untrack(() => start());
  });

  async function start() {
    current = null;
    editing = null;
    exams = [];
    if (!modulePath) return;
    loading = true;
    try {
      exams = await call("list_exams", modulePath);
      const kept = recall("exams", modulePath);
      outline = kept.outline ?? false;
      brief = kept.brief ?? false;
      compact = kept.compact ?? false;
      hideAdded = kept.hideAdded ?? false;
      pickerShut = kept.pickerShut ?? [];
      if (kept.open && exams.some((e) => e.path === kept.open)) await openExam(kept.open);
    } catch (err) {
      showToast(errorText(err));
    } finally {
      loading = false;
    }
  }

  const loadQuestions = () => ensureQuestions(modulePath);

  async function openExam(path) {
    try {
      const [exam] = await Promise.all([call("get_exam", path), loadQuestions()]);
      current = exam;
      scanning = recall("exams", modulePath).scanning === exam.path;
      closed = recall("exams", modulePath).closed?.[exam.path] ?? [];
      fillingKey = null;
      chosenKey = null;
      remember("exams", modulePath, { open: path });
    } catch (err) {
      showToast(errorText(err));
    }
  }

  function showScans(on) {
    scanning = on;
    remember("exams", modulePath, { scanning: on ? current.path : null });
  }

  const printed = $derived((current?.printed ?? []).some((f) => f.name === "layout.json"));

  function closeExam() {
    current = null;
    scanning = false;
    remember("exams", modulePath, { open: null });
    call("list_exams", modulePath).then((list) => (exams = list)).catch(() => {});
  }

  function created(exam) {
    exams = [exam, ...exams];
    openExam(exam.path);
    showToast(t("exams.created", { title: exam.title }));
  }

  const languages = $derived([...new Set(pools.filter((p) => p.exists).flatMap((p) => p.languages ?? []))]);
  const key = (pool, id) => `${pool}\n${id}`;
  const rows = $derived(new Map(questions.map((q) => [key(q.pool, q.id), q])));

  // --- the exam's questions ------------------------------------------------------------------

  // The exam as one list: sections where they start, questions with their row from the pools and their number,
  // counted straight through the sections.
  const entries = $derived.by(() => {
    let n = 0;
    let within = null; // the section the questions belong to, from its heading to the next
    return (current?.entries ?? []).map((e) => (e.section != null
      ? { ...e, kind: "section", k: (within = `section:${e.section}`) }
      : { ...e, kind: "question", k: key(e.pool, e.id), row: rows.get(key(e.pool, e.id)), number: ++n, sectionK: within }));
  });
  const asked = $derived(entries.filter((e) => e.kind === "question"));
  const inExam = $derived(new Set(asked.map((e) => e.k)));
  // Vignettes: a block of questions referring to the same situation, which the booklet prints once before them.
  const sceneOf = (e) => (e?.row?.vignette ? `${e.pool}|${e.row.vignette}` : null);
  const sceneStarts = $derived.by(() => {
    const out = {}; // the key of the block's first question -> the numbers of its questions
    let open = null;
    for (const e of asked) {
      const scene = sceneOf(e);
      if (scene && open && open.scene === scene) open.numbers.push(e.number);
      else open = scene ? (out[e.k] = { scene, numbers: [e.number] }) : null;
    }
    return out;
  });
  const sceneRows = $derived(new Map((store.vignettes ?? []).map((v) => [`${v.pool}|${v.id}`, v])));
  // a vignette is read once, however many of its questions the exam asks
  const sceneSeconds = $derived([...new Set(asked.map(sceneOf).filter(Boolean))]
    .reduce((sum, s) => sum + (sceneRows.get(s)?.time_seconds ?? 0), 0));
  const seconds = $derived(asked.reduce((sum, e) => sum + (e.row?.time_seconds ?? 0), 0) + sceneSeconds);
  const refersTo = (numbers) => (numbers.length === 1
    ? (printWords?.vignette_one ?? "{n}").replace("{n}", numbers[0])
    : (printWords?.vignette_many ?? "{first}–{last}").replace("{first}", numbers[0]).replace("{last}", numbers.at(-1)));
  const withoutTime = $derived(asked.filter((e) => e.row && e.row.time_seconds == null).length);
  const points = $derived(asked.reduce((sum, e) => sum + Number(e.points || 0), 0));
  // Points and time of each section, from its questions up to the next section.
  const totals = $derived.by(() => sectionTotals(entries));
  function sectionTotals(list) {
    const out = {};
    let open = null;
    for (const e of list) {
      if (e.kind === "section" || e.section) out[(open = e.k)] = { points: 0, seconds: 0, count: 0 };
      else if (open) {
        out[open].count += 1;
        out[open].points += Number(e.points || 0);
        out[open].seconds += e.row?.time_seconds ?? e.seconds ?? 0;
      }
    }
    return out;
  }
  const findingsFor = (id) => (current?.findings ?? []).filter((f) => f.question === id && f.severity !== "note");
  const sectionFindings = (id) => (current?.findings ?? []).filter((f) => f.params?.section === id);
  const examFindings = $derived((current?.findings ?? []).filter((f) => (!f.question || f.severity === "note") && !f.params?.section));
  // A text for one line: without the marks of bold, italic and code.
  const plain = (text) => text.replace(/\*\*|`/g, "").replace(/(^|[^*])\*([^*\n]+)\*/g, "$1$2");
  // A question's text in the exam's language; where it has none, in the interface's language, marked as missing.
  const stemOf = (row) => row?.stems?.[current?.language] ?? row?.stem ?? "";
  const untranslated = (row) => Boolean(row && current && !row.stems?.[current.language]);
  const formatPoints = (value) => Number(value).toLocaleString(undefined, { maximumFractionDigits: 1 });

  let saving = null;
  async function save(fields) {
    try {
      const answer = await call("update_exam", current.path, fields);
      if (answer.path !== current.path) remember("exams", modulePath, { open: answer.path }); // the folder moved
      current = answer;
      return true;
    } catch (err) {
      showToast(errorText(err));
      return false;
    }
  }

  const plainEntries = (list) => list.map((e) => (e.section != null
    ? { section: e.section, title: e.title ?? "", note: e.note ?? "", pool: e.pool ?? "", concept: e.concept ?? "" }
    : { pool: e.pool, id: e.id, points: Number(e.points) }));

  // A new section: the first one opens the exam, so that every question belongs to it; any further one starts at
  // the end and is dragged to where it begins. Titles follow the exam's language: Teil A, Teil B …
  function addSection() {
    if (guard()) return;
    const list = [...current.entries];
    const count = list.filter((e) => e.section != null).length;
    const title = `${current.language === "en" ? "Part" : "Teil"} ${String.fromCharCode(65 + (count % 26))}`;
    const section = { section: "", title, note: "" };
    if (count === 0) list.unshift(section);
    else list.push(section);
    current.entries = list;
    save({ entries: plainEntries(list) });
  }

  // --- what a section draws from, and which one is being filled ---------------------------------------
  //
  // A section may name a concept. The section being filled, chosen with the plus in its heading or by giving it a
  // concept, decides where the plus on the left puts a question; with a concept, the list on the left shows only
  // the questions about it.

  let fillingKey = $state(null);
  const filling = $derived(entries.find((e) => e.k === fillingKey && e.kind === "section") ?? null);
  const fillingName = $derived(filling?.concept ? (concepts.find(([p, c]) => p === filling.pool && c === filling.concept)?.[2] ?? filling.concept) : "");
  function fill(section) {
    fillingKey = fillingKey === section.k ? null : section.k;
  }

  // Every concept of the module's pools, for the choice in a section: [pool, concept, name].
  const concepts = $derived(
    [...new Map(questions.map((q) => [`${q.pool}|${q.concept}`, [q.pool, q.concept, q.concept_name]])).values()]
      .sort((a, b) => a[2].localeCompare(b[2])),
  );

  function setConcept(index, value) {
    if (guard()) return;
    const [pool, concept] = value ? value.split("|") : ["", ""];
    current.entries[index].pool = pool;
    current.entries[index].concept = concept;
    if (concept) fillingKey = entries[index].k;
    save({ entries: plainEntries(current.entries) });
  }

  // --- sections folded away ------------------------------------------------------------------------

  let closed = $state([]); // keys of the sections whose questions are folded away, per exam
  function toggleClosed(k) {
    closed = closed.includes(k) ? closed.filter((c) => c !== k) : [...closed, k];
    const kept = recall("exams", modulePath).closed ?? {};
    remember("exams", modulePath, { closed: { ...kept, [current.path]: closed } });
  }

  // Title and note are saved when the field is left, so that a reply from the core cannot overwrite typing.
  function setSection(index, field, value) {
    if (guard()) return;
    current.entries[index][field] = value;
    save({ entries: plainEntries(current.entries) });
  }
  const suggest = (s) => (s ? Math.max(1, Math.round((s / 60) * 2) / 2) : 1);

  // A new question goes to the end of the section being filled, or else to the end of the exam.
  function add(row) {
    if (guard()) return;
    const list = [...current.entries];
    const entry = { pool: row.pool, id: row.id, points: suggest(row.time_seconds) };
    const start = filling ? entries.findIndex((e) => e.k === filling.k) : -1;
    const next = start < 0 ? -1 : entries.findIndex((e, i) => i > start && e.kind === "section");
    list.splice(start < 0 || next < 0 ? list.length : next, 0, entry);
    current.entries = list;
    save({ entries: plainEntries(list) });
  }

  // The questions of the pools that refer to the same vignette as a row, in the order of their identifiers.
  const siblings = (row) => questions.filter((q) => q.pool === row.pool && q.vignette === row.vignette && q.status !== "retired")
    .sort((a, b) => a.id.localeCompare(b.id, undefined, { numeric: true }));
  // Several questions at once, like `add` one by one; the core puts them behind the others of their vignette.
  function addMany(list) {
    if (guard() || !list.length) return;
    const entries2 = [...current.entries];
    const start = filling ? entries.findIndex((e) => e.k === filling.k) : -1;
    const next = start < 0 ? -1 : entries.findIndex((e, i) => i > start && e.kind === "section");
    entries2.splice(start < 0 || next < 0 ? entries2.length : next, 0,
      ...list.map((row) => ({ pool: row.pool, id: row.id, points: suggest(row.time_seconds) })));
    current.entries = entries2;
    save({ entries: plainEntries(entries2) });
    showToast(t("vig.added", { n: list.length }));
  }

  function removeRow(row) {
    removeAt(current.entries.findIndex((e) => e.pool === row.pool && e.id === row.id));
  }

  function removeAt(index) {
    if (guard()) return;
    current.entries = current.entries.filter((_, i) => i !== index);
    save({ entries: plainEntries(current.entries) });
  }

  function move(index, step) {
    if (guard()) return;
    const list = [...current.entries];
    const target = index + step;
    if (target < 0 || target >= list.length) return;
    [list[index], list[target]] = [list[target], list[index]];
    current.entries = list;
    save({ entries: plainEntries(list) });
  }

  function setPoints(index, value) {
    if (guard()) return;
    current.entries[index].points = value;
    clearTimeout(saving);
    saving = setTimeout(() => save({ entries: plainEntries(current.entries) }), 400);
  }

  // Points for many questions at once: every choice question, every question of another kind, or all of them.
  let pointsOpen = $state(false);
  let pointsKind = $state("choice");
  let pointsValue = $state(1);
  const kindOf = (row) => (row?.type === "single" || row?.type === "multiple" ? "choice" : row?.type);
  const pointsKinds = $derived(["choice", "free_text", "labels"].filter((k) => asked.some((e) => kindOf(e.row) === k)));
  const pointsCount = $derived(asked.filter((e) => pointsKind === "all" || kindOf(e.row) === pointsKind).length);
  function openPoints() {
    if (guard()) return;
    if (!pointsKinds.includes(pointsKind)) pointsKind = pointsKinds[0] ?? "all";
    pointsOpen = true;
  }
  function setManyPoints(event) {
    event.preventDefault();
    if (guard()) return;
    const value = Math.round(Number(pointsValue) * 2) / 2; // half points at most, as for a single question
    if (!(value >= 0)) return;
    clearTimeout(saving);
    const list = current.entries.map((e) => (e.section == null
      && (pointsKind === "all" || kindOf(rows.get(key(e.pool, e.id))) === pointsKind) ? { ...e, points: value } : e));
    current.entries = list;
    pointsOpen = false;
    save({ entries: plainEntries(list) });
    showToast(t("exams.pointsSet", { n: pointsCount, points: formatPoints(value) }));
  }

  // `input` gets its saved value back when the change is refused, say a title another exam has on that date.
  async function saveSetting(name, value, input) {
    if (!(await save({ [name]: value })) && input) input.value = current[name];
  }

  // --- reordering by dragging ----------------------------------------------------------------------
  //
  // A question is grabbed by its handle on the right, or anywhere on its row in the list on the left. While it
  // is held, the exam folds into one line per question, so that even a long exam fits on the screen; the others
  // make room where it would land, and that place shows the number it will have. Letting go unfolds the exam
  // with the question in view and marked for a moment. Escape, or letting go of a new question outside the
  // exam, changes nothing.

  let listEl = $state(null); // the exam column, which scrolls
  let drag = $state(null); // { kind: "move" | "add", index, row, id, pool, type, stem, points, x, y, target }
  let pressed = null; // a press that has not moved far enough yet to be a drag
  let landedKey = $state(null); // the question that just landed, marked for a moment
  // The outline: the exam folded for good, one line per question under its section, for an overview of the whole
  // exam; a click on a line opens the exam at that question, and the lines are dragged like the questions.
  let outline = $state(false);
  let brief = $state(false); // the questions without their answers, to take less room
  function showBrief(on) {
    brief = on;
    remember("exams", modulePath, { brief: on });
  }
  // Settings and blueprint folded away, so that the questions get the height of the window; the bar above with
  // title, date and semester and the totals below stay.
  let compact = $state(false);
  function showCompact(on) {
    compact = on;
    remember("exams", modulePath, { compact: on });
  }
  function showOutline(on) {
    outline = on;
    remember("exams", modulePath, { outline: on });
  }
  function pressLine(event, line) {
    if (event.button !== 0 || line.slot) return;
    if (event.target.closest(".fold-toggle")) {
      event.preventDefault();
      toggleClosed(line.k);
      return;
    }
    if (locked) {
      openLine(line);
      return;
    }
    event.preventDefault();
    press(event, { kind: "move", index: line.index, line });
  }
  function openLine(line) {
    showOutline(false);
    markLanded(line.k);
  }
  let anchor = $state(0); // space above the folded exam, so that the grabbed line stays under the pointer

  function pressHandle(event, index) {
    if (event.button !== 0 || guard()) return;
    event.preventDefault();
    press(event, { kind: "move", index });
  }

  function pressRow(event, row) {
    if (event.button !== 0 || event.target.closest("button, input, a")) return;
    event.preventDefault();
    const index = current.entries.findIndex((e) => e.pool === row.pool && e.id === row.id);
    // Let go without moving, the press chooses the question instead of dragging it.
    const pick = key(row.pool, row.id);
    if (locked) {
      choose(pick, "picker");
      return;
    }
    press(event, index >= 0 ? { kind: "move", index, pick } : { kind: "add", row, pick });
  }

  // --- the chosen question: framed on both sides, its answers shown -------------------------------------
  //
  // A click on a question in the exam finds it in the list on the left, a click on a row of the list finds it in
  // the exam; on both sides it is framed, the list shows its answers below its text, and the exam shows them even
  // while the answers are hidden.
  let chosenKey = $state(null);

  async function choose(k, from) {
    chosenKey = k;
    await tick();
    if (from === "exam") {
      const row = document.querySelector(`.picker-list [data-key="${CSS.escape(k)}"]`);
      if (row) reveal(row);
      else showToast(t("exams.notInPicker"));
      return;
    }
    if (!inExam.has(k)) return;
    const within = entries.find((e) => e.k === k)?.sectionK;
    if (within && closed.includes(within)) toggleClosed(within);
    await tick();
    reveal(listEl?.querySelector(`[data-key="${CSS.escape(k)}"]`));
  }

  // Scrolls a question into view from its top, below the heading that stays at the top of its column
  // (scroll-margin-top in app.css), unless it is in full view already.
  function reveal(element) {
    if (!element) return;
    const box = element.closest(".exam-picker, .exam-list")?.getBoundingClientRect();
    const r = element.getBoundingClientRect();
    const margin = parseFloat(getComputedStyle(element).scrollMarginTop) || 0;
    if (box && r.top >= box.top + margin && r.bottom <= box.bottom) return;
    element.scrollIntoView({ block: "start" });
  }

  function clickEntry(event, k) {
    if (event.target.closest("button, input, a, label, select, textarea, .tag-pick, .time-pick")) return;
    choose(k, "exam");
  }

  // The chosen question's options, read like those of the exam when it is not in the exam yet.
  $effect(() => {
    const k = chosenKey;
    if (!k || !current || k in rendered) return;
    const row = rows.get(k);
    if (!row) return;
    untrack(() => {
      call("exam_items", current.language, [{ pool: row.pool, id: row.id }])
        .then((answer) => {
          if (!(k in rendered)) rendered = { ...rendered, [k]: answer.items[0] };
        })
        .catch(() => {});
    });
  });

  function press(event, what) {
    pressed = { ...what, x0: event.clientX, y0: event.clientY };
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
    window.addEventListener("keydown", onDragKey);
  }

  function release() {
    pressed = null;
    window.removeEventListener("pointermove", onPointerMove);
    window.removeEventListener("pointerup", onPointerUp);
    window.removeEventListener("keydown", onDragKey);
    document.body.classList.remove("dragging");
  }

  function onPointerMove(event) {
    if (!drag && pressed && Math.hypot(event.clientX - pressed.x0, event.clientY - pressed.y0) > 5) {
      begin(event);
      return; // the landing place is the grabbed one until the exam has folded around the pointer
    }
    if (!drag) return;
    drag.x = event.clientX;
    drag.y = event.clientY;
    drag.target = targetAt(drag.x, drag.y);
  }

  function begin(event) {
    const entry = pressed.kind === "move" ? entries[pressed.index] : null;
    const row = entry ? entry.row : pressed.row;
    drag = {
      kind: pressed.kind, index: pressed.index ?? -1, row: pressed.row ?? null, section: entry?.kind === "section",
      id: entry?.kind === "section" ? entry.title : (entry ?? row).id, pool: (entry ?? row).pool, k: entry?.k,
      type: entry?.kind === "section" ? "section" : row?.type, stem: entry?.kind === "section" ? entry.note : stemOf(row),
      seconds: row?.time_seconds ?? 0, points: entry ? Number(entry.points ?? 0) : suggest(row?.time_seconds),
      x: event.clientX, y: event.clientY, target: pressed.kind === "move" ? pressed.index : null, ready: false,
    };
    document.body.classList.add("dragging");
    // Once the exam has folded, the grabbed line sits under the pointer again: by scrolling, and where the folded
    // exam is too short to scroll, by moving it down. Otherwise a question grabbed in the middle of a long exam
    // would find the pointer below the folded list and jump to the end.
    anchor = 0;
    tick().then(() => {
      const slot = listEl?.querySelector(".drop-slot");
      if (slot) {
        let delta = slot.getBoundingClientRect().top - (event.clientY - 17);
        const before = listEl.scrollTop;
        listEl.scrollTop = before + delta;
        delta -= listEl.scrollTop - before;
        if (delta < 0) anchor = -delta;
      }
      tick().then(() => {
        if (!drag) return;
        drag.ready = true;
        drag.target = targetAt(drag.x, drag.y);
      });
    });
    requestAnimationFrame(scrollAtEdge);
  }

  // Where the question would land: the number of folded questions whose middle lies above the pointer.
  function targetAt(x, y) {
    if (!listEl) return null;
    if (!drag.ready) return drag.target;
    const box = listEl.getBoundingClientRect();
    if (x < box.left || x > box.right || y < box.top || y > box.bottom) return drag.kind === "move" ? drag.target : null;
    let n = 0;
    for (const el of listEl.querySelectorAll(".entry-compact:not(.drop-slot)")) {
      const r = el.getBoundingClientRect();
      if (r.top + r.height / 2 < y) n += 1;
    }
    return n;
  }

  // Near the upper or lower edge of the exam, the exam scrolls by itself, the faster the closer.
  function scrollAtEdge() {
    if (!drag || !listEl) return;
    const box = listEl.getBoundingClientRect();
    const edge = 56;
    if (drag.x >= box.left && drag.x <= box.right) {
      const step = drag.y < box.top + edge ? -(box.top + edge - drag.y) / 4
        : drag.y > box.bottom - edge ? (drag.y - box.bottom + edge) / 4 : 0;
      if (step) {
        listEl.scrollTop += Math.max(-24, Math.min(24, step));
        drag.target = targetAt(drag.x, drag.y);
      }
    }
    requestAnimationFrame(scrollAtEdge);
  }

  function onPointerUp() {
    const done = drag;
    const clicked = !done && pressed?.line; // a line of the outline pressed and let go without moving
    const picked = !done && pressed?.pick; // a row of the list pressed and let go without moving
    drag = null;
    release();
    if (clicked) openLine(clicked);
    if (picked) choose(picked, "picker");
    if (!done || done.target == null) return;
    const list = [...current.entries];
    anchor = 0;
    const moved = done.kind === "move" ? list.splice(done.index, 1)[0]
      : { pool: done.row.pool, id: done.row.id, points: done.points };
    list.splice(done.target, 0, moved);
    if (!(done.kind === "move" && done.target === done.index)) {
      current.entries = list;
      save({ entries: plainEntries(list) });
    }
    landed(moved);
  }

  function onDragKey(event) {
    if (event.key !== "Escape") return;
    event.preventDefault();
    drag = null;
    anchor = 0;
    release();
  }

  const landed = (entry) => markLanded(entry.section != null ? `section:${entry.section}` : key(entry.pool, entry.id));

  async function markLanded(k) {
    const within = entries.find((e) => e.k === k)?.sectionK;
    if (within && closed.includes(within)) toggleClosed(within);
    landedKey = k;
    await tick();
    listEl?.querySelector(`[data-key="${CSS.escape(landedKey)}"]`)?.scrollIntoView({ block: "center" });
    setTimeout(() => (landedKey = null), 1600);
  }

  // The folded exam while something is held: the rest in its order, and a place where it would land. Numbers and
  // the points of the sections are those after letting go, so that they change while the question travels.
  const folded = $derived.by(() => {
    if (!drag && !outline) return [];
    const severity = (id) => {
      const found = findingsFor(id);
      return found.some((f) => f.severity === "error") ? "error" : found.length ? "warning" : "";
    };
    const list = entries
      .map((e, index) => ({ e, index }))
      .filter(({ index }) => !(drag?.kind === "move" && index === drag.index))
      .map(({ e, index }) => (e.kind === "section"
        ? { k: e.k, index, section: true, id: e.title, stem: e.note }
        : { k: e.k, index, id: e.id, type: e.row?.type, stem: plain(stemOf(e.row)), points: Number(e.points),
            seconds: e.row?.time_seconds ?? 0, timed: e.row?.time_seconds != null, severity: severity(e.id) }));
    if (drag && drag.target != null) {
      list.splice(drag.target, 0, drag.section
        ? { k: drag.k, slot: true, section: true, id: drag.id, stem: drag.stem }
        : { k: "slot", slot: true, id: drag.id, type: drag.type, stem: drag.stem, points: drag.points, seconds: drag.seconds });
    }
    let n = 0;
    const numbered = list.map((x) => (x.section ? x : { ...x, number: ++n }));
    const sums = sectionTotals(numbered);
    // In the outline a folded section hides its lines; while something is held, everything is there to land in.
    let hidden = false;
    return numbered
      .map((x) => (x.section ? { ...x, sum: sums[x.k], closed: !drag && closed.includes(x.k) } : x))
      .filter((x) => (x.section ? ((hidden = x.closed), true) : !hidden));
  });

  // Up and down on a focused handle move the question without a mouse.
  function onHandleKey(event, index) {
    if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
    event.preventDefault();
    const step = event.key === "ArrowUp" ? -1 : 1;
    const k = entries[index].k;
    move(index, step);
    tick().then(() => listEl?.querySelector(`[data-key="${CSS.escape(k)}"] .drag-handle`)?.focus());
  }

  // --- the questions as the booklet shows them ----------------------------------------------------------

  // Read once per question and kept; read anew for another language or after the questions changed. Until the
  // new readings are there, the old ones stay on screen.
  let rendered = $state({}); // key(pool, id) -> item from exam_items
  let printWords = $state(null); // the booklet's words in the exam's language
  let renderedFor = "";
  $effect(() => {
    const lang = current?.language;
    const version = store.version;
    const refs = (current?.entries ?? []).filter((e) => e.section == null).map((e) => ({ pool: e.pool, id: e.id }));
    untrack(() => {
      if (!current) return;
      const stamp = `${current.path}|${lang}|${version}`;
      const fresh = stamp !== renderedFor;
      renderedFor = stamp;
      const wanted = fresh ? refs : refs.filter((r) => !(key(r.pool, r.id) in rendered));
      if (!wanted.length) return;
      call("exam_items", lang, wanted, current.path)
        .then((answer) => {
          if (renderedFor !== stamp) return;
          printWords = answer.words;
          const next = fresh ? {} : { ...rendered };
          for (const item of answer.items) next[key(item.pool, item.id)] = item;
          rendered = next;
        })
        .catch((err) => showToast(errorText(err)));
    });
  });

  // --- the blueprint: how many questions of which concept and level, and drawing by it ---------------------
  //
  // Drawing replaces the exam's questions by questions of the blueprint's concepts; sections stay, and questions
  // of a concept go into the section about it. A single question can be swapped for another of its concept.

  let avoidOthers = $state(true);
  let drawing = $state(false);
  const blueprint = $derived(current?.blueprint ?? []);
  const wantedCount = $derived(blueprint.reduce((sum, r) => sum + Number(r.count || 0), 0));
  const conceptName = (pool, id) => concepts.find(([p, c]) => (!pool || p === pool) && c === id)?.[2] ?? id;
  const plainBlueprint = (list) => list.map((r) => ({ pool: r.pool, concept: r.concept, count: Number(r.count) || 0,
    level: r.level || "", points: Number(r.points) || 0 }));

  function setRow(index, field, value) {
    if (guard()) return;
    const list = plainBlueprint(blueprint);
    if (field === "concept") [list[index].pool, list[index].concept] = value.split("|");
    else list[index][field] = value;
    save({ blueprint: list });
  }

  function addRow() {
    if (guard()) return;
    const free = concepts.find(([p, c]) => !blueprint.some((r) => r.pool === p && r.concept === c)) ?? concepts[0];
    if (!free) return;
    save({ blueprint: [...plainBlueprint(blueprint), { pool: free[0], concept: free[1], count: 1, level: "", points: 0 }] });
  }

  function dropRow(index) {
    if (guard()) return;
    save({ blueprint: plainBlueprint(blueprint).filter((_, i) => i !== index) });
  }

  async function drawExam() {
    if (guard()) return;
    if (asked.length && !(await ask({ title: t("blueprint.drawTitle"), message: t("blueprint.drawMessage", { n: asked.length }),
      action: t("blueprint.draw") }))) return;
    drawing = true;
    try {
      const answer = await call("draw_exam", current.path, avoidOthers);
      current = answer;
      const short = answer.shortfalls.map((f) => `${conceptName("", f.concept)} ${f.found}/${f.wanted}`).join(", ");
      showToast(short ? t("blueprint.drawnShort", { n: answer.drawn, short }) : t("blueprint.drawn", { n: answer.drawn }));
    } catch (err) {
      showToast(errorText(err));
    } finally {
      drawing = false;
    }
  }

  async function redrawQuestion(entry) {
    if (guard()) return;
    try {
      const answer = await call("redraw_question", current.path, entry.pool, entry.id);
      current = answer;
      showToast(t("blueprint.redrawn", { old: answer.old, new: answer.new }));
      markLanded(key(entry.pool, answer.new));
    } catch (err) {
      showToast(errorText(err));
    }
  }

  // --- freezing: the questions as they are now go into the exam folder -----------------------------------

  let freezing = $state(false);
  async function freezeExam() {
    if (!(await ask({ title: t("freeze.title"), message: t("freeze.message"), action: t("freeze.action") }))) return;
    freezing = true;
    try {
      const answer = await call("freeze_exam", current.path);
      current = answer;
      showToast(t("freeze.done", { n: answer.copied }));
    } catch (err) {
      showToast(errorText(err));
    } finally {
      freezing = false;
    }
  }

  async function unfreezeExam() {
    if (!(await ask({ title: t("freeze.undoTitle"), message: t("freeze.undoMessage"), action: t("freeze.undo"),
      danger: true }))) return;
    try {
      current = await call("unfreeze_exam", current.path);
      showToast(t("freeze.undone"));
    } catch (err) {
      showToast(errorText(err));
    }
  }

  // --- the answering time of a question, set from the exam ----------------------------------------
  //
  // The time is saved in the question in its pool. Points that are still what Markwise suggested for the old time
  // (one point per minute, one point without a time) follow the new one; points set by hand stay.

  async function setTime(index, seconds) {
    const entry = entries[index];
    const row = entry.row;
    const before = row?.time_seconds ?? null;
    try {
      const detail = await call("get_question", entry.pool, entry.id);
      await call("save_question", entry.pool, entry.id, { time_seconds: seconds }, detail.mtime_ns, false);
      if (row) row.time_seconds = seconds; // shown at once; the pools are read again below
      const time = formatTime(seconds);
      const points = suggest(seconds);
      if (Number(entry.points) === suggest(before) && points !== Number(entry.points)) {
        current.entries[index].points = points;
        await save({ entries: plainEntries(current.entries) });
        showToast(t("timePick.donePoints", { id: entry.id, time, points: formatPoints(points) }));
      } else {
        showToast(t("timePick.done", { id: entry.id, time }));
      }
      refreshQuestions(modulePath);
    } catch (err) {
      showToast(errorText(err));
    }
  }

  // The level, chosen from its label like the time, belongs to the question in its pool.
  async function setLevel(index, level) {
    const entry = entries[index];
    try {
      const detail = await call("get_question", entry.pool, entry.id);
      await call("save_question", entry.pool, entry.id, { level }, detail.mtime_ns, false);
      if (entry.row) entry.row.level = level; // shown at once; the pools are read again below
      showToast(t("levelPick.done", { id: entry.id, level: t(`level.${level}`) }));
      refreshQuestions(modulePath);
    } catch (err) {
      showToast(errorText(err));
    }
  }
  // The concept, chosen from its label: the question moves there in its pool, with its exam variants.
  async function moveConcept(pool, id, concept) {
    try {
      const result = await call("move_question", pool, id, concept);
      const row = rows.get(key(pool, id));
      if (row) Object.assign(row, { concept, concept_name: result.concept_name }); // shown at once; the pools are read again below
      const others = result.moved.length - 1;
      showToast(t(others ? "conceptPick.movedWith" : "conceptPick.moved", { id, name: result.concept_name, n: others }));
      refreshQuestions(modulePath);
    } catch (err) {
      showToast(errorText(err));
    }
  }
  const LEVEL_OPTIONS = $derived(["remember", "understand", "apply"].map((v) => ({ value: v, label: t(`level.${v}`) })));

  // --- editing a question without leaving the exam ----------------------------------------------------

  async function editQuestion(pool, id) {
    try {
      editing = await call("get_question", pool, id);
    } catch (err) {
      showToast(errorText(err));
    }
  }

  // A look at a question in a dialog: answers, feedback, findings and details, without leaving the exam.
  let previewing = $state(null);
  let previewOpen = $state(false);
  // The actions on one question, in a menu opened by a right-click on its row or by the row's "more" button:
  // preview, edit, release, and adding or removing it; in the exam also drawing another in its place.
  let rowMenu = $state(null);

  function questionActions(pool, id, at = null) {
    const row = rows.get(key(pool, id));
    const entryIndex = current.entries.findIndex((e) => e.pool === pool && e.id === id);
    const inside = entryIndex >= 0;
    const items = [
      { label: t("exams.preview"), icon: "eye", disabled: !row, onclick: () => previewQuestion(pool, id) },
      { label: t("exams.edit"), icon: "edit", disabled: !row, onclick: () => editQuestion(pool, id) },
    ];
    if (row && row.status !== "retired") {
      const reviewers = row.released_by ?? [];
      const mine = Boolean(sheet.me) && reviewers.includes(sheet.me);
      items.push(null, mine
        ? { label: t("life.withdraw"), icon: "undo", onclick: () => releaseStep("withdraw", pool, id) }
        : { label: t(reviewers.length ? "life.releaseAlso" : "life.release"), icon: "check", disabled: row.errors > 0,
          title: row.errors > 0 ? t("err.has_errors") : t("life.releaseHint"), onclick: () => releaseStep("release", pool, id) });
    }
    items.push(null);
    if (at !== null && entries[at]) {
      items.push({ label: t("exams.redrawShort"), title: t("blueprint.redraw"), icon: "refresh", disabled: locked || !row, onclick: () => redrawQuestion(entries[at]) });
    }
    items.push(inside
      ? { label: t("exams.remove"), icon: "trash", danger: true, disabled: locked, onclick: () => removeAt(entryIndex) }
      : { label: t("exams.add"), icon: "plus", disabled: locked || !row, onclick: () => add(row) });
    if (row?.vignette) {
      const others = siblings(row).filter((q) => !inExam.has(key(q.pool, q.id)));
      items.push({ label: t("vig.addAll", { n: others.length }), icon: "vignette", disabled: locked || !others.length,
        title: t("vig.addAllHint", { title: row.vignette_title }), onclick: () => addMany(others) });
    }
    return items;
  }

  // `at` is the question's place among the exam's entries, for the actions only the exam has.
  function openRowMenu(event, pool, id, at = null) {
    if (drag) return;
    event.preventDefault();
    const button = event.type === "contextmenu" ? null : event.currentTarget;
    const box = button?.getBoundingClientRect();
    rowMenu = {
      x: box ? box.right : event.clientX, y: box ? box.bottom + 4 : event.clientY, right: Boolean(box),
      opener: button, items: questionActions(pool, id, at),
    };
  }

  async function releaseStep(step, pool, id) {
    try {
      await call(step === "release" ? "release_question" : "withdraw_release", pool, id);
      showToast(t(`life.${step}Toast`, { id }));
      refreshQuestions(modulePath); // the exam checks itself anew once the questions are read again
    } catch (err) {
      showToast(errorText(err));
    }
  }

  async function previewQuestion(pool, id) {
    try {
      previewing = await call("get_question", pool, id);
      previewOpen = true;
    } catch (err) {
      showToast(errorText(err));
    }
  }

  // The quiz questions of the pool being edited, for the choice "exam variant of".
  const quizzes = $derived(editing ? questions.filter((q) => q.pool === editing.pool && q.quiz && !q.variant_of) : []);

  // Whenever the questions were read again, here or on another page, the exam checks itself anew: a time
  // added or an error fixed changes what it says.
  $effect(() => {
    store.version;
    untrack(() => {
      if (current && store.loaded) call("get_exam", current.path).then((exam) => (current = exam)).catch(() => {});
    });
  });

  // --- choosing questions ---------------------------------------------------------------------

  let search = $state("");
  let filter = $state({ pool: [], concept: [], level: [], type: [], use: ["exam"] });
  // Questions already in the exam can leave the list, so that it shows only what is still to choose from.
  let hideAdded = $state(false);
  function setHideAdded(on) {
    hideAdded = on;
    remember("exams", modulePath, { hideAdded: on });
  }
  const words = $derived(search.toLowerCase().split(/\s+/).filter(Boolean));
  const anyOf = (chosen, test) => !chosen.length || chosen.some(test);
  const candidates = $derived(
    questions.filter(
      (q) =>
        q.status !== "retired" &&
        anyOf(filter.pool, (v) => q.pool === v) &&
        anyOf(filter.concept, (v) => q.concept === v) &&
        (!filling?.concept || (q.pool === filling.pool && q.concept === filling.concept)) &&
        anyOf(filter.level, (v) => q.level === v) &&
        anyOf(filter.type, (v) => q.type === v) &&
        anyOf(filter.use, (v) => (v === "quiz" ? q.quiz : q.exam)) &&
        words.every((w) => q.search.includes(w)),
    ),
  );
  const hiddenAdded = $derived(hideAdded ? candidates.filter((q) => inExam.has(key(q.pool, q.id))).length : 0);
  const pickable = $derived(hideAdded ? candidates.filter((q) => !inExam.has(key(q.pool, q.id))) : candidates);
  // The questions to add, grouped like those on the Questions page; folded groups are kept per module.
  let pickerGroupBy = $state(readGrouping("picker"));
  $effect(() => keepGrouping("picker", pickerGroupBy));
  let pickerShut = $state([]);
  const pickerGroupOptions = $derived(groupings(["concept", "vignette", "type", "level", "time", "status", "use", "pool"],
    new Set(questions.map((q) => q.pool)).size).filter((k) => k !== "vignette" || store.vignettes?.length));
  const pickerGroups = $derived(groupRows(pickable, pickerGroupBy, t));
  const pickerGroupKey = (g) => `${pickerGroupBy}:${g.key}`;
  const pickerEntries = $derived(pickerGroups
    ? pickerGroups.flatMap((g) => {
      const shut = pickerShut.includes(pickerGroupKey(g));
      return [{ head: true, k: pickerGroupKey(g), label: g.label, count: g.rows.length, shut }, ...(shut ? [] : g.rows.map((q) => ({ q })))];
    })
    : pickable.map((q) => ({ q })));
  const pickerAllShut = $derived(Boolean(pickerGroups?.length) && pickerGroups.every((g) => pickerShut.includes(pickerGroupKey(g))));
  function keepPickerShut(list) {
    pickerShut = list;
    remember("exams", modulePath, { pickerShut: list });
  }
  function togglePickerGroup(k) {
    keepPickerShut(pickerShut.includes(k) ? pickerShut.filter((s) => s !== k) : [...pickerShut, k]);
  }
  function toggleAllPickerGroups() {
    const keys = (pickerGroups ?? []).map(pickerGroupKey);
    keepPickerShut(pickerAllShut ? pickerShut.filter((s) => !keys.includes(s)) : [...new Set([...pickerShut, ...keys])]);
  }
  const pickerConcepts = $derived(
    [...new Map(questions.filter((q) => anyOf(filter.pool, (v) => q.pool === v)).map((q) => [q.concept, q.concept_name])).entries()]
      .sort((a, b) => a[1].localeCompare(b[1])),
  );
  const TYPE_ICONS = { single: "single", multiple: "multiple", free_text: "freetext", labels: "labels" };
</script>

<div class="page page-wide">
  {#if !modulePath}
    <div class="page-head"><div><h1>{t("exams.title")}</h1><p>{t("exams.lead")}</p></div></div>
    <div class="empty"><div class="mark"><Icon name="exams" /></div><p>{t("exams.noModule")}</p></div>
  {:else if current}
    {#if editing}
      <!-- The same question sheet as on the Questions page; every change is saved at once. -->
      <div class="exam-shell exam-edit">
        <header class="editor-bar">
          <button class="btn ghost" onclick={() => (editing = null)}><Icon name="back" />{t("exams.backToExam")}</button>
          <b class="exam-title">{current.title}</b>
          <span class="spacer"></span>
          {#if editSaving}<span class="hint">{t("sheet.saving")}</span>{/if}
        </header>
        <div class="exam-edit-body">
          <QuestionSheet bind:question={editing} bind:saving={editSaving} {quizzes} language={current.language}
            variants={rows.get(key(editing.pool, editing.id))?.variants ?? []}
            onchanged={() => refreshQuestions(modulePath)} onvariant={() => refreshQuestions(modulePath)}
            ondeleted={() => { editing = null; refreshQuestions(modulePath); }} />
        </div>
      </div>
    {/if}
    {#if scanning && !editing}
      <ScanReview exam={current} onclose={() => showScans(false)} />
    {/if}
    <!-- Hidden, not closed, while a question is being edited or the scans are open: search, filters and scroll
         positions stay. -->
    <div class="exam-shell" style:display={editing || scanning ? "none" : null}>
      <header class="editor-bar">
        <button class="btn ghost" onclick={closeExam}><Icon name="back" />{t("exams.back")}</button>
        <b class="exam-title">{current.title}</b>
        <span class="tag">{formatDate(current.date)}</span>
        <span class="tag">{current.semester}</span>
        <span class="spacer"></span>
        <button class="icon-btn" title={t("modules.reveal")} aria-label={t("modules.reveal")} onclick={() => call("reveal", current.path).catch((err) => showToast(errorText(err)))}><Icon name="folder" /></button>
        <span class="freeze-tools" data-tour="exam-freeze">
          {#if locked}
            <span class="tag ok" title={t("freeze.frozenHint", { folder: current.frozen.folder })}><Icon name="lock" />{t("freeze.frozenTag", { date: formatDate(current.frozen.at) })}</span>
            <button class="btn ghost" onclick={unfreezeExam}>{t("freeze.undo")}</button>
          {:else}
            <button class="btn ghost" title={t("freeze.hint")} disabled={freezing || !asked.length} onclick={freezeExam}><Icon name="lock" />{t("freeze.action")}</button>
          {/if}
        </span>
        <button class="btn" data-tour="exam-scans" title={t(printed ? "exams.scansHint" : "err.scan_not_printed")} disabled={!printed}
          onclick={() => showScans(true)}><Icon name="upload" />{t("exams.scans")}</button>
        <button class="btn" data-tour="exam-preview" title={t("exams.previewHint")} disabled={!asked.length}
          onclick={() => call("open_preview", current.path).then(() => showToast(t("exams.previewOpened"))).catch((err) => showToast(errorText(err)))}><Icon name="eye" />{t("exams.preview")}</button>
        <button class="btn primary" data-tour="exam-print" onclick={() => (printOpen = true)}><Icon name="print" />{t("exams.print")}</button>
      </header>
      {#if locked}
        <p class="frozen-note"><Icon name="lock" />{t("freeze.note", { date: formatDate(current.frozen.at), by: current.frozen.by || "—" })}</p>
      {/if}
      <PrintExamDialog bind:open={printOpen} exam={current} onprinted={(exam) => (current = exam)} />
      <ParticipantsDialog bind:open={participantsOpen} exam={current} module={modulePath} onchanged={(exam) => (current = exam)} />
      <Dialog bind:open={pointsOpen} title={t("exams.pointsManyTitle")} lead={t("exams.pointsManyLead")}>
        <form id="many-points" class="form-grid single" onsubmit={setManyPoints}>
          <label class="field"><span>{t("exams.pointsFor")}</span>
            <select class="select" bind:value={pointsKind}>
              {#each [...pointsKinds, "all"] as k}<option value={k}>{t(`exams.pointsFor.${k}`)}</option>{/each}
            </select></label>
          <label class="field"><span>{t("exams.pointsEach")}</span>
            <input class="input input-small" type="number" min="0" step="0.5" required bind:value={pointsValue} />
            <span class="hint">{t("exams.pointsManyCount", { n: pointsCount, total: formatPoints(pointsCount * (Number(pointsValue) || 0)) })}</span></label>
        </form>
        {#snippet footer()}
          <button class="btn ghost" type="button" onclick={() => (pointsOpen = false)}>{t("dialog.cancel")}</button>
          <button class="btn primary" type="submit" form="many-points" disabled={!pointsCount}>{t("exams.pointsApply")}</button>
        {/snippet}
      </Dialog>

      <Dialog bind:open={previewOpen} title={previewing ? t("exams.previewTitle", { id: previewing.data.id }) : ""} wide>
        {#if previewing}
          <QuestionPreview question={previewing} variants={rows.get(key(previewing.pool, previewing.data.id))?.variants ?? []}
            lifecycle={false} language={current.language} onedit={() => { previewOpen = false; editing = previewing; }} />
        {/if}
      </Dialog>

      {#if !compact}
      <div class="exam-settings" data-tour="exam-settings">
        <label class="field" title={t("exams.renameHint")}><span>{t("exams.examTitle")}</span>
          <input class="input" value={current.title} disabled={locked} onchange={(e) => saveSetting("title", e.currentTarget.value, e.currentTarget)} /></label>
        <label class="field" title={t("exams.renameHint")}><span>{t("exams.date")}</span>
          <input class="input" type="date" value={current.date} disabled={locked} onchange={(e) => saveSetting("date", e.currentTarget.value, e.currentTarget)} /></label>
        {#if languages.length > 1}
          <div class="field">
            <span>{t("exams.language")}</span>
            <div class="seg" role="group">
              {#each languages as l}<button type="button" class:on={current.language === l} disabled={locked} onclick={() => saveSetting("language", l)}>{l === "de" ? "Deutsch" : "English"}</button>{/each}
            </div>
          </div>
        {/if}
        <div class="field">
          <span>{t("exams.answers")}</span>
          <div class="seg" role="group">
            {#each ["sheet", "inline"] as mode}
              <button type="button" class:on={current.answers === mode} title={t(`exams.answers.${mode}Hint`)} onclick={() => saveSetting("answers", mode)}>{t(`exams.answers.${mode}`)}</button>
            {/each}
          </div>
        </div>
        <label class="field grow"><span>{t("exams.examiners")}</span>
          <input class="input" value={current.examiners.join(", ")} placeholder={t("exams.examinersPlaceholder")} disabled={locked}
            onchange={(e) => saveSetting("examiners", e.currentTarget.value.split(","))} /></label>
        <label class="field" title={t("exams.durationHint")}><span>{t("exams.duration")}</span>
          <span class="with-unit"><input class="input input-small" type="number" min="0" step="5" value={current.duration || ""} disabled={locked}
            placeholder="–" onchange={(e) => saveSetting("duration", Number(e.currentTarget.value) || 0, e.currentTarget)} /><span>{t("exams.minutes")}</span></span></label>
        <label class="field" data-tour="exam-shuffle"><span>{t("exams.shuffle")}</span>
          <select class="select" value={current.shuffle} disabled={locked} title={t(`exams.shuffle.${current.shuffle}Hint`)}
            onchange={(e) => saveSetting("shuffle", e.currentTarget.value, e.currentTarget)}>
            {#each ["none", "groups", "individual", "options"] as mode}<option value={mode}>{t(`exams.shuffle.${mode}`)}</option>{/each}
          </select></label>
        <label class="field" title={t("exams.lettersHint")}><span>{t("exams.letters")}</span>
          <select class="select" value={current.letters ? "show" : "hide"} disabled={current.shuffle !== "none" || current.answers === "sheet"}
            onchange={(e) => saveSetting("hide_letters", e.currentTarget.value === "hide")}>
            <option value="show">{t("exams.letters.show")}</option><option value="hide">{t("exams.letters.hide")}</option>
          </select></label>
        {#if entries.some((e) => e.kind === "section")}
          <label class="field" title={t("exams.partsHint")}><span>{t("exams.parts")}</span>
            <select class="select" value={current.hide_parts ? "hide" : "show"}
              onchange={(e) => saveSetting("hide_parts", e.currentTarget.value === "hide")}>
              <option value="show">{t("exams.parts.show")}</option><option value="hide">{t("exams.parts.hide")}</option>
            </select></label>
        {/if}
        <label class="field" data-tour="exam-scoring"><span>{t("exams.scoring")}</span>
          <select class="select" value={current.scoring ?? "all"} disabled={locked} title={t(`exams.scoring.${current.scoring ?? "all"}Hint`)}
            onchange={(e) => saveSetting("scoring", e.currentTarget.value, e.currentTarget)}>
            {#each ["all", "partial"] as mode}<option value={mode}>{t(`exams.scoring.${mode}`)}</option>{/each}
          </select></label>
        <div class="field" data-tour="exam-participants">
          <span>{t("exams.participants")}</span>
          <button type="button" class="btn" title={t("participants.lead")} onclick={() => (participantsOpen = true)}>
            <Icon name="upload" />{current.participants ? t("exams.participantsCount", { n: current.participants }) : t("exams.participantsNone")}</button>
        </div>
      </div>

      <div class="exam-blueprint" data-tour="exam-blueprint">
        <div class="blueprint-head">
          <b>{t("blueprint.title")}</b>
          <span class="hint">{blueprint.length ? tn("blueprint.summary", wantedCount) : t("blueprint.none")}</span>
          <span class="spacer"></span>
          <button class="btn btn-small ghost" disabled={locked || !concepts.length} onclick={addRow}><Icon name="plus" />{t("blueprint.addRow")}</button>
          {#if blueprint.length}
            <label class="check-line" title={t("blueprint.avoidHint")}><input type="checkbox" bind:checked={avoidOthers} disabled={locked} />{t("blueprint.avoid")}</label>
            <button class="btn btn-small primary" disabled={locked || drawing} onclick={drawExam}><Icon name="wand" />{t("blueprint.draw")}</button>
          {/if}
        </div>
        {#if blueprint.length}
          <table class="blueprint-rows">
            <thead><tr><th>{t("q.meta.concept")}</th><th>{t("q.meta.level")}</th><th>{t("blueprint.count")}</th><th>{t("blueprint.points")}</th><th>{t("blueprint.has")}</th><th></th></tr></thead>
            <tbody>
              {#each blueprint as row, i (i)}
                <tr class:off={row.has !== row.count}>
                  <td><select class="select select-small" value={`${row.pool}|${row.concept}`} disabled={locked} onchange={(e) => setRow(i, "concept", e.currentTarget.value)}>
                    {#if !concepts.some(([p, c]) => p === row.pool && c === row.concept)}<option value={`${row.pool}|${row.concept}`}>{row.concept}</option>{/if}
                    {#each concepts as [pool, id, name] (pool + id)}<option value={`${pool}|${id}`}>{name}</option>{/each}
                  </select></td>
                  <td><select class="select select-small" value={row.level} disabled={locked} onchange={(e) => setRow(i, "level", e.currentTarget.value)}>
                    <option value="">{t("blueprint.anyLevel")}</option>
                    {#each LEVEL_OPTIONS as o}<option value={o.value}>{o.label}</option>{/each}
                  </select></td>
                  <td><input class="input input-small" type="number" min="0" step="1" value={row.count} disabled={locked}
                    onchange={(e) => setRow(i, "count", Number(e.currentTarget.value) || 0)} /></td>
                  <td><input class="input input-small" type="number" min="0" step="0.5" value={row.points || ""} placeholder={t("blueprint.fromTime")} disabled={locked}
                    title={t("blueprint.pointsHint")} onchange={(e) => setRow(i, "points", Number(e.currentTarget.value) || 0)} /></td>
                  <td class="blueprint-has" title={t("blueprint.hasHint", { available: row.available })}>{t("blueprint.hasOf", { has: row.has, count: row.count, available: row.available })}</td>
                  <td><button class="icon-btn small-icon danger" title={t("blueprint.removeRow")} aria-label={t("blueprint.removeRow")} disabled={locked} onclick={() => dropRow(i)}><Icon name="trash" /></button></td>
                </tr>
              {/each}
            </tbody>
          </table>
        {/if}
      </div>
      {/if}

      <div class="exam-totals" data-tour="exam-totals">
        <span><b>{asked.length}</b> {t(asked.length === 1 ? "exams.question" : "exams.questions")}</span>
        <span><b>{points.toLocaleString(undefined, { maximumFractionDigits: 1 })}</b> {t("exams.points")}</span>
        <button class="btn btn-small ghost" disabled={locked || !asked.length} title={t("exams.pointsManyHint")}
          onclick={openPoints}><Icon name="edit" />{t("exams.pointsMany")}</button>
        <span><b>{formatTotal(seconds)}</b> {t("exams.time")}</span>
        {#if withoutTime}<span class="warn-text">{t("stats.withoutTime", { n: withoutTime })}</span>{/if}
        {#each examFindings as f}<span class="tag {f.severity === 'error' ? 'red' : f.severity === 'warning' ? 'warn' : ''}">{findingText(f)}</span>{/each}
        <span class="spacer"></span>
        <button class="btn btn-small ghost head-toggle" class:shut={compact} data-tour="exam-compact" aria-expanded={!compact}
          title={t(compact ? "exams.headShowHint" : "exams.headHideHint")} onclick={() => showCompact(!compact)}>
          <Icon name="chevron" />{t(compact ? "exams.headShow" : "exams.headHide")}</button>
      </div>

      <div class="exam-split">
        <section class="exam-picker" aria-label={t("exams.choose")} data-tour="exam-picker">
          <h3 class="pane-title">{t("exams.choose")}</h3>
          {#if filling}
            <div class="filling-note">
              <span>{t("exams.filling", { title: filling.title || t("exams.sectionTitle") })}{#if fillingName}{" · "}<b>{fillingName}</b>{/if}</span>
              <button class="icon-btn small-icon" title={t("exams.fillingEnd")} aria-label={t("exams.fillingEnd")} onclick={() => (fillingKey = null)}>
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" fill="none" stroke-width="1.8" stroke-linecap="round" /></svg></button>
            </div>
          {/if}
          <div class="q-tools">
            <div class="search">
              <Icon name="search" />
              <input class="input" type="search" bind:value={search} placeholder={t("q.search")} aria-label={t("q.search")} />
            </div>
            <div class="q-filters">
              {#if pools.length > 1}
                <MultiSelect bind:selected={filter.pool} label={t("q.meta.pool")} allLabel={t("q.all.pools")}
                  options={pools.map((p) => ({ value: p.path, label: p.name }))} />
              {/if}
              <MultiSelect bind:selected={filter.concept} label={t("q.meta.concept")} allLabel={t("q.all.concepts")}
                options={pickerConcepts.map(([id, name]) => ({ value: id, label: name }))} />
              <MultiSelect bind:selected={filter.level} label={t("q.meta.level")} allLabel={t("q.all.levels")}
                options={["remember", "understand", "apply"].map((v) => ({ value: v, label: t(`level.${v}`) }))} />
              <MultiSelect bind:selected={filter.type} label={t("stats.type")} allLabel={t("q.all.types")}
                options={["single", "multiple", "free_text", "labels"].map((v) => ({ value: v, label: t(`type.${v}`) }))} />
              <MultiSelect bind:selected={filter.use} label={t("q.meta.use")} allLabel={t("q.all.use")}
                options={[{ value: "exam", label: t("use.exam") }, { value: "quiz", label: t("use.quiz") }]} />
            </div>
            <div class="picker-count">
              <span class="hint">{t("q.count", { shown: pickable.length, total: questions.length })}{#if hiddenAdded}{", "}{t(hiddenAdded === 1 ? "exams.hiddenAddedOne" : "exams.hiddenAdded", { n: hiddenAdded })}{/if}</span>
              <label class="check-line picker-hide" title={t("exams.hideAddedHint")}>
                <input type="checkbox" checked={hideAdded} onchange={(e) => setHideAdded(e.currentTarget.checked)} />{t("exams.hideAdded")}</label>
            </div>
            <div class="picker-group">
              <label class="sort group-by">
                <span>{t("group.label")}</span>
                <select class="select select-small" bind:value={pickerGroupBy}>
                  {#each pickerGroupOptions as key}<option value={key}>{t(`group.by.${key}`)}</option>{/each}
                </select>
              </label>
              {#if pickerGroups?.length}
                <button class="icon-btn small-icon" title={t(pickerAllShut ? "group.openAll" : "group.closeAll")}
                  aria-label={t(pickerAllShut ? "group.openAll" : "group.closeAll")} onclick={toggleAllPickerGroups}><Icon name={pickerAllShut ? "unfold" : "fold"} /></button>
              {/if}
            </div>
          </div>
          <div class="picker-list">
            {#each pickerEntries as entry (entry.head ? `group ${entry.k}` : entry.q.pool + entry.q.id)}
              {#if entry.head}
                <GroupHead label={entry.label} count={entry.count} shut={entry.shut} ontoggle={() => togglePickerGroup(entry.k)} />
              {:else}
              {@const q = entry.q}
              {@const added = inExam.has(key(q.pool, q.id))}
              {@const rowKey = key(q.pool, q.id)}
              {@const shown = chosenKey === rowKey ? rendered[rowKey] : null}
              <div class="picker-row" class:added class:chosen={chosenKey === rowKey} data-key={rowKey} class:held={drag && drag.pool === q.pool && drag.id === q.id}
                title={added ? t("exams.inExam") : t("exams.dragRow")} onpointerdown={(e) => pressRow(e, q)}
                oncontextmenu={(e) => openRowMenu(e, q.pool, q.id)}>
                <div class="entry-main">
                  <div class="q-row-head">
                    <span class="type-icon"><Icon name={TYPE_ICONS[q.type] ?? "questions"} /></span>
                    <span class="qid">{q.id}</span>
                    <span class="q-concept">{q.variant_of ? t("q.variantOf", { id: q.variant_of }) : q.concept_name}</span>
                    {#if q.errors}<span class="tag red"><i class="dot"></i>{q.errors} {t("sev.error")}</span>{/if}
                    {#if q.status === "draft"}<span class="tag warn" title={t("exams.draftHint")}>{t("status.draft")}</span>{/if}
                    {#if q.time_seconds}<span class="tag">{formatTime(q.time_seconds)}</span>{/if}
                    {#if q.vignette && pickerGroupBy !== "vignette"}<span class="vignette-mark" title={t("vig.ofQuestion", { title: q.vignette_title })}><Icon name="vignette" /></span>{/if}
                    {#if untranslated(q)}<span class="tag warn" title={t("exams.noLangHint")}>{t("exams.noLang", { lang: current.language.toUpperCase() })}</span>{/if}
                  </div>
                  {#if shown && !shown.missing}
                    <span class="q-stem">{@html inline(shown.stem)}</span>
                  {:else}
                    <span class="q-stem">{stemOf(q)}</span>
                  {/if}
                  {#if shown && !shown.missing && shown.options.length}
                    <ol class="picker-options">
                      {#each shown.options as o (o.id)}<li><span class="box" aria-hidden="true"></span><b>{o.id}</b><span>{@html inline(o.text)}</span></li>{/each}
                    </ol>
                  {/if}
                </div>
                <button class="icon-btn small-icon row-more" title={t("exams.rowMenu")} aria-label={t("exams.rowMenu")} aria-haspopup="menu"
                  onclick={(e) => openRowMenu(e, q.pool, q.id)}><Icon name="more" /></button>
                {#if added}
                  <button class="icon-btn small-icon picker-take" title={t("exams.remove")} aria-label={t("exams.remove")} disabled={locked} onclick={() => removeRow(q)}><Icon name="remove" /></button>
                {:else}
                  <button class="icon-btn small-icon picker-add" title={t("exams.add")} aria-label={t("exams.add")} disabled={locked} onclick={() => add(q)}><Icon name="plus" /></button>
                {/if}
              </div>
              {/if}
            {/each}
          </div>
        </section>
        <section class="exam-list" class:drop-zone={drag?.kind === "add"} aria-label={t("exams.content")} bind:this={listEl} data-tour="exam-list">
          <h3 class="pane-title exam-pane-title">
            <span>{drag ? t("exams.dragHint") : outline ? t("exams.outlineHint") : t("exams.content")}</span>
            {#if !drag}
              <span class="pane-actions">
                <button class="btn btn-small ghost" data-tour="exam-section" title={t("exams.addSectionHint")} disabled={locked} onclick={addSection}><Icon name="plus" />{t("exams.addSection")}</button>
                {#if !outline}
                  <button class="icon-btn small-icon" class:on={brief} aria-pressed={brief} title={t(brief ? "exams.showAnswers" : "exams.hideAnswers")}
                    aria-label={t(brief ? "exams.showAnswers" : "exams.hideAnswers")} onclick={() => showBrief(!brief)}><Icon name={brief ? "unfold" : "fold"} /></button>
                {/if}
                <span class="seg seg-small" role="group" aria-label={t("exams.view")} data-tour="exam-view">
                  <button class:on={!outline} title={t("exams.fullHint")} onclick={() => showOutline(false)}>{t("exams.full")}</button>
                  <button class:on={outline} title={t("exams.outlineTitle")} onclick={() => showOutline(true)}>{t("exams.outline")}</button>
                </span>
              </span>
            {/if}
          </h3>
          {#if !entries.length && !drag}<p class="muted pad">{t("exams.emptyExam")}</p>{/if}
          {#if drag || outline}
            <ol class="exam-entries compact" class:held={drag} style:padding-top="{anchor}px">
              {#each folded as x (x.k)}
                <li class="entry-compact" class:section-compact={x.section} class:drop-slot={x.slot} class:landed={landedKey === x.k}
                  class:line={outline && !drag} data-key={x.k} animate:flip={{ duration: 160 }}
                  role={outline && !drag ? "button" : null} tabindex={outline && !drag ? 0 : null}
                  onpointerdown={(e) => outline && !drag && pressLine(e, x)}
                  oncontextmenu={(e) => outline && !drag && !x.section && !x.slot && openRowMenu(e, entries[x.index].pool, x.id, x.index)}
                  onkeydown={(e) => outline && e.key === "Enter" && openLine(x)}>
                  {#if x.section}
                    {#if outline && !drag}<span class="fold-toggle" class:shut={x.closed} title={t(x.closed ? "exams.openSection" : "exams.closeSection")}><Icon name="chevron" /></span>{/if}
                    <span class="compact-title">{x.id || t("exams.sectionTitle")}</span>
                    <span class="compact-stem">{x.closed && x.sum ? t(x.sum.count === 1 ? "exams.question1" : "exams.questionsN", { n: x.sum.count }) : x.stem}</span>
                    {#if x.sum && outline && x.sum.seconds}<span class="compact-time">{formatTotal(x.sum.seconds)}</span>{/if}
                    {#if x.sum}<span class="compact-points">{formatPoints(x.sum.points)} {t("exams.pointsShort")}</span>{/if}
                  {:else}
                    <span class="compact-no">{x.number}</span>
                    <span class="type-icon"><Icon name={TYPE_ICONS[x.type] ?? "questions"} /></span>
                    <span class="qid">{x.id}</span>
                    {#if x.severity}<i class="line-dot {x.severity}" title={t(`sev.${x.severity}`)}></i>{/if}
                    <span class="compact-stem">{x.stem}</span>
                    {#if outline}<span class="compact-time" class:missing={!x.timed}>{x.timed ? formatTime(x.seconds) : t("exams.noTime")}</span>{/if}
                    <span class="compact-points">{formatPoints(x.points)} {t("exams.pointsShort")}</span>
                  {/if}
                </li>
              {/each}
            </ol>
          {:else}
          <ol class="exam-entries">
            {#each entries as entry, i (entry.k)}
              {#if entry.kind === "section"}
              {@const sum = totals[entry.k]}
              {@const shut = closed.includes(entry.k)}
              <li class="exam-section" class:landed={landedKey === entry.k} class:filling={fillingKey === entry.k} class:shut data-key={entry.k}>
                <div class="section-bar">
                  <button class="drag-handle" title={t("exams.dragHandle")} aria-label={t("exams.dragHandle")}
                    onpointerdown={(e) => pressHandle(e, i)} onkeydown={(e) => onHandleKey(e, i)}><Icon name="grip" /></button>
                  <button class="fold-toggle" class:shut aria-expanded={!shut} title={t(shut ? "exams.openSection" : "exams.closeSection")}
                    aria-label={t(shut ? "exams.openSection" : "exams.closeSection")} onclick={() => toggleClosed(entry.k)}><Icon name="chevron" /></button>
                  <input class="section-title" value={entry.title} disabled={locked} placeholder={t("exams.sectionTitle")} aria-label={t("exams.sectionTitle")}
                    onchange={(e) => setSection(i, "title", e.currentTarget.value.trim())} />
                  {#if sum}<span class="section-sum">{t(sum.count === 1 ? "exams.question1" : "exams.questionsN", { n: sum.count })} · {formatPoints(sum.points)} {t("exams.points")}{#if sum.seconds} · {formatTotal(sum.seconds)}{/if}</span>{/if}
                  <button class="icon-btn small-icon" class:on={fillingKey === entry.k} aria-pressed={fillingKey === entry.k}
                    title={t("exams.fillHint")} aria-label={t("exams.fillHint")} onclick={() => fill(entry)}><Icon name="plus" /></button>
                  <button class="icon-btn small-icon danger" title={t("exams.removeSection")} aria-label={t("exams.removeSection")} onclick={() => removeAt(i)}><Icon name="trash" /></button>
                </div>
                {#if !shut}
                  <div class="section-more">
                    <input class="section-note" value={entry.note} disabled={locked} placeholder={t("exams.sectionNote")} aria-label={t("exams.sectionNote")}
                      onchange={(e) => setSection(i, "note", e.currentTarget.value.trim())} />
                    <select class="select select-small section-concept" disabled={locked} aria-label={t("exams.sectionConcept")} title={t("exams.sectionConceptHint")}
                      value={entry.concept ? `${entry.pool}|${entry.concept}` : ""} onchange={(e) => setConcept(i, e.currentTarget.value)}>
                      <option value="">{t("exams.noConcept")}</option>
                      {#each concepts as [pool, id, name] (pool + id)}<option value={`${pool}|${id}`}>{name}</option>{/each}
                    </select>
                  </div>
                {/if}
                {#each sectionFindings(entry.section) as f}<span class="entry-finding {f.severity}">{findingText(f)}</span>{/each}
              </li>
              {:else if !closed.includes(entry.sectionK)}
              {@const item = rendered[entry.k]}
              {@const block = sceneStarts[entry.k]}
              {#if block}
                {@const scene = item?.vignette}
                <li class="exam-vignette">
                  <div class="vignette-box">
                    <div class="vignette-box-head"><Icon name="vignette" /><b>{scene?.title || entry.row?.vignette_title}</b>
                      <span class="muted small">{refersTo(block.numbers)}</span></div>
                    {#if scene && !brief}
                      <div class="vignette-box-text">{@html inline(scene.text)}</div>
                      {#if scene.figures?.length}
                        <div class="figures" style="--columns: {scene.figures.length > 1 ? scene.image_columns ?? 1 : 1}">
                          {#each scene.figures as f (f.name)}<figure class="figure"><img src={f.data} alt={t("q.image")} /></figure>{/each}
                        </div>
                      {/if}
                    {/if}
                  </div>
                </li>
              {/if}
              <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
              <li class="exam-entry" class:landed={landedKey === entry.k} class:chosen={chosenKey === entry.k} data-key={entry.k}
                onclick={(e) => clickEntry(e, entry.k)} oncontextmenu={(e) => openRowMenu(e, entry.pool, entry.id, i)}>
                <div class="entry-bar">
                  <button class="drag-handle" title={t("exams.dragHandle")} aria-label={t("exams.dragHandle")}
                    onpointerdown={(e) => pressHandle(e, i)} onkeydown={(e) => onHandleKey(e, i)}><Icon name="grip" /></button>
                  <span class="type-icon"><Icon name={TYPE_ICONS[entry.row?.type] ?? "questions"} /></span>
                  <span class="qid">{entry.id}</span>
                  {#if entry.row?.status === "draft"}<span class="tag warn" title={t("exams.draftHint")}>{t("status.draft")}</span>{/if}
                  {#if entry.row}
                    <ConceptPick quiet pool={entry.pool} concept={entry.row.concept} name={entry.row.concept_name}
                      variantOf={entry.row.variant_of} variants={entry.row.variants?.length ?? 0}
                      onchoose={(c) => moveConcept(entry.pool, entry.id, c)} />
                  {/if}
                  <span class="entry-gap"></span>
                  {#if entry.row?.level}<TagPick label={t(`level.${entry.row.level}`)} heading={t("levelPick.title", { id: entry.id })}
                    hint={t("pick.hint")} value={entry.row.level} options={LEVEL_OPTIONS} note={t("timePick.note")}
                    onchoose={(level) => setLevel(i, level)} />{/if}
                  {#if entry.row}<TimePick seconds={entry.row.time_seconds} title={entry.id} onchoose={(s) => setTime(i, s)} />{/if}
                  <label class="entry-points" title={t("exams.pointsHint")}>
                    <input class="input" type="number" min="0.5" step="0.5" value={entry.points} disabled={locked}
                      oninput={(e) => setPoints(i, Number(e.currentTarget.value))} aria-label={t("exams.points")} />
                    <span>{t("exams.pointsShort")}</span>
                  </label>
                  <span class="entry-tools">
                    <button class="icon-btn small-icon row-more" title={t("exams.rowMenu")} aria-label={t("exams.rowMenu")} aria-haspopup="menu"
                      onclick={(e) => openRowMenu(e, entry.pool, entry.id, i)}><Icon name="more" /></button>
                    <button class="icon-btn small-icon danger" title={t("exams.remove")} aria-label={t("exams.remove")} disabled={locked} onclick={() => removeAt(i)}><Icon name="trash" /></button>
                  </span>
                </div>
                {#each findingsFor(entry.id) as f}<span class="entry-finding {f.severity}">{findingText(f)}</span>{/each}
                {#if !item || !printWords}
                  <div class="booklet-item waiting">{stemOf(entry.row)}</div>
                {:else if item.missing}
                  <div class="booklet-item waiting">{t("exams.missing")}</div>
                {:else}
                  <ExamItem {item} number={entry.number} points={Number(entry.points)} words={printWords} brief={brief && chosenKey !== entry.k} />
                {/if}
              </li>
              {/if}
            {/each}
          </ol>
          {/if}
        </section>
      </div>
    </div>
    {#if drag}
      <div class="drag-ghost" class:nowhere={drag.target == null} style:left="{drag.x + 14}px" style:top="{drag.y - 16}px">
        <span class="type-icon"><Icon name={TYPE_ICONS[drag.type] ?? "questions"} /></span>
        <span class="qid">{drag.id}</span>
        <span class="compact-stem">{drag.stem}</span>
      </div>
    {/if}
  {:else}
    <div class="page-head">
      <div><h1>{t("exams.title")}</h1><p>{t("exams.lead")}</p></div>
      <div class="actions">
        <button class="btn primary" data-tour="exams-new" onclick={async () => { if (!pools.length) await loadQuestions(); newOpen = true; }}><Icon name="plus" />{t("exams.new")}</button>
      </div>
    </div>
    {#if loading}
      <p class="muted">{t("q.loading")}</p>
    {:else if !exams.length}
      <div class="empty"><div class="mark"><Icon name="exams" /></div><p>{t("exams.none")}</p></div>
    {:else}
      <div class="rows" data-tour="exams-list">
        {#each exams as exam (exam.path)}
          <button class="row-item exam-row" onclick={() => openExam(exam.path)}>
            <div class="text">
              <b>{exam.title}{#if exam.frozen}{" "}<span class="tag ok"><Icon name="lock" />{t("freeze.tag")}</span>{/if}</b>
              <span class="hint">{formatDate(exam.date)} · {exam.semester} · {exam.language === "de" ? "Deutsch" : "English"} · {t(`exams.answers.${exam.answers}`)}</span>
            </div>
            <span class="muted">{t(exam.questions === 1 ? "exams.countOne" : "exams.count", { n: exam.questions, points: exam.points.toLocaleString(undefined, { maximumFractionDigits: 1 }) })}</span>
          </button>
        {/each}
      </div>
    {/if}
  {/if}
</div>

<NewExamDialog bind:open={newOpen} module={modulePath} languages={languages.length ? languages : ["de", "en"]} oncreated={created} />

<ContextMenu bind:menu={rowMenu} />
