<script>
  import Dialog from "./Dialog.svelte";
  import { call } from "../lib/api.js";
  import { errorText, t } from "../lib/i18n.svelte.js";
  import { refreshWorkspace, showToast } from "../lib/state.svelte.js";

  // The module's name, short name and English name; an English exam prints the English one.
  let { open = $bindable(false), module = null } = $props();

  let name = $state("");
  let shortName = $state("");
  let nameEn = $state("");
  let busy = $state(false);
  let error = $state("");

  $effect(() => {
    if (open && module) {
      name = module.name ?? "";
      shortName = module.short_name ?? "";
      nameEn = module.name_en ?? "";
      error = "";
    }
  });

  const changed = $derived(
    !!module && (name.trim() !== module.name || shortName.trim() !== module.short_name || nameEn.trim() !== (module.name_en ?? "")),
  );

  async function save(event) {
    event.preventDefault();
    busy = true;
    error = "";
    try {
      const answer = await call("rename_module", module.path, { name, short_name: shortName, name_en: nameEn });
      await refreshWorkspace();
      open = false;
      showToast(t("moduleName.saved", { name: answer.name }));
    } catch (err) {
      error = errorText(err);
    } finally {
      busy = false;
    }
  }
</script>

<Dialog bind:open title={t("moduleName.title")} lead={t("moduleName.lead")}>
  <form id="module-name" class="form" onsubmit={save} oninput={() => (error = "")}>
    <div class="form-row">
      <label class="field grow">
        <span>{t("newModule.name")}</span>
        <input class="input" bind:value={name} />
      </label>
      <label class="field short">
        <span>{t("newModule.short")}</span>
        <input class="input" bind:value={shortName} maxlength="8" title={t("newModule.shortHint")} />
      </label>
    </div>
    <label class="field">
      <span>{t("newModule.nameEn")}</span>
      <input class="input" bind:value={nameEn} placeholder={t("newModule.nameEnPlaceholder")} />
    </label>
    <p class="form-info">{t("newModule.nameEnHint")}</p>
    {#if error}<p class="form-error" role="alert">{error}</p>{/if}
  </form>
  {#snippet footer()}
    <button class="btn ghost" type="button" onclick={() => (open = false)}>{t("dialog.cancel")}</button>
    <button class="btn primary" type="submit" form="module-name" disabled={busy || !changed}>{t("moduleName.save")}</button>
  {/snippet}
</Dialog>
