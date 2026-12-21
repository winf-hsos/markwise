<script>
  import Icon from "./Icon.svelte";
  import { call } from "../lib/api.js";
  import { chooseExam, chosenExam } from "../lib/examchoice.svelte.js";
  import { errorText, t } from "../lib/i18n.svelte.js";
  import { route } from "../lib/router.svelte.js";
  import { app, showToast } from "../lib/state.svelte.js";
  import { formatDate } from "../lib/time.js";

  // The choice of the exam at the top of Scans and Results, among the exams of the current module, newest first.
  // `exam` is bound to the chosen exam as list_exams gives it, or null. `page` is the route of the page that shows
  // it: the list is read again whenever that page comes into view, so that an exam printed meanwhile appears.
  let { exam = $bindable(null), page } = $props();

  const modulePath = $derived(app.settings?.current_module || "");
  let exams = $state([]);
  let loaded = $state(false);

  $effect(() => {
    const module = modulePath;
    if (route.path !== page) return;
    load(module);
  });

  async function load(module) {
    if (!module) {
      exams = [];
      loaded = true;
      return;
    }
    try {
      exams = await call("list_exams", module);
    } catch (err) {
      showToast(errorText(err));
      exams = [];
    }
    loaded = true;
    pick(chosenExam(module));
  }

  // The chosen exam, or else the newest printed one, or else the newest.
  function pick(path) {
    exam = exams.find((e) => e.path === path) ?? exams.find((e) => e.printed) ?? exams[0] ?? null;
  }

  $effect(() => {
    const path = chosenExam(modulePath); // another page chose an exam
    if (loaded && path && path !== exam?.path) pick(path);
  });

  function choose(event) {
    chooseExam(modulePath, event.currentTarget.value);
    pick(event.currentTarget.value);
  }
</script>

{#if !modulePath}
  <div class="empty"><div class="mark"><Icon name="modules" /></div><p>{t("flow.noModule")}</p></div>
{:else if loaded && !exams.length}
  <div class="empty"><div class="mark"><Icon name="exams" /></div><p>{t("flow.noExams")}</p></div>
{:else if exams.length}
  <label class="flow-exam">
    <span>{t("flow.exam")}</span>
    <select class="select" value={exam?.path ?? ""} onchange={choose}>
      {#each exams as e (e.path)}
        <option value={e.path}>{e.title} · {formatDate(e.date)}{e.printed ? "" : ` · ${t("flow.notPrinted")}`}</option>
      {/each}
    </select>
    <a class="btn ghost btn-small" href="#/exams" onclick={() => exam && chooseExam(modulePath, exam.path)}><Icon name="exams" />{t("flow.toExam")}</a>
  </label>
{/if}
