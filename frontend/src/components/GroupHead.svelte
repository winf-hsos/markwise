<script>
  import Icon from "./Icon.svelte";
  import { t } from "../lib/i18n.svelte.js";

  // The heading of a group of questions in a list: its name and how many questions it holds; a click folds the
  // group away or opens it again.
  let { label, count, shut = false, ontoggle } = $props();
</script>

<button type="button" class="group-head" class:shut aria-expanded={!shut}
  title={t(shut ? "group.open" : "group.close")} onclick={() => ontoggle?.()}>
  <span class="group-chevron"><Icon name="chevron" /></span>
  <span class="group-label">{label}</span>
  <span class="group-count">{count}</span>
</button>
