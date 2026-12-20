<script>
  import { tick, untrack } from "svelte";
  import Icon from "../components/Icon.svelte";
  import { afterUndo } from "../lib/undo.svelte.js";
  import Dialog from "../components/Dialog.svelte";
  import Menu from "../components/Menu.svelte";
  import { call } from "../lib/api.js";
  import { ask } from "../lib/confirm.svelte.js";
  import { errorText, t } from "../lib/i18n.svelte.js";
  import { app, pending, showToast } from "../lib/state.svelte.js";
  import { recall, remember } from "../lib/viewstate.svelte.js";
  import { refreshQuestions } from "../lib/questions.svelte.js";

  // The figures of the module's pools in one place: which questions and vignettes show each of them, and adding,
  // renaming, replacing and deleting them. Renaming carries every reference along; deleting needs a figure nothing
  // shows. Frozen exams keep copies of their figures and are not touched.
  const modulePath = $derived(app.settings?.current_module || "");
  const module = $derived(app.workspace.modules.find((m) => m.path === modulePath) ?? null);

  let pools = $state([]);
  let figures = $state([]);
  let loading = $state(false);
  let loaded = $state(false);
  let error = $state("");
  let search = $state("");
  let poolFilter = $state("");
  let show = $state("all"); // all | unused | missing
  let selected = $state(null); // { pool, name }
  let gridPane = $state(null);
  let restoredFor = $state("");
  let busy = $state(false);

  let addOpen = $state(false);
  let addPool = $state("");
  let addPath = $state("");
  let addError = $state("");
  let renameOpen = $state(false);
  let newName = $state("");
  let renameError = $state("");

  afterUndo(() => load()); // a step back or forward may have changed what this shows

  async function load() {
    if (!modulePath) return;
    loading = true;
    try {
      const answer = await call("list_figures", modulePath);
      pools = answer.pools;
      figures = answer.figures;
      error = "";
      loaded = true;
    } catch (err) {
      error = errorText(err);
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    modulePath;
    untrack(async () => {
      const kept = recall("images", modulePath);
      search = kept.search ?? "";
      poolFilter = kept.poolFilter ?? "";
      show = kept.show ?? "all";
      selected = kept.selected ?? null;
      restoredFor = "";
      loaded = false;
      figures = [];
      await load();
      await tick();
      if (gridPane && kept.scroll) gridPane.scrollTop = kept.scroll;
      restoredFor = modulePath;
    });
  });
  $effect(() => {
    const state = { search, poolFilter, show, selected: $state.snapshot(selected) };
    if (restoredFor === modulePath) untrack(() => remember("images", modulePath, state));
  });

  const words = $derived(search.toLowerCase().split(/\s+/).filter(Boolean));
  const shown = $derived(
    figures.filter(
      (f) =>
        (!poolFilter || f.pool === poolFilter) &&
        (show === "all" || (show === "unused" && !f.missing && !f.used_by.length) || (show === "missing" && f.missing)) &&
        words.every((w) => f.name.includes(w) || f.used_by.some((u) => u.id.toLowerCase().includes(w))),
    ),
  );
  const counts = $derived({
    unused: figures.filter((f) => !f.missing && !f.used_by.length).length,
    missing: figures.filter((f) => f.missing).length,
  });
  const current = $derived(selected ? (figures.find((f) => f.pool === selected.pool && f.name === selected.name) ?? null) : null);
  const several = $derived(pools.length > 1);

  function sizeText(f) {
    const kb = f.bytes / 1024;
    const size = kb >= 1024 ? `${(kb / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(kb))} KB`;
    return f.width ? `${f.width} × ${f.height} px · ${size}` : size;
  }

  // Changing a figure changes question files too: the question list reads them again.
  async function changed(next) {
    await load();
    if (next) selected = next;
    refreshQuestions(modulePath);
  }

  async function pickFile() {
    return await call("pick_file", "", "image");
  }

  function openAdd() {
    addPool = poolFilter || current?.pool || pools[0]?.path || "";
    addPath = "";
    addError = "";
    addOpen = true;
  }
  async function add(source) {
    if (!source) return;
    busy = true;
    addError = "";
    try {
      const made = await call("add_image", addPool, source);
      addOpen = false;
      search = "";
      show = "all";
      await changed({ pool: addPool, name: made.name });
      showToast(t("img.added", { name: made.name }));
    } catch (err) {
      addError = errorText(err);
    } finally {
      busy = false;
    }
  }
  async function browseAdd() {
    const picked = await pickFile();
    if (picked) await add(picked);
  }

  function openRename() {
    newName = current.name;
    renameError = "";
    renameOpen = true;
  }
  async function rename(event) {
    event.preventDefault();
    busy = true;
    try {
      const done = await call("rename_image", current.pool, current.name, newName);
      renameOpen = false;
      await changed({ pool: current.pool, name: done.name });
      showToast(t(done.changed.length === 1 ? "img.renamedOne" : "img.renamed", { name: done.name, n: done.changed.length }));
    } catch (err) {
      renameError = errorText(err);
    } finally {
      busy = false;
    }
  }

  async function replace() {
    const f = current;
    if (f.released.length && !(await ask({ title: t("img.replace"), message: t("img.replaceReleased", { ids: f.released.join(", ") }), action: t("img.replace") }))) return;
    const picked = app.info?.dialogs ? await pickFile() : null;
    if (!picked) return;
    try {
      await call("replace_image", f.pool, f.name, picked);
      await changed();
      showToast(t("img.replaced", { name: f.name }));
    } catch (err) {
      showToast(errorText(err));
    }
  }

  async function remove() {
    const f = current;
    if (!(await ask({ title: t("img.delete"), message: t("img.confirmDelete", { name: f.name }), action: t("img.delete"), danger: true }))) return;
    try {
      await call("delete_image", f.pool, f.name);
      selected = null;
      await changed();
      showToast(t("img.deleted", { name: f.name }));
    } catch (err) {
      showToast(errorText(err));
    }
  }

  const actions = $derived(
    current && !current.missing
      ? [
          { label: t("img.rename"), icon: "edit", onclick: openRename },
          ...(app.info?.dialogs ? [{ label: t("img.replace"), icon: "upload", onclick: replace }] : []),
          { label: t("img.delete"), icon: "trash", disabled: current.used_by.length > 0,
            hint: current.used_by.length ? t("img.deleteInUse") : "", onclick: remove },
        ]
      : [],
  );

  // Hand-overs: a question opens on the Questions page, a vignette on the Vignettes page.
  function openUser(f, u) {
    if (u.kind === "vignette") {
      pending.vignette = { pool: f.pool, id: u.id };
      location.hash = "#/vignettes";
    } else {
      pending.questionsFilter = { search: u.id };
      pending.openQuestion = { pool: f.pool, id: u.id };
      location.hash = "#/questions";
    }
  }
