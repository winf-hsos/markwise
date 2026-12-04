<script>
  import Dialog from "./Dialog.svelte";
  import Icon from "./Icon.svelte";
  import { call } from "../lib/api.js";
  import { errorText, t } from "../lib/i18n.svelte.js";
  import { app, showToast } from "../lib/state.svelte.js";

  // A newer release of Markwise: what is new, and "Update now", which downloads it, tests it and hands over to it,
  // so that the window closes and the new version opens (src/markwise/updates.py). The steps to do it by hand stay
  // folded below, for a program folder that cannot be written to; "Download" saves the ZIP and a text file with the
  // steps into the Downloads folder. When Markwise runs from the repository there is no program folder, and the
  // dialog says to update with git instead.

  let busy = $state(false);
  let progress = $state(null); // { phase, done, total }
  let restarting = $state(false);
  let saved = $state(null);
  let error = $state("");

  const latest = $derived(app.update?.latest);
  const program = $derived(app.update?.program_folder ?? "");
  const place = $derived(program.replace(/[\\/][^\\/]+$/, ""));
  const old = $derived(`${program.split(/[\\/]/).pop()} ${t("update.oldSuffix")}`);
  const mb = (bytes) => Math.round((bytes || 0) / 1048576).toLocaleString();
  const share = $derived(progress?.phase === "download" && progress.total ? (100 * progress.done) / progress.total
    : progress ? 100 : 0);

  $effect(() => {
    if (app.updateOpen) {
      saved = null;
      error = "";
    }
  });

  async function withProgress(work, start) {
    busy = true;
    error = "";
    progress = start;
    const timer = setInterval(async () => {
      try {
        progress = (await call("update_progress")) ?? progress;
      } catch {
        // the next poll tries again
      }
    }, 500);
    try {
      return await work();
    } catch (err) {
      error = errorText(err);
      return null;
    } finally {
      clearInterval(timer);
      busy = false;
      if (!restarting) progress = null;
    }
  }

  async function install() {
    await withProgress(async () => {
      await call("install_update");
      restarting = true;
      progress = { phase: "restart", done: 0, total: 0 };
    }, { phase: "download", done: 0, total: latest?.size ?? 0 });
  }

  async function fetchIt() {
    const result = await withProgress(() => call("download_update"), { phase: "download", done: 0, total: latest?.size ?? 0 });
    if (result) saved = result;
  }

  const releasePage = () => call("open_release_page").catch((err) => showToast(errorText(err)));
</script>

<Dialog bind:open={app.updateOpen} title={t("update.title", { version: latest?.version ?? "" })}
  lead={t(program ? "update.lead" : "update.leadRepo", { current: app.update?.current ?? "" })} wide>
  <div class="update">
    {#if latest?.notes}
      <div class="field"><span>{t("update.notes")}</span><div class="update-notes">{latest.notes}</div></div>
    {/if}
    {#if !program}
      <p class="hint">{t("update.repo")}</p>
    {/if}
    {#if progress}
      <div class="update-progress" role="status">
        <span class="bar"><span class:pulse={progress.phase !== "download"} style:width={`${share}%`}></span></span>
        <span>{t(`update.phase.${progress.phase}`, { done: mb(progress.done), total: mb(progress.total) })}</span>
      </div>
    {/if}
    {#if error}
      <p class="form-error" role="alert">{error}</p>
    {/if}
    {#if program}
      <details class="more" open={Boolean(error) || Boolean(saved)}>
        <summary>{t("update.byHand")}</summary>
        <ol class="update-steps">
          <li>{t("update.step1", { file: latest?.asset ?? "", size: mb(latest?.size) })}</li>
          <li>{t("update.step2")}</li>
          <li>{t("update.step3", { old })}<code>{program}</code></li>
          <li>{t("update.step4")}<code>{place}</code>{t("update.step4b")}</li>
          <li>{t("update.step5")}</li>
          <li>{t("update.step6")}</li>
        </ol>
        {#if saved}
          <div class="update-saved" role="status"><Icon name="check" />
            <div><b>{t("update.saved")}</b><code>{saved.zip}</code><span>{t("update.savedSteps")}</span><code>{saved.steps}</code></div>
          </div>
        {/if}
        <div><button class="btn ghost" type="button" disabled={busy || restarting || !latest} onclick={fetchIt}>
          <Icon name="download" />{t(saved ? "update.again" : "update.download")}</button></div>
      </details>
    {/if}
  </div>
  {#snippet footer()}
    <button class="btn ghost" type="button" onclick={releasePage}>{t("update.page")}</button>
    <span class="spacer"></span>
    <button class="btn ghost" type="button" disabled={restarting} onclick={() => (app.updateOpen = false)}>{t("dialog.close")}</button>
    {#if program}
      <button class="btn primary" type="button" disabled={busy || restarting || !latest} onclick={install}>
        <Icon name="refresh" />{t("update.now")}</button>
    {/if}
  {/snippet}
</Dialog>
