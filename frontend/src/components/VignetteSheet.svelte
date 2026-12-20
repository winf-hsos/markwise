<script>
  import Icon from "./Icon.svelte";
  import Menu from "./Menu.svelte";
  import InlineText from "./InlineText.svelte";
  import TimePick from "./TimePick.svelte";
  import CodeDialog from "./CodeDialog.svelte";
  import ImageDialog from "./ImageDialog.svelte";
  import { CODE_LANGUAGES, detectLanguage } from "../lib/highlight.js";
  import { call } from "../lib/api.js";
  import { afterUndo } from "../lib/undo.svelte.js";
  import { ask } from "../lib/confirm.svelte.js";
  import { findingText, errorText, t, ui } from "../lib/i18n.svelte.js";
  import { setQuestionLanguage, sheet } from "../lib/sheet.svelte.js";
  import { showToast } from "../lib/state.svelte.js";

  // One vignette to read and change in place, like a question: its title, text, figures, code and reading time,
  // each saved the moment it changes, in the order the changes were made. `vignette` is what get_vignette gives and
  // follows every save. The page hears of the rest: `onchanged` once the changes pause, `ondeleted` after a
  // deletion, `onquestions` to show its questions in the question list, `onnew` to start a question for it, and
  // `onopenquestion(id)` to open one of them.
  let { vignette = $bindable(), saving = $bindable(0), onchanged, ondeleted, onquestions, onnew, onopenquestion } = $props();

  // A step back or forward may have changed the vignette: it is read again from its file.
  afterUndo(() => {
    const [pool, id] = [vignette?.pool, vignette?.id];
    if (!pool) return;
    call("get_vignette", pool, id).then((v) => vignette?.pool === pool && vignette?.id === id && (vignette = v)).catch(() => {});
  });

  const own = $derived(vignette.data);
  const languages = $derived(vignette.languages);
  const shown = $derived(languages.includes(sheet.lang) ? sheet.lang : languages.includes(ui.lang) ? ui.lang : languages[0]);
  const pick = (value) => (value && typeof value === "object" ? value[shown] ?? "" : value ?? "");
  const missing = $derived(languages.filter((l) => !String(own.text?.[l] ?? "").trim()));

  let queue = Promise.resolve();
  let later = null;
  function save(fields) {
    const { pool, id } = vignette;
    saving += 1;
    queue = queue.then(async () => {
      try {
        const same = vignette.pool === pool && vignette.id === id;
        const result = await call("save_vignette", pool, id, fields, same ? vignette.mtime_ns : null, false);
        if (vignette.pool === pool && vignette.id === id) vignette = result.vignette;
        if (result.changed) {
          showToast(t("edit.saved"));
          clearTimeout(later);
          later = setTimeout(() => onchanged?.(), 900);
        }
      } catch (err) {
        showToast(err.code === "conflict" ? t("sheet.conflict") : errorText(err));
        try {
          if (vignette.pool === pool && vignette.id === id) vignette = await call("get_vignette", pool, id);
        } catch {
          /* gone; the page notices when it reads the pools again */
        }
      } finally {
        saving -= 1;
      }
    });
  }
  const setText = (key, value) => save({ [key]: { [shown]: value } });

  // --- figures and code, as with a question ---------------------------------------------------------------------
  let codeOpen = $state(false);
  let imageOpen = $state(false);
  const perLanguage = $derived(Boolean(own.code) && typeof own.code === "object");
  const code = $derived(perLanguage ? own.code[shown] ?? "" : own.code ?? "");
  const saveCode = (text, language) => save({ code: perLanguage ? { [shown]: text } : text, code_language: language });
  const images = $derived(Array.isArray(own.images) ? own.images : own.image ? [own.image] : []);
  const columns = $derived(Number.isInteger(own.image_columns) ? own.image_columns : 1);
  const languageName = (id) => CODE_LANGUAGES.find(([key]) => key === id)?.[1];
  const codeLanguageName = $derived(languageName(own.code_language) ?? languageName(detectLanguage(code)) ?? t("attach.unknownLanguage"));
  const codeLines = $derived(code ? code.split("\n").length : 0);
  const addItems = $derived([
    { label: own.code ? t("attach.codeEdit") : t("attach.code"), icon: "code", onclick: () => (codeOpen = true) },
    { label: images.length ? t("attach.imageChange") : t("attach.image"), icon: "image", onclick: () => (imageOpen = true) },
  ]);

  const severityClass = { error: "red", warning: "warn", note: "" };
  const actions = $derived([
    { label: t("q.openFile"), icon: "upload", onclick: () => call("open_file", vignette.path).catch((err) => showToast(errorText(err))) },
    { label: t("vig.delete"), icon: "trash", disabled: vignette.questions.length > 0,
      hint: vignette.questions.length ? t("vig.deleteInUse") : "", onclick: remove },
  ]);
  async function remove() {
    if (!(await ask({ title: t("vig.delete"), message: t("vig.confirmDelete", { id: vignette.id }), action: t("vig.delete"), danger: true }))) return;
    try {
      await call("delete_vignette", vignette.pool, vignette.id);
      showToast(t("vig.deleted"));
      ondeleted?.();
    } catch (err) {
      showToast(errorText(err));
    }
  }
</script>

