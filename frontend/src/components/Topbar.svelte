<script>
  import Icon from "./Icon.svelte";
  import { t } from "../lib/i18n.svelte.js";
  import { app, setCurrentModule } from "../lib/state.svelte.js";
  import { guide } from "../lib/guide.svelte.js";
  import { history, undoOrRedo, undoLabel } from "../lib/undo.svelte.js";

  let open = $state(false);

  const modules = $derived(app.workspace.modules);
  const current = $derived(modules.find((m) => m.path === app.settings?.current_module) ?? null);

  function closeOnOutside(event) {
    if (open && !event.target.closest(".module-switch")) open = false;
  }
</script>

<svelte:window onclick={closeOnOutside} />

<header class="topbar">
  <div class="module-switch" class:open data-tour="module-switch">
    <button class="module-current" aria-haspopup="true" aria-expanded={open} onclick={() => (open = !open)}>
      {#if current}
        <span class="module-short">{current.short_name}</span><span>{current.name}</span>
      {:else}
        <span class="muted">{t("top.noModule")}</span>
      {/if}
      <Icon name="chevron" />
    </button>
    <div class="module-menu" role="menu">
      {#each modules as m}
        <button role="menuitem" class:on={m.path === current?.path} disabled={!m.exists}
          onclick={() => { open = false; setCurrentModule(m.path); }}><span class="module-short">{m.short_name}</span>{m.name}</button>
      {/each}
      <a role="menuitem" href="#/modules" class="all" onclick={() => (open = false)}>{t("top.allModules")}</a>
    </div>
  </div>
  {#if current}
    <span class="path"><Icon name="folder" />{current.path}</span>
  {/if}
  <div class="topbar-undo">
    <button class="icon-btn" disabled={!history.undo || history.busy} onclick={() => undoOrRedo("undo")}
      title={history.undo ? t("undo.button", { what: undoLabel(history.undo) }) : t("undo.nothing")} aria-label={t("undo.label")}><Icon name="undo" /></button>
    <button class="icon-btn" disabled={!history.redo || history.busy} onclick={() => undoOrRedo("redo")}
      title={history.redo ? t("redo.button", { what: undoLabel(history.redo) }) : t("redo.nothing")} aria-label={t("redo.label")}><Icon name="redo" /></button>
  </div>
  <button class="icon-btn topbar-help" title={t("help.button")} aria-label={t("help.button")} onclick={() => (guide.helpOpen = true)}><Icon name="help" /></button>
</header>
