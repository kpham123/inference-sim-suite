#!/usr/bin/env python3
"""Which slice of inference can each processor win from NVIDIA? One plot and one map by speed tier, with the
sub-models as knobs.

Decides: at which speed per user (tokens/s) a processor's published claim makes it enough cheaper per token than
NVIDIA GB300 NVL72 that a buyer would send that traffic to it, and how much of the claim has to hold for that.
Checked against: model 1's cost ratio for the same inputs, and the page's JavaScript against this file (test_compare.py).
Cannot tell you: anything the sources leave out. Each vendor measured a different model at a different speed, so the
points are each vendor's claim against NVIDIA, not a benchmark of one vendor against another.
usage: compare.py              print the table
       compare.py --html FILE  write the interactive page (one file, no network needed)
"""
import argparse
import glob
import json
import math
import os

import m1_capacity_cost as m1
import m3_network as m3
import m5_airflow as m5
import m6_coolant_loop as m6
import m7_reliability as m7
import m8_serviceability as m8
import target as T

TEMPLATE = os.path.join(T.HERE, "template")
TIERS = [50, 100, 200, 400]     # tokens/s per user: chat, interactive, coding agents, real time


def names():
    out = []
    for path in sorted(glob.glob(os.path.join(T.HERE, "targets", "*.yaml"))):
        name = os.path.basename(path)[:-5]
        if not name.startswith("_") and "compare" in T.read(name):
            out.append(name)
    return out


def shared():
    s = T._flatten(T.read("_shared"), "", {})
    return s


def energy_share(s):
    """Energy's share of what a GB300 rack costs per year (racks and energy only, as in model 1)."""
    b, e = s["baseline_rack"], s["economics"]
    capex = b["price_usd"] / e["life_years"]
    energy = b["power_kw"] * b["pue"] / 1000 * 8760 * e["utilization"] * e["energy_usd_mwh"]
    return energy / (capex + energy)


def point(speed, tpmw_x, es, tpusd_x=None, price_per_kw_x=None):
    """Cost per token over NVIDIA's, split into the hardware part and the energy part."""
    energy = es / tpmw_x
    if tpusd_x is not None:
        capex = max(1 / tpusd_x - energy, 0.05 / tpusd_x)
    else:
        capex = (1 - es) * price_per_kw_x / tpmw_x
    return dict(speed=speed, x=tpmw_x, capex=capex, energy=energy)


def facility(name, c):
    """What each cooling design asks of this chip's published rack (models 5 and 6); None when no rack power is published."""
    t = T.load(name)
    r = t["product_rack"]
    kw = r["power_kw"]
    liq = m6.run(t, kw=kw, racks=100)
    return dict(rack_kw=kw, chip_w=r.get("chip_tdp_w"), native=r["cooling"], air_cfm=m6.cfm(kw, m5.DESIGN_RISE),
                lpm=liq["rack_lpm"], racks_per_cdu=liq["per_cdu"], cdus_per_100=liq["cdus"], liquid_share=t["coolant"]["liquid_share"])


def processor(name, s):
    raw = T.read(name)
    assumed = {}
    c = T._flatten(raw["compare"], "compare", assumed)
    es = energy_share(s)
    sources, notes = [], [v.split(":", 1)[1].strip() for v in assumed.values()]
    if c["kind"] == "curve":
        t = T.load(name)
        pc, bc = m1.curves(t)
        k, b = t["product_rack"], t["baseline_rack"]
        ppk = (k["price_usd"] / (k["power_kw"] * k["pue"])) / (b["price_usd"] / (b["power_kw"] * b["pue"]))
        lo, hi = max(pc[0][0], bc[0][0]), min(pc[-1][0], bc[-1][0])
        speeds = sorted({lo, hi} | {x for x, _ in pc + bc if lo <= x <= hi} | {v for v in range(50, 600, 10) if lo <= v <= hi})
        pts = [point(v, m1.at(pc, v) / m1.at(bc, v), es, price_per_kw_x=ppk) for v in speeds]
        span = (speeds[0], speeds[-1])
        sources = [t["performance"]["source"]]
        names_ = {"price_usd": "rack price", "pue": "PUE", "power_kw": "rack power", "chip_tdp_w": "chip power"}
        notes += [t.assumed[f].split(":", 1)[1].strip() + f" ({names_.get(f.split('.')[-1], f.split('.')[-1].replace('_', ' '))})" for f in t.assumed if f.startswith("product_rack.")]
        price_assumed = "product_rack.price_usd" in t.assumed
        alone_to = pc[-1][0]
    else:
        span = None
        pts = []
        for p in c["points"]:
            if not str(p.get("source", "")).startswith("https://"):
                raise ValueError(f"{name}: compare point without a public source")
            sources.append(p["source"])
            if c["kind"] == "per_chip":
                tpmw = p["per_chip_x"] * c["versus_chip_kw"] / c["chip_kw"]
            else:
                tpmw = p["tpmw_x"]
            pts.append(point(p.get("speed"), tpmw, es, tpusd_x=p.get("tpusd_x"), price_per_kw_x=c.get("price_per_kw_x")))
        price_assumed = "compare.price_per_kw_x" in assumed
        known = [q["speed"] for q in c["points"] if q.get("speed")]
        span = (min(known), max(known)) if known else None
        alone_to = pts[-1]["speed"]
    for extra in ("versus_assumed", "caveat"):
        if c.get(extra):
            notes.append(c[extra])
    fac = facility(name, c) if c["kind"] == "curve" else None
    return dict(facility=fac, id=name, label=c["label"], versus=c["versus"], cooling=c["cooling"], chips_per_server=c["chips_per_server"],
                speed=c.get("speed"), status=c["status"], workload=c["workload"], points=pts,
                price_assumed=price_assumed, alone_to=alone_to, range=span, notes=notes, one_wafer=bool(c.get("one_wafer")),
                published=[] if c["kind"] == "curve" else [q["speed"] for q in c["points"] if q.get("speed")], sources=list(dict.fromkeys(sources)))


