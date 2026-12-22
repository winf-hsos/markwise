<script>
  import GradingKeyDialog from "./GradingKeyDialog.svelte";
  import Icon from "./Icon.svelte";
  import MetricHelp from "./MetricHelp.svelte";
  import MetricsDialog from "./MetricsDialog.svelte";
  import ResultChart from "./ResultChart.svelte";
  import SortTable from "./SortTable.svelte";
  import { afterUndo } from "../lib/undo.svelte.js";
  import { call } from "../lib/api.js";
  import { ask } from "../lib/confirm.svelte.js";
  import { errorText, t, tn } from "../lib/i18n.svelte.js";
  import { showToast } from "../lib/state.svelte.js";

  // Points, pass mark and grades by § 5 (3) AT from the scans read so far, in tabs: an overview, the grades, the
  // points per question, the item analysis with the striking of a faulty question (letter d), and charts to copy.
  // Every table sorts by a click on a column head and filters. `exam` is the exam as get_exam answers; `version`
  // changes whenever the scans or decisions change, so that the results are worked out again.
  let { exam, version = 0 } = $props();

  let result = $state(null);
  let busy = $state(false);
  let error = $state("");
  let tab = $state("overview");
  let keyOpen = $state(false);
  let metricsOpen = $state(false);
  let metricTerm = $state("discrimination");
  function explain(term) {
    metricTerm = term;
    metricsOpen = true;
  }

  afterUndo(() => load()); // a step back or forward may have changed what this shows

  async function load() {
    try {
      result = await call("grade_exam", exam.path);
      error = "";
    } catch (err) {
      error = errorText(err);
    }
  }

  $effect(() => {
    version;
    load();
  });

  const TABS = ["overview", "grades", "matrix", "analysis", "charts"];
  const num = (v, digits = 2) => (v === null || v === undefined ? "–" : Number(v).toLocaleString(undefined, { maximumFractionDigits: digits }));
  const markWhy = $derived(!result ? "" : [t("results.markShare", { percent: num(result.key.pass_share), points: num(result.pass_by_share) })]
    .concat(result.key.mean_less === null ? [] : [t("results.markMean", { percent: num(100 - result.key.mean_less), points: num(result.pass_by_mean) })]).join(" · "));
  const grade = (g) => Number(g).toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const rate = (r) => (r === null || r === undefined ? "–" : `${Math.round(r * 100)} %`);
  const pending = $derived(result ? Object.entries(result.pending).filter(([, n]) => n > 0) : []);
  const empty = $derived(result && !result.participants);
  const short = (s, n = 90) => { const plain = (s ?? "").replace(/[*_`$\[\]]/g, "").replace(/\s+/g, " ").trim(); return plain.length > n ? `${plain.slice(0, n - 1)}…` : plain; };

  // --- grades ----------------------------------------------------------------------------------------------

  let gradeSearch = $state("");
  let gradeShow = $state("all"); // all, passed, failed, notes
  let gradeSort = $state({ key: "booklet", dir: "asc" });
  const gradeRows = $derived.by(() => {
    if (!result) return [];
    const q = gradeSearch.trim().toLowerCase();
    return result.rows.filter((r) => (!q || `${r.booklet} ${r.name} ${r.student_number}`.toLowerCase().includes(q))
      && (gradeShow === "all" || (gradeShow === "passed" ? r.grade < 5 : gradeShow === "failed" ? r.grade >= 5 : r.notes.length > 0)));
  });
  const gradeColumns = $derived([
    { key: "booklet", label: t("scans.booklet") },
    { key: "name", label: t("results.name"), value: (r) => r.name || null },
    { key: "student_number", label: t("results.studentNumber"), value: (r) => r.student_number || null },
    { key: "points", label: t("results.points"), numeric: true },
    { key: "percent", label: "%", numeric: true },
    { key: "share_above", label: t("results.above"), title: t("results.aboveHint"), numeric: true, help: "above" },
    { key: "grade", label: t("results.grade"), numeric: true },
    { key: "notes", label: t("results.notes"), value: (r) => r.notes.length || null },
  ]);

  // --- points per question ---------------------------------------------------------------------------------

  let matrixSearch = $state("");
  let matrixShow = $state("all");
  let matrixSort = $state({ key: "booklet", dir: "asc" });
  const matrixRows = $derived.by(() => {
    if (!result) return [];
    const q = matrixSearch.trim().toLowerCase();
    return result.rows.filter((r) => (!q || `${r.booklet} ${r.name} ${r.student_number}`.toLowerCase().includes(q))
      && (matrixShow === "all" || (matrixShow === "passed" ? r.grade < 5 : r.grade >= 5)));
  });
  const matrixColumns = $derived(result ? [
    { key: "booklet", label: t("scans.booklet") },
    { key: "name", label: t("results.person"), value: (r) => r.name || r.student_number || null },
    ...result.analysis.map((a) => ({ key: `q${a.number}`, label: String(a.number), numeric: true,
      title: `${a.number} · ${a.id} · ${num(a.points)} ${t("results.points")}\n${short(a.stem, 200)}`,
      value: (r) => r.scores[a.number] ?? null, question: a })),
    { key: "points", label: "Σ", title: t("results.points"), numeric: true },
    { key: "grade", label: t("results.grade"), numeric: true },
  ] : []);
  // how much of a question's points a cell got, as the strength of its blue
  const heat = (v, points) => (v === null || v === undefined || !points ? "" : `background: rgba(0, 158, 227, ${0.08 + 0.42 * (v / points)})`);

  // --- item analysis ----------------------------------------------------------------------------------------

  let itemSearch = $state("");
  let itemShow = $state("all"); // all, flagged, struck
  let itemType = $state("all");
  let itemSort = $state({ key: "number", dir: "asc" });
  const itemTypes = $derived(result ? [...new Set(result.analysis.map((a) => a.type))] : []);
  const itemRows = $derived.by(() => {
    if (!result) return [];
    const q = itemSearch.trim().toLowerCase();
    return result.analysis.filter((a) => (!q || `${a.number} ${a.id} ${a.pool} ${short(a.stem, 1000)}`.toLowerCase().includes(q))
      && (itemType === "all" || a.type === itemType)
      && (itemShow === "all" || (itemShow === "flagged" ? a.flags.length > 0 : a.struck)));
  });
  const itemColumns = $derived([
    { key: "number", label: t("results.question"), numeric: true },
    { key: "stem", label: t("results.questionText"), value: (a) => `${a.id} ${short(a.stem)}` },
    { key: "type", label: t("results.type"), value: (a) => t(`results.type.${a.type}`) },
    { key: "points", label: t("results.points"), numeric: true },
    { key: "rate", label: t("results.rate"), title: t("results.rateHint"), numeric: true, help: "rate" },
    { key: "discrimination", label: t("results.discrimination"), title: t("results.discriminationHint"), numeric: true, help: "discrimination" },
    { key: "flags", label: t("results.flags"), value: (a) => a.flags.map((f) => t(`results.flag.${f}`)).join(", ") || null, help: "flags" },
    { key: "struck", label: t("results.struck"), value: (a) => (a.struck ? 1 : 0), numeric: true, help: "struck" },
  ]);
  const flaggedCount = $derived(result ? result.analysis.filter((a) => a.flags.length).length : 0);

  async function strike(a) {
    const on = !a.struck;
    if (on && !(await ask({ title: t("results.strikeTitle", { n: a.number }), message: t("results.strikeMessage"),
      action: t("results.strike"), danger: true }))) return;
    try {
      result = await call("strike_question", exam.path, a.number, on);
    } catch (err) {
      showToast(errorText(err));
    }
  }

  async function write() {
    busy = true;
    try {
      const path = await call("write_results", exam.path);
      showToast(t("results.written", { file: path.split(/[\\/]/).pop() }));
    } catch (err) {
      showToast(errorText(err));
    } finally {
      busy = false;
    }
  }

  function noteText(n) {
    if (n.code === "pages_missing") return t("results.note.pages_missing", { pages: n.pages.join(", ") });
    if (n.code === "cases_open") return t("results.note.cases_open", { n: n.count });
    if (n.code === "strike_protected") return t("results.note.strike_protected");
    if (n.code === "points_above_maximum") return t("results.note.points_above_maximum", { question: n.question });
    return n.code;
  }
</script>

{#snippet headHelp(col)}
  {#if col.help}<MetricHelp term={col.help} show={explain} />{/if}
{/snippet}

{#snippet search(value, set, placeholder)}
  <label class="results-search"><Icon name="search" />
    <input class="input" type="search" {value} oninput={(e) => set(e.currentTarget.value)} {placeholder} /></label>
{/snippet}

<div class="results">
  {#if error}
    <p class="form-error" role="alert">{error}</p>
  {:else if empty}
    <div class="empty">
      <div class="mark"><Icon name="chart" /></div>
      <p>{t("results.none")}</p>
      {#if result.old_print}<p class="form-error" role="alert">{t("results.oldPrint")}</p>
      {:else}<p class="hint">{t("results.noneHint")}</p>{/if}
      <div class="empty-actions">
        <a class="btn ghost" href="#/scans"><Icon name="upload" />{t("results.toScans")}</a>
        <button class="btn ghost" type="button" onclick={() => (keyOpen = true)}><Icon name="settings" />{t("key.button")}</button>
      </div>
    </div>
  {:else if result}
    {#if !result.final}
      <div class="results-provisional" role="status">
        <Icon name="warn" />
        <div>
          <b>{t("results.provisional")}</b>
          <span>{pending.map(([k, n]) => tn(`results.pending.${k}`, n)).concat(result.problems ? [tn("results.pending.problems", result.problems)] : []).join(" · ")}</span>
        </div>
      </div>
    {/if}

    <div class="results-bar">
      <div class="tabs" role="tablist" data-tour="results-tabs">
        {#each TABS as k (k)}
          <button type="button" role="tab" aria-selected={tab === k} class:on={tab === k} onclick={() => (tab = k)}>
            {t(`results.tab.${k}`)}{#if k === "analysis" && flaggedCount}<span class="tag warn">{flaggedCount}</span>{/if}
          </button>
        {/each}
      </div>
      <span class="spacer"></span>
      <button class="btn btn-small ghost" type="button" data-tour="results-metrics" onclick={() => explain(tab === "analysis" ? "discrimination" : "mark")}><Icon name="help" />{t("metric.button")}</button>
      <button class="btn btn-small" type="button" data-tour="results-key" onclick={() => (keyOpen = true)}><Icon name="settings" />{t("key.button")}{#if result.key.own}<span class="tag warn">{t("key.own")}</span>{/if}</button>
      <button class="btn btn-small primary" data-tour="results-write" disabled={busy} onclick={write}><Icon name="download" />{t("results.write")}</button>
    </div>

    {#if tab === "overview"}
      {#if result.unread}<p class="hint">{tn("results.unread", result.unread)}</p>{/if}
      <div class="results-figures">
        <div><span>{t("results.participants")}</span><b>{result.participants}</b></div>
        <div><span>{t("results.maximum")}<MetricHelp term="maximum" show={explain} /></span><b>{num(result.maximum)}</b></div>
        <div><span>{t("results.mean")}<MetricHelp term="mean" show={explain} /></span><b>{num(result.mean)}</b></div>
        <div title={result.key.own ? t("key.ownHint") : t("results.markHint")}><span>{t("results.mark")}<MetricHelp term="mark" show={explain} /></span><b>{num(result.pass_mark)}</b>
          <small>{markWhy}</small></div>
        <div><span>{t("results.passed")}<MetricHelp term="passed" show={explain} /></span><b>{result.passed} / {result.participants}</b>
          <small>{Math.round((100 * result.passed) / result.participants)} %</small></div>
        <div><span>{t("results.scoring")}<MetricHelp term="scoring" show={explain} /></span><b class="small">{t(`exams.scoring.${result.scoring}`)}</b></div>
        {#if result.struck.length}<div><span>{t("results.struck")}<MetricHelp term="struck" show={explain} /></span><b class="small">{result.struck.join(", ")}</b></div>{/if}
      </div>
      <div class="chart-grid">
        <ResultChart kind="grades" {result} {exam} help={() => explain("above")} />
        <ResultChart kind="points" {result} {exam} help={() => explain("mark")} />
      </div>

    {:else if tab === "grades"}
      <div class="results-filters">
        {@render search(gradeSearch, (v) => (gradeSearch = v), t("results.searchPeople"))}
        <div class="seg seg-small">
          {#each ["all", "passed", "failed", "notes"] as k (k)}
            <button type="button" class:on={gradeShow === k} onclick={() => (gradeShow = k)}>{t(`results.show.${k}`)}</button>
          {/each}
        </div>
        <span class="muted">{t("results.shown", { n: gradeRows.length, total: result.rows.length })}</span>
      </div>
      <div class="table-wrap">
        <SortTable columns={gradeColumns} rows={gradeRows} rowKey={(r) => r.booklet} bind:sort={gradeSort} headExtra={headHelp}
          rowClass={(r) => (r.grade >= 5 ? "fail" : "")}>
          {#snippet cell(r, col)}
            {#if col.key === "points"}{num(r.points)}
            {:else if col.key === "percent"}{num(r.percent, 1)}
            {:else if col.key === "share_above"}{r.share_above === null ? "–" : num(r.share_above, 1)}
            {:else if col.key === "grade"}<b>{grade(r.grade)}</b>
            {:else if col.key === "notes"}{#each r.notes as n}<span class="tag {n.code === 'strike_protected' ? '' : 'warn'}">{noteText(n)}</span>{/each}
            {:else}{r[col.key] || "—"}{/if}
          {/snippet}
        </SortTable>
      </div>

    {:else if tab === "matrix"}
      <div class="results-filters">
        {@render search(matrixSearch, (v) => (matrixSearch = v), t("results.searchPeople"))}
        <div class="seg seg-small">
          {#each ["all", "passed", "failed"] as k (k)}
            <button type="button" class:on={matrixShow === k} onclick={() => (matrixShow = k)}>{t(`results.show.${k}`)}</button>
          {/each}
        </div>
        <span class="muted">{t("results.matrixHint")}</span>
      </div>
      <div class="table-wrap">
        <SortTable columns={matrixColumns} rows={matrixRows} rowKey={(r) => r.booklet} bind:sort={matrixSort} compact sticky={2}
          rowClass={(r) => (r.grade >= 5 ? "fail" : "")}>
          {#snippet cell(r, col)}
            {#if col.question}
              {@const v = r.scores[col.question.number]}
              <span class="heat" class:struck={col.question.struck} style={heat(v, col.question.points)}>{num(v)}</span>
            {:else if col.key === "points"}<b>{num(r.points)}</b>
            {:else if col.key === "grade"}<b>{grade(r.grade)}</b>
            {:else if col.key === "name"}{r.name || r.student_number || "—"}
            {:else}{r[col.key]}{/if}
          {/snippet}
        </SortTable>
      </div>

    {:else if tab === "analysis"}
      <p class="hint results-lead">{t("results.analysisLead")}</p>
      <div class="results-filters">
        {@render search(itemSearch, (v) => (itemSearch = v), t("results.searchItems"))}
        <div class="seg seg-small">
          {#each ["all", "flagged", "struck"] as k (k)}
            <button type="button" class:on={itemShow === k} onclick={() => (itemShow = k)}>{t(`results.show.${k}`)}</button>
          {/each}
        </div>
        {#if itemTypes.length > 1}
          <select class="select select-small" bind:value={itemType} aria-label={t("results.type")}>
            <option value="all">{t("results.allTypes")}</option>
            {#each itemTypes as k (k)}<option value={k}>{t(`results.type.${k}`)}</option>{/each}
          </select>
        {/if}
        <span class="muted">{t("results.shown", { n: itemRows.length, total: result.analysis.length })}</span>
      </div>
      <div class="table-wrap">
        <SortTable columns={itemColumns} rows={itemRows} rowKey={(a) => a.number} bind:sort={itemSort} headExtra={headHelp}
          rowClass={(a) => (a.struck ? "struck" : "")}>
          {#snippet cell(a, col)}
            {#if col.key === "stem"}
              <code>{a.id}</code><small>{short(a.stem)}</small>
              {#each a.labels ?? [] as label (label.id)}
                <small class="muted">{t("results.marker", { id: label.id })} {rate(label.rate)}</small>
              {/each}
            {:else if col.key === "type"}{t(`results.type.${a.type}`)}
            {:else if col.key === "points"}{num(a.points)}
            {:else if col.key === "rate"}
              <span class="rate-cell"><span class="rate-bar"><span class:flag={a.flags.length && !a.struck} style:width={`${(a.rate ?? 0) * 100}%`}></span></span>{rate(a.rate)}</span>
            {:else if col.key === "discrimination"}<span class:neg={a.discrimination !== null && a.discrimination < 0}>{num(a.discrimination)}</span>
            {:else if col.key === "flags"}{#each a.flags as f}<span class="tag warn">{t(`results.flag.${f}`)}</span>{/each}
            {:else if col.key === "struck"}
              <input type="checkbox" checked={a.struck} aria-label={t("results.strikeTitle", { n: a.number })}
                onchange={(e) => { e.currentTarget.checked = a.struck; strike(a); }} />
            {:else}{a[col.key]}{/if}
          {/snippet}
        </SortTable>
      </div>

    {:else}
      <p class="hint results-lead">{t("chart.lead")}</p>
      <div class="chart-grid">
        <ResultChart kind="grades" {result} {exam} help={() => explain("above")} />
        <ResultChart kind="points" {result} {exam} help={() => explain("mark")} />
        <ResultChart kind="rates" {result} {exam} help={() => explain("rate")} />
        <ResultChart kind="items" {result} {exam} help={() => explain("discrimination")} />
      </div>
    {/if}
  {:else}
    <div class="spinner"></div>
  {/if}
</div>

{#if result}
  <GradingKeyDialog bind:open={keyOpen} {exam} {result} onsaved={(r) => (result = r)} />
  <MetricsDialog bind:open={metricsOpen} bind:term={metricTerm} {result} />
{/if}
