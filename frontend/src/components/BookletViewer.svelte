<script>
  import { tick, untrack } from "svelte";
  import Icon from "./Icon.svelte";
  import { call } from "../lib/api.js";
  import { errorText, t, tn } from "../lib/i18n.svelte.js";
  import { showToast } from "../lib/state.svelte.js";
  import { afterUndo } from "../lib/undo.svelte.js";

  // Looking through the booklets as they were read: each page straightened and upright, with what the scan read
  // drawn on it (which can be hidden), the corrections by whose mark they are about, and the choice questions with
  // nothing ticked. A click on a student's answer box corrects it, as a decision like any other. `summary` is the
  // scan summary; `ondecided` gets the summary after a correction; `jump` asks to show a booklet page, and `seq`
  // tells a new jump from an old one.
  let { exam, summary, ondecided, jump = null } = $props();

  afterUndo(() => { if (chosen) open(chosen, true); }); // a correction taken back with Ctrl+Z

  const CATEGORIES = ["student_mark", "student_number", "examiner_missing", "examiner_unclear", "checked"];
  let show = $state("all"); // all, corrections, open, unanswered
  let categories = $state([...CATEGORIES]);
  let marks = $state(true); // what was read, drawn on the pages
  let chosen = $state(null);
  let view = $state(null);
  let images = $state({});
  let loading = $state(false);
  let flash = $state(null); // the box or question to point at after a jump
  let pagesEl = $state(null);

  const casesOf = (bk) => (summary?.cases ?? []).filter((c) => c.booklet === bk);
  const corrections = (bk) => casesOf(bk).filter((c) => categories.includes(c.category));
  const counts = $derived(Object.fromEntries(CATEGORIES.map((k) => [k, (summary?.cases ?? []).filter((c) => c.category === k).length])));

  const booklets = $derived((summary?.booklets ?? []).filter((b) => {
    if (show === "corrections") return corrections(b.booklet).length > 0;
    if (show === "open") return b.open > 0;
    if (show === "unanswered") return b.unanswered.length > 0;
    return true;
  }));

  // what to list for the chosen booklet under the filter, each with the page and box it points at
  const findings = $derived.by(() => {
    if (!chosen || show === "all") return [];
    if (show === "unanswered") {
      return (summary?.booklets.find((b) => b.booklet === chosen)?.unanswered ?? []).map((u) => ({
        key: `u${u.question}`, page: u.page, question: u.question, text: t("bv.noTick", { n: u.question }) }));
    }
    const list = show === "open" ? casesOf(chosen).filter((c) => !c.decided) : corrections(chosen);
    return list.map((c) => ({ key: c.key, page: c.page, case: c.key, text: caseText(c), decided: c.decided }));
  });

  function caseText(c) {
    const what = t(`bv.cat.${c.category}`);
    if (c.kind === "student") return what;
    if (c.kind === "label") return `${what} · ${t("bv.question", { n: c.question })} ${c.option})`;
    if (c.kind === "points") return `${what} · ${t("bv.question", { n: c.question })}`;
    return `${what} · ${t("bv.question", { n: c.question })} ${c.option}`;
  }

  $effect(() => {
    // keep a booklet chosen that the filter shows
    if (!booklets.length) return;
    const first = booklets[0].booklet;
    untrack(() => {
      if (!chosen || !booklets.some((b) => b.booklet === chosen)) open(first);
    });
  });

  $effect(() => {
    const j = jump;
    if (!j) return;
    untrack(() => {
      show = "all";
      open(j.booklet).then(() => goTo({ page: j.page, case: j.key }));
    });
  });

  async function open(bk, keepImages = false) {
    if (chosen !== bk) {
      chosen = bk;
      view = null;
      if (!keepImages) images = {};
    }
    loading = true;
    try {
      const v = await call("booklet_view", exam.path, bk);
      if (chosen !== bk) return;
      view = v;
      loadImages(bk, v);
    } catch (err) {
      showToast(errorText(err));
    } finally {
      loading = false;
    }
  }

  // one page after the other, since a page read before the images were kept is read again from its PDF
  async function loadImages(bk, v) {
    for (const p of v.pages) {
      if (p.missing || images[`${bk}-${p.page}`]) continue;
      try {
        const url = await call("scan_page", exam.path, bk, p.page);
        if (chosen !== bk) return;
        images = { ...images, [`${bk}-${p.page}`]: url };
      } catch (err) {
        images = { ...images, [`${bk}-${p.page}`]: "" };
        showToast(errorText(err));
      }
    }
  }

  async function goTo(f) {
    flash = f.case ?? (f.question ? `q${f.question}` : null);
    await tick();
    pagesEl?.querySelector(`[data-page="${f.page}"]`)?.scrollIntoView({ block: "start", behavior: "smooth" });
    setTimeout(() => {
      const el = pagesEl?.querySelector(".bv-box.flash");
      el?.scrollIntoView({ block: "center", behavior: "smooth" });
    }, 350);
  }

  function boxClass(b) {
    const out = [`k-${b.kind}`, `s-${b.state}`];
    if (b.category) out.push(`c-${b.category}`);
    if (b.unanswered) out.push("unanswered");
    if (b.category && !categories.includes(b.category) && show === "corrections") out.push("dim");
    if (flash && (b.case === flash || `q${b.question}` === flash && b.unanswered)) out.push("flash");
    return out.join(" ");
  }

  function boxTitle(b) {
    const state = (s) => t(`bv.state.${s}`);
    const head = b.kind === "student" ? t("bv.studentDigit", { position: (b.digit_position ?? 0) + 1, digit: b.digit })
      : b.kind === "answer" ? `${t("bv.question", { n: b.question })} ${b.option}`
      : b.kind === "points" ? `${t("bv.question", { n: b.question })} · ${t("bv.points", { value: b.option === "h" ? "½" : b.option })}`
      : `${t("bv.question", { n: b.question })} ${String(b.option).replace(":", ") ")}`;
    let text = `${head} · ${t("bv.read")}: ${state(b.read)}`;
    if (b.kind === "answer" && b.state !== b.read && b.state !== "open") text += ` · ${t("bv.counts")}: ${state(b.state)}`;
    if (b.category) text += ` · ${t(`bv.cat.${b.category}`)}${b.decided ? "" : ` (${t("bv.openCase")})`}`;
    if (b.kind === "answer") text += ` · ${t("bv.clickToCorrect")}`;
    return text;
  }

  async function correct(b) {
    if (b.kind !== "answer") return;
    const to = b.state === "ticked" ? "empty" : "ticked";
    // back to what the scan read: the correction is taken back rather than noted twice
    const value = b.category === "checked" && to === b.read ? null : to;
    try {
      const s = await call("decide_case", exam.path, `${chosen}/${b.id}`, value);
      ondecided?.(s);
      await open(chosen, true);
    } catch (err) {
      showToast(errorText(err));
    }
  }

  const pct = (v, total) => `${(100 * v) / total}%`;
