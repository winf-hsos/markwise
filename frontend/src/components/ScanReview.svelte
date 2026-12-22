<script>
  import { onDestroy, tick } from "svelte";
  import BookletViewer from "./BookletViewer.svelte";
  import Icon from "./Icon.svelte";
  import InlineText from "./InlineText.svelte";
  import { afterUndo } from "../lib/undo.svelte.js";
  import { call } from "../lib/api.js";
  import { errorText, t, tn } from "../lib/i18n.svelte.js";
  import { app, showToast } from "../lib/state.svelte.js";

  // The exam's scans: read the PDFs from the copier, decide the doubtful cases one by one with the keyboard, and see
  // which booklets came back and what went wrong on the way. Everything is kept in the exam's folder "Scans";
  // `exam` is the exam as list_exams or get_exam answers. The grades are on the page Results. `active` is false while
  // the page is in the background, so that its keys do not decide cases from another page.
  let { exam, active = true } = $props();

  let summary = $state(null);
  let reading = $state(false);
  let progress = $state(null);
  let path = $state("");
  let showDecided = $state(false);
  let mode = $state("cases"); // the doubtful cases one by one, or the booklets page by page
  let jump = $state(null); // a case to show in its booklet
  let index = $state(0);
  let crops = $state({});
  let entry = $state("");
  let entryField = $state(null);
  let poll = null;

  afterUndo(() => load()); // a step back or forward may have changed what this shows

  async function load() {
    try {
      summary = await call("scan_summary", exam.path);
    } catch (err) {
      showToast(errorText(err));
    }
  }
  load();
  onDestroy(() => clearInterval(poll));

  const cases = $derived((summary?.cases ?? []).filter((c) => showDecided || !c.decided));
  const current = $derived(cases[Math.min(index, cases.length - 1)] ?? null);
  // the question of a free-text or labelling case, to mark the answer on the screen
  const asked = $derived(current?.exam_question ? summary?.questions?.[current.exam_question] ?? null : null);
  const term = $derived(current?.kind === "label" ? asked?.labels.find((l) => l.id === current.option)?.answer ?? "" : "");
  const bookletCount = $derived((summary?.booklets.length ?? 0) + (summary?.unread.length ?? 0));

  $effect(() => {
    const c = current;
    for (const name of [c?.crop_before, c?.crop]) {
      if (!name || crops[name]) continue;
      call("scan_crop", exam.path, name).then((url) => (crops = { ...crops, [name]: url })).catch(() => {});
    }
  });

  $effect(() => {
    const c = current;
    // An unclear student number comes with its question mark selected, so that typing the digit replaces it.
    entry = c?.decided ? String(c.decided.value ?? "") : c?.kind === "student" ? (c.reading ?? "") : "";
    if (c && c.kind !== "box" && c.kind !== "label") {
      tick().then(() => {
        entryField?.focus();
        const at = entry.indexOf("?");
        if (at >= 0) entryField?.setSelectionRange(at, at + 1);
      });
    }
  });

  async function readFiles(files) {
    if (!files.length) return;
    reading = true;
    poll = setInterval(async () => {
      try { progress = await call("scan_progress"); } catch { /* the next poll tries again */ }
    }, 400);
    try {
      summary = await call("read_scans", exam.path, files);
      index = 0;
      path = "";
      showToast(t("scans.readDone", { pages: summary.pages }));
    } catch (err) {
      showToast(errorText(err));
      await load();
    } finally {
      clearInterval(poll);
      reading = false;
      progress = null;
    }
  }

  async function pick() {
    const picked = await call("pick_file", "", "pdf").catch((err) => showToast(errorText(err)));
    if (picked) readFiles([picked]);
  }

  async function forget(file) {
    try {
      summary = await call("forget_scan", exam.path, file);
      showToast(t("scans.forgotten", { file }));
    } catch (err) {
      showToast(errorText(err));
    }
  }

  async function decide(value) {
    if (!current) return;
    try {
      summary = await call("decide_case", exam.path, current.key, value);
      // Without the decided cases the list shrinks under the cursor, so the same place shows the next case.
      if (showDecided && value !== null) index += 1;
      index = Math.max(0, Math.min(index, cases.length - 1));
    } catch (err) {
      showToast(errorText(err));
    }
  }

  function move(step) {
    index = Math.max(0, Math.min(index + step, cases.length - 1));
  }

  function keys(event) {
    if (!active || mode !== "cases" || !current || reading || event.ctrlKey || event.altKey || event.metaKey) return;
    const typing = event.target.closest?.("input, textarea, select");
    if (event.key === "ArrowRight" || (event.key === "Enter" && !typing && current.decided)) { move(1); event.preventDefault(); return; }
    if (event.key === "ArrowLeft") { move(-1); event.preventDefault(); return; }
    if (typing) return;
    const k = event.key.toLowerCase();
    if (current.kind === "label") {
      // a marker of a labelling question: right, half right or wrong, as the examiner meant it
      const value = k === "r" || k === "1" ? 1 : k === "h" || k === "5" ? 0.5 : k === "f" || k === "w" || k === "0" ? 0
        : null;
      if (value !== null) { decide(value); event.preventDefault(); }
      else if (k === "backspace" && current.decided) { decide(null); event.preventDefault(); }
      return;
    }
    if (current.kind !== "box") return;
    if (k === "x" || k === "k" || k === "1") { decide("ticked"); event.preventDefault(); }
    else if (k === "l" || k === "e" || k === "0") { decide("empty"); event.preventDefault(); }
    else if (k === "backspace" && current.decided) { decide(null); event.preventDefault(); }
  }

  function submitEntry(event) {
    event.preventDefault();
    if (entry.trim()) decide(entry.trim());
  }

  function caseTitle(c) {
    if (c.kind === "box") return t("scans.case.box", { booklet: c.booklet, page: c.page, question: c.question, option: c.option });
    if (c.kind === "student") return t("scans.case.student", { booklet: c.booklet, page: c.page });
    if (c.kind === "label") return t("scans.case.label", { booklet: c.booklet, page: c.page, question: c.question, label: c.option });
    return t("scans.case.points", { booklet: c.booklet, page: c.page, question: c.question });
  }

  function caseWhy(c) {
    if (c.kind === "box") return t(`scans.reason.${c.reason}`);
    if (c.kind === "student" && c.reason) return t(`scans.reason.${c.reason}`, { reading: c.reading });
    if (c.kind === "student") return c.reading ? t("scans.studentRead", { reading: c.reading }) : t("scans.studentNone");
    if (c.kind === "label") {
      return c.reading ? t("scans.labelRead", { reading: c.reading.split(",").map((m) => t(`scans.label.${m}`)).join(", ") })
        : t("scans.labelNone");
    }
    return c.reading ? t("scans.pointsRead", { reading: c.reading.replace(/,/g, ", ") }) : t("scans.pointsNone");
  }

  function decisionText(c) {
    if (!c.decided) return "";
    if (c.kind === "box") return t(c.decided.state === "ticked" ? "scans.ticked" : "scans.empty");
    if (c.kind === "points") return t("scans.pointsValue", { n: Number(c.decided.value).toLocaleString() });
    if (c.kind === "label") return t(`scans.label.${{ 1: "r", 0.5: "h", 0: "w" }[Number(c.decided.value)]}`);
    return c.decided.value;
  }

  function problemText(p) {
    const key = `scans.problem.${p.code}`;
    const text = t(key, { ...p, missing: (p.missing ?? []).join(", "), reasons: (p.reasons ?? []).join(", "),
      count: p.pages?.length, pages: (p.pages ?? []).join(", ") });
    return text === key ? `${p.code}${p.message ? ": " + p.message : ""}` : text;
  }

  const where = (p) => (p.file && p.page ? t("scans.where", { file: p.file, page: p.page }) : p.file ?? "");
