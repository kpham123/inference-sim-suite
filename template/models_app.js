// The five models as live widgets: sliders with defaults, numbers and a chart that move together.
// The math below is a port of m3, m4, m5, m6, m7 and m8; test_models_web.py runs both and compares.
const M = (() => {
  const RHO = 1.2, CP = 1005, CFM = 2118.88, DESIGN = 15;
  function tail(n, q, k) {
    if (k >= n) return 0;
    let lt = n * Math.log(1 - q), top = lt;
    const terms = [lt];
    for (let i = 1; i <= k; i++) { lt += Math.log((n - i + 1) / i * q / (1 - q)); terms.push(lt); if (lt > top) top = lt; }
    let sum = 0;
    for (const t of terms) sum += Math.exp(t - top);
    return Math.max(0, 1 - Math.exp(top) * sum);
  }
  function spares(needed, q, target) {
    const ok = s => tail(needed + s, q, s) <= 1 - target;
    if (ok(0)) return 0;
    let lo = 0, hi = 1;
    while (!ok(hi) && hi < 1e6) { lo = hi; hi *= 2; }
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (ok(mid)) hi = mid; else lo = mid; }
    return hi;
  }

  function net(D, k) {                       // model 3
    const n = D.network, c = k.chips;
    const one = c < 2 ? 0 : k.latency * 1e-6 + 2 * (c - 1) / c * n.batch * n.hidden * n.bytes / (k.link * 1e9 * k.eff);
    return { share: 2 * n.layers * one * k.speed, per_token_ms: 2 * n.layers * one * 1000, budget_ms: 1000 / k.speed };
  }
  function flow(w, rise) { return w / (RHO * CP * rise); }
  function fanW(w, rise, a) { const q = flow(w, rise); return q * a.fan_pa * Math.pow(q / flow(w, DESIGN), 2) / a.fan_efficiency; }
  function chipT(cw, rise, a) { return a.inlet_c + a.preheat_k + rise / 2 + cw * (a.r_fixed + a.r_air * Math.pow(rise / DESIGN, .8)); }
  function air(D, k) {                       // model 5
    const a = Object.assign({}, D.airflow, { fan_pa: k.fan_pa, r_air: k.r_air });
    const w = k.rack_kw * 1000 / k.servers, q = flow(w, k.rise);
    const base = chipT(0, k.rise, a);
    return { cfm_server: q * CFM, cfm_rack: q * CFM * k.servers, fan_w: fanW(w, k.rise, a), fan_share: fanW(w, k.rise, a) / w,
             chip_c: chipT(k.chip_w, k.rise, a), limit_w: (a.chip_limit_c - base) / (chipT(1, k.rise, a) - base), server_kw: w / 1000 };
  }
  function rel(D, k) {                       // models 7 and 8
    const r = D.reliability, hands = D.hands_h[k.tray ? "tray" : "cabled"];
    const repair = k.response / 60 + hands + k.vendor_share * k.vendor_wait;
    const x = k.mult * (k.chips * r.chip_failures_per_year + r.server_failures_per_year) / 8760 * repair, q = x / (1 + x);
    const n = Math.round(k.fleet), racks = Math.max(1, Math.round(n / 8));
    if (q >= 0.5) return { repair_h: repair, hands_h: hands, wait_h: k.vendor_share * k.vendor_wait, down: q, swamped: true, anywhere: null, locked: null, anywhere_share: 1, locked_share: 1 };
    const anywhere = spares(n, q, r.full_capacity_target);
    const locked = spares(8, q, Math.pow(r.full_capacity_target, 1 / racks)) * racks;
    return { repair_h: repair, hands_h: hands, wait_h: k.vendor_share * k.vendor_wait, down: q, anywhere: anywhere, locked: locked,
             anywhere_share: anywhere / n, locked_share: locked / (racks * 8) };
  }
  function friction(c, lpm, dia, len) {
    const d = dia / 1000, v = lpm / 60000 / (Math.PI * d * d / 4), re = c.density * v * d / c.viscosity;
    const f = 0.25 / Math.pow(Math.log10(c.roughness_mm / dia / 3.7 + 5.74 / Math.pow(re, .9)), 2);
    return { kpa: f * len / d * c.density * v * v / 2 / 1000, v: v };
  }
  function cool(D, k) {                      // model 6
    const c = D.coolant, wet = k.kw * k.share, lpm = wet / (c.density * c.cp_kj_kgk * k.rise) * 60000;
    const byHeat = Math.floor(c.cdu_kw / wet), byFlow = Math.floor(k.cdu_lpm / lpm), per = Math.max(Math.min(byHeat, byFlow), 0);
    const h = per ? friction(c, per * lpm, c.header_mm, k.header_m) : { kpa: NaN, v: NaN };
    const need = h.kpa + c.rack_drop_kpa;
    return { wet_kw: wet, rack_lpm: lpm, by_heat: byHeat, by_flow: byFlow, per_cdu: per, cdus: per ? Math.ceil(k.racks / per) + 1 : NaN,
             header_kpa: h.kpa, velocity: h.v, need_kpa: need, margin_kpa: k.cdu_kpa - need };
  }
  function power(D, k) {                     // model 4
    const p = D.power, amps = k.kw * 1000 / k.volts;
    const rating = p.busbar_amps.slice().sort((a, b) => a - b).find(r => r >= amps);
    return { none: Math.ceil(k.kw / p.shelf_kw_n0), spare_supply: Math.ceil(k.kw / p.shelf_kw_n1), spare_shelf: Math.ceil(k.kw / p.shelf_kw_n0) + 1,
             two_feeds: Math.ceil(k.kw / p.shelf_kw_nn), amps: amps, loss_w: amps * amps * k.mohm / 1000, drop_v: amps * k.mohm / 1000,
             rating: rating === undefined ? null : rating, share: rating === undefined ? null : amps / rating };
  }
  return { net: net, air: air, rel: rel, cool: cool, power: power, flow: flow, fanW: fanW, chipT: chipT };
})();
if (typeof module !== "undefined") module.exports = { M: M };

