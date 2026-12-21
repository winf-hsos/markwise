<script>
  import Icon from "./Icon.svelte";
  import { afterUndo } from "../lib/undo.svelte.js";
  import { call } from "../lib/api.js";
  import { ask } from "../lib/confirm.svelte.js";
  import { errorText, t, tn } from "../lib/i18n.svelte.js";
  import { showToast } from "../lib/state.svelte.js";

  // Points, pass mark and grades by § 5 (3) AT from the scans read so far, the item analysis with the striking of a
  // faulty question (letter d), and the results workbook. `exam` is the exam as get_exam answers; `version` changes
  // whenever the scans or decisions change, so that the results are worked out again.
  let { exam, version = 0 } = $props();

  let result = $state(null);
  let busy = $state(false);
  let error = $state("");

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

  const num = (v, digits = 2) => (v === null || v === undefined ? "–" : Number(v).toLocaleString(undefined, { maximumFractionDigits: digits }));
  const grade = (g) => Number(g).toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const pending = $derived(result ? Object.entries(result.pending).filter(([, n]) => n > 0) : []);
  const most = $derived(result ? Math.max(1, ...Object.values(result.scale)) : 1);
  const rows = $derived(result ? [...result.rows].sort((a, b) => a.booklet.localeCompare(b.booklet)) : []);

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

<div class="results">
  {#if error}
    <p class="form-error" role="alert">{error}</p>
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
    {#if result.unread}<p class="hint">{tn("results.unread", result.unread)}</p>{/if}

    <div class="results-figures">
      <div><span>{t("results.participants")}</span><b>{result.participants}</b></div>
      <div><span>{t("results.maximum")}</span><b>{num(result.maximum)}</b></div>
      <div><span>{t("results.mean")}</span><b>{num(result.mean)}</b></div>
      <div title={t("results.markHint")}><span>{t("results.mark")}</span><b>{num(result.pass_mark)}</b>
        <small>{t("results.markWhy", { share: num(result.pass_by_share), mean: num(result.pass_by_mean) })}</small></div>
      <div><span>{t("results.passed")}</span><b>{result.passed} / {result.participants}</b></div>
      <div><span>{t("results.scoring")}</span><b class="small">{t(`exams.scoring.${result.scoring}`)}</b></div>
    </div>

    <div class="results-split">
      <section>
        <div class="results-head">
          <h3 class="pane-title">{t("results.grades")}</h3>
          <button class="btn btn-small primary" data-tour="results-write" disabled={busy || !result.participants} onclick={write}><Icon name="download" />{t("results.write")}</button>
        </div>
        <table class="results-table">
          <thead><tr><th>{t("scans.booklet")}</th><th>{t("scans.who")}</th><th class="n">{t("results.points")}</th><th class="n">%</th><th class="n">{t("results.grade")}</th><th></th></tr></thead>
          <tbody>
            {#each rows as r (r.booklet)}
              <tr class:fail={r.grade >= 5}>
                <td>{r.booklet}</td>
                <td>{r.name || r.student_number || "—"}{#if r.name && r.student_number}<small>{r.student_number}</small>{/if}</td>
                <td class="n">{num(r.points)}</td>
                <td class="n">{num(r.percent, 1)}</td>
                <td class="n"><b>{grade(r.grade)}</b></td>
                <td>{#each r.notes as n}<span class="tag {n.code === 'strike_protected' ? '' : 'warn'}">{noteText(n)}</span>{/each}</td>
              </tr>
            {/each}
          </tbody>
        </table>
        <h3 class="pane-title">{t("results.scale")}</h3>
        <div class="results-scale">
          {#each Object.entries(result.scale) as [g, n] (g)}
            <span class="g">{grade(g)}</span><span class="bar"><span class:fail={Number(g) >= 5} style:width={`${(100 * n) / most}%`}></span></span><span class="n">{n}</span>
          {/each}
        </div>
      </section>

      <section>
        <h3 class="pane-title">{t("results.analysis")}</h3>
        <p class="hint results-lead">{t("results.analysisLead")}</p>
        <table class="results-table">
          <thead><tr><th class="n">{t("results.question")}</th><th>ID</th><th class="n" title={t("results.rateHint")}>{t("results.rate")}</th>
            <th class="n" title={t("results.discriminationHint")}>{t("results.discrimination")}</th><th></th><th>{t("results.struck")}</th></tr></thead>
          <tbody>
            {#each result.analysis as a (a.number)}
              <tr class:struck={a.struck}>
                <td class="n">{a.number}</td>
                <td><code>{a.id}</code></td>
                <td class="n">{a.rate === null ? "–" : `${Math.round(a.rate * 100)} %`}</td>
                <td class="n">{num(a.discrimination)}</td>
                <td>{#each a.flags as f}<span class="tag warn">{t(`results.flag.${f}`)}</span>{/each}</td>
                <td><input type="checkbox" checked={a.struck} aria-label={t("results.strikeTitle", { n: a.number })} onchange={(e) => { e.currentTarget.checked = a.struck; strike(a); }} /></td>
              </tr>
              <!-- a labelling question: how well each marker went, to see which term was hard -->
              {#each a.labels ?? [] as label (label.id)}
                <tr class="label-row" class:struck={a.struck}>
                  <td></td>
                  <td class="muted">{t("results.marker", { id: label.id })}</td>
                  <td class="n">{label.rate === null ? "–" : `${Math.round(label.rate * 100)} %`}</td>
                  <td></td><td></td><td></td>
                </tr>
              {/each}
            {/each}
          </tbody>
        </table>
      </section>
    </div>
  {:else}
    <div class="spinner"></div>
  {/if}
</div>
