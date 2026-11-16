<script>
  import Dialog from "./Dialog.svelte";
  import FolderField from "./FolderField.svelte";
  import Icon from "./Icon.svelte";
  import { call } from "../lib/api.js";
  import { ask } from "../lib/confirm.svelte.js";
  import { errorText, t } from "../lib/i18n.svelte.js";
  import { showToast } from "../lib/state.svelte.js";
  import { recall, remember } from "../lib/viewstate.svelte.js";

  // Takes the participant list of an exam from the examination system's export (CSV or Excel): which column holds
  // the student number and which the name, Markwise guesses from the headings and remembers per module what was
  // chosen last. The list stays in the exam folder; booklet numbers stay with their student numbers when a newer
  // export is read again. `onchanged` receives the exam as get_exam answers it.
  let { open = $bindable(false), exam, module, onchanged } = $props();

  let path = $state("");
  let preview = $state(null); // { header, rows, total, columns }
  let columns = $state({ student_number: "", last_name: "", first_name: "", name: "" });
  let whole = $state(false); // the name in one column instead of last and first name
  let busy = $state(false);
  let error = $state("");
  let timer = null;

  $effect(() => {
    if (open) {
      error = "";
      path = "";
      preview = null;
    }
  });

  $effect(() => {
    const file = path.trim();
    clearTimeout(timer);
    preview = null;
    error = "";
    if (!file) return;
    timer = setTimeout(() => read(file), 250);
  });

  async function read(file) {
    try {
      const answer = await call("preview_participants", file);
      if (path.trim() !== file) return;
      preview = answer;
      // what was chosen last for this module, if the export has those columns again; else Markwise's guess
      const kept = recall("participants", module).columns;
      const usable = kept && Object.values(kept).every((c) => !c || answer.header.includes(c));
      const chosen = usable ? kept : answer.columns;
      columns = { student_number: "", last_name: "", first_name: "", name: "", ...chosen };
      whole = Boolean(columns.name) || (!columns.first_name && Boolean(columns.last_name) && /^name$/i.test(columns.last_name));
      if (whole && !columns.name) columns.name = columns.last_name;
    } catch (err) {
      if (path.trim() === file) error = errorText(err);
    }
  }

  const wanted = $derived(whole
    ? { student_number: columns.student_number, name: columns.name }
    : { student_number: columns.student_number, last_name: columns.last_name, first_name: columns.first_name });
  const cell = (row, heading) => (heading && preview ? row[preview.header.indexOf(heading)] ?? "" : "");
  const shown = $derived((preview?.rows ?? []).map((row) => ({
    number: cell(row, wanted.student_number),
    name: whole ? cell(row, wanted.name) : [cell(row, wanted.first_name), cell(row, wanted.last_name)].filter(Boolean).join(" "),
  })));
  const ready = $derived(Boolean(preview && wanted.student_number && (whole ? wanted.name : wanted.last_name)));

  async function take(event) {
    event.preventDefault();
    busy = true;
    error = "";
    try {
      const answer = await call("import_participants", exam.path, path.trim(), wanted);
      remember("participants", module, { columns: wanted });
      onchanged?.(answer);
      const r = answer.imported;
      showToast(t("participants.done", { total: r.total, added: r.added, kept: r.kept, removed: r.removed }));
      open = false;
    } catch (err) {
      error = errorText(err);
    } finally {
      busy = false;
    }
  }

  async function drop() {
    if (!(await ask({ title: t("participants.removeTitle"), message: t("participants.removeMessage"),
      action: t("participants.remove"), danger: true }))) return;
    try {
      onchanged?.(await call("remove_participants", exam.path));
      showToast(t("participants.removed"));
    } catch (err) {
      showToast(errorText(err));
    }
  }
</script>

<Dialog bind:open title={t("participants.title")} lead={t("participants.lead")} wide>
  <form id="participants-form" class="form-grid single" onsubmit={take}>
    {#if exam?.participants}
      <div class="field">
        <span>{t("participants.current", { n: exam.participants })}</span>
        <div class="print-files">
          <button type="button" class="btn ghost" onclick={() => call("reveal", exam.path).catch((err) => showToast(errorText(err)))}><Icon name="folder" />{t("participants.showFolder")}</button>
          <button type="button" class="btn ghost danger" onclick={drop}><Icon name="remove" />{t("participants.remove")}</button>
        </div>
      </div>
    {/if}
    <FolderField label={t("participants.file")} kind="file" fileKind="table" bind:value={path} hint={t("participants.fileHint")} />
    {#if preview}
      <div class="field">
        <span>{t("participants.columns", { n: preview.total })}</span>
        <div class="seg" role="group">
          <button type="button" class:on={!whole} onclick={() => (whole = false)}>{t("participants.split")}</button>
          <button type="button" class:on={whole} onclick={() => { whole = true; columns.name ||= columns.last_name; }}>{t("participants.whole")}</button>
        </div>
      </div>
      <div class="participant-columns">
        <label class="field"><span>{t("participants.number")}</span>
          <select class="select" bind:value={columns.student_number}>
            <option value="">—</option>
            {#each preview.header as h}<option value={h}>{h}</option>{/each}
          </select></label>
        {#if whole}
          <label class="field"><span>{t("participants.name")}</span>
            <select class="select" bind:value={columns.name}>
              <option value="">—</option>
              {#each preview.header as h}<option value={h}>{h}</option>{/each}
            </select></label>
        {:else}
          <label class="field"><span>{t("participants.lastName")}</span>
            <select class="select" bind:value={columns.last_name}>
              <option value="">—</option>
              {#each preview.header as h}<option value={h}>{h}</option>{/each}
            </select></label>
          <label class="field"><span>{t("participants.firstName")}</span>
            <select class="select" bind:value={columns.first_name}>
              <option value="">{t("participants.noColumn")}</option>
              {#each preview.header as h}<option value={h}>{h}</option>{/each}
            </select></label>
        {/if}
      </div>
      <table class="participant-preview">
        <thead><tr><th>{t("participants.number")}</th><th>{t("participants.name")}</th></tr></thead>
        <tbody>
          {#each shown as p, i (i)}<tr><td>{p.number || "—"}</td><td>{p.name || "—"}</td></tr>{/each}
        </tbody>
      </table>
      <span class="hint">{t("participants.previewHint")}</span>
    {/if}
    {#if error}<p class="form-error" role="alert">{error}</p>{/if}
  </form>
  {#snippet footer()}
    <button class="btn ghost" type="button" onclick={() => (open = false)}>{t("dialog.close")}</button>
    <button class="btn primary" type="submit" form="participants-form" disabled={busy || !ready}>
      <Icon name="upload" />{t(exam?.participants ? "participants.again" : "participants.take")}</button>
  {/snippet}
</Dialog>
