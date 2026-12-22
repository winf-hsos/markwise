<script>
  import { untrack } from "svelte";
  import Dialog from "./Dialog.svelte";
  import Icon from "./Icon.svelte";
  import { call } from "../lib/api.js";
  import { errorText, t } from "../lib/i18n.svelte.js";
  import { showToast } from "../lib/state.svelte.js";

  // The pass mark and the grade steps of one exam. The points beside each step follow while typing, from the maximum
  // and the mean of the results shown.
  let { open = $bindable(false), exam, result, onsaved } = $props();

  let share = $state("");
  let useMean = $state(true);
  let less = $state("");
  let steps = $state({});
  let busy = $state(false);
  let error = $state("");

  const text = (n) => Number(n).toLocaleString(undefined, { maximumFractionDigits: 2, useGrouping: false });
  const parse = (s) => (String(s).trim() === "" ? NaN : Number(String(s).trim().replace(",", ".")));
  const grade = (g) => Number(g).toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 });

  function fill(key) {
    share = text(key.pass_share);
    useMean = key.mean_less !== null;
    less = text(key.mean_less ?? result.key_by_regulations.mean_less);
    steps = Object.fromEntries(Object.entries(key.steps).map(([g, v]) => [g, text(v)]));
    error = "";
  }

  $effect(() => {
    if (open) untrack(() => fill(result.key));
  });

  // integer-like keys never occur ("1.0", "1.3"), so the order of the grades is that of the answer
  const grades = $derived(Object.keys(result.key.steps));
  const inRange = (n, low, high) => n >= low && n <= high;
  const problems = $derived.by(() => {
    const bad = {};
    if (!inRange(parse(share), 1, 100)) bad.share = t("err.grading_key_percent", { low: 1, high: 100 });
    if (useMean && !inRange(parse(less), 0, 99)) bad.less = t("err.grading_key_percent", { low: 0, high: 99 });
    grades.forEach((g, i) => {
      const n = parse(steps[g]);
      if (!inRange(n, 0, 100)) bad[g] = t("err.grading_key_percent", { low: 0, high: 100 });
      else if (n <= (i + 1 < grades.length ? parse(steps[grades[i + 1]]) : 0)) bad[g] = t("err.grading_key_order", { grade: grade(g) });
    });
    return bad;
  });
  const firstProblem = $derived(Object.values(problems)[0] ?? "");
  const mark = $derived.by(() => {
    const byShare = (parse(share) / 100) * result.maximum;
    return useMean && result.participants ? Math.min(byShare, ((100 - parse(less)) / 100) * result.mean) : byShare;
  });
  const from = (percent) => { const p = mark + (percent / 100) * (result.maximum - mark); return Number.isFinite(p) ? text(p) : "–"; };
  const own = $derived.by(() => {
    const d = result.key_by_regulations;
    return parse(share) !== d.pass_share || !useMean || parse(less) !== d.mean_less || grades.some((g) => parse(steps[g]) !== d.steps[g]);
  });

  async function save(event) {
    event.preventDefault();
    if (firstProblem || busy) return;
    busy = true;
    try {
      onsaved(await call("set_grading_key", exam.path, { pass_share: parse(share), mean_less: useMean ? parse(less) : null,
        steps: Object.fromEntries(grades.map((g) => [g, parse(steps[g])])) }));
      open = false;
      showToast(t("key.saved"));
    } catch (err) {
      error = errorText(err);
    } finally {
      busy = false;
    }
  }
</script>

<Dialog bind:open title={t("key.title")} lead={t("key.lead")}>
  <form id="grading-key" class="key-form" onsubmit={save}>
    <h3>{t("results.mark")}</h3>
    <label class="key-line"><span>{t("key.share")}</span>
      <span class="key-input"><input class="input" inputmode="decimal" bind:value={share} aria-invalid={!!problems.share} /> %</span></label>
    <label class="key-line"><span><input type="checkbox" bind:checked={useMean} />{t("key.mean")}</span>
      <span class="key-input"><input class="input" inputmode="decimal" bind:value={less} disabled={!useMean} aria-label={t("key.less")} aria-invalid={!!problems.less} /> %</span></label>
    <p class="hint">{result.participants ? t("key.markNow", { points: Number.isFinite(mark) ? text(mark) : "–", max: text(result.maximum) })
      : t(useMean ? "key.markLater" : "key.markNow", { points: Number.isFinite(mark) ? text(mark) : "–", max: text(result.maximum) })}</p>

    <h3>{t("key.steps")}</h3>
    <p class="hint">{t("key.stepsHint")}</p>
    <table class="key-steps">
      <thead><tr><th>{t("results.grade")}</th><th>{t("key.from")}</th><th>{t("key.points")}</th></tr></thead>
      <tbody>
        {#each grades as g (g)}
          <tr><td><b>{grade(g)}</b></td>
            <td><span class="key-input"><input class="input" inputmode="decimal" bind:value={steps[g]} aria-label={t("key.stepLabel", { grade: grade(g) })} aria-invalid={!!problems[g]} /> %</span></td>
            <td>{from(parse(steps[g]))}</td></tr>
        {/each}
        <tr><td><b>{grade(4)}</b></td><td>{t("key.passed")}</td><td>{from(0)}</td></tr>
        <tr><td><b>{grade(5)}</b></td><td>{t("key.below")}</td><td></td></tr>
      </tbody>
    </table>
    {#if firstProblem || error}<p class="form-error" role="alert">{firstProblem || error}</p>
    {:else if own}<p class="key-own"><Icon name="warn" /><span>{t("key.ownHint")}</span></p>{/if}
  </form>
  {#snippet footer()}
    <button class="btn ghost key-reset" type="button" disabled={!own} onclick={() => fill(result.key_by_regulations)}>{t("key.reset")}</button>
    <button class="btn ghost" type="button" onclick={() => (open = false)}>{t("dialog.cancel")}</button>
    <button class="btn primary" type="submit" form="grading-key" disabled={busy || !!firstProblem}>{t("key.save")}</button>
  {/snippet}
</Dialog>
