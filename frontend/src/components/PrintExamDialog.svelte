<script>
  import Dialog from "./Dialog.svelte";
  import Icon from "./Icon.svelte";
  import { call } from "../lib/api.js";
  import { errorText, t } from "../lib/i18n.svelte.js";
  import { showToast } from "../lib/state.svelte.js";

  // Typesets an exam into its print folder, then offers the PDFs of the last print to open. With a participant
  // list every participant gets a booklet with name and student number, followed by the spare booklets, unless
  // anonymous booklets are chosen; without a list, or anonymous, as many numbered booklets as asked for, whose names
  // come from the list by the student number when the scans are read. `exam` is the exam as get_exam answers;
  // `onprinted` receives it again with the new files. On request each booklet also goes into a PDF of its own, for a
  // printer that staples each job by itself; the choice stays with the exam.
  let { open = $bindable(false), exam, onprinted } = $props();

  let copies = $state(30);
  let spares = $state(0);
  let anonymous = $state(false);
  let apart = $state(false);
  let busy = $state(false);
  let error = $state("");

  $effect(() => {
    if (open) {
      error = "";
      spares = exam?.spares ?? 0;
      const chosen = Boolean(exam?.anonymous);  // read from the exam only, so that the switch below is not undone
      anonymous = chosen;
      apart = Boolean(exam?.booklet_files);
      if (chosen && exam?.participants) copies = exam.participants + (exam.spares ?? 0);
    }
  });

  const listed = $derived(exam?.participants ?? 0);
  const personal = $derived(anonymous ? 0 : listed);
  const total = $derived(personal ? personal + Math.max(0, Math.round(spares) || 0) : Math.max(1, Math.round(copies) || 1));

  function choose(on) {
    if (on && !anonymous) copies = listed + Math.max(0, Math.round(spares) || 0);
    anonymous = on;
  }
  const errors = $derived((exam?.findings ?? []).filter((f) => f.severity === "error").length);
  const pdfs = $derived((exam?.printed ?? []).filter((f) => f.name.endsWith(".pdf") || f.folder));
  const when = $derived(
    exam?.printed?.length ? new Date(Math.max(...exam.printed.map((f) => f.modified)) * 1000).toLocaleString() : "",
  );

  async function typeset(event) {
    event.preventDefault();
    busy = true;
    error = "";
    try {
      if (personal && Math.max(0, Math.round(spares) || 0) !== exam.spares) {
        await call("update_exam", exam.path, { spares: Math.max(0, Math.round(spares) || 0) });
      }
      if (listed && anonymous !== Boolean(exam.anonymous)) await call("update_exam", exam.path, { anonymous });
      if (apart !== Boolean(exam.booklet_files)) await call("update_exam", exam.path, { booklet_files: apart });
      const answer = await call("print_exam", exam.path, total);
      onprinted?.(answer);
      showToast(t("print.done", { n: total }));
    } catch (err) {
      error = errorText(err);
    } finally {
      busy = false;
    }
  }

  const openFile = (name) => call("open_printed", exam.path, name).catch((err) => showToast(errorText(err)));
</script>

<Dialog bind:open title={t("print.title")} lead={t(exam?.answers === "inline" ? "print.leadInline" : "print.leadSheet")}>
  <form id="print-exam" class="form-grid single" onsubmit={typeset}>
    {#if listed}
      <div class="field">
        <span>{t("print.kind")}</span>
        <div class="seg" role="group">
          <button type="button" class:on={!anonymous} onclick={() => choose(false)}>{t("print.named")}</button>
          <button type="button" class:on={anonymous} onclick={() => choose(true)}>{t("print.anonymous")}</button>
        </div>
      </div>
    {/if}
    {#if personal}
      <p class="hint">{t("print.personal", { n: personal })}</p>
      <label class="field"><span>{t("print.spares")}</span>
        <input class="input" type="number" min="0" max="99" step="1" bind:value={spares} />
        <span class="hint">{t("print.sparesHint", { total })}</span></label>
    {:else}
      <label class="field"><span>{t("print.copies")}</span>
        <input class="input" type="number" min="1" max="999" step="1" bind:value={copies} />
        <span class="hint">{t(listed ? "print.anonymousHint" : "print.copiesHint", { n: listed })}</span></label>
    {/if}
    <label class="check-line print-apart"><input type="checkbox" bind:checked={apart} />{t("print.apart")}</label>
    <p class="hint">{t(exam?.answers === "inline" ? "print.apartHintInline" : exam?.shuffle && exam.shuffle !== "none"
      ? "print.apartHintSheetShuffled" : "print.apartHintSheet")}</p>
    {#if exam?.shuffle && exam.shuffle !== "none"}<p class="hint">{t(`print.shuffle.${exam.shuffle}`)}</p>{/if}
    {#if !exam?.frozen}<p class="hint">{t("print.notFrozen")}</p>{/if}
    {#if errors}<p class="form-error" role="alert">{t("print.hasErrors", { n: errors })}</p>{/if}
    {#if pdfs.length}
      <div class="field">
        <span>{t("print.last", { when })}</span>
        <div class="print-files">
          {#each pdfs as f (f.name)}
            <button type="button" class="btn ghost" onclick={() => openFile(f.name)}>
              <Icon name={f.folder ? "folder" : "file"} />{f.folder ? t("print.apartFolder", { name: f.name, n: f.files }) : f.name}</button>
          {/each}
        </div>
      </div>
    {/if}
    {#if error}<p class="form-error" role="alert">{error}</p>{/if}
  </form>
  {#if busy}
    <div class="assist-veil" role="status"><div class="spinner"></div><b>{t("print.busy")}</b></div>
  {/if}
  {#snippet footer()}
    <button class="btn ghost" type="button" onclick={() => (open = false)}>{t("dialog.close")}</button>
    <button class="btn primary" type="submit" form="print-exam" disabled={busy || errors > 0 || !exam?.entries?.length}>
      <Icon name="print" />{t(pdfs.length ? "print.again" : "print.make")}</button>
  {/snippet}
</Dialog>