<article class="preview vignette-sheet">
  <header class="preview-head">
    <div class="preview-title">
      <span class="qid">{vignette.id}</span>
      <span class="tag">{t("vig.label")}</span>
      <TimePick seconds={own.time_seconds ?? null} title={vignette.id} note={t("vig.timeNote")} align="left"
        onchoose={(time_seconds) => save({ time_seconds })} />
    </div>
    <div class="preview-tools">
      {#if languages.length > 1}
        <div class="seg seg-small" role="group">
          {#each languages as code}
            <button class:on={shown === code} onclick={() => setQuestionLanguage(code)}
              title={missing.includes(code) ? t("edit.missingIn", { lang: code.toUpperCase() }) : null}>{code.toUpperCase()}{#if missing.includes(code)}<i class="dot warn-dot"></i>{/if}</button>
          {/each}
        </div>
      {/if}
      <Menu label={t("life.more")} items={actions} />
    </div>
  </header>

  {#if vignette.released.length}
    <p class="form-info vignette-released">{t("vig.releasedNote", { ids: vignette.released.join(", ") })}</p>
  {/if}

  <InlineText class="vignette-title" value={pick(own.title)} placeholder={t("vig.title")} label={t("vig.title")} onsave={(v) => setText("title", v)} />
  <InlineText class="stem" value={pick(own.text)} placeholder={t("vig.text")} label={t("vig.text")} onsave={(v) => setText("text", v)} />
  {#if vignette.figures?.length}
    <div class="figures" style="--columns: {vignette.figures.length > 1 ? vignette.image_columns ?? 1 : 1}">
      {#each vignette.figures as f (f.name)}
        <figure class="figure">{#if f.data}<img src={f.data} alt={t("q.image")} />{:else}<span class="missing-figure">{f.name}</span>{/if}</figure>
      {/each}
    </div>
  {/if}
  {#if code}<InlineText code value={code} language={own.code_language} label={t("sheet.code")} onsave={(v) => saveCode(v, own.code_language ?? "")} />{/if}

  <div class="attachments">
    {#if own.code}
      <div class="attachment-card">
        <span class="attachment-icon"><Icon name="code" /></span>
        <span class="attachment-text"><b>{t("attach.code")}</b><span>{codeLanguageName} · {t(codeLines === 1 ? "attach.line" : "attach.lines", { n: codeLines })}</span></span>
        <button type="button" class="icon-btn" title={t("attach.codeEdit")} aria-label={t("attach.codeEdit")} onclick={() => (codeOpen = true)}><Icon name="edit" /></button>
        <button type="button" class="icon-btn danger" title={t("attach.removeCode")} aria-label={t("attach.removeCode")} onclick={() => save({ code: "", code_language: "" })}><Icon name="trash" /></button>
      </div>
    {/if}
    {#if images.length}
      <div class="attachment-card">
        <span class="attachment-thumbs">
          {#each (vignette.figures ?? []).slice(0, 3) as f (f.name)}
            <span class="attachment-icon">{#if f.data}<img src={f.data} alt="" />{:else}<Icon name="image" />{/if}</span>
          {/each}
        </span>
        <span class="attachment-text"><b>{images.length === 1 ? t("edit.image") : t("attach.figures", { n: images.length })}</b><span>{images.join(", ")}</span></span>
        <button type="button" class="icon-btn" title={t("attach.imageChange")} aria-label={t("attach.imageChange")} onclick={() => (imageOpen = true)}><Icon name="edit" /></button>
        <button type="button" class="icon-btn danger" title={t("attach.removeImages")} aria-label={t("attach.removeImages")} onclick={() => save({ images: [], image_columns: 1 })}><Icon name="trash" /></button>
      </div>
    {/if}
    <Menu buttonLabel={t("sheet.attach")} items={addItems} align="left" />
  </div>

  <section class="preview-section">
    <div class="concept-head-row">
      <h4 class="sub">{t(vignette.questions.length === 1 ? "vig.questionsOne" : "vig.questions", { n: vignette.questions.length })}</h4>
      <span class="spacer"></span>
      <button class="btn" onclick={() => onquestions?.()} disabled={!vignette.questions.length}><Icon name="questions" />{t("concepts.showQuestions")}</button>
      <button class="btn" onclick={() => onnew?.()}><Icon name="plus" />{t("q.new")}</button>
    </div>
    {#if vignette.questions.length}
      <ul class="vignette-questions">
        {#each vignette.questions as q (q.id)}
          <li><button class="link-btn" onclick={() => onopenquestion?.(q.id)}><span class="qid">{q.id}</span>
            <span class="muted">{q.stems?.[shown] || q.stem}</span></button>
            {#if q.status === "released" || q.status === "piloted"}<span class="status-mark" title={t("status.released")}><Icon name="check" /></span>{/if}</li>
        {/each}
      </ul>
    {:else}
      <p class="muted">{t("vig.noQuestions")}</p>
    {/if}
  </section>

  <section class="preview-section">
    <h4 class="sub">{t("q.findings")}</h4>
    {#if vignette.findings.length === 0}
      <p class="check-ok"><Icon name="check" />{t("q.noFindings")}</p>
    {:else}
      <ul class="findings">
        {#each vignette.findings as f}
          <li><span class="tag {severityClass[f.severity]}">{t(`sev.${f.severity}`)}</span>{findingText(f)}</li>
        {/each}
      </ul>
    {/if}
  </section>

  <section class="preview-section">
    <dl class="meta">
      {#if own.created_by || own.created_at}<dt>{t("q.meta.created")}</dt><dd>{t("q.by", { name: own.created_by || "–", date: own.created_at ?? "" })}</dd>{/if}
      <dt>{t("q.meta.pool")}</dt><dd>{vignette.pool_name}</dd>
      <dt>{t("q.meta.file")}</dt><dd class="small">{vignette.path}</dd>
    </dl>
  </section>
</article>

<CodeDialog bind:open={codeOpen} {code} language={own.code_language ?? ""} onapply={saveCode} />
<ImageDialog bind:open={imageOpen} pool={vignette.pool} current={images} {columns}
  onapply={(chosen, cols) => save({ images: chosen.map((f) => f.name), image_columns: cols })} />