</script>

<div class="page page-wide">
  <div class="page-head">
    <div>
      <h1>{t("img.pageTitle")}</h1>
      <p>{t("img.pageLead")}</p>
    </div>
    {#if module && pools.length}
      <div class="actions">
        <button class="btn" onclick={load} disabled={loading}><Icon name="refresh" />{t("q.reload")}</button>
        <button class="btn primary" data-tour="img-add" onclick={openAdd}><Icon name="plus" />{t("img.add")}</button>
      </div>
    {/if}
  </div>

  {#if !module}
    <div class="empty">
      <div class="mark"><Icon name="image" /></div>
      <h2>{t("q.noModule.title")}</h2>
      <p>{t("q.noModule.text")}</p>
      <div class="actions"><a class="btn primary" href="#/modules"><Icon name="modules" />{t("q.toModules")}</a></div>
    </div>
  {:else if error && !loaded}
    <p class="form-error">{error}</p>
  {:else}
    <div class="q-tools concept-tools">
      <div class="search" data-tour="img-search">
        <Icon name="search" />
        <input class="input" type="search" bind:value={search} placeholder={t("img.search")} aria-label={t("img.search")} />
      </div>
      {#if several}
        <select class="select" bind:value={poolFilter} aria-label={t("q.meta.pool")}>
          <option value="">{t("q.all.pools")}</option>
          {#each pools as p}<option value={p.path}>{p.name}</option>{/each}
        </select>
      {/if}
      <div class="seg seg-small" role="group" aria-label={t("img.show")} data-tour="img-filter">
        <button class:on={show === "all"} onclick={() => (show = "all")}>{t("img.all")}</button>
        <button class:on={show === "unused"} onclick={() => (show = "unused")}>{t("img.unused")} ({counts.unused})</button>
        {#if counts.missing || show === "missing"}
          <button class:on={show === "missing"} onclick={() => (show = "missing")}>{t("img.missing")} ({counts.missing})</button>
        {/if}
      </div>
      <span class="q-count">{t("img.count", { shown: shown.length, total: figures.length })}</span>
    </div>
    <div class="q-split image-split">
      <div class="q-list-pane image-pane" bind:this={gridPane} data-tour="img-grid"
        onscroll={() => remember("images", modulePath, { scroll: gridPane.scrollTop })}>
        {#if loading && !loaded}<p class="muted pad">{t("loading")}</p>
        {:else if !figures.length}<p class="muted pad">{t("img.none")}</p>
        {:else if !shown.length}<p class="muted pad">{t("q.noMatch")}</p>{/if}
        <div class="image-grid page-grid" role="listbox" aria-label={t("img.pageTitle")}>
          {#each shown as f (f.pool + f.name)}
            <button type="button" class="image-tile" class:on={current === f} class:missing={f.missing} role="option" aria-selected={current === f}
              onclick={() => (selected = { pool: f.pool, name: f.name })}>
              <span class="image-thumb">
                {#if f.data}<img src={f.data} alt="" />{:else}<Icon name="warn" />{/if}
                <span class="image-uses" class:none={!f.used_by.length} title={t("img.usedBy", { n: f.used_by.length })}>{f.used_by.length}</span>
              </span>
              <span class="image-name">{f.name}</span>
              {#if several && !poolFilter}<span class="image-pool">{f.pool_name}</span>{/if}
            </button>
          {/each}
        </div>
      </div>
      <div class="q-preview-pane" data-tour="img-sheet">
        {#if current}
          <article class="preview image-sheet">
            <header class="preview-head">
              <div class="preview-title">
                <span class="qid">{current.name}</span>
                {#if current.missing}<span class="tag red"><i class="dot"></i>{t("img.noFile")}</span>
                {:else}<span class="tag">{current.files.join(" · ")}</span>{/if}
              </div>
              <div class="preview-tools">
                {#if actions.length}<Menu label={t("life.more")} items={actions} />{/if}
              </div>
            </header>

            {#if current.missing}
              <p class="form-error">{t("img.missingNote")}</p>
            {:else}
              {#if current.released.length}
                <p class="form-info">{t("img.releasedNote", { ids: current.released.join(", ") })}</p>
              {/if}
              <figure class="figure image-large"><img src={current.data} alt={current.name} /></figure>
              <div class="image-actions">
                <button class="btn" onclick={openRename}><Icon name="edit" />{t("img.rename")}</button>
                {#if app.info?.dialogs}<button class="btn" onclick={replace}><Icon name="upload" />{t("img.replace")}</button>{/if}
                {#if !current.used_by.length}<button class="btn danger" onclick={remove}><Icon name="trash" />{t("img.delete")}</button>{/if}
              </div>
            {/if}

            <section class="preview-section">
              <h4 class="sub">{current.used_by.length ? t(current.used_by.length === 1 ? "img.usedByOne" : "img.usedBy", { n: current.used_by.length }) : t("img.notUsed")}</h4>
              {#if current.used_by.length}
                <ul class="vignette-questions">
                  {#each current.used_by as u (u.kind + u.id)}
                    <li><button class="link-btn" onclick={() => openUser(current, u)}><span class="qid">{u.id}</span>
                      <span class="muted">{u.kind === "vignette" ? t("vig.label") : t("img.question")}</span></button>
                      {#if u.status === "released" || u.status === "piloted"}<span class="status-mark" title={t("status.released")}><Icon name="check" /></span>{/if}</li>
                  {/each}
                </ul>
              {:else}
                <p class="muted">{t("img.notUsedNote")}</p>
              {/if}
            </section>

            {#if !current.missing}
              <section class="preview-section">
                <dl class="meta">
                  <dt>{t("img.size")}</dt><dd>{sizeText(current)}</dd>
                  <dt>{t("q.meta.pool")}</dt><dd>{current.pool_name}</dd>
                  <dt>{t("q.meta.file")}</dt><dd class="small">{current.pool}\images\{current.files[0]}</dd>
                </dl>
              </section>
            {/if}
          </article>
        {:else}
          <div class="empty quiet"><p>{t("img.select")}</p></div>
        {/if}
      </div>
    </div>
  {/if}
</div>

<Dialog bind:open={addOpen} title={t("img.add")} lead={t("img.addLead")}>
  <div class="form">
    {#if several}
      <label class="field">
        <span>{t("newQ.pool")}</span>
        <select class="select" bind:value={addPool}>
          {#each pools as p}<option value={p.path}>{p.name}</option>{/each}
        </select>
      </label>
    {/if}
    <div class="image-add">
      {#if app.info?.dialogs}
        <button type="button" class="btn primary" onclick={browseAdd} disabled={busy || !addPool}><Icon name="upload" />{t("attach.imageFromFile")}</button>
      {:else}
        <input class="input" bind:value={addPath} placeholder={t("attach.imagePath")} aria-label={t("attach.imagePath")} />
        <button type="button" class="btn primary" onclick={() => add(addPath.trim())} disabled={busy || !addPath.trim() || !addPool}>{t("attach.imageAdd")}</button>
      {/if}
      <small class="hint">{t("attach.imageHint")}</small>
    </div>
    {#if addError}<p class="form-error" role="alert">{addError}</p>{/if}
  </div>
  {#snippet footer()}
    <button class="btn ghost" type="button" onclick={() => (addOpen = false)}>{t("dialog.cancel")}</button>
  {/snippet}
</Dialog>

<Dialog bind:open={renameOpen} title={t("img.rename")} lead={current?.used_by.length ? t("img.renameLead", { n: current.used_by.length }) : t("img.renameLeadUnused")}>
  <form id="rename-image" class="form" onsubmit={rename} oninput={() => (renameError = "")}>
    <label class="field">
      <span>{t("img.name")}</span>
      <input class="input" bind:value={newName} />
      <small class="hint">{t("img.nameHint")}</small>
    </label>
    {#if renameError}<p class="form-error" role="alert">{renameError}</p>{/if}
  </form>
  {#snippet footer()}
    <button class="btn ghost" type="button" onclick={() => (renameOpen = false)}>{t("dialog.cancel")}</button>
    <button class="btn primary" type="submit" form="rename-image" disabled={busy || !newName.trim() || newName === current?.name}>{t("img.rename")}</button>
  {/snippet}
</Dialog>