function mountModels(D) {
  const $ = (e, s) => e.querySelector(s);
  const f0 = v => Math.round(v).toLocaleString("en-US"), f1 = v => v.toFixed(1), pc = v => Math.round(v * 100) + "%", pc1 = v => (v * 100).toFixed(1) + "%";
  const INK = "var(--ink,#111)", INK2 = "var(--ink2,#666)", RULE = "var(--rule,#d0d5dd)", BLUE = "#2a78d6", ORANGE = "#c76a00", GREEN = "#0a8a0a", RED = "#c0392b";

  // A small line chart. series: [{pts:[[x,y]...], color, label, dash}], marks: [[x,y,color]], hlines: [[y,label]]
  function chart(o) {
    const W = 560, H = 280, L = 66, R = 90, T = 10, B = 40, [x0, x1] = o.x, [y0, y1] = o.y;
    const sx = v => L + (v - x0) / (x1 - x0) * (W - L - R), sy = v => H - B - (Math.min(Math.max(v, y0), y1) - y0) / (y1 - y0) * (H - T - B);
    let s = "";
    const ticks = (a, b, n) => { const out = []; for (let i = 0; i <= n; i++) out.push(a + (b - a) * i / n); return out; };
    ticks(y0, y1, 4).forEach(v => s += `<line x1="${L}" x2="${W - R}" y1="${sy(v)}" y2="${sy(v)}" stroke="${RULE}"/><text x="${L - 6}" y="${sy(v) + 4}" text-anchor="end">${o.yfmt(v)}</text>`);
    ticks(x0, x1, 4).forEach(v => s += `<text x="${sx(v)}" y="${H - B + 16}" text-anchor="middle">${o.xfmt(v)}</text>`);
    const labels = [];
    (o.hlines || []).forEach(([v, t]) => { s += `<line x1="${L}" x2="${W - R}" y1="${sy(v)}" y2="${sy(v)}" stroke="${RED}" stroke-dasharray="5 4"/>`; labels.push([sy(v), t, RED]); });
    o.series.forEach(se => {
      s += `<polyline fill="none" stroke="${se.color}" stroke-width="2" ${se.dash ? 'stroke-dasharray="6 4"' : ""} points="${se.pts.map(([x, y]) => sx(x).toFixed(1) + "," + sy(y).toFixed(1)).join(" ")}"/>`;
      labels.push([sy(se.pts[se.pts.length - 1][1]), se.label, se.color]);
    });
    labels.sort((a, b) => a[0] - b[0]);
    labels.forEach((l, i) => { if (i && l[0] < labels[i - 1][0] + 14) l[0] = labels[i - 1][0] + 14; s += `<text x="${W - R + 4}" y="${l[0] + 4}" style="fill:${l[2]}">${l[1]}</text>`; });
    (o.marks || []).forEach(([x, y, c]) => s += `<circle cx="${sx(x)}" cy="${sy(y)}" r="6" fill="${c}" stroke="var(--bg,#fff)" stroke-width="2"/>`);
    s += `<text x="${(L + W - R) / 2}" y="${H - 6}" text-anchor="middle">${o.xlabel}</text><text transform="translate(12 ${(T + H - B) / 2}) rotate(-90)" text-anchor="middle">${o.ylabel}</text>`;
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${o.alt}" class="mw-svg"><style>.mw-svg text{font:14px system-ui,sans-serif;fill:${INK2}}</style>${s}</svg>`;
  }
  const sweep = (a, b, n, fn) => Array.from({ length: n + 1 }, (_, i) => { const x = a + (b - a) * i / n; return [x, fn(x)]; });

  // [key, label, min, max, step, default, format]
  const SPECS = {
    network: {
      knobs: [["speed", "Tokens per second per user", 50, 400, 10, 200, v => v], ["chips", "Chips sharing one model", 2, 16, 1, D.network.group_chips, v => v],
              ["link", "Link bandwidth (GB/s per direction)", 100, 1800, 50, D.network.link_gb_s, v => v], ["latency", "All-reduce latency at 64 KiB (µs)", 1, 60, .1, D.network.latency_us, f1],
              ["eff", "Link bandwidth efficiency", .5, 1, .01, D.network.efficiency, v => v.toFixed(2)]],
      presets: [["In-switch reduction (NVLS)", { latency: D.network.latency_us, eff: D.network.efficiency }], ["Ring", { latency: D.network.ring_latency_us, eff: D.network.ring_efficiency }]],
      run(k) {
        const o = M.net(D, k);
        return { out: o.share >= 1 ? `The network alone would take <b>${f1(o.per_token_ms)} ms</b> of a ${f1(o.budget_ms)} ms token, so this speed cannot be reached.` : `<b>${pc(o.share)}</b> of each token's ${f1(o.budget_ms)} ms goes to the network (${f1(o.per_token_ms)} ms).`,
          fig: chart({ x: [0, 60], y: [0, 1], xfmt: v => f0(v), yfmt: pc, xlabel: "All-reduce latency (µs)", ylabel: "Share of token time on the network",
            alt: "Share of each token's time on the network against all-reduce latency, one line per link speed, with the chosen setting marked",
            series: [100, 450, 900, 1800].map((bw, i) => ({ label: bw + " GB/s", color: [RED, ORANGE, BLUE, GREEN][i], pts: sweep(1, 60, 59, x => Math.min(1, M.net(D, Object.assign({}, k, { link: bw, latency: x })).share)) })),
            marks: [[k.latency, Math.min(1, o.share), INK]] }) };
      } },
    airflow: {
      knobs: [["rack_kw", "Rack power (kW)", 10, 140, 1, 40, v => v], ["servers", "Servers per rack", 4, 18, 1, 8, v => v], ["rise", "Air temperature rise (K)", 8, 24, .5, 15, v => v],
              ["chip_w", "Chip power (W)", 100, 1000, 10, 350, v => v], ["fan_pa", "Server pressure drop at 15 K (Pa)", 200, 1000, 10, D.airflow.fan_pa, v => v],
              ["r_air", "Heatsink to air resistance at 15 K (K/W)", .02, .15, .005, D.airflow.r_air, v => v.toFixed(3)]],
      run(k) {
        const o = M.air(D, k), t = r => M.air(D, Object.assign({}, k, { rise: r }));
        return { out: `<b>${f0(o.cfm_rack)} CFM</b> a rack (${f0(o.cfm_server)} per ${f1(o.server_kw)} kW server). Fans take <b>${pc1(o.fan_share)}</b> of server power. A ${k.chip_w} W chip reaches <b>${f0(o.chip_c)} C</b> against the ${D.airflow.chip_limit_c} C limit${o.chip_c > D.airflow.chip_limit_c ? ", so air does not hold it" : ""}; the most this air holds is ${f0(o.limit_w)} W.`,
          fig: chart({ x: [8, 24], y: [25, 125], xfmt: f0, yfmt: f0, xlabel: "Air temperature rise (K)", ylabel: "Chip temperature (C)", alt: "Chip temperature against air temperature rise with the limit marked",
            series: [{ label: "chip", color: BLUE, pts: sweep(8, 24, 32, r => t(r).chip_c) }], hlines: [[D.airflow.chip_limit_c, "limit"]], marks: [[k.rise, o.chip_c, INK]] }) +
            chart({ x: [8, 24], y: [0, .32], xfmt: f0, yfmt: pc, xlabel: "Air temperature rise (K)", ylabel: "Fan share of server power", alt: "Fan power as a share of server power against air temperature rise",
              series: [{ label: "fans", color: ORANGE, pts: sweep(8, 24, 32, r => t(r).fan_share) }], marks: [[k.rise, Math.min(o.fan_share, .32), INK]] }) };
      },
      extra(host) {
        const c = D.cfd, st = { f: "speed" };
        const box = document.createElement("div"); box.className = "mw-cfd";
        host.appendChild(box);
        const draw = () => {
          const d = c.cases.ducted, g = c.cases.gaps;
          box.innerHTML = `<h4>Where the air goes: OpenFOAM, one 4U server, ${f0(d.cells)} cells (a stored result, not recomputed here)</h4>` +
            `<div class="mw-row">${[["speed", "Air speed"], ["temperature", "Air temperature"]].map(([v, n]) => `<button data-f="${v}" aria-pressed="${st.f === v}">${n}</button>`).join("")}</div>` +
            `<img src="${c.images[st.f]}" alt="${st.f === "speed" ? "Air speed" : "Air temperature"} in a horizontal slice through the server, heatsinks filling the cross section on the left and gaps around them on the right; air flows down the page">` +
            `<p>Left, heatsinks fill the cross section: <b>${pc(d.through_heatsinks)}</b> of the air goes through them at ${f0(d.pressure_pa)} Pa. Right, gaps around them: <b>${pc(g.through_heatsinks)}</b> at ${f0(g.pressure_pa)} Pa. ` +
            `Heat balance: ${d.rise_k.toFixed(2)} K rise against ${d.rise_1d_k.toFixed(2)} K by hand. ` +
            `${st.f === "speed" ? "Darker is faster; speeds above 6 m/s are drawn darkest." : "Darker is hotter, from the 25 C inlet to 78 C, the hottest air in the slice; this is air, not chip temperature."} Slice 4.4 cm above the floor of the 17.6 cm server. Orange lines mark the heatsinks.</p>`;
        };
        box.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; st.f = b.dataset.f; draw(); });
        draw();
      } },
    reliability: {
      knobs: [["fleet", "Fleet size (servers)", 80, 4000, 80, 800, v => v], ["mult", "Failure rate (× the Llama 3 rate)", .5, 10, .5, 1, v => v + "×"], ["chips", "Chips per server", 1, 16, 1, 8, v => v],
              ["response", "Time to reach the rack (min)", 15, 720, 15, D.serviceability.response_min, v => v], ["vendor_share", "Repairs that wait for a vendor part", 0, 1, .05, D.reliability.vendor_return_share, pc],
              ["vendor_wait", "Vendor part turnaround (h)", 12, 336, 4, D.serviceability.vendor_wait_h, v => v]],
      checks: [["tray", "Cable-free tray (a one-unit swap)", false]],
      run(k) {
        const o = M.rel(D, k), at = m => M.rel(D, Object.assign({}, k, { mult: m }));
        if (o.swamped) return { out: `A failed server is out <b>${f1(o.repair_h)} h</b> and the fleet fails faster than it is repaired: on average ${pc(o.down)} of the servers are down, so no number of spares holds ${pc(D.reliability.full_capacity_target)} of the time. Shorten the repair or lower the failure rate.`,
          fig: chart({ x: [0, 10], y: [0, .5], xfmt: v => (Math.round(v * 10) / 10) + "×", yfmt: pc, xlabel: "Failure rate, × Llama 3", ylabel: "Spare servers, share of fleet", alt: "No spare count holds the fleet at these settings", series: [{ label: "any rack", color: BLUE, pts: sweep(.5, 10, 19, m => Math.min(at(m).anywhere_share, .5)) }, { label: "own rack", color: ORANGE, pts: sweep(.5, 10, 19, m => Math.min(at(m).locked_share, .5)) }], marks: [] }) };
        return { out: `A failed server is out <b>${f1(o.repair_h)} h</b> (${f1(k.response / 60 + o.hands_h)} to reach the rack and do the work, ${f1(o.wait_h)} expected waiting for parts). To hold every server up ${pc(D.reliability.full_capacity_target)} of the time: <b>${o.anywhere} spares</b> (${pc1(o.anywhere_share)}) if a spare fits anywhere, <b>${o.locked} spares</b> (${pc1(o.locked_share)}) if each rack needs its own.`,
          fig: chart({ x: [0, 10], y: [0, .5], xfmt: v => (Math.round(v * 10) / 10) + "×", yfmt: pc, xlabel: "Failure rate, × Llama 3", ylabel: "Spare servers, share of fleet", alt: "Spare servers as a share of the fleet against failure rate, for spares that fit anywhere and for rack-local spares",
            series: [{ label: "any rack", color: BLUE, pts: sweep(.5, 10, 19, m => at(m).anywhere_share) }, { label: "own rack", color: ORANGE, pts: sweep(.5, 10, 19, m => at(m).locked_share) }],
            marks: [[k.mult, o.anywhere_share, BLUE], [k.mult, Math.min(o.locked_share, .5), ORANGE]] }) };
      } },
    coolant: {
      knobs: [["kw", "Rack power (kW)", 20, 140, 1, 60, v => v], ["share", "Heat taken by cold plates", .3, 1, .05, D.coolant.liquid_share, pc], ["rise", "Coolant temperature rise (K)", 4, 20, 1, D.coolant.rise_k, v => v],
              ["header_m", "Header length (m)", 10, 200, 5, D.coolant.header_m, v => v], ["racks", "Racks to cool", 10, 400, 10, 100, v => v]],
      presets: [["Unit with N+1 pumps: 1,800 L/min at 1.98 bar", { cdu_lpm: 1800, cdu_kpa: 198 }], ["Unit on one pump: 1,200 L/min at 2.44 bar", { cdu_lpm: 1200, cdu_kpa: 244 }]],
      hidden: { cdu_lpm: D.coolant.cdu_lpm, cdu_kpa: D.coolant.cdu_kpa },
      run(k) {
        const o = M.cool(D, k);
        return { out: `<b>${f0(o.rack_lpm)} L/min</b> a rack (${(o.rack_lpm / o.wet_kw).toFixed(2)} L/min per kW of liquid heat). One ${D.coolant.cdu_name} serves <b>${o.per_cdu} racks</b>: flow allows ${o.by_flow}, rated heat allows ${o.by_heat}. ${k.racks} racks need <b>${o.cdus} units</b>, one spare. Pressure: rack ${f0(D.coolant.rack_drop_kpa)} plus header ${f0(o.header_kpa)} = ${f0(o.need_kpa)} kPa of ${f0(k.cdu_kpa)} kPa${o.margin_kpa < 0 ? ", short" : ""}.`,
          fig: chart({ x: [20, 140], y: [0, 100], xfmt: f0, yfmt: f0, xlabel: "Rack power (kW)", ylabel: "Racks per cooling unit", alt: "Racks one cooling unit can serve against rack power, limited by pump flow and by rated heat",
            series: [{ label: "pump flow", color: BLUE, pts: sweep(20, 140, 60, kw => M.cool(D, Object.assign({}, k, { kw: kw })).by_flow) }, { label: "rated heat", color: ORANGE, pts: sweep(20, 140, 60, kw => M.cool(D, Object.assign({}, k, { kw: kw })).by_heat), dash: true }],
            marks: [[k.kw, Math.min(o.per_cdu, 100), INK]] }) };
      } },
    power: {
      knobs: [["kw", "Rack power (kW)", 10, 300, 1, 40, v => v], ["volts", "Busbar voltage (V)", 48, 800, 2, D.power.bus_volts, v => v], ["mohm", "Busbar path resistance (mΩ)", .02, .5, .01, D.power.path_mohm, v => v.toFixed(2)]],
      run(k) {
        const o = M.power(D, k);
        return { out: `Shelves of ${D.power.shelf_kw_n0} kW: <b>${o.none}</b> with no spare, <b>${o.spare_shelf}</b> with a spare shelf, ${o.spare_supply} counting one spare supply per shelf, ${o.two_feeds} if two feeds must each carry the rack. Busbar current <b>${f0(o.amps)} A</b>${o.rating ? `, ${pc(o.share)} of a ${f0(o.rating)} A busbar (the smallest listed rating that carries it: ${D.power.busbar_amps.map(f0).join(", ")} A)` : ", past every listed busbar"}; ${f0(o.loss_w)} W lost across ${k.mohm.toFixed(2)} mΩ (${f1(o.drop_v)} V drop).${k.kw > D.power.low_volt_limit_kw && k.volts <= 60 ? " Past the ~" + D.power.low_volt_limit_kw + " kW where NVIDIA puts the limit of 54 V racks." : ""}`,
          fig: chart({ x: [0, 320], y: [0, 6000], xfmt: f0, yfmt: f0, xlabel: "Rack power (kW)", ylabel: "Busbar current (A)", alt: "Busbar current against rack power at 50 V, 400 V and 800 V, with the chosen setting marked",
            series: [[50, BLUE], [400, ORANGE], [800, GREEN]].map(([v, c]) => ({ label: v + " V", color: c, pts: sweep(0, 320, 32, kw => kw * 1000 / v) })), hlines: [[1400, "1,400 A"]], marks: [[k.kw, Math.min(o.amps, 6000), INK]] }) };
      } },
  };

  Object.keys(SPECS).forEach(name => {
    const host = document.getElementById("model-" + name);
    if (!host) return;
    const sp = SPECS[name], K = {}, dflt = {};
    sp.knobs.forEach(([key, , , , , d]) => { K[key] = d; dflt[key] = d; });
    (sp.checks || []).forEach(([key, , d]) => { K[key] = d; dflt[key] = d; });
    Object.assign(K, sp.hidden || {}); Object.assign(dflt, sp.hidden || {});
    host.classList.add("mw");
    host.innerHTML = `<div class="mw-grid"><div class="mw-knobs"><div class="mw-row"><button class="mw-reset">Reset to defaults</button><span class="mw-note"></span></div>` +
      (sp.presets ? `<div class="mw-row">${sp.presets.map(([n], i) => `<button data-preset="${i}">${n}</button>`).join("")}</div>` : "") +
      sp.knobs.map(([key, label, min, max, step]) => `<label>${label}<output data-o="${key}"></output><input type="range" data-k="${key}" min="${min}" max="${max}" step="${step}"></label>`).join("") +
      (sp.checks || []).map(([key, label]) => `<div class="mw-check"><input type="checkbox" id="mw-${name}-${key}" data-c="${key}"><label for="mw-${name}-${key}">${label}</label></div>`).join("") +
      `</div><div class="mw-view"><p class="mw-out"></p><div class="mw-fig"></div></div></div>`;
    const fmt = {}; sp.knobs.forEach(([key, , , , , , f]) => fmt[key] = f);
    const draw = () => {
      sp.knobs.forEach(([key]) => { $(host, `input[data-k=${key}]`).value = K[key]; $(host, `[data-o=${key}]`).textContent = fmt[key](K[key]); });
      (sp.checks || []).forEach(([key]) => $(host, `input[data-c=${key}]`).checked = K[key]);
      const moved = Object.keys(dflt).some(k => K[k] !== dflt[k]);
      const rb = $(host, ".mw-reset"); rb.disabled = !moved; rb.classList.toggle("dirty", moved);
      host.querySelectorAll("[data-preset]").forEach(b => { const pr = sp.presets[+b.dataset.preset][1]; b.setAttribute("aria-pressed", Object.keys(pr).every(key => Math.abs(K[key] - pr[key]) < 1e-9)); });
      $(host, ".mw-note").textContent = moved ? "Moved away from the defaults" : "Showing the defaults";
      const r = sp.run(K); $(host, ".mw-out").innerHTML = r.out; $(host, ".mw-fig").innerHTML = r.fig;
    };
    host.addEventListener("input", e => { const el = e.target; if (el.dataset.k) K[el.dataset.k] = +el.value; else if (el.dataset.c) K[el.dataset.c] = el.checked; draw(); });
    host.addEventListener("click", e => {
      const b = e.target.closest("button"); if (!b) return;
      if (b.classList.contains("mw-reset")) Object.assign(K, dflt);
      else if (b.dataset.preset) Object.assign(K, sp.presets[+b.dataset.preset][1]);
      else return;
      draw();
    });
    draw();
    if (sp.extra) sp.extra(host);
  });
}
