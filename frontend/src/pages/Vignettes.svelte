<script>
  import { tick, untrack } from "svelte";
  import Icon from "../components/Icon.svelte";
  import Dialog from "../components/Dialog.svelte";
  import VignetteSheet from "../components/VignetteSheet.svelte";
  import { call } from "../lib/api.js";
  import { errorText, t, ui } from "../lib/i18n.svelte.js";
  import { sheet } from "../lib/sheet.svelte.js";
  import { app, pending, showToast } from "../lib/state.svelte.js";
  import { recall, remember } from "../lib/viewstate.svelte.js";
  import { ensureQuestions, questionsOf, refreshQuestions } from "../lib/questions.svelte.js";

  // Vignettes: a situation, a case or a scenario that several questions refer to. On the left the vignettes of the
  // module's pools, on the right the one chosen, changed in place like a question.
  const modulePath = $derived(app.settings?.current_module || "");
  const module = $derived(app.workspace.modules.find((m) => m.path === modulePath) ?? null);
  const store = $derived(questionsOf(modulePath));
  const pools = $derived(store.pools.filter((p) => p.exists));
  const vignettes = $derived(store.vignettes ?? []);
  const error = $derived(store.error && !store.loaded ? errorText(store.error) : "");

  let search = $state("");
  let poolFilter = $state("");
  let selected = $state(null); // { pool, id }
  let detail = $state(null);
  let saving = $state(0);
  let listPane = $state(null);
  let restoredFor = $state("");
  let newOpen = $state(false);
  let added = $state({ pool: "", title: "" });
  let addError = $state("");

  $effect(() => {
    modulePath;
    untrack(async () => {
      const kept = recall("vignettes", modulePath);
      search = kept.search ?? "";
      poolFilter = kept.poolFilter ?? "";
      selected = kept.selected ?? null;
      detail = null;
      restoredFor = "";
      await ensureQuestions(modulePath);
      takePending();
      if (selected) await show(selected);
      await tick();
      if (listPane && kept.scroll) listPane.scrollTop = kept.scroll;
      restoredFor = modulePath;
    });
  });
  $effect(() => {
    const state = { search, poolFilter, selected: $state.snapshot(selected) };
    if (restoredFor === modulePath) untrack(() => remember("vignettes", modulePath, state));
  });
  // Another page (a question's vignette) may send the person here for one vignette.
  function takePending() {
    if (!pending.vignette) return false;
    selected = pending.vignette;
    pending.vignette = null;
    search = "";
    poolFilter = "";
    return true;
  }
  $effect(() => {
    if (!pending.vignette) return;
    untrack(() => {
      if (restoredFor === modulePath && takePending()) show(selected);
    });
  });
  // The pools were read again: the selection follows.
  $effect(() => {
    store.version;
    untrack(() => {
      if (!selected || !store.loaded || saving) return;
      if (!vignettes.some((v) => v.pool === selected.pool && v.id === selected.id)) {
        selected = null;
        detail = null;
      }
    });
  });

  const lang = $derived(sheet.lang || ui.lang);
  const words = $derived(search.toLowerCase().split(/\s+/).filter(Boolean));
  const shown = $derived(vignettes.filter((v) => (!poolFilter || v.pool === poolFilter) && words.every((w) => v.search.includes(w))));
  const current = $derived(selected ? (shown.find((v) => v.pool === selected.pool && v.id === selected.id) ?? null) : null);
  const titleOf = (v) => v.titles?.[lang] || v.title;

  async function show(v) {
    selected = { pool: v.pool, id: v.id };
    try {
      detail = await call("get_vignette", v.pool, v.id);
    } catch (err) {
      detail = null;
      showToast(errorText(err));
    }
  }
  const load = () => refreshQuestions(modulePath);

  function openNew() {
    added = { pool: poolFilter || current?.pool || pools[0]?.path || "", title: "" };
    addError = "";
    newOpen = true;
  }
  async function add(event) {
    event.preventDefault();
    try {
      const made = await call("create_vignette", added.pool, added.title, lang);
      newOpen = false;
      search = "";
      selected = { pool: made.pool, id: made.id };
      detail = made;
      await load();
      showToast(t("vig.created", { id: made.id }));
    } catch (err) {
      addError = errorText(err);
    }
  }

  // Hand-overs to the Questions page: its list for this vignette, a new question for it, or one of its questions.
  function showQuestions() {
    pending.questionsFilter = { pool: detail.pool, vignette: [detail.id] };
    location.hash = "#/questions";
  }
  function newQuestion() {
    pending.newQuestion = { pool: detail.pool, vignette: detail.id };
    location.hash = "#/questions";
  }
  function openQuestion(id) {
    pending.questionsFilter = { search: id };
    pending.openQuestion = { pool: detail.pool, id };
    location.hash = "#/questions";
  }
