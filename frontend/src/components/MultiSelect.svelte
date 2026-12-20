<script>
  import { t } from "../lib/i18n.svelte.js";

  // A filter with several choices: a button that names what is chosen, and a list of check boxes below it.
  // Nothing chosen means everything is shown; the button then names the filter and says "all" on pointing at it.
  // As a choice rather than a filter (the concepts of a section), `noneLabel` names the empty choice on the button,
  // `clearLabel` the button that empties it, and `onchange` hears of every change.
  let { selected = $bindable([]), options = [], allLabel, label, noneLabel = "", clearLabel = "", disabled = false,
    onchange = null } = $props();

  let open = $state(false);
  let root;
  let panel = $state(null);
  let toLeft = $state(false);

  // The list opens to the right of the button, unless the box that clips it (a scrolling pane or the window) has
  // no room there; then it opens to the left, so that no option is cut off.
  $effect(() => {
    if (!panel) return;
    toLeft = false;
    let clip = root.parentElement;
    while (clip && clip !== document.body && getComputedStyle(clip).overflowX === "visible") clip = clip.parentElement;
    const right = clip && clip !== document.body ? clip.getBoundingClientRect().right : window.innerWidth;
    const box = panel.getBoundingClientRect();
    toLeft = box.right > right && root.getBoundingClientRect().right - box.width >= 0;
  });

  const chosen = $derived(options.filter((o) => selected.includes(o.value)));
  const summary = $derived(
    chosen.length === 0 ? noneLabel || label : chosen.length === 1 ? chosen[0].label : `${chosen[0].label} +${chosen.length - 1}`,
  );

  function toggle(value) {
    choose(selected.includes(value) ? selected.filter((v) => v !== value) : [...selected, value]);
  }

  function choose(list) {
    selected = list;
    onchange?.(list);
  }

  function onwindowclick(event) {
    if (open && root && !root.contains(event.target)) open = false;
  }

  function onkeydown(event) {
    if (event.key === "Escape" && open) {
      open = false;
      event.stopPropagation();
    }
  }
</script>

<svelte:window onclick={onwindowclick} />

<div class="multi" bind:this={root} {onkeydown}>
  <button type="button" class="select multi-button" class:active={chosen.length} aria-haspopup="true" aria-expanded={open} {disabled}
    aria-label={label} title={chosen.length ? `${label}: ${chosen.map((o) => o.label).join(", ")}` : allLabel} onclick={() => (open = !open)}>
    <span>{summary}</span>
  </button>
  {#if open}
    <div class="multi-panel" class:to-left={toLeft} role="group" aria-label={label} bind:this={panel}>
      <button type="button" class="multi-all" disabled={!chosen.length} onclick={() => choose([])}>{clearLabel || t("filter.all")}</button>
      {#each options as option (option.value)}
        <label class="multi-option">
          <input type="checkbox" checked={selected.includes(option.value)} onchange={() => toggle(option.value)} />
          <span>{option.label}</span>
          {#if option.count != null}<span class="multi-count">{option.count}</span>{/if}
        </label>
      {/each}
    </div>
  {/if}
</div>
