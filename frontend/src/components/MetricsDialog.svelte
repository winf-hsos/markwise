<script>
  import Dialog from "./Dialog.svelte";
  import { METRICS, metric } from "../lib/metrics.js";
  import { t, ui } from "../lib/i18n.svelte.js";

  // What the figures of the results mean, one at a time, with the list of all beside it. `term` is the figure shown;
  // the question marks on the page set it and open the dialog.
  let { open = $bindable(false), term = $bindable("discrimination"), result } = $props();

  const num = (v, digits = 2) => Number(v).toLocaleString(undefined, { maximumFractionDigits: digits });
  const shown = $derived(metric(term, ui.lang));
  const here = $derived(result?.participants && shown.here ? shown.here(result, num) : null);
</script>

<Dialog bind:open title={t("metric.title")} wide>
  <div class="metrics">
    <nav aria-label={t("metric.title")}>
      {#each METRICS as key (key)}
        <button type="button" class:on={term === key} aria-current={term === key ? "true" : undefined} onclick={() => (term = key)}>{metric(key, ui.lang).name}</button>
      {/each}
    </nav>
    <article aria-live="polite">
      <h3>{shown.name}</h3>
      <p class="metric-short">{shown.short}</p>
      {#if here}<p class="metric-here"><b>{t("metric.here")}</b> {here}</p>{/if}
      <h4>{t("metric.what")}</h4>
      <p>{shown.what}</p>
      <h4>{t("metric.how")}</h4>
      <p>{shown.how}</p>
      <h4>{t("metric.read")}</h4>
      {#if shown.scale}
        <table><tbody>
          {#each shown.scale as [value, meaning] (value)}<tr><th scope="row">{value}</th><td>{meaning}</td></tr>{/each}
        </tbody></table>
      {/if}
      <p>{shown.read}</p>
    </article>
  </div>
</Dialog>
