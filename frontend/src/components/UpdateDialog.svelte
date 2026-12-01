<script>
  import Dialog from "./Dialog.svelte";
  import Icon from "./Icon.svelte";
  import { call } from "../lib/api.js";
  import { errorText, t } from "../lib/i18n.svelte.js";
  import { app, showToast } from "../lib/state.svelte.js";

  // A newer release of Markwise: what is new, and how to put it in place of the program folder. Markwise does not
  // replace itself; "Download" saves the ZIP and a text file with the same steps into the Downloads folder, so that
  // the steps are at hand once Markwise is closed. When Markwise runs from the repository there is no program
  // folder, and the dialog says to update with git instead.

  let busy = $state(false);
  let progress = $state(null);
  let saved = $state(null);
  let error = $state("");

  const latest = $derived(app.update?.latest);
  const program = $derived(app.update?.program_folder ?? "");
  const place = $derived(program.replace(/[\\/][^\\/]+$/, ""));
  const old = $derived(`${program.split(/[\\/]/).pop()} ${t("update.oldSuffix")}`);
  const mb = (bytes) => Math.round((bytes || 0) / 1048576).toLocaleString();

  $effect(() => {
    if (app.updateOpen) {
      saved = null;
      error = "";
    }
  });

  async function fetchIt() {
    busy = true;
    error = "";
    progress = { done: 0, total: latest?.size ?? 0 };
    const timer = setInterval(async () => {
      try {
        progress = (await call("update_progress")) ?? progress;
      } catch {
        // the next poll tries again
      }
    }, 500);
    try {
      saved = await call("download_update");
    } catch (err) {
      error = errorText(err);
    } finally {
      clearInterval(timer);
      busy = false;
      progress = null;
    }
  }

  const releasePage = () => call("open_release_page").catch((err) => showToast(errorText(err)));
</script>

<Dialog bind:open={app.updateOpen} title={t("update.title", { version: latest?.version ?? "" })}
  lead={t("update.lead", { current: app.update?.current ?? "" })} wide>
  <div class="update">
    {#if latest?.notes}
      <div class="field"><span>{t("update.notes")}</span><div class="update-notes">{latest.notes}</div></div>
    {/if}
    {#if program}
      <div class="field">
        <span>{t("update.how")}</span>
        <ol class="update-steps">
          <li>{t("update.step1", { file: latest?.asset ?? "", size: mb(latest?.size) })}</li>
          <li>{t("update.step2")}</li>
          <li>{t("update.step3", { old })}<code>{program}</code></li>
          <li>{t("update.step4")}<code>{place}</code>{t("update.step4b")}</li>
          <li>{t("update.step5")}</li>
          <li>{t("update.step6")}</li>
        </ol>
        <p class="hint">{t("update.keep")}</p>
      </div>
    {:else}
      <p class="hint">{t("update.repo")}</p>
    {/if}
    {#if progress}
      <div class="update-progress" role="status">
        <span class="bar"><span style:width={`${progress.total ? (100 * progress.done) / progress.total : 0}%`}></span></span>
        <span>{t("update.progress", { done: mb(progress.done), total: mb(progress.total) })}</span>
      </div>
    {/if}
    {#if saved}
      <div class="update-saved" role="status"><Icon name="check" />
        <div><b>{t("update.saved")}</b><code>{saved.zip}</code><span>{t("update.savedSteps")}</span><code>{saved.steps}</code></div>
      </div>
    {/if}
    {#if error}<p class="form-error" role="alert">{error}</p>{/if}
  </div>
  {#snippet footer()}
    <button class="btn ghost" type="button" onclick={releasePage}>{t("update.page")}</button>
    <span class="spacer"></span>
    <button class="btn ghost" type="button" onclick={() => (app.updateOpen = false)}>{t("dialog.close")}</button>
    {#if program}
      <button class="btn primary" type="button" disabled={busy || !latest} onclick={fetchIt}>
        <Icon name="download" />{t(saved ? "update.again" : "update.download")}</button>
    {/if}
  {/snippet}
</Dialog>
