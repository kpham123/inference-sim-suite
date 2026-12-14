// The interactive map. mountChips(host, D, {embedded}) draws it inside a shadow root so the post's styles and ours never meet.
function mountChips(host, D, opts) {
  opts = opts || {};
  const root = host.attachShadow({ mode: "open" });
  const css = `
.app{--bg:#fcfcfb;--card:#fff;--ink:#0b0b0b;--ink2:#52514e;--line:#e4e3df;--zone:#0ca30c14;--good:#0a8a0a;--warn:#b77900;--accent:#2a78d6;
  color:var(--ink);font:14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;margin:12px 0;max-width:1180px}
.top,.bottom{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:16px;align-items:start}.bottom{margin-top:6px}
.app.dark{--bg:#1a1a19;--card:#222221;--ink:#fff;--ink2:#c3c2b7;--line:#3a3a37;--zone:#0ca30c22;--good:#35c235;--warn:#fab219;--accent:#3987e5}
.app.embedded{--bg:transparent}.app.embedded:not(.dark){--card:transparent}.app.embedded.dark{--card:transparent}
*{box-sizing:border-box}
h1{font-size:19px;margin:0 0 2px}h2{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--ink2);margin:0 0 6px}
p{margin:4px 0;color:var(--ink2);font-size:13px}
.plot{background:var(--pbg,var(--bg));padding-bottom:6px;position:sticky;top:var(--stick,0px);z-index:2}.glink{margin:6px 0 0;font-size:12px}.note{font-size:12px}
.app.embedded{--pbg:var(--page,#fff)}
svg{width:100%;height:auto;display:block;touch-action:manipulation}
svg text{fill:var(--ink2);font:12px system-ui,sans-serif}
.grid{stroke:var(--line)}.one{stroke:var(--ink2);stroke-dasharray:4 4}
.pt{cursor:pointer}.pt text{fill:var(--ink);font-size:12.5px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin-bottom:10px}
label{display:grid;grid-template-columns:1fr auto;gap:0 8px;font-size:13px;margin:7px 0 0}
label output{font-variant-numeric:tabular-nums;font-weight:600}
label input[type=range]{grid-column:1/-1;width:100%;accent-color:var(--accent);height:26px;margin:0}
.check{display:flex;gap:8px;align-items:center;font-size:13px;margin-top:8px}.check label{margin:0;display:block}
table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums;margin:0}
th,td{text-align:right;padding:5px 4px;border:0;border-bottom:1px solid var(--line);background:none}th:first-child,td:first-child{text-align:left}
th{color:var(--ink2);font-weight:500}tbody tr{cursor:pointer}tr.sel{background:var(--zone)}
.resetrow{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:6px 0;background:var(--pbg,var(--bg))}
.resetrow span{font-size:12px;color:var(--ink2)}
button{font:inherit;background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:5px 12px;cursor:pointer}
#reset.dirty{border-color:var(--accent);background:var(--accent);color:#fff;font-weight:600}#reset:disabled{opacity:.45;cursor:default}
.tiers{display:flex;gap:6px;flex-wrap:wrap;margin:4px 0}.tiers button{padding:3px 9px;font-size:13px}.tiers button.on{border-color:var(--accent);color:var(--accent);font-weight:600}
td.win{background:var(--zone)}th.on{color:var(--accent);font-weight:700}th[data-tier]{cursor:pointer}.none{color:var(--ink2);font-size:12px}.est{color:var(--ink2)}.est small{font-style:italic}
.displaces{color:var(--good)}.cheaper{color:var(--warn)}.costs{color:var(--ink2)}
a{color:var(--accent)}
details summary{cursor:pointer;font-weight:600;font-size:14px}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--ink2);margin-top:2px}.legend.legend2{display:none}.legend svg{display:inline;width:14px;height:14px;vertical-align:-3px;margin-right:3px}
@media (max-width:820px){.top,.bottom{display:block}.plot{border-bottom:1px solid var(--line)}.plot svg{max-height:34vh}.plot .note{display:none}#knobs{margin-top:8px}.plot .legend{display:none}.legend.legend2{display:flex}}`;
  root.innerHTML = `<style>${css}</style><div class="app${opts.embedded ? " embedded" : ""}">
<div class="top"><div class="plot">
    ${opts.embedded ? "" : "<h1>Where each inference chip leads</h1>"}
    <div class="tiers" id="tiers"></div>
    <svg id="chart" viewBox="0 0 640 430" role="img" aria-label="Scatter plot of cost per token against tokens per megawatt, relative to NVIDIA GB300 NVL72"></svg>
    <div class="legend"><span><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="4.5" fill="#0a8a0a" stroke="#0a8a0a" stroke-width="2"/></svg>published at this speed</span><span><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="4.5" fill="none" stroke="#0a8a0a" stroke-width="2"/></svg>price or comparison assumed</span><span><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="4.5" fill="none" stroke="#0a8a0a" stroke-width="2" stroke-dasharray="3 2"/></svg>nearest published figure</span><span>green band: far enough ahead to move the traffic</span><span>blue line: the selected chip's path across the speeds its vendor published</span></div><p class="note">Tap a dot or a row to pick a chip with a price. Costs cover hardware, spares and energy. Failure rates come from one H100 fleet and are not known for any of these chips; repair times are assumptions; the network sliders start from NVIDIA\'s measured link because no vendor publishes its own. Vendors measured different models at different speeds.</p>
  </div>
<div id="knobs"></div></div>
<div class="bottom"><div class="legend legend2"><span><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="4.5" fill="#0a8a0a" stroke="#0a8a0a" stroke-width="2"/></svg>published at this speed</span><span><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="4.5" fill="none" stroke="#0a8a0a" stroke-width="2"/></svg>price or comparison assumed</span><span><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="4.5" fill="none" stroke="#0a8a0a" stroke-width="2" stroke-dasharray="3 2"/></svg>nearest published figure</span><span>green band: far enough ahead to move the traffic</span><span>blue line: the selected chip's path across the speeds its vendor published</span></div><div class="card map"><h2>Cost per token vs. GB300 NVL72, by speed (tokens/s per user)</h2><table><thead id="head"></thead><tbody id="rows"></tbody></table><p id="foot"></p></div>
<div class="card" id="detail"></div></div></div>`;
  const app = root.querySelector(".app");
  const dark = () => opts.embedded ? document.documentElement.getAttribute("data-theme") === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  // The sticky parts need the page's own background behind them.
  const pageBg = () => { for (let e = host; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (c && c !== "transparent" && c !== "rgba(0, 0, 0, 0)") return c; } return dark() ? "#0f1727" : "#fff"; };
  const theme = () => { app.classList.toggle("dark", dark()); app.style.setProperty("--page", pageBg()); };
  theme();
  // A sticky site header would cover the chart: stick just below it.
  const stick = () => {
    let h = 0;
    document.elementsFromPoint(innerWidth / 2, 2).forEach(e => { const st = getComputedStyle(e); if ((st.position === "fixed" || st.position === "sticky") && !host.contains(e) && !e.contains(host)) h = Math.max(h, e.getBoundingClientRect().bottom); });
    app.style.setProperty("--stick", Math.round(h) + "px");
  };
  if (opts.embedded) { stick(); addEventListener("resize", stick); }
  if (opts.embedded) new MutationObserver(theme).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  else matchMedia("(prefers-color-scheme: dark)").addEventListener("change", theme);

  const K = Object.assign({}, D.knobs), OWN = {};
  D.processors.forEach(p => OWN[p.id] = Object.assign({}, D.own));
  let selected = "normal";
  const $ = s => root.querySelector(s);
  const pct = v => Math.round(v * 100) + "%";
  const times = v => (v >= 10 ? v.toFixed(0) : v.toFixed(2)) + "×";
  const cls = v => v === "costs more" ? "costs" : v;
  const word = { "displaces": "leads", "cheaper": "close", "costs more": "GB300 leads" };
  const TIER = { 50: "chat", 100: "interactive", 200: "coding agents", 400: "real time" };
  const fixed = p => p.points[0].speed === null;   // one claim with no speed range

  // Where a processor shows at the chosen speed: its figure there, or else its nearest published figure.
  function show(p) {
    if (!K.speed) return { r: place(D, p, K, OWN[p.id]), exact: true, note: "" };
    if (fixed(p)) return { r: place(D, p, Object.assign({}, K, { speed: null }), OWN[p.id]), exact: false, note: "its one claim" };
    const [lo, hi] = p.range, exact = K.speed >= lo - 0.5 && K.speed <= hi + 0.5, s = Math.min(Math.max(K.speed, lo), hi);
    return { r: place(D, p, Object.assign({}, K, { speed: s }), OWN[p.id]), exact: exact, note: exact ? "" : "figure at " + Math.round(s) };
  }

  const W = 640, H = 430, L = 58, R = 14, T = 12, B = 46;
  const XR = [0.2, 40], YR = [0.03, 3];
  const clamp = (v, r) => Math.min(Math.max(v, r[0]), r[1]);
  const sx = v => L + (Math.log(clamp(v, XR) / XR[0]) / Math.log(XR[1] / XR[0])) * (W - L - R);
  const sy = v => T + (Math.log(clamp(v, YR) / YR[0]) / Math.log(YR[1] / YR[0])) * (H - T - B);

  function chart(res) {
    let s = `<rect x="${L}" y="${T}" width="${W - L - R}" height="${sy(1 - K.margin) - T}" fill="var(--zone)"/>`;
    [0.25, 0.5, 1, 2, 5, 10, 20].forEach(v => s += `<line class="${v === 1 ? "one" : "grid"}" x1="${sx(v)}" x2="${sx(v)}" y1="${T}" y2="${H - B}"/><text x="${sx(v)}" y="${H - B + 16}" text-anchor="middle">${v}×</text>`);
    [0.05, 0.1, 0.25, 0.5, 1, 2].forEach(v => s += `<line class="${v === 1 ? "one" : "grid"}" x1="${L}" x2="${W - R}" y1="${sy(v)}" y2="${sy(v)}"/><text x="${L - 6}" y="${sy(v) + 4}" text-anchor="end">${v}×</text>`);
    s += `<text x="${(L + W - R) / 2}" y="${H - 8}" text-anchor="middle">Tokens per megawatt, × GB300 →</text>`;
    s += `<text transform="translate(13 ${(T + H - B) / 2}) rotate(-90)" text-anchor="middle">Cost per token, × GB300 (cheaper ↑)</text>`;
    const trail = [];
    res.forEach(({ p }) => {   // the selected chip's path across the speeds its vendor published
      if (fixed(p) || p.id !== selected) return;
      const a = p.range[0], b = p.range[1], path = [];
      let first = null, last = null;
      for (let i = 0; i <= 40; i++) {
        const r = place(D, p, Object.assign({}, K, { speed: a + (b - a) * i / 40 }), OWN[p.id]);
        if (r && r.x >= XR[0] && r.x <= XR[1] && r.cost >= YR[0] && r.cost <= YR[1]) { const q = [sx(r.x).toFixed(1), sy(r.cost).toFixed(1), r.speed]; path.push(q); if (i === 0) first = q; if (i === 40) last = q; }
      }
      if (path.length < 2) return;
      s += `<polyline points="${path.map(q => q[0] + "," + q[1]).join(" ")}" fill="none" stroke="var(--accent)" stroke-width="2" opacity=".6"/>`;
      if (first) trail.push([+first[0], +first[1], Math.round(first[2]) + " tok/s"]);
      if (last) trail.push([+last[0], +last[1], Math.round(last[2]) + " tok/s"]);
    });
    // Labels: try several spots around each dot, take the first that touches no dot and no other label.
    const textW = t => t.length * 6.3 + 6;
    const dots = res.map(o => [sx(o.r.x), sy(o.r.cost), 11]).concat([[sx(1), sy(1), 10]]);
    const boxes = [];
    const rect = (x, y, w, anchor) => anchor === "end" ? [x - w, y - 11, x, y + 3] : anchor === "middle" ? [x - w / 2, y - 11, x + w / 2, y + 3] : [x, y - 11, x + w, y + 3];
    const hit = (a, b) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
    const inside = r => r[0] >= L - 4 && r[2] <= W - R + 4 && r[1] >= T - 2 && r[3] <= H - B + 2;
    const cost = r => boxes.reduce((t, q) => t + hit(r, q), 0) + dots.reduce((t, d) => t + hit(r, [d[0] - d[2], d[1] - d[2], d[0] + d[2], d[1] + d[2]]), 0) + (inside(r) ? 0 : 400);
    function put(x, y, text) {
      const w = textW(text);
      const cands = [[12, 4, "start"], [-12, 4, "end"], [12, -11, "start"], [-12, -11, "end"], [12, 19, "start"], [-12, 19, "end"], [0, -16, "middle"], [0, 24, "middle"], [26, 4, "start"], [-26, 4, "end"], [18, -24, "start"], [-18, -24, "end"], [18, 32, "start"], [-18, 32, "end"]];
      let best = null;
      for (const [dx, dy, anchor] of cands) {
        const r = rect(x + dx, y + dy, w, anchor), c = cost(r);
        if (!best || c < best.c) best = { c: c, dx: dx, dy: dy, anchor: anchor, r: r };
        if (c === 0) break;
      }
      boxes.push(best.r);
      return best;
    }
    const sorted = res.slice().sort((a, b) => (b.p.id === selected) - (a.p.id === selected) || a.r.cost - b.r.cost);
    const gb = put(sx(1), sy(1), "GB300 NVL72");
    s += `<g><rect x="${sx(1) - 6}" y="${sy(1) - 6}" width="12" height="12" transform="rotate(45 ${sx(1)} ${sy(1)})" fill="var(--ink)"/><text x="${sx(1) + gb.dx}" y="${sy(1) + gb.dy}" text-anchor="${gb.anchor}">GB300 NVL72</text></g>`;
    sorted.forEach(({ p, r, exact, note }) => {
      const x = sx(r.x), y = sy(r.cost), colour = exact ? `var(--${{ "displaces": "good", "cheaper": "warn", "costs more": "ink2" }[r.verdict]})` : "var(--ink2)";
      const hollow = !exact || p.price_assumed || (K.restate && p.versus !== "GB300");
      const off = r.cost > YR[1] || r.cost < YR[0] || r.x > XR[1] || r.x < XR[0];
      const text = p.label + (r.unreachable ? " (cannot reach this speed)" : off ? " (" + times(r.cost) + ", off the chart)" : "") + (note ? " (" + (K.speed && /figure at/.test(note) ? note + ", not " + K.speed : note.replace("its one claim", "one claim")) + ")" : "");
      const l = put(x, y, text);
      s += `<g class="pt" data-id="${p.id}"><circle cx="${x}" cy="${y}" r="18" fill="transparent"/>` +
        `<circle cx="${x}" cy="${y}" r="${p.id === selected ? 9 : 6.5}" fill="${hollow ? "var(--bg,transparent)" : colour}" stroke="${colour}" stroke-width="3"${exact ? "" : ' stroke-dasharray="3.5 2.5"'}/>` +
        `<text x="${x + l.dx}" y="${y + l.dy}" text-anchor="${l.anchor}" style="${p.id === selected ? "font-weight:700" : ""}">${text}</text></g>`;
    });
    trail.forEach(([x, y, text]) => { const l = put(x, y, text); s += `<text x="${x + l.dx}" y="${y + l.dy}" text-anchor="${l.anchor}" style="font-size:11px">${text}</text>`; });
    $("#chart").innerHTML = s;
  }

  function table() {
    $("#head").innerHTML = "<tr><th>Tokens/s per user</th>" + D.tiers.map(t => `<th data-tier="${t}" class="${K.speed === t ? "on" : ""}">${t}<br><small>${TIER[t]}</small></th>`).join("") + "</tr>";
    const cell = r => r.unreachable ? `<td class="costs">cannot reach<br><small>this speed</small></td>` : `<td class="${r.verdict === "displaces" ? "win " : ""}${cls(r.verdict)}">${times(r.cost)}<br><small>${word[r.verdict]}</small></td>`;
    let html = D.processors.slice().sort((a, b) => fixed(a) - fixed(b)).map(p => {
      let cells;
      if (fixed(p)) {
        const r = place(D, p, Object.assign({}, K, { speed: null }), OWN[p.id]);
        cells = `<td colspan="${D.tiers.length}" class="${cls(r.verdict)}">${times(r.cost)} ${word[r.verdict]}<br><small class="none">one claim, ${p.workload}</small></td>`;
      } else {
        const own = K.speed;
        cells = D.tiers.map(t => {
          K.speed = t;
          const { r, exact, note } = show(p);
          K.speed = own;
          if (exact) return p.published.length && !p.published.some(v => Math.abs(v - t) < 0.5) ? cell(r).replace("</small>", "<br>estimate</small>") : cell(r);
          return `<td class="est">${r.unreachable ? "cannot reach" : times(r.cost)}<br><small>${note}, not ${t}</small></td>`;
        }).join("");
      }
      return `<tr data-id="${p.id}" class="${p.id === selected ? "sel" : ""}"><td>${p.label}</td>${cells}</tr>`;
    }).join("");
    D.listed.forEach(x => html += `<tr><td>${x.label}</td><td colspan="${D.tiers.length}" class="none"><a href="${x.source}" target="_blank" rel="noopener">${x.claim}</a></td></tr>`);
    const v = D.rival;
    html += `<tr><td>${v.label}</td>` + D.tiers.map(t => `<td class="none">${t === v.speed ? `<a href="${v.source}" target="_blank" rel="noopener">${v.short}</a>` : ""}</td>`).join("") + "</tr>";
    $("#rows").innerHTML = html;
    $("#foot").textContent = "Under 1× is cheaper than GB300. Leading means at least " + pct(K.margin) + " cheaper. A dashed dot, and a gray figure in the table, is the vendor's nearest published figure. It is not a claim at the speed you picked. Solid dots are published at this speed; hollow means a price or comparison is assumed. At the fast end the rival is NVIDIA's own LPX rack, which has no price or power published to compare against.";
    $("#tiers").innerHTML = [null].concat(D.tiers).map(t => `<button data-tier="${t || 0}" class="${K.speed === t ? "on" : ""}">${t ? t + " tok/s" : "each vendor's own"}</button>`).join("");
  }

  // Models 5 and 6 for the selected chip's published rack: what each cooling design asks of it.
  function facility(p) {
    const f = p.facility;
    if (!f) return `<p><b>Cooling:</b> ${p.label} has no published maximum rack power or chip power, so airflow, coolant flow and cooling-unit counts are not computed.</p>`;
    const a = D.airflow, rise = K.air_rise, c = K.cooling === "published" ? f.native : K.cooling;
    let air = `air needs ${Math.round(f.air_cfm * 15 / rise).toLocaleString()} CFM per rack at a ${rise} K rise`;
    if (f.chip_w) {
      const t = a.inlet_c + a.preheat_k + rise / 2 + f.chip_w * (a.r_fixed + a.r_air * Math.pow(rise / 15, .8));
      air += `; a ${f.chip_w} W chip reaches ${t.toFixed(0)} C against the ${a.chip_limit_c} C limit${t > a.chip_limit_c ? ", so air does not hold it" : ""}`;
    }
    return `<p><b>Cooling at ${f.rack_kw} kW a rack</b> (selected: ${COOLING.find(x => x[0] === K.cooling)[1].toLowerCase()}${K.cooling === "published" ? ", " + f.native : ""}). In ${air}. In liquid, ${Math.round(f.lpm)} L/min per rack on ${Math.round(f.liquid_share * 100)}% cold-plate share; a cooling unit serves ${f.racks_per_cdu} such racks, so 100 racks need ${f.cdus_per_100} units. Immersion and the liquid unit have no public price here, so the design changes energy only, through PUE${c === "air" ? " and fan power" : ""}.</p>`;
  }

  function detail(res) {
    const { p, r, exact, note } = res.find(x => x.p.id === selected);
    const speed = fixed(p) ? "one claim, no speed" : Math.round(r.speed) + " tokens/s per user" + (exact ? "" : " (nearest published figure)");
    const between = exact && p.points.length === 2 && p.points.every(q => Math.abs(q.speed - r.speed) > 0.5) ? " (interpolated between two published points)" : "";
    $("#detail").innerHTML = `<h2>${p.label}</h2><p>${p.status}. Compared with ${p.versus}${K.restate && p.versus !== "GB300" ? `, normalized to GB300 NVL72 (÷${D.gb300_over[p.versus]}, a ratio that moves a lot with model and speed)` : ""}. ${p.workload}. ${speed}${between}.</p>` +
      (p.notes.length ? `<p><b>Assumptions and caveats:</b> ${p.notes.join(". ")}.</p>` : "") +
      `<p>${p.sources.map((u, i) => `<a href="${u}" target="_blank" rel="noopener">source ${i + 1}</a>`).join(" · ")}</p>` +
      facility(p) +
      `<p>${times(r.cost)} cost per token, ${times(r.x)} tokens per MW. To lead it needs ${pct(r.claim_needed)} of its claim to hold${r.claim_needed > 1 ? ", which is more than it claims" : ""}.</p><p>Spare servers needed: ${(r.spares * 100).toFixed(1)}% of the fleet, against ${(r.nv_spares * 100).toFixed(1)}% for GB300, at ${r.repair_h.toFixed(0)} h MTTR.</p>`;
  }

  const dirty = () => JSON.stringify(Object.assign({}, K, { speed: null })) !== JSON.stringify(Object.assign({}, D.knobs, { speed: null })) || D.processors.some(p => JSON.stringify(OWN[p.id]) !== JSON.stringify(D.own));
  function draw() {
    $("#reset").classList.toggle("dirty", dirty());
    $("#reset").disabled = !dirty();
    $("#asof").textContent = dirty() ? "Moved away from the published numbers" : "Showing the vendors' published numbers as of " + D.as_of;
    const res = D.processors.map(p => Object.assign({ p: p }, show(p)));
    chart(res); table(); detail(res);
  }

  // Knobs, grouped by the model each one comes from. [key, name, min, max, step, format]
  const GROUPS = [
    ["This chip", true, [["claim", "Realized performance vs. vendor claim", .05, 1.5, .05, pct], ["price", "System price (× assumed)", .25, 3, .05, times], ["fail", "Failure rate, AFR (× baseline)", .5, 10, .5, times], ["latency_us", "Collective latency, all-reduce (µs)", 1, 60, .1, v => v.toFixed(1) + " µs"], ["link_gb_s", "Scale-up link bandwidth (GB/s per direction)", 100, 1800, 50, v => v + " GB/s"]]],
    ["Economics and benchmarks", false, [["claim", "Realized performance, all vendor claims", .05, 1.5, .05, pct], ["margin", "Required cost advantage to switch", 0, .6, .05, pct], ["nv_price", "GB300 NVL72 system price (× TCO model)", .5, 1.5, .05, times]]],
    ["Reliability and sparing", false, [["fail", "AFR multiple, all hardware", .5, 10, .5, times], ["fleet", "Fleet size (servers)", 80, 4000, 80, v => v]]],
    ["Repair time (assumed)", false, [["response_min", "Mean time to respond, technician on site (min)", 15, 720, 15, v => v + " min"], ["vendor_share", "RMA rate, repairs needing a vendor part", 0, 1, .05, pct], ["vendor_wait_h", "RMA turnaround (hours)", 12, 336, 4, v => v + " h"]]],
    ["Cooling and energy", false, [["air_rise", "Server air ΔT (K)", 8, 25, .5, v => v + " K"], ["pue_air", "PUE, air-cooled hall", 1.1, 1.8, .01, v => v.toFixed(2)], ["pue_liquid", "PUE, liquid-cooled hall", 1.05, 1.4, .01, v => v.toFixed(2)], ["pue_immersion", "PUE, immersion-cooled hall", 1.02, 1.3, .01, v => v.toFixed(2)], ["energy", "Energy price (× $70/MWh)", .5, 4, .1, times]]],
  ];
  const LINKS = { 0: [["Interconnect", "network"]], 2: [["Fleet operations", "reliability"]], 3: [["Fleet operations", "reliability"]], 4: [["Facility: air", "airflow"], ["Facility: coolant", "coolant"]] };
  const COOLING = [["published", "As each vendor publishes"], ["air", "Air"], ["liquid", "Direct-to-chip liquid"], ["immersion", "Immersion"]];
  const CHECKS = { 1: [["restate", "Normalize older comparators (H200, B200) to GB300 NVL72"]], 2: [["locked", "Rack-local spares only (no cross-rack sparing)"]], 3: [["tray", "Tool-less blind-mate trays (vs. cabled FRU swap)"]] };

  function knobs() {
    const box = $("#knobs");
    box.innerHTML = '<div class="resetrow"><button id="reset">Reset to published numbers</button><span id="asof"></span></div>' + GROUPS.map(([title, open, list], g) =>
      `<details class="card" ${open ? "open" : ""}><summary>${g === 0 ? '<span id="who"></span>' : title}</summary>` +
      (LINKS[g] ? `<p class="glink">How it works: ${LINKS[g].map(([n, h]) => `<a href="#${h}" target="_top">${n}</a>`).join(" · ")}</p>` : "") +
      list.map(([key, name, min, max, step]) => `<label>${name}<output id="o${g}_${key}"></output><input type="range" data-g="${g}" data-k="${key}" min="${min}" max="${max}" step="${step}"></label>`).join("") +
      (g === 4 ? `<label>Cooling design, all challengers<select data-s="cooling">${COOLING.map(([v, n]) => `<option value="${v}">${n}</option>`).join("")}</select></label>` : "") +
      (CHECKS[g] || []).map(([key, name]) => `<div class="check"><input type="checkbox" id="c_${key}" data-c="${key}"><label for="c_${key}">${name}</label></div>`).join("") + "</details>").join("") +
      '';
    // One group open at a time, so the knobs never grow taller than the chart beside them and nothing needs to be pinned.
    box.addEventListener("toggle", e => { if (e.target.open) box.querySelectorAll("details[open]").forEach(d => { if (d !== e.target) d.open = false; }); }, true);
    box.addEventListener("input", e => {
      const el = e.target;
      if (el.dataset.s) K[el.dataset.s] = el.value;
      else if (el.dataset.c) K[el.dataset.c] = el.checked;
      else if (el.dataset.k) {
        const v = +el.value;
        if (el.dataset.g === "0") OWN[selected][el.dataset.k] = v; else K[el.dataset.k] = v;
      }
      sync(el); draw();
    });
    $("#reset").onclick = () => { Object.assign(K, D.knobs); Object.values(OWN).forEach(o => Object.assign(o, D.own)); sync(); draw(); };
  }
  function sync(skip) {
    GROUPS.forEach(([, , list], g) => list.forEach(([key, , , , , fmt]) => {
      const el = $(`input[data-g="${g}"][data-k="${key}"]`);
      const v = g === 0 ? OWN[selected][key] : (K[key] || 0);
      if (el !== skip) el.value = v;
      $(`#o${g}_${key}`).textContent = fmt(v);
      if (g === 0 && (key === "latency_us" || key === "link_gb_s")) el.closest("label").style.display = D.processors.find(p => p.id === selected).one_wafer ? "none" : "";
    }));
    $("select[data-s=cooling]").value = K.cooling;
    Object.values(CHECKS).flat().forEach(([key]) => $("#c_" + key).checked = K[key]);
    $("#who").textContent = D.processors.find(p => p.id === selected).label + ": adjustments";
  }
  root.addEventListener("click", e => {
    const tier = e.target.closest("[data-tier]");
    if (tier) { K.speed = +tier.dataset.tier || null; draw(); return; }
    const hit = e.target.closest("[data-id]");
    if (hit) { selected = hit.dataset.id; sync(); draw(); }
  });
  knobs(); sync(); draw();
}