def listed():
    """Processors with a claim too thin to price."""
    out = []
    for path in sorted(glob.glob(os.path.join(T.HERE, "targets", "*.yaml"))):
        raw = T.read(os.path.basename(path)[:-5])
        if "listed" in raw:
            out.append(raw["listed"])
    return out


def data():
    s = shared()
    v = s["versus_nvidia"]
    r = s["reliability"]
    sv, net = s["serviceability"], s["network"]
    knobs = dict(speed=None, restate=True, claim=1.0, margin=v["switch_margin"], nv_price=1.0, energy=1.0,
                 fail=1.0, locked=False, fleet=800, pue_air=v["pue_air"], pue_liquid=v["pue_liquid"], pue_immersion=v["pue_immersion"], cooling="published", air_rise=m5.DESIGN_RISE,
                 response_min=sv["response_min"], vendor_share=r["vendor_return_share"], vendor_wait_h=sv["vendor_wait_h"], tray=False)
    own = dict(claim=1.0, price=1.0, fail=1.0, link_gb_s=net["link_gb_s"], latency_us=net["latency_us"])
    hands = {design: m8.on_site_hours(sv, design, response=0) for design in ("cabled", "tray")}
    as_of = max(T.read(n).get("read_on", "") for n in names())
    return dict(as_of=as_of, listed=listed(), tiers=TIERS, rival=T.read("nvidia")["rival"], es=energy_share(s), gb300_over=v["gb300_over"], tray=v["tray_gpus"], reliability=r, knobs=knobs, own=own, network=net, airflow=s["airflow"], hands_h=hands,
                pue=dict(air=v["pue_air"], liquid=v["pue_liquid"]), processors=[processor(n, s) for n in names()])


def at_speed(p, speed):
    """The processor's point at this speed, interpolated in logs; None outside what was published.
    A processor with one fixed claim has no speed and is shown at every speed."""
    pts = p["points"]
    if pts[0]["speed"] is None:
        return pts[0]
    want = speed or p["speed"]
    if want < pts[0]["speed"] - 0.5 or want > pts[-1]["speed"] + 0.5:
        return None
    for a, b in zip(pts, pts[1:]):
        if want <= b["speed"] or b is pts[-1]:
            f = min(max((want - a["speed"]) / (b["speed"] - a["speed"]), 0), 1)
            mix = lambda k: math.exp(math.log(a[k]) + f * (math.log(b[k]) - math.log(a[k])))
            return dict(speed=want, x=mix("x"), capex=mix("capex"), energy=mix("energy"))
    return dict(pts[0], speed=want)


def repair_hours(d, k):
    """Mean hours a failed server is out (model 8)."""
    return k["response_min"] / 60 + d["hands_h"]["tray" if k["tray"] else "cabled"] + k["vendor_share"] * k["vendor_wait_h"]


