<script>
  import { t } from "../lib/i18n.svelte.js";
  import { app, checkUpdate, updateSettings } from "../lib/state.svelte.js";
  import { refreshAllQuestions } from "../lib/questions.svelte.js";
  import { transportName } from "../lib/api.js";
  import LanguageModelSettings from "../components/LanguageModelSettings.svelte";

  let examiner = $state(app.settings?.examiner ?? "");
  let saved = $state(false);
  let transport = $state("");
  transportName().then((name) => (transport = name));


  const changed = $derived(examiner.trim() !== (app.settings?.examiner ?? ""));
  const updateStatus = $derived(
    app.updateChecking ? t("settings.updatesChecking")
      : !app.update ? ""
      : app.update.error ? t("settings.updatesOffline")
      : app.update.newer ? t("settings.updatesNewer", { version: app.update.latest.version })
      : t("settings.updatesCurrent", { version: app.update.current }),
  );

  async function setLanguage(lang) {
    await updateSettings({ language: lang });
    refreshAllQuestions(); // the lists show question texts in the interface's language where there is one
  }

  async function saveExaminer(event) {
    event.preventDefault();
    await updateSettings({ examiner: examiner.trim() });
    saved = true;
    setTimeout(() => (saved = false), 1600);
  }
</script>

<div class="page">
  <div class="page-head">
    <div>
      <h1>{t("settings.title")}</h1>
      <p>{t("settings.lead")}</p>
    </div>
  </div>

  <div class="settings">
    <section>
      <h2 class="section-title">{t("settings.general")}</h2>
      <div class="rows">
        <div class="row-item" data-tour="settings-language">
          <div class="text"><b>{t("settings.language")}</b></div>
          <div class="seg" role="group" aria-label={t("settings.language")}>
            <button class:on={app.settings?.language === "de"} onclick={() => setLanguage("de")}>Deutsch</button>
            <button class:on={app.settings?.language === "en"} onclick={() => setLanguage("en")}>English</button>
          </div>
        </div>
        <form class="row-item" onsubmit={saveExaminer} data-tour="settings-examiner">
          <div class="text">
            <b>{t("settings.examiner")}</b>
            <span class="hint">{t("settings.examinerHint")}</span>
          </div>
          <div class="control">
            <input class="input" bind:value={examiner} placeholder="Prof. Dr. …" aria-label={t("settings.examiner")} />
            <button class="btn" class:primary={changed} type="submit" disabled={!changed && !saved}>
              {saved ? t("settings.saved") : t("settings.save")}
            </button>
          </div>
        </form>
      </div>
    </section>

    <div data-tour="settings-llm"><LanguageModelSettings /></div>

    <section>
      <h2 class="section-title">{t("settings.about")}</h2>
      <div class="rows">
        <dl class="about">
          <dt>{t("settings.version")}</dt><dd>{app.info?.version}</dd>
          <dt>{t("settings.file")}</dt><dd class="small">{app.info?.settings_file}</dd>
          <dt>{t("settings.bridge")}</dt><dd>{transport ? t("settings.bridge." + transport) : ""}</dd>
        </dl>
        <div class="row-item" data-tour="settings-updates">
          <div class="text">
            <b>{t("settings.updates")}</b>
            <span class="hint">{updateStatus || t("settings.updatesHint")}</span>
          </div>
          <div class="control">
            <label class="check-line"><input type="checkbox" checked={app.settings?.check_updates !== false}
              onchange={(e) => updateSettings({ check_updates: e.currentTarget.checked })} />{t("settings.updatesAuto")}</label>
            {#if app.update?.newer}
              <button class="btn primary" onclick={() => (app.updateOpen = true)}>{t("settings.updatesShow")}</button>
            {:else}
              <button class="btn" disabled={app.updateChecking} onclick={() => checkUpdate(true)}>{t("settings.updatesNow")}</button>
            {/if}
          </div>
        </div>
      </div>
    </section>
  </div>
</div>
