<script>
  import Icon from "./Icon.svelte";
  import { metric } from "../lib/metrics.js";
  import { t, ui } from "../lib/i18n.svelte.js";

  // The small question mark beside a figure; `show(term)` opens its explanation.
  let { term, show } = $props();
  const label = $derived(t("metric.explain", { name: metric(term, ui.lang).name }));
</script>

<button class="metric-help" type="button" title={label} aria-label={label} onclick={() => show(term)}><Icon name="help" /></button>
