<script>
  import Icon from "./Icon.svelte";
  import { call } from "../lib/api.js";
  import { errorText, t } from "../lib/i18n.svelte.js";
  import { showToast } from "../lib/state.svelte.js";

  // One chart of the results as an SVG with its title and the exam in the picture, so that a copy stands on its
  // own in slides or a report. The colours are written into the SVG, not taken from the theme: the copy is a
  // picture on white. `kind` is grades, points, rates or items; `result` is what grade_exam answers.
  let { kind, result, exam, help } = $props();

  const W = 640, H = 380;
  const P = { left: 56, right: 20, top: 92, bottom: 56 };
  const C = { blue: "#009ee3", red: "#c62828", amber: "#d08a00", grey: "#b8bec7", ink: "#1f2937", muted: "#5f6b7a",
    grid: "#e6e9ee", axis: "#9aa3ae", bandRed: "#fbeaea", bandAmber: "#fdf4e2" };
  const FONT = "'Segoe UI', Arial, sans-serif";

  let svg = $state(null);
  let tip = $state(null);
  let busy = $state(false);

  const num = (v, d = 1) => Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
  const grade = (g) => Number(g).toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const pct = (v) => `${Math.round(v * 100)} %`;
  const plotW = W - P.left - P.right, plotH = H - P.top - P.bottom;

  function niceStep(span, count = 5, min = 0) {
    const raw = Math.max(span / count, min || 1e-9);
    const mag = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw);
    return Math.max(step, min);
  }
  const ticks = (lo, hi, step) => {
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(Math.round(v * 1000) / 1000 + 0);
    return out;
  };

  const subtitle = $derived(`${exam.title.length > 38 ? `${exam.title.slice(0, 37)}…` : exam.title} · ${new Date(exam.date).toLocaleDateString()} · n = ${result.participants}`);

  // --- the four charts, each as { title, note, bars|points, x and y axes } ---------------------------------

  const model = $derived.by(() => {
    if (kind === "grades") {
      const cats = Object.keys(result.scale);
      const counts = cats.map((g) => result.scale[g]);
      const step = niceStep(Math.max(1, ...counts), 5, 1);
      const top = Math.max(step, Math.ceil(Math.max(1, ...counts) / step) * step);
      const band = plotW / cats.length;
      const bars = cats.map((g, i) => {
        const fail = Number(g) >= 5;
        return { x: P.left + i * band + band * 0.18, w: band * 0.64, v: counts[i], label: grade(g), fail,
          colour: fail ? C.red : C.blue,
          tip: `${t("results.grade")} ${grade(g)}: ${counts[i]} (${result.participants ? pct(counts[i] / result.participants) : "–"})` };
      });
      return { title: t("chart.grades"), note: t("chart.gradesNote", { passed: result.passed, n: result.participants,
        share: result.participants ? pct(result.passed / result.participants) : "–" }),
        top, yTicks: ticks(0, top, step), yLabel: t("chart.count"), xLabel: t("results.grade"), bars,
        legend: [[C.blue, t("chart.passed")], [C.red, t("chart.failed")]] };
    }
    if (kind === "points") {
      const max = result.maximum || 1;
      const w = max <= 40 ? 1 : niceStep(max, 30, 1);
      const n = Math.ceil(max / w + 1e-9) || 1;
      const counts = Array(n).fill(0), failed = Array(n).fill(0);
      for (const r of result.rows) {
        const i = Math.min(n - 1, Math.floor(r.points / w + 1e-9));
        counts[i] += 1;
        if (r.grade >= 5) failed[i] += 1;
      }
      const step = niceStep(Math.max(1, ...counts), 5, 1);
      const top = Math.max(step, Math.ceil(Math.max(1, ...counts) / step) * step);
      const sx = (v) => P.left + (v / (n * w)) * plotW;
      const bars = counts.map((c, i) => {
        const lo = i * w, hi = lo + w;
        return { x: sx(lo) + 1, w: Math.max(1, sx(hi) - sx(lo) - 2), v: c, below: failed[i] < c ? failed[i] : 0, colour: c && failed[i] === c ? C.red : C.blue,
          tip: `${w === 1 ? num(lo) : `${num(lo)}–${num(hi)}`} ${t("results.points")}: ${c}${failed[i] ? ` (${failed[i]} ${t("chart.failed")})` : ""}` };
      });
      const xStep = niceStep(n * w, 8, 1);
      return { title: t("chart.points"), note: t("chart.pointsNote", { max: num(max) }), top, yTicks: ticks(0, top, step),
        yLabel: t("chart.count"), xLabel: t("results.points"), bars, xTicks: ticks(0, n * w, xStep).map((v) => [sx(v), num(v)]),
        lines: [[sx(result.pass_mark), C.ink, "6 4"], [sx(result.mean), C.muted, "2 3"]],
        legend: [[C.blue, t("chart.passed")], [C.red, t("chart.failed")],
          [C.ink, `${t("results.mark")} ${num(result.pass_mark, 2)}`, "6 4"], [C.muted, `${t("results.mean")} ${num(result.mean, 2)}`, "2 3"]] };
    }
    if (kind === "rates") {
      const items = result.analysis;
      const band = plotW / Math.max(1, items.length);
      const sy = (v) => P.top + plotH * (1 - v);
      const bars = items.map((a, i) => {
        const flagged = a.flags.length > 0 && !a.struck;
        return { x: P.left + i * band + band * 0.16, w: Math.max(2, band * 0.68), v: a.rate ?? 0, struck: a.struck,
          colour: a.struck ? C.grey : flagged ? C.amber : C.blue,
          label: items.length <= 40 || (i + 1) % 2 === 0 ? String(a.number) : "",
          tip: `${t("results.question")} ${a.number} (${a.id}): ${a.rate === null ? "–" : pct(a.rate)}${a.flags.length ? ` · ${a.flags.map((f) => t(`results.flag.${f}`)).join(", ")}` : ""}${a.struck ? ` · ${t("results.struck")}` : ""}` };
      });
      return { title: t("chart.rates"), note: t("chart.ratesNote"), top: 1, yTicks: [0, 0.2, 0.4, 0.6, 0.8, 1],
        yFormat: pct, yLabel: t("results.rate"), xLabel: t("chart.question"), bars,
        guides: [[sy(0.2), "20 %"], [sy(0.95), "95 %"]],
        legend: [[C.blue, t("chart.unremarkable")], [C.amber, t("chart.flagged")], ...(items.some((a) => a.struck) ? [[C.grey, t("results.struck")]] : [])] };
    }
    // items: facility against discrimination
    const items = result.analysis.filter((a) => a.rate !== null && a.discrimination !== null);
    const ds = items.map((a) => a.discrimination);
    const lo = Math.min(-0.2, ...ds.map((d) => Math.floor((d - 0.05) * 10) / 10));
    const hi = Math.max(0.8, ...ds.map((d) => Math.ceil((d + 0.05) * 10) / 10));
    const sx = (v) => P.left + v * plotW;
    const sy = (v) => P.top + plotH * (1 - (v - lo) / (hi - lo));
    const points = items.map((a) => {
      const flagged = a.flags.length > 0 && !a.struck;
      return { cx: sx(a.rate), cy: sy(a.discrimination), colour: a.struck ? C.grey : flagged ? C.amber : C.blue,
        label: flagged ? String(a.number) : "",
        tip: `${t("results.question")} ${a.number} (${a.id}) · ${t("results.rate")} ${pct(a.rate)} · ${t("results.discrimination")} ${num(a.discrimination, 2)}${a.flags.length ? ` · ${a.flags.map((f) => t(`results.flag.${f}`)).join(", ")}` : ""}` };
    });
    return { title: t("chart.items"), note: t("chart.itemsNote"), scatter: true, points, lo, hi, sx, sy,
      yTicks: ticks(lo, hi, 0.2), xTicks: [0, 0.2, 0.4, 0.6, 0.8, 1].map((v) => [sx(v), pct(v)]),
      yLabel: t("results.discrimination"), xLabel: t("results.rate"),
      legend: [[C.blue, t("chart.unremarkable")], [C.amber, t("chart.flagged")], ...(items.some((a) => a.struck) ? [[C.grey, t("results.struck")]] : [])] };
  });

  const yOf = (v) => P.top + plotH * (1 - v / model.top);

  function move(e) {
    const mark = e.target.closest?.("[data-tip]");
    if (!mark) { tip = null; return; }
    const box = e.currentTarget.getBoundingClientRect();
    tip = { text: mark.dataset.tip, x: e.clientX - box.left, y: e.clientY - box.top };
  }

  // --- copying and saving ------------------------------------------------------------------------------

  async function png() {
    const clone = svg.cloneNode(true);
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    clone.setAttribute("width", W * 2);
    clone.setAttribute("height", H * 2);
    const text = new XMLSerializer().serializeToString(clone);
    const img = new Image();
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(text);
    await img.decode();
    const canvas = document.createElement("canvas");
    canvas.width = W * 2;
    canvas.height = H * 2;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0);
    return canvas;
  }

  async function copy() {
    busy = true;
    try {
      const canvas = await png();
      try {
        const blob = await new Promise((done) => canvas.toBlob(done, "image/png"));
        await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
      } catch {
        await call("copy_chart", canvas.toDataURL("image/png")); // Windows puts it there when the browser engine will not
      }
      showToast(t("chart.copied"));
    } catch {
      showToast(t("chart.copyFailed"));
    } finally {
      busy = false;
    }
  }

  async function save() {
    busy = true;
    try {
      const canvas = await png();
      const path = await call("save_chart", exam.path, model.title, canvas.toDataURL("image/png"));
      showToast(t("chart.saved", { file: path.split(/[\\/]/).slice(-2).join("\\") }));
    } catch (err) {
      showToast(errorText(err));
    } finally {
      busy = false;
    }
  }
