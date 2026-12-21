<script>
  import ExamChooser from "../components/ExamChooser.svelte";
  import ExamResults from "../components/ExamResults.svelte";
  import Icon from "../components/Icon.svelte";
  import { t } from "../lib/i18n.svelte.js";
  import { route } from "../lib/router.svelte.js";
  import { untrack } from "svelte";

  // Points, pass mark, grades, item analysis and the results workbook of the chosen exam, worked out again each time
  // the page comes into view, since cases may have been decided on Scans meanwhile.
  let exam = $state(null);
  let version = $state(0);

  $effect(() => {
    if (route.path === "/results") untrack(() => (version += 1));
  });
</script>

<div class="page page-wide results-page">
  <div class="page-head">
    <div><h1>{t("results.title")}</h1><p>{t("flow.resultsLead")}</p></div>
  </div>
  <div data-tour="results-exam"><ExamChooser bind:exam page="/results" /></div>
  {#if exam && !exam.printed}
    <div class="empty"><div class="mark"><Icon name="print" /></div><p>{t("err.scan_not_printed")}</p></div>
  {:else if exam}
    {#key exam.path}
      <div class="results-scroll" data-tour="results-view"><ExamResults {exam} {version} /></div>
    {/key}
  {/if}
</div>
