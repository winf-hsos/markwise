<script>
  import ExamChooser from "../components/ExamChooser.svelte";
  import Icon from "../components/Icon.svelte";
  import ScanReview from "../components/ScanReview.svelte";
  import { t } from "../lib/i18n.svelte.js";
  import { route } from "../lib/router.svelte.js";

  // After the exam: read the scanned booklets of the chosen exam and decide the doubtful cases. The step between
  // Exams and Results.
  let exam = $state(null);
</script>

<div class="page page-wide">
  <div class="page-head">
    <div><h1>{t("scans.title")}</h1><p>{t("flow.scansLead")}</p></div>
  </div>
  <div data-tour="scans-exam"><ExamChooser bind:exam page="/scans" /></div>
  {#if exam && !exam.printed}
    <div class="empty"><div class="mark"><Icon name="print" /></div><p>{t("err.scan_not_printed")}</p></div>
  {:else if exam}
    {#key exam.path}
      <ScanReview {exam} active={route.path === "/scans"} />
    {/key}
  {/if}
</div>
