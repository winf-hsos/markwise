<script>
  import { tick, untrack } from "svelte";
  import Icon from "../components/Icon.svelte";
  import QuestionSheet from "../components/QuestionSheet.svelte";
  import QuestionStats from "../components/QuestionStats.svelte";
  import MultiSelect from "../components/MultiSelect.svelte";
  import { TIME_BUCKETS, bucketLabel, timeBucket } from "../lib/time.js";
  import NewQuestionDialog from "../components/NewQuestionDialog.svelte";
  import { call } from "../lib/api.js";
  import { ask } from "../lib/confirm.svelte.js";
  import { errorText, t, ui } from "../lib/i18n.svelte.js";
  import { setQuestionLanguage, sheet } from "../lib/sheet.svelte.js";
  import { app, pending, showToast } from "../lib/state.svelte.js";
  import { recall, remember } from "../lib/viewstate.svelte.js";
  import { dropQuestions, ensureQuestions, questionsOf, refreshQuestions } from "../lib/questions.svelte.js";
  import { route } from "../lib/router.svelte.js";
  import GroupHead from "../components/GroupHead.svelte";
  import { groupRows, groupings, keepGrouping, readGrouping } from "../lib/grouping.js";

  const modulePath = $derived(app.settings?.current_module || "");
  const module = $derived(app.workspace.modules.find((m) => m.path === modulePath) ?? null);

  // The questions come from memory, shared with the other pages; see lib/questions.svelte.js.
  const store = $derived(questionsOf(modulePath));
  const pools = $derived(store.pools);
  // The languages of the module's pools, for the one switch that shows every question in one of them.
  const questionLanguages = $derived([...new Set(pools.flatMap((p) => p.languages ?? []))]);
  const listLanguage = $derived(questionLanguages.includes(sheet.lang) ? sheet.lang
    : questionLanguages.includes(ui.lang) ? ui.lang : questionLanguages[0]);
  const questions = $derived(store.questions);
  const loading = $derived(store.loading);
  const error = $derived(store.error && !store.loaded ? errorText(store.error) : "");
  let selected = $state(null); // { pool, id }
  let detail = $state(null);
  let fresh = $state(""); // the key of a question just created, whose text opens for typing
  let newOpen = $state(false);
  let newPreset = $state({});
  let listPane = $state(null);
  let restoredFor = $state(""); // the module whose remembered state this page shows
  let collapsed = $state([]); // keys of the questions whose variants are folded away
  let shutGroups = $state([]); // groups folded away, as "grouping:key"

  // Every filter but the search is a list: several values of one filter count as "or", the filters as "and".
  const blank = { search: "", pool: [], concept: [], level: [], status: [], type: [], use: [], findings: [], time: [], vignette: [] };
  let filter = $state(normalized({}));

  // Filters remembered or handed over as single values, from before they took several, become lists.
  function normalized(given) {
    const result = { ...blank };
    for (const [key, value] of Object.entries(given ?? {})) {
      if (!(key in blank)) continue;
      result[key] = key === "search" ? String(value ?? "") : Array.isArray(value) ? value : value ? [value] : [];
    }
    return result;
  }

  // Read the pools again, here or on another page: the selection follows, and its preview shows the new state.
  const load = () => refreshQuestions(modulePath);
  $effect(() => {
    store.version;
    untrack(() => {
      if (!selected || !store.loaded) return;
      if (!questions.some((q) => q.id === selected.id && q.pool === selected.pool)) selected = null;
      else if (detail) show(selected);
    });
  });
  $effect(() => {
    if (store.error && store.loaded) untrack(() => showToast(errorText(store.error)));
  });

  // Whenever the page opens or another module becomes the current one: take up where the person left this
  // module (filters, selection, scroll position), then load.
  $effect(() => {
    modulePath;
    untrack(() => restore());
  });

  async function restore() {
    const kept = recall("questions", modulePath);
    detail = null;
    selected = kept.selected ?? null;
    filter = normalized(kept.filter);
    collapsed = kept.collapsed ?? [];
    shutGroups = kept.shutGroups ?? [];
    // Another page may have sent the person here for one concept, or to add a question to it.
    if (pending.questionsFilter) {
      filter = normalized(pending.questionsFilter);
      pending.questionsFilter = null;
    }
    const wanted = pending.newQuestion;
    pending.newQuestion = null;
    restoredFor = ""; // remember nothing until the remembered state is back, or a half-done restore overwrites it
    await ensureQuestions(modulePath);
    if (pending.openQuestion) {
      selected = pending.openQuestion; // another page asked for one question
      pending.openQuestion = null;
    }
    if (selected) await show(selected);
    await tick();
    if (listPane && kept.scroll && !wanted) listPane.scrollTop = kept.scroll;
    if (wanted) {
      newPreset = wanted;
      newOpen = true;
    }
    restoredFor = modulePath;
  }

  // The page stays open in the background, so a hand-over from another page can arrive while it lives.
  $effect(() => {
    const wanted = pending.questionsFilter;
    const create = pending.newQuestion;
    const opening = pending.openQuestion;
    if (!wanted && !create && !opening) return;
    untrack(() => {
      if (restoredFor !== modulePath) return; // restore() takes it up
      if (wanted) filter = normalized(wanted);
      if (opening) {
        pending.openQuestion = null;
        show(opening);
      }
      if (create) {
        newPreset = create;
        newOpen = true;
      }
      pending.questionsFilter = null;
      pending.newQuestion = null;
    });
  });

  // Remember what the page shows, for the next visit.
  $effect(() => {
    const state = {
      filter: $state.snapshot(filter),
      selected: $state.snapshot(selected),
      collapsed: $state.snapshot(collapsed),
      shutGroups: $state.snapshot(shutGroups),
    };
    if (restoredFor === modulePath) untrack(() => remember("questions", modulePath, state));
  });

  function onListScroll() {
    remember("questions", modulePath, { scroll: listPane.scrollTop });
  }

  const words = $derived(filter.search.toLowerCase().split(/\s+/).filter(Boolean));
  const any = (chosen, test) => !chosen.length || chosen.some(test);
  const shown = $derived(
    questions.filter(
      (q) =>
        any(filter.pool, (v) => q.pool === v) &&
        any(filter.concept, (v) => q.concept === v) &&
        any(filter.level, (v) => q.level === v) &&
        any(filter.status, (v) => q.status === v) &&
        any(filter.type, (v) => q.type === v) &&
        any(filter.use, (v) => (v === "quiz" ? q.quiz : q.exam)) &&
        any(filter.findings, (v) => (v === "errors" ? q.errors > 0 : v === "warnings" ? q.warnings > 0 : !q.errors && !q.warnings)) &&
        any(filter.time, (v) => timeBucket(q.time_seconds) === v) &&
        any(filter.vignette, (v) => (v === "" ? !q.vignette : q.vignette === v)) &&
        words.every((w) => q.search.includes(w)),
    ),
  );
  // Releasing every draft the list shows at once, for example a pool taken over from another format; questions
  // with errors stay drafts.
  const drafts = $derived(shown.filter((q) => q.status === "draft"));
  let releasing = $state(false);
  async function releaseShown() {
    const n = drafts.length;
    if (!n || !(await ask({ title: t(n === 1 ? "q.releaseAllTitleOne" : "q.releaseAllTitle", { n }),
      message: t("q.releaseAllMessage"), action: t("q.releaseAllAction") }))) return;
    releasing = true;
    try {
      const result = await call("release_questions", drafts.map((q) => ({ pool: q.pool, id: q.id })));
      const kept = result.refused.length;
      showToast(kept ? t("q.releasedSome", { n: result.released.length, kept, ids: result.refused.map((r) => r.id).join(", ") })
        : t("q.releasedAll", { n: result.released.length }));
      await load();
      if (detail && result.released.some((r) => r.pool === detail.pool && r.id === detail.id)) {
        detail = await call("get_question", detail.pool, detail.id);
      }
    } catch (err) {
      showToast(errorText(err));
    } finally {
      releasing = false;
    }
  }

  // Sorting: the order is kept per computer, so that the list opens the way it was left.
  const SORTS = {
    id: (a, b) => a.id.localeCompare(b.id, undefined, { numeric: true }),
    concept: (a, b) => a.concept_name.localeCompare(b.concept_name) || SORTS.id(a, b),
    modified: (a, b) => b.modified - a.modified,
    level: (a, b) => LEVELS.indexOf(a.level) - LEVELS.indexOf(b.level) || SORTS.id(a, b),
    status: (a, b) => STATUSES.indexOf(a.status) - STATUSES.indexOf(b.status) || SORTS.id(a, b),
    findings: (a, b) => b.errors - a.errors || b.warnings - a.warnings || SORTS.id(a, b),
  };
  const LEVELS = ["remember", "understand", "apply"];
  const TYPE_ICONS = { single: "single", multiple: "multiple", free_text: "freetext", labels: "labels" };
  const STATUSES = ["draft", "released", "piloted", "retired"];
  let sort = $state(readSort());
  function readSort() {
    try {
      const saved = localStorage.getItem("markwise-question-sort");
      return saved in SORTS ? saved : "id";
    } catch {
      return "id";
    }
  }
  $effect(() => {
    try {
      localStorage.setItem("markwise-question-sort", sort);
    } catch {
      /* no storage: the order is simply not kept */
    }
  });
  const sorted = $derived([...shown].sort(SORTS[sort]));

  // The overview above the list, shown or hidden as it was left on this computer.
  let statsOpen = $state(readStatsOpen());
  function readStatsOpen() {
    try {
      return localStorage.getItem("markwise-question-stats") === "open";
    } catch {
      return false;
    }
  }
  $effect(() => {
    try {
      localStorage.setItem("markwise-question-stats", statsOpen ? "open" : "closed");
    } catch {
      /* no storage: the choice is simply not kept */
    }
  });
  // Variants stand right below the question they vary, in the order of their identifiers. A variant whose
  // parent is filtered out stands on its own, with a note which question it varies.
  const listed = $derived.by(() => {
    const key = (pool, id) => `${pool}\n${id}`;
    const inList = new Set(shown.map((q) => key(q.pool, q.id)));
    const below = new Map();
    for (const q of shown) {
      if (q.variant_of && inList.has(key(q.pool, q.variant_of))) {
        const parent = key(q.pool, q.variant_of);
        below.set(parent, [...(below.get(parent) ?? []), q]);
      }
    }
    const rows = [];
    for (const q of sorted) {
      if (q.variant_of && inList.has(key(q.pool, q.variant_of))) continue;
      const own = key(q.pool, q.id);
      const kids = below.get(own) ?? [];
      const folded = collapsed.includes(own);
      rows.push({ q, child: false, orphan: Boolean(q.variant_of), kids: kids.length, folded });
      if (!folded) for (const v of kids.sort(SORTS.id)) rows.push({ q: v, child: true, orphan: false, kids: 0, folded: false });
    }
    return rows;
  });

  // Variants fold away below their question, one question at a time or all at once, and open again the same way.
  const rowKey = (q) => `${q.pool}\n${q.id}`;
  const withVariants = $derived(listed.filter((r) => r.kids).map((r) => rowKey(r.q)));
  const allFolded = $derived(withVariants.length > 0 && withVariants.every((k) => collapsed.includes(k)));
  function toggleVariants(q) {
    const k = rowKey(q);
    collapsed = collapsed.includes(k) ? collapsed.filter((c) => c !== k) : [...collapsed, k];
  }
  // Variants the list folds away: counted above the list, skipped when paging.
  const hidden = $derived(shown.length - listed.length);
  function unfoldAll() {
    collapsed = collapsed.filter((k) => !withVariants.includes(k));
  }
  function toggleAllVariants() {
    collapsed = allFolded ? collapsed.filter((k) => !withVariants.includes(k)) : [...new Set([...collapsed, ...withVariants])];
  }
  // Groups: the questions by concept, type or another property, each group folded away or open on its own or
  // all at once. A variant stays below its question, in that question's group.
  let groupBy = $state(readGrouping("questions"));
  $effect(() => keepGrouping("questions", groupBy));
  const groupOptions = $derived(groupings(["concept", "vignette", "type", "level", "status", "use", "time", "findings", "pool"], pools.length)
    .filter((key) => key !== "vignette" || store.vignettes?.length));
  const blocks = $derived.by(() => {
    const result = new Map();
    let last = null;
    for (const r of listed) {
      if (!r.child) result.set(rowKey(r.q), (last = [r]));
      else last?.push(r);
    }
    return result;
  });
  const groups = $derived(groupRows(listed.filter((r) => !r.child).map((r) => r.q), groupBy, t));
  const groupKey = (g) => `${groupBy}:${g.key}`;
  const entries = $derived(groups
    ? groups.flatMap((g) => {
      const shut = shutGroups.includes(groupKey(g));
      const count = g.rows.reduce((n, q) => n + 1 + (blocks.get(rowKey(q))?.[0].kids ?? 0), 0);
      return [{ head: true, k: groupKey(g), label: g.label, count, shut },
        ...(shut ? [] : g.rows.flatMap((q) => blocks.get(rowKey(q)) ?? []))];
    })
    : listed);
  const allGroupsShut = $derived(Boolean(groups?.length) && groups.every((g) => shutGroups.includes(groupKey(g))));
  function toggleGroup(k) {
    shutGroups = shutGroups.includes(k) ? shutGroups.filter((s) => s !== k) : [...shutGroups, k];
  }
  function toggleAllGroups() {
    const keys = (groups ?? []).map(groupKey);
    shutGroups = allGroupsShut ? shutGroups.filter((s) => !keys.includes(s)) : [...new Set([...shutGroups, ...keys])];
  }
  const order = $derived(entries.filter((r) => !r.head).map((r) => r.q));

  // Concepts for the filter, by name: [id, name], from the questions of the chosen pool.
  const concepts = $derived(
    [...new Map(questions.filter((q) => any(filter.pool, (v) => q.pool === v)).map((q) => [q.concept, q.concept_name])).entries()]
      .sort((a, b) => a[1].localeCompare(b[1])),
  );
  const filtered = $derived(Object.entries(filter).some(([, v]) => v.length > 0));
  // The selection counts only while the question is in the list: a filter or search that drops it empties the
  // preview, and undoing the filter brings it back.
  const selectedRow = $derived(selected ? (shown.find((q) => q.id === selected.id && q.pool === selected.pool) ?? null) : null);

  async function show(row) {
    selected = { pool: row.pool, id: row.id };
    if (fresh !== rowKey(row)) fresh = "";
    try {
      detail = await call("get_question", row.pool, row.id);
    } catch (err) {
      detail = null;
      showToast(errorText(err));
    }
  }

  let saving = $state(0); // saves under way in the question sheet

  // Paging through the questions as the list shows them, also while the list is hidden.
  const position = $derived(selectedRow ? order.indexOf(selectedRow) : -1);
  function step(by) {
    const next = order[Math.max(0, Math.min(order.length - 1, position + by))];
    if (!next || next === selectedRow) return;
    show(next);
    document.getElementById(`q-${next.pool}-${next.id}`)?.scrollIntoView({ block: "nearest" });
  }

  // The list beside the question, shown or hidden as it was left on this computer.
  // The width of the list, dragged at its edge and kept on this computer; a double click gives the default back.
  const LIST_WIDTH = 340;
  let listWidth = $state(readListWidth());
  let split = $state(null);
  function readListWidth() {
    try {
      const saved = Number(localStorage.getItem("markwise-question-list-width"));
      return saved >= 240 ? saved : LIST_WIDTH;
    } catch {
      return LIST_WIDTH;
    }
  }
  function keepListWidth(width) {
    const most = split ? Math.max(240, split.getBoundingClientRect().width - 380) : 900;
    listWidth = Math.round(Math.max(240, Math.min(most, width)));
    try {
      localStorage.setItem("markwise-question-list-width", String(listWidth));
    } catch {
      /* no storage: the width is simply not kept */
    }
  }
  function dragEdge(event) {
    if (event.button !== 0) return;
    event.preventDefault();
    const start = event.clientX;
    const from = listWidth;
    const edge = event.currentTarget;
    try {
      edge.setPointerCapture(event.pointerId); // the drag goes on when the pointer leaves the narrow edge
    } catch {
      /* no pointer to capture: moves over the edge still count */
    }
    document.body.classList.add("resizing");
    const move = (e) => keepListWidth(from + e.clientX - start);
    const stop = () => {
      edge.removeEventListener("pointermove", move);
      edge.removeEventListener("pointerup", stop);
      document.body.classList.remove("resizing");
    };
    edge.addEventListener("pointermove", move);
    edge.addEventListener("pointerup", stop);
  }
  function edgeKey(event) {
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      keepListWidth(listWidth + (event.key === "ArrowLeft" ? -24 : 24));
    }
  }

  let listOpen = $state(readListOpen());
  function readListOpen() {
    try {
      return localStorage.getItem("markwise-question-list") !== "closed";
    } catch {
      return true;
    }
  }
  $effect(() => {
    try {
      localStorage.setItem("markwise-question-list", listOpen ? "open" : "closed");
    } catch {
      /* no storage: the choice is simply not kept */
    }
  });
  // Without the list there is always a question to see.
  $effect(() => {
    if (!listOpen && !selectedRow && order.length) untrack(() => show(order[0]));
  });

  // Up and down move through the list while the search field or the list has the focus; Alt with left and right,
  // or Page Up and Down, page through the questions from anywhere but a text field.
  function onkeydown(event) {
    if (route.path === "/questions" && !event.target.closest?.("textarea, input, select")
      && ((event.altKey && ["ArrowLeft", "ArrowRight"].includes(event.key)) || ["PageUp", "PageDown"].includes(event.key))) {
      event.preventDefault();
      step(event.key === "ArrowLeft" || event.key === "PageUp" ? -1 : 1);
      return;
    }
    if (route.path !== "/questions" || !["ArrowDown", "ArrowUp"].includes(event.key) || event.target.closest?.("select, .preview")) return;
    if (!shown.length) return;
    event.preventDefault();
    const index = selectedRow ? order.indexOf(selectedRow) : -1;
    const next = order[Math.max(0, Math.min(order.length - 1, index + (event.key === "ArrowDown" ? 1 : -1)))];
    show(next);
    document.getElementById(`q-${next.pool}-${next.id}`)?.scrollIntoView({ block: "nearest" });
  }

  // The quiz questions of the pool shown, for the choice "exam variant of".
  const quizzes = $derived(detail ? questions.filter((q) => q.pool === detail.pool && q.quiz && !q.variant_of) : []);

  // A new question shows at once, with its text open for typing; filters that would hide it are cleared.
  async function created(question) {
    showToast(t("newQ.created", { id: question.id }));
    selected = { pool: question.pool, id: question.id };
    detail = question;
    fresh = rowKey(question);
    await load();
    if (!selectedRow) filter = normalized({});
  }

  // What the sheet reports back: a variant just created is chosen, deleted questions leave the list at once.
  function variantCreated(question) {
    selected = { pool: question.pool, id: question.id };
    load();
  }
  function deleted(pool, ids) {
    dropQuestions(modulePath, pool, ids); // out of the list at once; reading the pools again takes a moment
    selected = null;
    detail = null;
    load();
  }
