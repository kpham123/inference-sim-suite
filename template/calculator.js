/* __PRODUCT__ against __BASE__, from __VENDOR__'s published curve. Mounts into #cim-calc; needs curve.js (RackCurve) loaded first. */
(function () {
  var root = document.getElementById("cim-calc");
  if (!root) return;
  var M = window.RackCurve;
  if (!M) { root.textContent = "The calculator needs curve.js."; return; }

  // [input, label, unit, min, max, step, scale shown = model value / scale]
  var MAIN = [
    ["speed", "Speed per user", "tok/s", 50, __MAX__, 5, 1],
    ["users", "Users to serve", "", 1000, 100000, 1000, 1],
    ["k_price", "__PRODUCT__ rack price", "$M", 0.5, 12, 0.1, 1e6]
  ];
  var MORE = [
    ["g_price", "__BASE__ rack price", "$M", 1, 8, 0.01, 1e6],
    ["energy", "Energy price", "$/MWh", 20, 200, 5, 1]
  ];
  var P = Object.assign({}, M.DEFAULTS);
  new URLSearchParams(location.search).forEach(function (v, k) { if (k in P && isFinite(parseFloat(v))) P[k] = parseFloat(v); });

  var css = ".cim{--ci:var(--ink,#1f2328);--cm:var(--muted,#667085);--cr:var(--rule,#e5e7eb);--cb:var(--code-bg,#f4f5f7);--ca:var(--accent,#2563eb);color:var(--ci);font-size:13px;line-height:1.35;margin:1rem 0 1.25rem}" +
    ".cim *{box-sizing:border-box}" +
    ".cim .knobs{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px 22px}" +
    ".cim .knob{display:grid;grid-template-columns:1fr auto;align-items:center;gap:2px 8px}" +
    ".cim .knob label{font-weight:600}.cim .knob label span{font-weight:400;color:var(--cm);margin-left:4px}" +
    ".cim .knob input[type=number]{width:6.8em;font:inherit;font-size:16px;text-align:right;padding:3px 6px;border:1px solid var(--cr);border-radius:6px;background:transparent;color:var(--ci)}" +
    ".cim .knob input[type=range]{grid-column:1/-1;width:100%;height:30px;margin:0;accent-color:var(--ca);cursor:pointer}" +
    ".cim .tools{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0;align-items:center}" +
    ".cim button{font:inherit;padding:5px 12px;border:1px solid var(--cr);border-radius:6px;background:transparent;color:var(--ci);cursor:pointer}" +
    ".cim button[aria-pressed=true]{background:var(--ca);border-color:var(--ca);color:#fff}" +
    ".cim summary{cursor:pointer;font-weight:600;margin:4px 0 8px}" +
    ".cim .kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:12px 0}" +
    ".cim .kpi{border:1px solid var(--cr);border-radius:8px;padding:8px 10px;background:var(--cb)}.cim .kpi small,.cim .kpi i{display:block;font-style:normal;color:var(--cm);font-size:11px}" +
    ".cim .kpi b{display:block;font-size:20px;font-variant-numeric:tabular-nums}" +
    ".cim .charts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}" +
    ".cim .card{border:1px solid var(--cr);border-radius:8px;padding:9px 10px;min-width:0}.cim .card h4{margin:0 0 6px;font-size:13px}" +
    ".cim svg{display:block;width:100%;height:auto}" +
    ".cim .bar{display:grid;grid-template-columns:6.2em 1fr 4.6em;gap:6px;align-items:center;margin:4px 0}.cim .bar div{height:16px;border-radius:3px}.cim .bar b{text-align:right;font-variant-numeric:tabular-nums}" +
    ".cim .sub{color:var(--cm);font-size:11px;margin:8px 0 2px}" +
    "@media (max-width:700px){.cim .kpis{grid-template-columns:repeat(4,minmax(0,1fr));gap:4px;position:sticky;bottom:0;z-index:5;background:var(--bg,#fff);padding:6px 0;margin:6px 0}" +
    ".cim .kpi{padding:5px 6px}.cim .kpi b{font-size:15px}.cim .kpi small,.cim .kpi i{font-size:10px;line-height:1.2}.cim .knobs{gap:2px}.cim .knob input[type=number]{padding:1px 6px}.cim .charts{grid-template-columns:minmax(0,1fr)}}";
  var st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);

  root.className = "cim";
  root.innerHTML = '<div class="knobs" data-box="main"></div>' +
    '<div class="tools"><button type="button" data-reset style="margin-left:auto">Reset</button></div>' +
    '<details><summary>More inputs</summary><div class="knobs" data-box="more"></div></details>' +
    '<div class="kpis" data-out="kpis" aria-live="polite"></div>' +
    '<div class="charts">' +
    '<div class="card"><h4>Tokens/s per MW vs speed (__VENDOR__\'s curve)</h4><div data-out="c1"></div></div>' +
    '<div class="card"><h4>Facility MW needed vs speed</h4><div data-out="c2"></div></div>' +
    '<div class="card"><h4>$ per million tokens vs __PRODUCT__ rack price ($M)</h4><div data-out="c3"></div></div>' +
    '<div class="card"><h4>To serve your users</h4><div data-out="c4"></div></div></div>';
  var q = function (s) { return root.querySelector(s); };
  var out = function (n) { return q('[data-out="' + n + '"]'); };
  var knobs = [];

  function knob(def, box) {
    var key = def[0], k = def[6], id = "cim-" + key, d = document.createElement("div");
    d.className = "knob";
    d.innerHTML = '<label for="' + id + '">' + def[1] + (def[2] ? "<span>" + def[2] + "</span>" : "") + '</label>' +
      '<input id="' + id + '" type="number" inputmode="decimal" step="any" min="0">' +
      '<input type="range" aria-label="' + def[1] + '" min="' + def[3] + '" max="' + def[4] + '" step="' + def[5] + '">';
    var box_ = d.querySelector("input[type=number]"), range = d.querySelector("input[type=range]");
    range.oninput = function () { P[key] = parseFloat(range.value) * k; box_.value = range.value; draw(); };
    box_.oninput = function () { var v = parseFloat(box_.value); if (isFinite(v) && v > 0) { P[key] = v * k; range.value = v; draw(); } };
    box.appendChild(d);
    knobs.push(function () { var v = +(P[key] / k).toFixed(3); box_.value = v; range.value = v; });
  }
  MAIN.forEach(function (d) { knob(d, q('[data-box="main"]')); });
  MORE.forEach(function (d) { knob(d, q('[data-box="more"]')); });
  q("[data-reset]").onclick = function () { P = Object.assign({}, M.DEFAULTS); sync(); draw(); };
  function sync() { knobs.forEach(function (f) { f(); }); }

  function num(v) {
    if (!isFinite(v)) return "n/a";
    if (v >= 1000) return Math.round(v).toLocaleString("en-US");
    if (v >= 100) return v.toFixed(0);
    if (v >= 10) return v.toFixed(1);
    return v.toFixed(2);
  }
  function whole(v) { return Math.round(v).toLocaleString("en-US"); }
  function run(over) { return M.run(Object.assign({}, P, over)); }
  function tick(v) { return v >= 1e6 ? +(v / 1e6).toFixed(1) + "M" : v >= 1000 ? +(v / 1000).toFixed(0) + "K" : +v.toFixed(v < 10 ? 1 : 0) + ""; }

  // series: [{f, color}] sampled over [lo, hi]; null leaves a gap; log=true uses a log y axis
  function chart(el, lo, hi, cur, series, opt) {
    var W = Math.max(240, el.clientWidth || 320), H = 180, L = 44, R = 12, T = 12, B = 34;
    var all = [], i, x;
    series.forEach(function (s) { s.pts = []; for (i = 0; i <= 160; i++) { x = lo + (hi - lo) * i / 160; var v = s.f(x); s.pts.push([x, v]); if (v !== null && isFinite(v)) all.push(v); } });
    var ymax = Math.max.apply(null, all), ymin = Math.min.apply(null, all);
    var a, b, Y;
    if (opt.log) { a = Math.floor(Math.log10(ymin)); b = Math.ceil(Math.log10(ymax)); Y = function (v) { return H - B - (Math.log10(v) - a) / (b - a) * (H - B - T); }; }
    else { ymax = (opt.ymax || ymax) * 1.08; Y = function (v) { return H - B - v / ymax * (H - B - T); }; }
    var X = function (v) { return L + (v - lo) / (hi - lo) * (W - L - R); };
    var s = '<svg viewBox="0 0 ' + W + " " + H + '" role="img">';
    var ticks = []; if (opt.log) { for (i = a; i <= b; i++) ticks.push(Math.pow(10, i)); } else { for (i = 0; i <= 3; i++) ticks.push(ymax * i / 3); }
    ticks.forEach(function (v) { s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(v || (opt.log ? 1 : 0)) + '" y2="' + Y(v || (opt.log ? 1 : 0)) + '" stroke="var(--cr)"/><text x="' + (L - 5) + '" y="' + (Y(v || (opt.log ? 1 : 0)) + 4) + '" font-size="10" text-anchor="end" fill="var(--cm)">' + (opt.money ? "$" + tick(v) : tick(v)) + "</text>"; });
    for (i = 0; i <= 4; i++) { x = lo + (hi - lo) * i / 4; s += '<text x="' + X(x) + '" y="' + (H - B + 13) + '" font-size="10" text-anchor="' + (i === 4 ? "end" : "middle") + '" fill="var(--cm)">' + +x.toFixed(x < 20 ? 1 : 0) + "</text>"; }
    series.forEach(function (se, k) {
      var d = "", pen = false;
      se.pts.forEach(function (p) { if (p[1] === null || !isFinite(p[1]) || (!opt.log && p[1] > ymax)) { pen = false; return; } d += (pen ? "L" : "M") + X(p[0]).toFixed(1) + "," + Y(p[1]).toFixed(1); pen = true; });
      s += '<path d="' + d + '" fill="none" stroke="' + se.color + '" stroke-width="2.5"/>';
      var v = se.f(cur);
      if (v !== null && isFinite(v) && cur >= lo && cur <= hi && (opt.log || v <= ymax)) s += '<circle cx="' + X(cur) + '" cy="' + Y(v) + '" r="4.5" fill="' + se.color + '"/>';
      s += '<rect x="' + (L + k * 100) + '" y="' + (H - 10) + '" width="9" height="9" fill="' + se.color + '"/><text x="' + (L + k * 100 + 13) + '" y="' + (H - 2) + '" font-size="10" fill="var(--ci)">' + se.name + "</text>";
    });
    if (cur >= lo && cur <= hi) s += '<line x1="' + X(cur) + '" x2="' + X(cur) + '" y1="' + T + '" y2="' + (H - B) + '" stroke="var(--cm)" stroke-dasharray="3 3"/>';
    el.innerHTML = s + "</svg>";
  }
  function bars(title, gpu, cim, fmt) {
    var mx = Math.max(gpu, cim) || 1;
    var row = function (l, v, c) { return '<div class="bar"><span>' + l + '</span><span><div style="width:' + (isFinite(v) ? Math.max(v / mx * 100, 2) : 0) + "%;background:" + c + '"></div></span><b>' + fmt(v) + "</b></div>"; };
    return '<div class="sub">' + title + "</div>" + row("__BASE__", gpu, "var(--cm)") + row("__PRODUCT__", cim, "var(--ca)");
  }
  function kpi(l, v, sub) { return '<div class="kpi"><small>' + l + "</small><b>" + v + "</b><i>" + sub + "</i></div>"; }

  function draw() {
    var o = M.run(P), k = o.k, g = o.g, none = "not plotted";
    var kOut = k === null;
    out("kpis").innerHTML =
      kpi("Facility power", kOut ? "n/a" : num(k.mw) + " MW", g ? "vs " + num(g.mw) + " MW on __BASE__" : "__BASE__ " + none) +
      kpi("Racks needed", kOut ? "n/a" : whole(k.racks), g ? "vs " + whole(g.racks) + " __BASE__" : "__BASE__ " + none) +
      kpi("Per million tokens", kOut ? "n/a" : "$" + num(k.cost), g ? "vs $" + num(g.cost) + " on __BASE__" : "__BASE__ " + none) +
      kpi("Users per __PRODUCT__ rack", kOut ? "n/a" : whole(k.users_per_rack), "at this speed");
    var ca = "var(--ca)", cm = "var(--cm)";
    var of = function (key, field) { return function (x) { var r = run({ speed: x }); return r[key] ? r[key][field] : null; }; };
    chart(out("c1"), 50, __MAX__, P.speed, [{ name: "__PRODUCT__", color: ca, f: of("k", "tpmw") }, { name: "__BASE__", color: cm, f: of("g", "tpmw") }], { log: true });
    chart(out("c2"), 50, __MAX__, P.speed, [{ name: "__PRODUCT__", color: ca, f: of("k", "mw") }, { name: "__BASE__", color: cm, f: of("g", "mw") }], { log: true });
    var hi = Math.max(12, P.k_price / 1e6);
    var series = [{ name: "__PRODUCT__", color: ca, f: function (x) { var r = run({ k_price: x * 1e6 }); return r.k ? r.k.cost : null; } }];
    if (g) series.push({ name: "__BASE__", color: cm, f: function () { return g.cost; } });
    chart(out("c3"), 0.5, hi, P.k_price / 1e6, series, { money: true });
    out("c4").innerHTML = k && g ? bars("Facility MW", g.mw, k.mw, num) + bars("Racks", g.racks, k.racks, whole) +
      bars("$ per million tokens", g.cost, k.cost, function (v) { return "$" + num(v); }) +
      '<div class="sub">Costs cover racks and energy. __PRODUCT__ matches __BASE__ per token at $' + num(o.parity_price / 1e6) + "M a rack.</div>" :
      '<div class="sub">' + (k ? "__VENDOR__ plots __BASE__ only up to about __BASE_END__ tokens/s per user. __PRODUCT__ needs " + num(k.mw) + " MW and " + whole(k.racks) + " racks here." : "Outside the plotted range.") + "</div>";
  }

  sync(); draw();
  var t; window.addEventListener("resize", function () { clearTimeout(t); t = setTimeout(draw, 150); });
})();
