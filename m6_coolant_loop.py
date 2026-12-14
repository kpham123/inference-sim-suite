#!/usr/bin/env python3
"""Model 6, coolant loop, for any target: flow per rack, racks per CDU with a pump spare, CDU count, pressure budget.
Extends the cooling-loop arithmetic (https://kismetlabs.xyz/blog/cooling-loops-pid-and-controls/).

Decides: what going liquid would take: flow, pipe, CDUs, and what air is still needed.
Checked against: the published CDU ratings and rack pressure budget in targets/_shared.yaml, and the pipe table
in that post (test_m6.py).
Cannot tell you: how flow splits between branches, anything in time (pump trip, start-up), or CDU performance at
water temperatures other than the rating's. It is steady one-pipe arithmetic; no loop has been built or measured.
usage: m6_coolant_loop.py [target] [rack kW ...]
"""
import math
import sys

import target as T


def lpm(kw, density, cp, rise):
    """Litres per minute that carry kw at this temperature rise."""
    return kw / (density * cp * rise) * 60000


def friction_kpa(flow_lpm, dia_mm, length_m, c):
    """Darcy-Weisbach loss in a straight pipe; Swamee-Jain friction factor (turbulent flow)."""
    d = dia_mm / 1000
    v = flow_lpm / 60000 / (math.pi * d * d / 4)
    re = c["density"] * v * d / c["viscosity"]
    f = 0.25 / math.log10(c["roughness_mm"] / dia_mm / 3.7 + 5.74 / re ** 0.9) ** 2
    return f * length_m / d * c["density"] * v * v / 2 / 1000, v


def cfm(kw, rise):
    """Air volume for kw at this rise, cubic feet per minute."""
    return kw / (1.2 * 1.005 * rise) * 2118.88


def run(t, kw=None, racks=None):
    c = t["coolant"]
    kw = kw or t["product_rack"]["power_kw"]
    racks = racks or t["reliability"]["fleet_racks"]
    wet = kw * c["liquid_share"]
    flow = lpm(wet, c["density"], c["cp_kj_kgk"], c["rise_k"])
    by_heat, by_flow = int(c["cdu_kw"] // wet), int(c["cdu_lpm"] // flow)
    per_cdu = min(by_heat, by_flow)
    if per_cdu < 1:
        raise ValueError("one rack needs more than one CDU")
    header, velocity = friction_kpa(per_cdu * flow, c["header_mm"], c["header_m"], c)
    need = header + c["rack_drop_kpa"]
    return dict(kw=kw, liquid_kw=wet, rack_lpm=flow, lpm_per_kw=flow / wet, by_heat=by_heat, by_flow=by_flow, per_cdu=per_cdu,
                cdu_load_kw=per_cdu * wet, cdus=math.ceil(racks / per_cdu) + 1, racks=racks,
                header_kpa=header, velocity=velocity, need_kpa=need, margin_kpa=c["cdu_kpa"] - need,
                pump_kw=per_cdu * flow / 60000 * need / 0.7,
                air_left_cfm=cfm(kw - wet, c["air_rise_k"]), all_air_cfm=cfm(kw, c["air_rise_k"]))


def main(name, sizes):
    t = T.load(name)
    c = t["coolant"]
    sizes = sizes or t["page"]["power_sizes_kw"]
    air = t["product_rack"]["cooling"] == "air"
    print(f"{t['product']}" + (f": published as air cooled, so every liquid figure here is a what-if" if air else ""))
    for kw in sizes:
        o = run(t, kw)
        print(f"\n{kw:g} kW rack, {c['liquid_share']:.0%} to liquid ({o['liquid_kw']:.0f} kW), {c['rise_k']} K rise")
        print(f"  coolant {o['rack_lpm']:.0f} L/min per rack ({o['lpm_per_kw']:.2f} L/min per kW)")
        print(f"  air still needed {o['air_left_cfm']:,.0f} CFM, against {o['all_air_cfm']:,.0f} CFM all on air")
        print(f"  one {c['cdu_name']} with a spare pump carries {o['per_cdu']} racks ({o['cdu_load_kw']:.0f} kW): "
              f"flow allows {o['by_flow']}, rated heat allows {o['by_heat']}")
        print(f"  {o['racks']} racks need {o['cdus']} CDUs, one of them spare")
        print(f"  pressure: rack {c['rack_drop_kpa']} + header {o['header_kpa']:.0f} kPa at {o['velocity']:.1f} m/s = {o['need_kpa']:.0f} "
              f"of {c['cdu_kpa']} kPa available" + ("" if o["margin_kpa"] >= 0 else "  SHORT: bigger pipe or fewer racks"))
    print("\nNot validated: no loop has been measured. Branch balance and transients are not modeled.")


if __name__ == "__main__":
    args = sys.argv[1:]
    main(args[0] if args else "normal", [float(a) for a in args[1:]])
