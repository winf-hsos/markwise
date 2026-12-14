<script>
  import { tick } from "svelte";
  import Icon from "./Icon.svelte";

  // A menu at the pointer (right-click) or below a "more" button, for the actions on one row of a list.
  // `menu` is { x, y, items, opener, right } or null: `items` are { label, icon, onclick, disabled, hint, danger },
  // null for a dividing line; `right` puts the menu's right edge at `x`, under a button at the end of a row.
  // Arrow keys move between the items, Escape closes and gives the focus back to the button that opened it.
  let { menu = $bindable(null) } = $props();

  let list = $state();
  let left = $state(0);
  let top = $state(0);

  $effect(() => {
    if (!menu) return;
    left = menu.x;
    top = menu.y;
    tick().then(() => {
      if (!list) return;
      const box = list.getBoundingClientRect();
      const x = menu.right ? menu.x - box.width : menu.x;
      left = Math.max(8, Math.min(x, window.innerWidth - box.width - 8));
      top = menu.y + box.height > window.innerHeight - 8 ? Math.max(8, menu.y - box.height) : menu.y;
      buttons()[0]?.focus();
    });
  });

  const buttons = () => [...(list?.querySelectorAll("button:not(:disabled)") ?? [])];

  function close(giveBack = false) {
    const opener = menu?.opener;
    menu = null;
    if (giveBack) opener?.focus?.();
  }

  function choose(item) {
    if (item.disabled) return;
    close();
    item.onclick();
  }

  function onKey(event) {
    if (!menu) return;
    if (event.key === "Escape") {
      event.preventDefault();
      close(true);
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const all = buttons();
      const at = all.indexOf(document.activeElement);
      all[(at + (event.key === "ArrowDown" ? 1 : -1) + all.length) % all.length]?.focus();
    } else if (event.key === "Tab") {
      close();
    }
  }

  function onOutside(event) {
    if (menu && list && !list.contains(event.target)) close();
  }
</script>

<svelte:window onkeydown={onKey} onpointerdown={onOutside} onresize={() => close()} onblur={() => close()}
  onscrollcapture={() => close()} />

{#if menu}
  <div class="menu-list context-menu" role="menu" bind:this={list} style:left="{left}px" style:top="{top}px"
    oncontextmenu={(e) => e.preventDefault()}>
    {#each menu.items as item}
      {#if item}
        <button type="button" role="menuitem" class:danger={item.danger} disabled={item.disabled} aria-disabled={item.disabled}
          title={item.title ?? null} onclick={() => choose(item)}>
          {#if item.icon}<Icon name={item.icon} />{/if}
          <span>{item.label}</span>
          {#if item.hint}<span class="menu-hint">{item.hint}</span>{/if}
        </button>
      {:else}
        <hr class="menu-line" />
      {/if}
    {/each}
  </div>
{/if}