</script>

<div class="bv">
  <aside class="bv-side" data-tour="scans-filter">
    <label class="field"><span>{t("bv.show")}</span>
      <select class="select" bind:value={show}>
        <option value="all">{t("bv.show.all")}</option>
        <option value="corrections">{t("bv.show.corrections")}</option>
        <option value="open">{t("bv.show.open")}</option>
        <option value="unanswered">{t("bv.show.unanswered")}</option>
      </select>
    </label>
    {#if show === "corrections"}
      <div class="bv-cats">
        {#each CATEGORIES as k (k)}
          <label class="check-line"><input type="checkbox" value={k} bind:group={categories} />
            <span class="bv-swatch c-{k}"></span>{t(`bv.cat.${k}`)}<span class="muted">{counts[k]}</span></label>
        {/each}
      </div>
    {:else if show === "unanswered"}
      <p class="hint">{t("bv.unansweredHint")}</p>
    {/if}
    <div class="bv-list" role="listbox" aria-label={t("bv.booklets")}>
      {#each booklets as b (b.booklet)}
        <button type="button" class="bv-item" class:on={b.booklet === chosen} onclick={() => open(b.booklet)}>
          <b>{b.booklet}</b>
          <span class="bv-who">{b.name || b.student_number || "—"}</span>
          {#if show === "corrections"}<span class="tag">{corrections(b.booklet).length}</span>
          {:else if show === "unanswered"}<span class="tag red">{b.unanswered.length}</span>
          {:else if b.open}<span class="tag warn">{b.open}</span>{/if}
        </button>
      {:else}
        <p class="hint">{t("bv.none")}</p>
      {/each}
    </div>
  </aside>

  <section class="bv-main">
    {#if view}
      <div class="bv-bar">
        <b>{t("bv.booklet", { n: view.booklet })}</b>
        <span class="muted">{view.name || "—"}{view.student_number ? ` · ${view.student_number}` : ""}</span>
        <span class="spacer"></span>
        <label class="check-line" data-tour="scans-marks"><input type="checkbox" bind:checked={marks} />{t("bv.marks")}</label>
      </div>
      {#if findings.length}
        <div class="bv-findings">
          {#each findings as f (f.key)}
            <button type="button" class="tag" class:ok={f.decided} onclick={() => goTo(f)}>{t("bv.page", { n: f.page })} · {f.text}</button>
          {/each}
        </div>
      {/if}
      {#if marks}
        <div class="bv-legend">
          <span><i class="bv-swatch s-ticked"></i>{t("bv.legend.ticked")}</span>
          <span><i class="bv-swatch k-points s-ticked"></i>{t("bv.legend.examiner")}</span>
          <span><i class="bv-swatch s-open"></i>{t("bv.legend.open")}</span>
          <span><i class="bv-swatch c-decided"></i>{t("bv.legend.decided")}</span>
          <span><i class="bv-swatch c-checked"></i>{t("bv.legend.checked")}</span>
          <span><i class="bv-swatch unanswered"></i>{t("bv.legend.unanswered")}</span>
        </div>
      {/if}
      <div class="bv-pages" bind:this={pagesEl}>
        {#each view.pages as p (p.page)}
          <figure class="bv-page" data-page={p.page}>
            <figcaption>{t("bv.page", { n: p.page })}</figcaption>
            {#if p.missing}
              <div class="bv-missing">{t("bv.missing")}</div>
            {:else}
              <div class="bv-sheet" style:aspect-ratio={`${p.width} / ${p.height}`}>
                {#if images[`${view.booklet}-${p.page}`]}
                  <img src={images[`${view.booklet}-${p.page}`]} alt={t("bv.page", { n: p.page })} draggable="false" />
                {:else if images[`${view.booklet}-${p.page}`] === undefined}
                  <div class="bv-loading"><div class="spinner"></div></div>
                {/if}
                {#each p.boxes as b (b.id)}
                  {@const cls = boxClass(b)}
                  <button type="button" class="bv-box {cls}" class:hidden={!marks} disabled={b.kind !== "answer"}
                    style:left={pct(b.x - b.size / 2, p.width)} style:top={pct(b.y - b.size / 2, p.height)}
                    style:width={pct(b.size, p.width)} style:height={pct(b.size, p.height)}
                    title={boxTitle(b)} aria-label={boxTitle(b)} onclick={() => correct(b)}></button>
                {/each}
              </div>
            {/if}
          </figure>
        {/each}
      </div>
    {:else if loading}
      <div class="spinner"></div>
    {/if}
  </section>
</div>
