<script>
  import { highlight } from "../lib/highlight.js";
  import { inline } from "../lib/inline.js";

  // One question as the printed booklet shows it: number and points, what kind of answer is expected, the text,
  // code and figures, the options with empty boxes, the lines and the point strip of a free-text question, or a line
  // and the examiner's boxes per marker of a labelling question.
  // `item` comes from exam_items, `words` are the booklet's words in the exam's language. `brief` leaves out
  // the answers and keeps figures and code small, so that a question takes little room. The solution is always
  // shown, in green, since whoever puts the exam together may see it: ticked boxes at the correct options, the
  // expected answer of a free-text question, the answer on each marker's line; `brief` keeps it to one line.
  let { item, number, points, words, brief = false } = $props();

  const correct = $derived((item.options ?? []).filter((o) => o.correct));

  const unit = $derived(points === 1 ? words.point : words.points);
  const strip = $derived.by(() => {
    const top = Math.max(0, Math.floor(points));
    const steps = Array.from({ length: Math.min(top, 20) + 1 }, (_, i) => String(i));
    return item.half_points ? [...steps, "½"] : steps;
  });
</script>

<div class="booklet-item" class:brief>
  <div class="booklet-head">
    <b>{words.question} {number}</b>
    <span>{points.toLocaleString(undefined, { maximumFractionDigits: 1 })} {unit}</span>
  </div>
  {#if item.type === "single" || item.type === "multiple" || item.type === "labels"}<div class="booklet-hint">{words[item.type]}</div>{/if}
  <div class="booklet-stem">{@html inline(item.stem)}</div>
  {#if item.code}<pre class="booklet-code hljs"><code>{@html highlight(item.code, item.code_language)}</code></pre>{/if}
  {#if item.figures.length}
    <div class="booklet-figures" style="--columns: {item.figures.length > 1 ? item.image_columns || 1 : 1}">
      {#each item.figures as f (f.name)}<img src={f.data} alt={f.name} />{/each}
    </div>
  {/if}
  {#if brief}
    {#if correct.length}
      <div class="booklet-solution brief">{#each correct as o, i (o.id)}{#if i}<span class="sep">·</span>{/if}<b>{o.id}</b> {@html inline(o.text)}{/each}</div>
    {:else if item.type === "labels" && item.labels?.length}
      <div class="booklet-solution brief">{#each item.labels as id, i}{#if i}<span class="sep">·</span>{/if}<b>{id})</b> {item.answers?.[id] ?? ""}{/each}</div>
    {:else if item.type === "free_text" && item.expected}
      <div class="booklet-solution brief">{@html inline(item.expected)}</div>
    {/if}
  {:else if item.type === "free_text"}
    {#if item.expected}
      <div class="booklet-solution"><small>{words.expected}</small><div>{@html inline(item.expected)}</div></div>
    {/if}
    <div class="booklet-lines" style="--lines: {item.lines}"></div>
    <div class="booklet-strip">
      <span>{words.examiners_only}</span>
      {#each strip as s}<span class="cell"><small>{s}</small><i></i></span>{/each}
    </div>
  {:else if item.type === "labels"}
    <div class="booklet-labels">
      <span></span><span></span><span class="booklet-labels-head">{words.examiners_only}</span>
      {#each item.labels ?? [] as id}
        <b>{id})</b><i class="booklet-line">{#if item.answers?.[id]}<span class="booklet-answer">{item.answers[id]}</span>{/if}</i>
        <span class="booklet-marks">{#each item.half_points ? ["✓", "½", "✗"] : ["✓", "✗"] as s}<span class="cell"><small>{s}</small><i></i></span>{/each}</span>
      {/each}
    </div>
  {:else}
    <ol class="booklet-options">
      {#each item.options as o (o.id)}
        <li class:correct={o.correct}><i class="booklet-box">{#if o.correct}<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>{/if}</i><b>{o.id}</b><span>{@html inline(o.text)}</span></li>
      {/each}
    </ol>
  {/if}
</div>