</script>

<div class="page page-wide">
  <div class="page-head">
    <div>
      <h1>{t("vig.pageTitle")}</h1>
      <p>{t("vig.pageLead")}</p>
    </div>
    {#if module && pools.length}
      <div class="actions">
        <button class="btn" onclick={load} disabled={store.loading}><Icon name="refresh" />{t("q.reload")}</button>
        <button class="btn primary" data-tour="vig-new" onclick={openNew}><Icon name="plus" />{t("vig.new")}</button>
      </div>
    {/if}
  </div>

  {#if !module}
    <div class="empty">
      <div class="mark"><Icon name="vignette" /></div>
      <h2>{t("q.noModule.title")}</h2>
      <p>{t("q.noModule.text")}</p>
      <div class="actions"><a class="btn primary" href="#/modules"><Icon name="modules" />{t("q.toModules")}</a></div>
    </div>
  {:else if error}
    <p class="form-error">{error}</p>
  {:else}
    <div class="q-tools concept-tools">
      <div class="search" data-tour="vig-search">
        <Icon name="search" />
        <input class="input" type="search" bind:value={search} placeholder={t("vig.search")} aria-label={t("vig.search")} />
      </div>
      {#if pools.length > 1}
        <select class="select" bind:value={poolFilter} aria-label={t("q.meta.pool")}>
          <option value="">{t("q.all.pools")}</option>
          {#each pools as p}<option value={p.path}>{p.name}</option>{/each}
        </select>
      {/if}
      <span class="q-count">{t("vig.count", { shown: shown.length, total: vignettes.length })}</span>
    </div>
    <div class="q-split">
      <div class="q-list-pane" role="listbox" aria-label={t("vig.pageTitle")} bind:this={listPane} data-tour="vig-list"
        onscroll={() => remember("vignettes", modulePath, { scroll: listPane.scrollTop })}>
        {#if store.loading && !store.loaded}<p class="muted pad">{t("loading")}</p>
        {:else if !vignettes.length}<p class="muted pad">{t("vig.none")}</p>
        {:else if !shown.length}<p class="muted pad">{t("q.noMatch")}</p>{/if}
        {#each shown as v (v.pool + v.id)}
          <button class="q-row concept-row" class:on={current === v} role="option" aria-selected={current === v} onclick={() => show(v)}>
            <span class="q-row-head">
              <span class="concept-name">{titleOf(v) || v.id}</span>
              {#if v.errors}<span class="tag red"><i class="dot"></i>{v.errors} {t("sev.error")}</span>
              {:else if v.warnings}<span class="tag warn"><i class="dot"></i>{t("sev.warning")}</span>{/if}
              <span class="count" title={t(v.questions.length === 1 ? "vig.questionsOne" : "vig.questions", { n: v.questions.length })}>{v.questions.length}</span>
            </span>
            <span class="q-stem">{v.unreadable ? t("q.unreadable") : v.text}</span>
            <span class="q-concept">{v.id}{#if pools.length > 1 && !poolFilter} · {v.pool_name}{/if}</span>
          </button>
        {/each}
      </div>
      <div class="q-preview-pane" data-tour="vig-sheet">
        {#if detail && current}
          {#if saving}<div class="sheet-nav"><span class="hint">{t("sheet.saving")}</span></div>{/if}
          <VignetteSheet bind:vignette={detail} bind:saving onchanged={load}
            ondeleted={() => { selected = null; detail = null; load(); }}
            onquestions={showQuestions} onnew={newQuestion} onopenquestion={openQuestion} />
        {:else}
          <div class="empty quiet"><p>{t("vig.select")}</p></div>
        {/if}
      </div>
    </div>
  {/if}
</div>

<Dialog bind:open={newOpen} title={t("vig.new")} lead={t("vig.newLead")}>
  <form id="new-vignette" class="form" onsubmit={add} oninput={() => (addError = "")}>
    {#if pools.length > 1}
      <label class="field">
        <span>{t("newQ.pool")}</span>
        <select class="select" bind:value={added.pool}>
          {#each pools as p}<option value={p.path}>{p.name}</option>{/each}
        </select>
      </label>
    {/if}
    <label class="field">
      <span>{t("vig.title")}</span>
      <input class="input" bind:value={added.title} placeholder={t("vig.titlePlaceholder")} />
    </label>
    {#if addError}<p class="form-error" role="alert">{addError}</p>{/if}
  </form>
  {#snippet footer()}
    <button class="btn ghost" type="button" onclick={() => (newOpen = false)}>{t("dialog.cancel")}</button>
    <button class="btn primary" type="submit" form="new-vignette" disabled={!added.pool}>{t("vig.create")}</button>
  {/snippet}
</Dialog>