def spare_share(d, chips, per_rack, mult, k):
    """Extra servers bought as spares, as a share of the fleet (model 7)."""
    r = d["reliability"]
    x = mult * (chips * r["chip_failures_per_year"] + r["server_failures_per_year"]) / 8760 * repair_hours(d, k)
    q = x / (1 + x)
    n = int(k["fleet"])
    if k["locked"]:
        racks = max(1, round(n / per_rack))
        return m7.pooled_spares(racks, per_rack, q, r["full_capacity_target"]) / (racks * per_rack)
    return m7.spares(n, q, r["full_capacity_target"]) / n


def place(d, p, knobs=None, own=None):
    """Where a processor lands. own: this processor's knobs {claim, price, fail, link_gb_s, latency_us}."""
    k = dict(d["knobs"], **(knobs or {}))
    o = dict(d["own"], **(own or {}))
    b = at_speed(p, k["speed"])
    if b is None:
        return None
    g = d["gb300_over"].get(p["versus"], 1.0) if k["restate"] else 1.0
    x0, capex, energy = b["x"] / g, b["capex"] * g, b["energy"] * g
    pue = {"air": k["pue_air"], "liquid": k["pue_liquid"], "immersion": k["pue_immersion"]}
    cool = p["cooling"] if k["cooling"] == "published" else k["cooling"]
    fans = m5.rack_power_factor(1000, k["air_rise"], d["airflow"]) if cool == "air" else 1.0     # model 5
    pue_p = pue[cool] / d["pue"][p["cooling"]] * fans
    pue_n = pue["liquid"] / d["pue"]["liquid"]
    sp = 1 + spare_share(d, p["chips_per_server"], 8, k["fail"] * o["fail"], k)
    sn = 1 + spare_share(d, d["tray"], 18, k["fail"], k)
    claim = k["claim"] * o["claim"]
    net = m3.throughput_factor(d["network"], b["speed"] or 200, o["link_gb_s"], o["latency_us"])        # model 3
    unreachable = not p["one_wafer"] and m3.share(d["network"], b["speed"] or 200, link_gb_s=o["link_gb_s"], latency_us=o["latency_us"]) >= 0.98
    cost = 999.0 if unreachable else (capex * o["price"] * sp + energy * k["energy"] * pue_p) / (claim * net) / (
        (1 - d["es"]) * k["nv_price"] * sn + d["es"] * k["energy"] * pue_n)
    limit = 1 - k["margin"]
    verdict = "displaces" if cost <= limit else "cheaper" if cost < 1 else "costs more"
    return dict(speed=b["speed"], x=x0 * claim * net * pue_n / pue_p, cost=cost, verdict=verdict,
                unreachable=unreachable, claim_needed=claim * cost / limit, spares=sp - 1, nv_spares=sn - 1, network=net, repair_h=repair_hours(d, k))


def read_template(name):
    with open(os.path.join(TEMPLATE, name), encoding="utf-8") as f:
        return f.read()


def render(shell, d):
    blob = json.dumps(d).replace("</", "<\\/")
    text = read_template(shell).replace("/*__MATH__*/", read_template("scatter_math.js")).replace("/*__APP__*/", read_template("scatter_app.js")).replace("__DATA__", blob)
    return text.encode("ascii", "backslashreplace").decode("ascii").replace("\\xd7", "\\u00d7")   # ASCII only, so no page charset can garble it


def html(d):
    """The map on its own page."""
    return render("scatter.html", d)


def script(d):
    """The map as a script that mounts into #chips-map on a post."""
    return render("scatter_embed.js", d)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--html")
    a.add_argument("--js")
    args = a.parse_args()
    d = data()
    if args.html or args.js:
        for path, text in ((args.html, html), (args.js, script)):
            if path:
                os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text(d))
                print("wrote " + path)
        return
    print(f"Cost per token over GB300 NVL72, by tokens/s per user. A tier is led at {d['knobs']['margin']:.0%} cheaper or better (*).")
    print(f"{'processor':24}" + "".join(f"{t:>9}" for t in d["tiers"]))
    for p in d["processors"]:
        if p["points"][0]["speed"] is None:
            o = place(d, p)
            print(f"{p['label']:24}  {o['cost']:.2f}x{'*' if o['verdict'] == 'displaces' else ''} on its one claim, no speed range")
            continue
        cells = [place(d, p, {"speed": t}) for t in d["tiers"]]
        text = [f"{o['cost']:.2f}x" + ("*" if o["verdict"] == "displaces" else " ") if o else "-" for o in cells]
        print(f"{p['label']:24}" + "".join(f"{c:>9}" for c in text))
    r = d["rival"]
    print(f"{r['label']:24} at {r['speed']}: {r['claim']}")


if __name__ == "__main__":
    main()
