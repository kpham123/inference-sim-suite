#!/usr/bin/env python3
"""Model 1, capacity and cost, for any target. Throughput comes only from what the company has published.

Decides: speed tier, rack count, product rack price at cost parity with the baseline.
Checked against: the vendor's own statements (test_m1.py).
Cannot tell you: anything the published figures leave out (model, context length, precision).
A speed the company has not published returns None; nothing is extrapolated.
usage: m1_capacity_cost.py [target]      (default: normal)
"""
import math
import sys

import target as T


def curves(t):
    """(product, baseline) as sorted lists of (speed, tok/s per MW). Either may be empty."""
    perf = t["performance"]
    if perf["kind"] == "points":
        return tuple(sorted((p["speed"], p.get("tok_s_per_mw")) for p in perf.get(side) or []) for side in ("product", "baseline"))
    a = perf["pixel_axes"]
    out = []
    for side in ("product_px", "baseline_px"):
        pts = []
        for pair in (perf.get(side) or "").split():
            x, y = map(float, pair.split(","))
            pts.append(((x - a["x0_px"]) * a["x_ref_value"] / (a["x_ref_px"] - a["x0_px"]),
                        a["y_ref_value"] * 10 ** (-(y - a["y_ref_px"]) / a["px_per_decade"])))
        out.append(pts)
    return tuple(out)


def at(curve, s, kind="curve"):
    """tok/s per MW at speed s, or None. curve: linear in the log of throughput. points: published speeds only; a
    point may carry a speed with no throughput per MW, and then there is nothing to size from."""
    if not curve:
        return None
    if kind == "points":
        return next((y for x, y in curve if abs(x - s) <= 0.5), None)
    if s < curve[0][0] - 0.5 or s > curve[-1][0] + 0.5:
        return None
    for (x0, y0), (x1, y1) in zip(curve, curve[1:]):
        if s <= x1 or (x1, y1) == curve[-1]:
            f = min(max((s - x0) / (x1 - x0), 0), 1)
            return 10 ** (math.log10(y0) + f * (math.log10(y1) - math.log10(y0)))


def side(p, tpmw, rack):
    if tpmw is None:
        return None
    demand = p["users"] * p["speed"]
    mw = demand / tpmw
    per_rack_mw = rack["power_kw"] * rack["pue"] / 1000
    racks = math.ceil(mw / per_rack_mw - 1e-9)
    mtok = demand * 3600 * 8760 * p["utilization"] / 1e6
    energy = mw * 8760 * p["utilization"] * p["energy_usd_mwh"]
    price = rack.get("price_usd")      # no price, no cost: nothing is filled in
    capex = None if price is None else racks * price
    cost = None if price is None else (capex / p["life_years"] + energy) / mtok
    return dict(tpmw=tpmw, mw=mw, racks=racks, capex=capex, cost=cost,
                users_per_rack=p["users"] / (mw / per_rack_mw), it_mw=racks * rack["power_kw"] / 1000, mtok=mtok, energy=energy)


def run(t, speed=None, users=None, product=None, baseline=None):
    """product and baseline: dicts overriding rack fields, e.g. product={"price_usd": 4e6}."""
    p = dict(t["economics"], users=users or t["workload"]["users"], speed=speed or t["workload"]["speed_tok_s"])
    kind = t["performance"]["kind"]
    pc, bc = curves(t)
    k = side(p, at(pc, p["speed"], kind), dict(t["product_rack"], **(product or {})))
    b = side(p, at(bc, p["speed"], kind), dict(t["baseline_rack"], **(baseline or {})))
    out = dict(p=p, product=k, baseline=b)
    if k and b:
        out["power_ratio"] = b["mw"] / k["mw"]
    if k and b and k["cost"] is not None and b["cost"] is not None:
        out["saving"] = (b["cost"] - k["cost"]) * k["mtok"]
        out["parity_price"] = (b["cost"] * k["mtok"] - k["energy"]) * p["life_years"] / k["racks"]
    return out


def check_statements(t):
    """[(statement, got, expected, ok)] for each vendor statement in the target file."""
    kind = t["performance"]["kind"]
    pc, bc = curves(t)
    results = []
    for s in t["vendor_statements"]:
        speed = s.get("speed")
        if speed == "baseline_end":
            speed = bc[-1][0]
        if s["check"] == "ratio":
            a, b = at(pc, speed, kind), at(bc, speed, kind)
            got = a / b if a and b else None
        elif s["check"] == "product_level":
            got = at(pc, speed, kind)
        elif s["check"] == "product_min_speed":
            got = pc[0][0] if pc else None
        elif s["check"] == "product_max_speed":
            got = pc[-1][0] if pc else None
        else:
            raise ValueError("unknown check " + s["check"])
        results.append((s["says"], got, s["value"], got is not None and abs(got / s["value"] - 1) <= s["tol"]))
    return results


def main(name):
    t = T.load(name)
    print(f"{t['company']}: {t['product']} against {t['baseline_rack']['name']}")
    print("vendor statements the model must reproduce:")
    for says, got, want, ok in check_statements(t):
        print(f"  {'pass' if ok else 'FAIL'}  {says}: model {got:,.2f}, stated {want:,}" if got else f"  FAIL  {says}: model has no value")
    kind = t["performance"]["kind"]
    speeds = sorted({x for c in curves(t) for x, _ in c}) if kind == "points" else [100, 160, 200, round(curves(t)[1][-1][0]), 300, 400, 500]
    print(f"{'tok/s':>6} {'MW':>7} {'base MW':>8} {'racks':>6} {'base':>6} {'$/M':>7} {'base $/M':>9} {'parity $M':>10}")
    cell = lambda d, k, f: format(d[k], f) if d and d[k] is not None else "-"
    for s in speeds:
        o = run(t, speed=s)
        k, b = o["product"], o["baseline"]
        parity = f"{o['parity_price'] / 1e6:.2f}" if "parity_price" in o else "-"
        print(f"{s:6.0f} {cell(k, 'mw', '.1f'):>7} {cell(b, 'mw', '.1f'):>8} {cell(k, 'racks', 'd'):>6} {cell(b, 'racks', 'd'):>6} {cell(k, 'cost', '.2f'):>7} {cell(b, 'cost', '.2f'):>9} {parity:>10}")
    print("inputs with no public figure:")
    for field, why in t.assumed.items():
        print(f"  {field}: {why.split(':', 1)[1].strip()}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "normal")