</script>

<svelte:window {onkeydown} />

<div class="page page-wide">
  <div class="page-head">
    <div>
      <h1>{t("questions.title")}</h1>
      <p>{pools.length ? t("q.from", { pools: pools.map((p) => p.name).join(t("q.and")) }) : t("questions.lead")}</p>
    </div>
    {#if module}
      <div class="actions">
        {#if questionLanguages.length > 1}
          <div class="seg" role="group" aria-label={t("q.languageHint")} title={t("q.languageHint")} data-tour="q-language">
            {#each questionLanguages as code}
              <button class:on={listLanguage === code} aria-pressed={listLanguage === code}
                onclick={() => setQuestionLanguage(code)}>{code.toUpperCase()}</button>
            {/each}
          </div>
        {/if}
        <button class="btn" onclick={load} disabled={loading}><Icon name="refresh" />{t("q.reload")}</button>
        {#if pools.some((p) => p.exists)}
          <button class="btn primary" data-tour="q-new" onclick={() => { newPreset = { pool: filter.pool.length === 1 ? filter.pool[0] : "", concept: filter.concept.length === 1 ? filter.concept[0] : "" }; newOpen = true; }}><Icon name="plus" />{t("q.new")}</button>
        {/if}
      </div>
    {/if}
  </div>

  {#if !module}
    <div class="empty">
      <div class="mark"><Icon name="questions" /></div>
      <h2>{t("q.noModule.title")}</h2>
      <p>{t("q.noModule.text")}</p>
      <div class="actions"><a class="btn primary" href="#/modules"><Icon name="modules" />{t("q.toModules")}</a></div>
    </div>
  {:else if error}
    <p class="form-error">{error}</p>
  {:else if !loading && pools.length === 0}
    <div class="empty"><div class="mark"><Icon name="questions" /></div><p>{t("q.noPool")}</p></div>
  {:else}
    <div class="q-tools">
      <div class="search" data-tour="q-search">
        <Icon name="search" />
        <input class="input" type="search" bind:value={filter.search} placeholder={t("q.search")} aria-label={t("q.search")} />
      </div>
      <div class="q-filters" data-tour="q-filters">
        {#if pools.length > 1}
          <MultiSelect bind:selected={filter.pool} label={t("q.meta.pool")} allLabel={t("q.all.pools")}
            options={pools.map((p) => ({ value: p.path, label: p.name }))} />
        {/if}
        <MultiSelect bind:selected={filter.concept} label={t("q.meta.concept")} allLabel={t("q.all.concepts")}
          options={concepts.map(([id, name]) => ({ value: id, label: name }))} />
        <MultiSelect bind:selected={filter.level} label={t("q.meta.level")} allLabel={t("q.all.levels")}
          options={["remember", "understand", "apply"].map((v) => ({ value: v, label: t(`level.${v}`) }))} />
        <MultiSelect bind:selected={filter.status} label={t("q.meta.status")} allLabel={t("q.all.status")}
          options={["draft", "released", "piloted", "retired"].map((v) => ({ value: v, label: t(`status.${v}`) }))} />
        <MultiSelect bind:selected={filter.type} label={t("stats.type")} allLabel={t("q.all.types")}
          options={["single", "multiple", "free_text", "labels"].map((v) => ({ value: v, label: t(`type.${v}`) }))} />
        <MultiSelect bind:selected={filter.use} label={t("q.meta.use")} allLabel={t("q.all.use")}
          options={[{ value: "exam", label: t("use.exam") }, { value: "quiz", label: t("use.quiz") }]} />
        <MultiSelect bind:selected={filter.findings} label={t("filter.findings")} allLabel={t("q.all.findings")}
          options={[{ value: "errors", label: t("q.findings.errors") }, { value: "warnings", label: t("q.findings.warnings") }, { value: "none", label: t("q.findings.none") }]} />
        <MultiSelect bind:selected={filter.time} label={t("filter.time")} allLabel={t("q.all.times")}
          options={TIME_BUCKETS.map((v) => ({ value: v, label: bucketLabel(v, t) }))} />
        {#if store.vignettes?.length || filter.vignette.length}
          <MultiSelect bind:selected={filter.vignette} label={t("vig.label")} allLabel={t("q.all.vignettes")}
            options={[{ value: "", label: t("group.noVignette") },
              ...(store.vignettes ?? []).map((v) => ({ value: v.id, label: v.titles?.[listLanguage] || v.title }))]} />
        {/if}
      </div>
      <div class="q-count" data-tour="q-count">
        <span>{filtered ? t("q.count", { shown: shown.length, total: questions.length }) : t("q.countAll", { total: questions.length })}{#if hidden}{", "}<button
          class="link-btn" title={t("q.unfoldAll")} onclick={unfoldAll}>{t(hidden === 1 ? "q.foldedOne" : "q.folded", { n: hidden })}</button>{/if}</span>
        {#if filtered}
          <button class="icon-btn small-icon" title={t("q.reset")} aria-label={t("q.reset")} onclick={() => (filter = normalized({}))}><Icon name="filter-off" /></button>
        {/if}
        {#if drafts.length}
          <button class="btn btn-small ghost" title={t("q.releaseAllHint")} disabled={releasing} onclick={releaseShown}>
            <Icon name="check" />{t("q.releaseAll", { n: drafts.length })}</button>
        {/if}
        {#if withVariants.length}
          <button class="icon-btn small-icon" title={t(allFolded ? "q.unfoldAll" : "q.foldAll")} aria-label={t(allFolded ? "q.unfoldAll" : "q.foldAll")}
            onclick={toggleAllVariants}><Icon name={allFolded ? "unfold" : "fold"} /></button>
        {/if}
        <button class="icon-btn small-icon" class:on={listOpen} aria-pressed={listOpen} title={t(listOpen ? "q.listHide" : "q.listShow")}
          aria-label={t(listOpen ? "q.listHide" : "q.listShow")} onclick={() => (listOpen = !listOpen)}><Icon name="panel" /></button>
        <button class="icon-btn small-icon" class:on={statsOpen} aria-pressed={statsOpen} title={t(statsOpen ? "stats.hide" : "stats.show")}
          aria-label={t(statsOpen ? "stats.hide" : "stats.show")} onclick={() => (statsOpen = !statsOpen)}><Icon name="chart" /></button>
        <label class="sort group-by" data-tour="q-group">
          <span>{t("group.label")}</span>
          <select class="select select-small" bind:value={groupBy}>
            {#each groupOptions as key}<option value={key}>{t(`group.by.${key}`)}</option>{/each}
          </select>
        </label>
        {#if groups?.length}
          <button class="icon-btn small-icon" title={t(allGroupsShut ? "group.openAll" : "group.closeAll")}
            aria-label={t(allGroupsShut ? "group.openAll" : "group.closeAll")} onclick={toggleAllGroups}><Icon name={allGroupsShut ? "unfold" : "fold"} /></button>
        {/if}
        <label class="sort">
          <span>{t("sort.label")}</span>
          <select class="select select-small" bind:value={sort}>
            {#each Object.keys(SORTS) as key}<option value={key}>{t(`sort.${key}`)}</option>{/each}
          </select>
        </label>
      </div>
    </div>

    {#if statsOpen && questions.length}<QuestionStats rows={shown} bind:filter />{/if}

    <div class="q-split" class:solo={!listOpen} bind:this={split}
      style:grid-template-columns={listOpen ? `${listWidth}px minmax(0, 1fr)` : null}>
      {#if listOpen}
        <div class="pane-edge" role="separator" aria-orientation="vertical" aria-label={t("q.listWidth")} title={t("q.listWidth")}
          aria-valuenow={listWidth} tabindex="0" style:left="{listWidth - 3}px"
          onpointerdown={dragEdge} ondblclick={() => keepListWidth(LIST_WIDTH)} onkeydown={edgeKey}></div>
      {/if}
      <div class="q-list-pane" role="listbox" hidden={!listOpen} data-tour="q-list" aria-label={t("questions.title")} bind:this={listPane} onscroll={onListScroll}>
        {#if loading && questions.length === 0}
          <p class="muted pad">{t("q.loading")}</p>
        {:else if shown.length === 0}
          <p class="muted pad">{t("q.noMatch")}</p>
        {/if}
        {#each entries as { head, k, label, count, shut, q, child, orphan, kids, folded } (head ? `group ${k}` : q.pool + q.id)}
          {#if head}
            <GroupHead {label} {count} {shut} ontoggle={() => toggleGroup(k)} />
          {:else}
          <div class="q-row-wrap">
          <button id={`q-${q.pool}-${q.id}`} class="q-row" class:variant-row={child} class:retired={q.status === "retired"} class:on={selectedRow === q} role="option" aria-selected={selectedRow === q} onclick={() => show(q)}>
            <span class="q-row-head">
              {#if child}<span class="variant-branch" aria-hidden="true"></span>{/if}
              <span class="type-icon" title={t(`type.${q.type}`)} aria-label={t(`type.${q.type}`)}><Icon name={TYPE_ICONS[q.type] ?? "questions"} /></span>
              <span class="qid">{q.id}</span>
              {#if child}<span class="q-concept">{t("q.variantLabel")}</span>
              {:else if orphan}<span class="q-concept">{t("q.variantOf", { id: q.variant_of })}</span>
              {:else}<span class="q-concept">{q.concept_name}</span>{/if}
              {#if !child && q.variants.length}<span class="tag variant-count">{t(q.variants.length === 1 ? "q.variantCount1" : "q.variantCount", { n: q.variants.length })}</span>{/if}
              {#if q.errors}<span class="tag red"><i class="dot"></i>{q.errors} {t("sev.error")}</span>
              {:else if q.warnings}<span class="tag warn"><i class="dot"></i>{t("sev.warning")}</span>{/if}
              {#if q.status === "released"}<span class="status-mark" title={t("status.released")}><Icon name="check" /></span>{/if}
              {#if q.status === "retired"}<span class="tag">{t("status.retired")}</span>{/if}
              {#if q.quiz}<span class="tag">{q.exam ? t("use.both") : t("use.quiz")}</span>{/if}
              {#if q.vignette && groupBy !== "vignette"}<span class="vignette-mark" title={t("vig.ofQuestion", { title: q.vignette_title })}><Icon name="vignette" /></span>{/if}
            </span>
            <span class="q-stem">{q.unreadable ? t("q.unreadable") : q.stems?.[listLanguage] ?? q.stem}</span>
          </button>
          {#if kids}
            <button class="variant-toggle" class:folded aria-expanded={!folded} title={t(folded ? "q.unfold" : "q.fold", { n: kids })}
              aria-label={t(folded ? "q.unfold" : "q.fold", { n: kids })} onclick={() => toggleVariants(q)}><Icon name="chevron" /></button>
          {/if}
          </div>
          {/if}
        {/each}
      </div>
      <div class="q-preview-pane">
        {#if detail && selectedRow}
          <div class="sheet-nav" data-tour="q-nav">
            <button class="icon-btn small-icon" title={t("sheet.prev")} aria-label={t("sheet.prev")} disabled={position <= 0} onclick={() => step(-1)}><Icon name="back" /></button>
            <span title={hidden ? t("sheet.positionFolded") : null}>{t("sheet.position", { n: position + 1, total: order.length })}</span>
            <button class="icon-btn small-icon flip" title={t("sheet.next")} aria-label={t("sheet.next")} disabled={position >= order.length - 1} onclick={() => step(1)}><Icon name="back" /></button>
            {#if saving}<span class="hint">{t("sheet.saving")}</span>{/if}
          </div>
          <QuestionSheet bind:question={detail} bind:saving variants={selectedRow.variants} {quizzes}
            onvignette={(id) => { pending.vignette = { pool: detail.pool, id }; location.hash = "#/vignettes"; }}
            fresh={fresh === rowKey(detail)} onchanged={load} onvariant={variantCreated} ondeleted={deleted} />
        {:else}
          <div class="empty quiet"><p>{t("q.select")}</p></div>
        {/if}
      </div>
    </div>
  {/if}
</div>

<NewQuestionDialog bind:open={newOpen} {pools} preset={newPreset} oncreated={created} />
