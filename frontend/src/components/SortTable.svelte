<script>
  // A table sorted by a click on any column head, again for the other way round. `columns` are
  // { key, label, title?, numeric?, value?(row) } where `value` gives what to sort by (the row's `key` field
  // otherwise; null and undefined always go last); `cell` renders a cell, `rowClass` gives a row its classes, and
  // `headExtra` renders something beside a column head, such as a question mark.
  let { columns, rows, rowKey, cell, headExtra, rowClass = () => "", sort = $bindable(null), compact = false, sticky = 0 } = $props();

  const valueOf = (col, row) => (col.value ? col.value(row) : row[col.key]);

  const sorted = $derived.by(() => {
    if (!sort) return rows;
    const col = columns.find((c) => c.key === sort.key);
    if (!col) return rows;
    const dir = sort.dir === "desc" ? -1 : 1;
    return [...rows].sort((a, b) => {
      const x = valueOf(col, a), y = valueOf(col, b);
      if (x === y) return 0;
      if (x === null || x === undefined || Number.isNaN(x)) return 1;
      if (y === null || y === undefined || Number.isNaN(y)) return -1;
      if (typeof x === "number" && typeof y === "number") return (x - y) * dir;
      return String(x).localeCompare(String(y), undefined, { numeric: true }) * dir;
    });
  });

  function by(col) {
    if (col.sortable === false) return;
    sort = sort?.key === col.key ? { key: col.key, dir: sort.dir === "asc" ? "desc" : "asc" }
      : { key: col.key, dir: col.numeric ? "desc" : "asc" };
  }
</script>

<table class="sort-table" class:compact>
  <thead>
    <tr>
      {#each columns as col, i (col.key)}
        <th class:n={col.numeric} class:stick={i < sticky} title={col.title}
          aria-sort={sort?.key === col.key ? (sort.dir === "asc" ? "ascending" : "descending") : undefined}>
          <div class="th-line">
            {#if col.sortable === false}{col.label}{:else}
              <button type="button" class="th-sort" class:on={sort?.key === col.key} onclick={() => by(col)}>
                {col.label}<span class="arrow">{sort?.key === col.key ? (sort.dir === "asc" ? "▲" : "▼") : "↕"}</span>
              </button>
            {/if}
            {@render headExtra?.(col)}
          </div>
        </th>
      {/each}
    </tr>
  </thead>
  <tbody>
    {#each sorted as row (rowKey(row))}
      <tr class={rowClass(row)}>
        {#each columns as col, i (col.key)}
          <td class:n={col.numeric} class:stick={i < sticky}>{@render cell(row, col)}</td>
        {/each}
      </tr>
    {/each}
  </tbody>
</table>
