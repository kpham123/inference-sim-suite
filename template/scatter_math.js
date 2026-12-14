// Port of place() in compare.py. test_compare.py runs both and compares.
function atSpeed(p, speed) {
  const pts = p.points;
  if (pts[0].speed === null) return pts[0];
  const want = speed || p.speed;
  if (want < pts[0].speed - 0.5 || want > pts[pts.length - 1].speed + 0.5) return null;
  for (let i = 1; i < pts.length; i++) {
    const a = pts[i - 1], b = pts[i];
    if (want <= b.speed || i === pts.length - 1) {
      const f = Math.min(Math.max((want - a.speed) / (b.speed - a.speed), 0), 1);
      const mix = k => Math.exp(Math.log(a[k]) + f * (Math.log(b[k]) - Math.log(a[k])));
      return { speed: want, x: mix("x"), capex: mix("capex"), energy: mix("energy") };
    }
  }
  return Object.assign({}, pts[0], { speed: want });
}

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
// model 8
function repairHours(d, k) {
  return k.response_min / 60 + d.hands_h[k.tray ? "tray" : "cabled"] + k.vendor_share * k.vendor_wait_h;
}
// model 3: two all-reduces per layer
function netShare(n, speed, bw, lat) {
  const c = n.group_chips;
  const one = c < 2 ? 0 : lat * 1e-6 + 2 * (c - 1) / c * n.batch * n.hidden * n.bytes / (bw * 1e9 * n.efficiency);
  return 2 * n.layers * one * speed;
}
function netFactor(n, speed, bw, lat) {
  const before = 1 - netShare(n, speed, n.link_gb_s, n.latency_us), after = 1 - netShare(n, speed, bw, lat);
  return Math.max(after, 0.02) / Math.max(before, 0.02);
}
// model 5: fan power goes with flow cubed
function fanFactor(a, rise) {
  const share = r => 1000 / (1.2 * 1005 * r) * a.fan_pa * Math.pow(15 / r, 2) / a.fan_efficiency / 1000;
  return 1 + share(rise) - share(15);
}
const _spareCache = new Map();
function spareShare(d, chips, perRack, mult, k) {
  const key = [chips, perRack, mult, repairHours(d, k), k.fleet, k.locked].join("|");
  if (_spareCache.has(key)) return _spareCache.get(key);
  const v = spareShare0(d, chips, perRack, mult, k);
  if (_spareCache.size > 5000) _spareCache.clear();
  _spareCache.set(key, v);
  return v;
}
function spareShare0(d, chips, perRack, mult, k) {
  const r = d.reliability;
  const x = mult * (chips * r.chip_failures_per_year + r.server_failures_per_year) / 8760 * repairHours(d, k);
  const q = x / (1 + x), n = Math.round(k.fleet);
  if (k.locked) {
    const racks = Math.max(1, Math.round(n / perRack));
    return spares(perRack, q, Math.pow(r.full_capacity_target, 1 / racks)) * racks / (racks * perRack);
  }
  return spares(n, q, r.full_capacity_target) / n;
}

function place(d, p, knobs, own) {
  const k = Object.assign({}, d.knobs, knobs || {});
  const o = Object.assign({}, d.own, own || {});
  const b = atSpeed(p, k.speed);
  if (!b) return null;
  const g = k.restate ? (d.gb300_over[p.versus] || 1) : 1;
  const x0 = b.x / g, capex = b.capex * g, energy = b.energy * g;
  const pue = { air: k.pue_air, liquid: k.pue_liquid, immersion: k.pue_immersion };
  const cool = k.cooling === "published" ? p.cooling : k.cooling;
  const fans = cool === "air" ? fanFactor(d.airflow, k.air_rise) : 1;
  const pueP = pue[cool] / d.pue[p.cooling] * fans, pueN = pue.liquid / d.pue.liquid;
  const sp = 1 + spareShare(d, p.chips_per_server, 8, k.fail * o.fail, k);
  const sn = 1 + spareShare(d, d.tray, 18, k.fail, k);
  const claim = k.claim * o.claim;
  const net = netFactor(d.network, b.speed || 200, o.link_gb_s, o.latency_us);
  const unreachable = !p.one_wafer && netShare(d.network, b.speed || 200, o.link_gb_s, o.latency_us) >= 0.98;
  const cost = unreachable ? 999 : (capex * o.price * sp + energy * k.energy * pueP) / (claim * net) /
    ((1 - d.es) * k.nv_price * sn + d.es * k.energy * pueN);
  const limit = 1 - k.margin;
  const verdict = cost <= limit ? "displaces" : cost < 1 ? "cheaper" : "costs more";
  return { speed: b.speed, x: x0 * claim * net * pueN / pueP, cost: cost, verdict: verdict,
           unreachable: unreachable, claim_needed: claim * cost / limit, spares: sp - 1, nv_spares: sn - 1, network: net, repair_h: repairHours(d, k) };
}
if (typeof module !== "undefined") module.exports = { place: place };