</script>

<figure class="chart-card">
  <div class="chart-tools">
    {#if help}<button class="btn btn-small ghost" type="button" onclick={help} title={t("metric.button")} aria-label={t("metric.button")}><Icon name="help" /></button>{/if}
    <button class="btn btn-small ghost" disabled={busy} onclick={copy} title={t("chart.copyHint")}><Icon name="copy" />{t("chart.copy")}</button>
    <button class="btn btn-small ghost" disabled={busy} onclick={save} title={t("chart.saveHint")}><Icon name="download" />{t("chart.save")}</button>
  </div>
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div class="chart-area" onmousemove={move} onmouseleave={() => (tip = null)}>
    <svg bind:this={svg} viewBox="0 0 {W} {H}" role="img" aria-label={`${model.title}. ${model.note}`} font-family={FONT}>
      <rect x="0" y="0" width={W} height={H} fill="#ffffff" />
      <text x="18" y="32" font-size="20" font-weight="600" fill={C.ink}>{model.title}</text>
      <text x="18" y="54" font-size="13" fill={C.muted}>{subtitle} · {model.note}</text>

      <!-- legend, top right -->
      {#each model.legend as [colour, label, dash], i (label)}
        <g transform="translate({W - P.right - 168}, {16 + i * 17})">
          {#if dash}<line x1="0" x2="12" y1="6" y2="6" stroke={colour} stroke-width="2" stroke-dasharray={dash} />
          {:else}<rect width="11" height="11" rx="2" fill={colour} />{/if}
          <text x="18" y="10.5" font-size="12.5" fill={C.muted}>{label}</text>
        </g>
      {/each}

      {#if model.scatter}
        <!-- where a question does not tell apart, and where it is very hard or very easy -->
        <rect x={P.left} y={model.sy(0.1)} width={plotW} height={P.top + plotH - model.sy(0.1)} fill={C.bandRed} />
        <rect x={P.left} y={P.top} width={model.sx(0.2) - P.left} height={plotH} fill={C.bandAmber} opacity="0.7" />
        <rect x={model.sx(0.95)} y={P.top} width={P.left + plotW - model.sx(0.95)} height={plotH} fill={C.bandAmber} opacity="0.7" />
        <text x={P.left + plotW - 6} y={P.top + plotH - 8} font-size="11" fill={C.red} text-anchor="end">{t("chart.noSeparation")}</text>
        {#each model.yTicks as v (v)}
          <line x1={P.left} x2={P.left + plotW} y1={model.sy(v)} y2={model.sy(v)} stroke={v === 0 ? C.axis : C.grid} />
          <text x={P.left - 8} y={model.sy(v) + 4} font-size="12" fill={C.muted} text-anchor="end">{num(v, 1)}</text>
        {/each}
        {#each model.xTicks as [x, label] (label)}
          <line x1={x} x2={x} y1={P.top} y2={P.top + plotH} stroke={C.grid} />
          <text x={x} y={P.top + plotH + 18} font-size="12" fill={C.muted} text-anchor="middle">{label}</text>
        {/each}
        {#each model.points as p, i (i)}
          <circle cx={p.cx} cy={p.cy} r="5.5" fill={p.colour} stroke="#ffffff" stroke-width="2" />
          <circle cx={p.cx} cy={p.cy} r="11" fill="transparent" data-tip={p.tip} class="hit" />
          {#if p.label}<text x={p.cx + 9} y={p.cy - 7} font-size="11" font-weight="600" fill={C.ink}>{p.label}</text>{/if}
        {/each}
      {:else}
        {#each model.yTicks as v (v)}
          <line x1={P.left} x2={P.left + plotW} y1={yOf(v)} y2={yOf(v)} stroke={v === 0 ? C.axis : C.grid} />
          <text x={P.left - 8} y={yOf(v) + 4} font-size="12" fill={C.muted} text-anchor="end">{model.yFormat ? model.yFormat(v) : num(v)}</text>
        {/each}
        {#each model.guides ?? [] as [y, label] (label)}
          <line x1={P.left} x2={P.left + plotW} y1={y} y2={y} stroke={C.amber} stroke-dasharray="4 4" />
        {/each}
        {#each model.bars as b, i (i)}
          {@const y = yOf(b.v)}
          {@const h = P.top + plotH - y}
          {#if h > 0}
            <path d={`M${b.x},${P.top + plotH} V${y + Math.min(4, h)} q0,-${Math.min(4, h)} ${Math.min(4, b.w / 2)},-${Math.min(4, h)} H${b.x + b.w - Math.min(4, b.w / 2)} q${Math.min(4, b.w / 2)},0 ${Math.min(4, b.w / 2)},${Math.min(4, h)} V${P.top + plotH} Z`} fill={b.colour} />
            {#if b.below}
              <!-- the failed part of a bin at its foot, with a gap of white above it -->
              {@const yb = yOf(b.below)}
              <rect x={b.x} y={yb} width={b.w} height={P.top + plotH - yb} fill={C.red} />
              {#if b.below < b.v}<line x1={b.x} x2={b.x + b.w} y1={yb - 1} y2={yb - 1} stroke="#ffffff" stroke-width="2" />{/if}
            {/if}
          {/if}
          <rect x={b.x - 2} y={P.top} width={b.w + 4} height={plotH} fill="transparent" data-tip={b.tip} class="hit" />
          {#if kind === "grades" && b.v > 0}<text x={b.x + b.w / 2} y={y - 6} font-size="12" font-weight="600" fill={C.ink} text-anchor="middle">{b.v}</text>{/if}
          {#if b.label}<text x={b.x + b.w / 2} y={P.top + plotH + 18} font-size={kind === "rates" && model.bars.length > 25 ? 9.5 : 11.5} fill={C.muted} text-anchor="middle">{b.label}</text>{/if}
        {/each}
        {#each model.xTicks ?? [] as [x, label] (label)}
          <text x={x} y={P.top + plotH + 18} font-size="12" fill={C.muted} text-anchor="middle">{label}</text>
        {/each}
        {#each model.lines ?? [] as [x, colour, dash], i (i)}
          <line x1={x} x2={x} y1={P.top - 4} y2={P.top + plotH} stroke={colour} stroke-width="2" stroke-dasharray={dash} />
        {/each}
      {/if}

      <text x={P.left + plotW / 2} y={H - 14} font-size="13" fill={C.muted} text-anchor="middle">{model.xLabel}</text>
      <text transform="translate(16, {P.top + plotH / 2}) rotate(-90)" font-size="13" fill={C.muted} text-anchor="middle">{model.yLabel}</text>
    </svg>
    {#if tip}<div class="chart-tip" style:left={`${tip.x + 14}px`} style:top={`${tip.y + 10}px`}>{tip.text}</div>{/if}
  </div>
</figure>