</script>

<svelte:window onkeydown={keys} />

<div class="exam-shell scan-shell">
  <header class="editor-bar">
    <b class="exam-title">{exam.title}</b>
    <span class="spacer"></span>
    {#if summary?.sources.length}
      <button class="btn ghost" onclick={() => call("open_scans_folder", exam.path).catch((err) => showToast(errorText(err)))}><Icon name="folder" />{t("scans.folder")}</button>
    {/if}
    {#if app.info?.dialogs}
      <button class="btn primary" data-tour="scans-read" disabled={reading} onclick={pick}><Icon name="upload" />{t("scans.read")}</button>
    {/if}
  </header>

  {#if !app.info?.dialogs}
    <form class="scan-path" onsubmit={(e) => { e.preventDefault(); if (path.trim()) readFiles([path.trim()]); }}>
      <input class="input" bind:value={path} placeholder={t("scans.pathPlaceholder")} spellcheck="false" />
      <button class="btn primary" type="submit" disabled={reading || !path.trim()}><Icon name="upload" />{t("scans.read")}</button>
    </form>
  {/if}

  {#if reading}
    <div class="scan-progress" role="status">
      <div class="spinner"></div>
      <span>{progress ? t("scans.reading", progress) : t("scans.readingStart")}</span>
      {#if progress}<div class="bar"><div style:width={`${(100 * progress.page) / progress.pages}%`}></div></div>{/if}
    </div>
  {/if}

  {#if summary && !summary.sources.length && !reading}
    <div class="empty scan-empty">
      <div class="mark"><Icon name="upload" /></div>
      <p>{t("scans.none")}</p>
      <p class="hint">{t("scans.noneHint")}</p>
    </div>
  {:else if summary}
    <div class="exam-totals">
      <span><b>{summary.pages}</b> {t("scans.pages")}</span>
      <span><b>{summary.booklets.length}</b> {t("scans.bookletsOf", { n: bookletCount })}</span>
      <span class:warn-text={summary.open > 0}><b>{summary.open}</b> {t("scans.open")}</span>
      {#if summary.problems.length}<span class="tag red">{tn("scans.problems", summary.problems.length)}</span>{/if}
      <span class="spacer"></span>
      <div class="seg" role="group" data-tour="scans-mode">
        <button type="button" class:on={mode === "cases"} onclick={() => (mode = "cases")}>{t("scans.cases")}</button>
        <button type="button" class:on={mode === "booklets"} onclick={() => (mode = "booklets")}>{t("bv.booklets")}</button>
      </div>
      {#if mode === "cases"}
        <label class="check-line"><input type="checkbox" bind:checked={showDecided} onchange={() => (index = 0)} />{t("scans.showDecided")}</label>
      {/if}
      {#if summary.booklets.length}
        <a class="btn ghost btn-small" href="#/results"><Icon name="chart" />{t("flow.toResults")}</a>
      {/if}
    </div>

    {#if mode === "booklets"}
      <BookletViewer {exam} {summary} {jump} ondecided={(next) => (summary = next)} />
    {:else}
    <div class="scan-split">
      <section class="scan-case" aria-label={t("scans.cases")} data-tour="scans-cases">
        {#if current}
          <div class="case-head">
            <button class="icon-btn" aria-label={t("scans.prev")} title={t("scans.prev")} disabled={index === 0} onclick={() => move(-1)}><Icon name="back" /></button>
            <span class="case-count">{t("scans.caseOf", { n: Math.min(index, cases.length - 1) + 1, total: cases.length })}</span>
            <button class="icon-btn flip" aria-label={t("scans.next")} title={t("scans.next")} disabled={index >= cases.length - 1} onclick={() => move(1)}><Icon name="back" /></button>
            <span class="spacer"></span>
            {#if current.decided}<span class="tag ok"><Icon name="check" />{decisionText(current)}</span>{/if}
            <button class="icon-btn" aria-label={t("bv.showInBooklet")} title={t("bv.showInBooklet")}
              onclick={() => { jump = { booklet: current.booklet, page: current.page, key: current.key }; mode = "booklets"; }}><Icon name="eye" /></button>
          </div>
          <h3>{caseTitle(current)}</h3>
          <p class="hint">{caseWhy(current)}</p>
          {#if asked && (current.kind === "points" || current.kind === "label")}
            <div class="case-question">
              {#if asked.scene}
                <details><summary>{t("scans.scene", { title: asked.scene.title })}</summary><InlineText value={asked.scene.text} /></details>
              {/if}
              <InlineText value={asked.stem} />
              {#if asked.code}<InlineText value={asked.code} code />{/if}
              {#if current.kind === "points" && asked.expected}
                <div class="case-expected"><strong>{t("scans.expected")}</strong><InlineText value={asked.expected} /></div>
              {:else if term}
                <div class="case-expected"><strong>{t("scans.expectedTerm", { marker: current.option })}</strong><InlineText value={term} /></div>
              {/if}
              {#if asked.notes}<div class="case-expected"><strong>{t("scans.notes")}</strong><InlineText value={asked.notes} /></div>{/if}
            </div>
          {/if}
          <!-- a free-text answer shows its whole answer area, begun on the page before if it did -->
          <div class="case-crop" class:area={current.kind === "points"}>
            {#if current.crop_before && crops[current.crop_before]}
              <img src={crops[current.crop_before]} alt={caseTitle(current)} />
            {/if}
            {#if current.crop && crops[current.crop]}<img src={crops[current.crop]} alt={caseTitle(current)} />
            {:else if current.crop}<div class="spinner"></div>
            {:else}<p class="hint">{t("scans.noCrop")}</p>{/if}
          </div>
          {#if current.kind === "box"}
            <div class="case-actions">
              <button class="btn" class:primary={current.decided?.state === "ticked"} onclick={() => decide("ticked")}>
                <Icon name="check" />{t("scans.ticked")}<kbd class="k">X</kbd></button>
              <button class="btn" class:primary={current.decided?.state === "empty"} onclick={() => decide("empty")}>
                {t("scans.empty")}<kbd class="k">L</kbd></button>
              {#if current.decided}<button class="btn ghost" onclick={() => decide(null)}><Icon name="undo" />{t("scans.undo")}</button>{/if}
            </div>
            <p class="hint">{t("scans.keysBox")}</p>
          {:else if current.kind === "label"}
            <div class="case-actions">
              {#each [[1, "r", "R"], [0.5, "h", "H"], [0, "w", "F"]] as [value, mark, key]}
                <button class="btn" class:primary={current.decided && Number(current.decided.value) === value} onclick={() => decide(value)}>
                  {#if mark === "r"}<Icon name="check" />{/if}{t(`scans.label.${mark}`)}<kbd class="k">{key}</kbd></button>
              {/each}
              {#if current.decided}<button class="btn ghost" onclick={() => decide(null)}><Icon name="undo" />{t("scans.undo")}</button>{/if}
            </div>
            <p class="hint">{t("scans.keysLabel")}</p>
          {:else}
            <form class="case-actions" onsubmit={submitEntry}>
              <input class="input" bind:this={entryField} bind:value={entry} inputmode={current.kind === "student" ? "numeric" : "decimal"}
                placeholder={t(current.kind === "student" ? "scans.studentPlaceholder" : "scans.pointsPlaceholder")} spellcheck="false" />
              <button class="btn primary" type="submit" disabled={!entry.trim()}><Icon name="check" />{t("scans.decide")}</button>
              {#if current.decided}<button class="btn ghost" type="button" onclick={() => decide(null)}><Icon name="undo" />{t("scans.undo")}</button>{/if}
            </form>
            <p class="hint">{t(current.kind === "student" ? "scans.keysStudent" : "scans.keysPoints")}</p>
          {/if}
        {:else}
          <div class="empty"><div class="mark"><Icon name="check" /></div><p>{t(summary.cases.length ? "scans.allDecided" : "scans.noCases")}</p></div>
        {/if}
      </section>

      <aside class="scan-side" data-tour="scans-booklets">
        {#if summary.problems.length}
          <h3 class="pane-title">{t("scans.problemsTitle")}</h3>
          <ul class="scan-problems">
            {#each summary.problems as p, i (i)}<li><Icon name="warn" /><span>{problemText(p)}{#if where(p)}<small>{where(p)}</small>{/if}
              {#if p.code === "file_other_exam"}
                <button class="btn btn-small" title={t("scans.forget")} disabled={reading} onclick={() => forget(p.file)}><Icon name="trash" />{t("scans.forgetFile")}</button>
              {/if}</span></li>{/each}
          </ul>
        {/if}
        <h3 class="pane-title">{t("scans.bookletsTitle")}</h3>
        <table class="scan-booklets">
          <thead><tr><th>{t("scans.booklet")}</th><th>{t("scans.who")}</th><th>{t("scans.state")}</th></tr></thead>
          <tbody>
            {#each summary.booklets as b (b.booklet)}
              <tr>
                <td>{b.booklet}</td>
                <td>{b.name || b.student_number || "—"}{#if b.name && b.student_number}<small>{b.student_number}</small>{/if}</td>
                <td>{#if b.missing_pages.length}<span class="tag red">{t("scans.missingPages", { pages: b.missing_pages.join(", ") })}</span>
                  {:else if b.open}<span class="tag warn">{t("scans.bookletOpen", { n: b.open })}</span>
                  {:else}<span class="tag ok"><Icon name="check" />{t("scans.bookletDone")}</span>{/if}</td>
              </tr>
            {/each}
          </tbody>
        </table>
        {#if summary.unread.length}
          <p class="hint">{tn("scans.unread", summary.unread.length, { list: summary.unread.map((u) => u.booklet).join(", ") })}</p>
        {/if}
        <h3 class="pane-title">{t("scans.sources")}</h3>
        <ul class="scan-sources">
          {#each summary.sources as s (s.file)}
            <li><Icon name="file" /><span>{s.file}<small>{t("scans.sourcePages", { n: s.pages })}</small></span>
              <button class="icon-btn small-icon danger" title={t("scans.forget")} aria-label={t("scans.forget")} disabled={reading} onclick={() => forget(s.file)}><Icon name="trash" /></button></li>
          {/each}
        </ul>
      </aside>
    </div>
    {/if}
  {/if}
</div>
