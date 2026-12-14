#!/usr/bin/env python3
"""Model 4, rack power distribution, for any target: power shelves, busbar, distribution voltage, load steps.
Extends the load-transient model (https://kismetlabs.xyz/blog/gpu-load-transients/) from a hall to one rack.

Decides: shelf count under each redundancy rule, busbar rating, whether 50 V is enough or 800 V DC is needed.
Checked against: the shelf datasheet's own ratings (test_m4.py).
Cannot tell you: droop or converter control behaviour (needs a circuit transient model and waveforms), or how
the vendor actually distributes power, unless the target file says.
usage: m4_rack_power.py [target] [rack kW ...]
"""
import math
import sys

import target as T


def shelves(kw, p):
    """Shelf count by redundancy rule."""
    return {
        "no spare": math.ceil(kw / p["shelf_kw_n0"]),
        "one spare supply per shelf": math.ceil(kw / p["shelf_kw_n1"]),
        "one spare shelf": math.ceil(kw / p["shelf_kw_n0"]) + 1,
        "two feeds, each able to carry the rack": math.ceil(kw / p["shelf_kw_nn"]),
    }


def bus(kw, volts, p):
    amps = kw * 1000 / volts
    loss_w = amps ** 2 * p["path_mohm"] / 1000
    return dict(volts=volts, amps=amps, loss_w=loss_w, drop_v=amps * p["path_mohm"] / 1000, loss_share=loss_w / (kw * 1000))


def busbar(amps, p):
    """Smallest listed rating that carries the current, or None."""
    return next((r for r in sorted(p["busbar_amps"]) if r >= amps), None)


def step(kw, p):
    """A synchronized square-wave load: the step in kW, and the storage that would flatten it to its average."""
    swing = kw * p["step_fraction"]
    d = p["step_duty"]
    return dict(swing_kw=swing, flatten_kj=swing * d * (1 - d) * p["step_period_s"], amps=swing * 1000 / p["bus_volts"])


def run(t, kw=None):
    p = t["power"]
    kw = kw or t["product_rack"]["power_kw"]
    low = bus(kw, p["bus_volts"], p)
    r = t["product_rack"]
    out = dict(kw=kw, shelves=shelves(kw, p), low=low, high=bus(kw, p["high_volts"], p), busbar=busbar(low["amps"], p),
               step=step(kw, p), needs_high_volts=kw > p["low_volt_limit_kw"], input_kw=kw / p["efficiency"],
               shelf_loss_kw=kw / p["efficiency"] - kw)
    if "servers" in r:
        out["kw_per_server"] = kw / r["servers"]
        out["free_units"] = r["rack_units"] - r["servers"] * r["server_units"]
        if "chip_tdp_w" in r and "chips" in r:
            out["chip_share"] = r["chips"] * r["chip_tdp_w"] / 1000 / r["power_kw"]
    return out


def main(name, sizes):
    t = T.load(name)
    p = t["power"]
    first = run(t)
    print(f"{t['product']}: {first['kw']} kW" + (f", {first['kw_per_server']:.1f} kW per server, chips are {first['chip_share']:.0%} of rack power, "
          f"{first['free_units']}U left after servers" if "chip_share" in first else ""))
    for kw in sizes or [first["kw"]]:
        o = run(t, kw)
        print(f"\n{kw:g} kW rack on shelves of {p['shelf_kw_n0']} kW")
        for rule, n in o["shelves"].items():
            print(f"  {rule:42} {n} shelves")
        lo, hi = o["low"], o["high"]
        print(f"  {lo['volts']} V: {lo['amps']:,.0f} A, busbar {o['busbar'] or 'none listed'} A"
              + (f" ({lo['amps'] / o['busbar']:.0%} loaded)" if o["busbar"] else "") + f", {lo['loss_w']:.0f} W lost in the shared path ({lo['loss_share']:.2%})")
        print(f"  {hi['volts']} V: {hi['amps']:,.0f} A, {hi['loss_w']:.2f} W lost in the same resistance")
        print(f"  conversion loss in the shelves {o['shelf_loss_kw']:.1f} kW")
        s = o["step"]
        print(f"  load step {s['swing_kw']:.0f} kW ({s['amps']:,.0f} A at {p['bus_volts']} V); flattening it takes {s['flatten_kj']:.1f} kJ of storage")
        print(f"  800 V DC needed: {'yes' if o['needs_high_volts'] else 'no'} (the 50 V limit cited is about {p['low_volt_limit_kw']} kW)")


if __name__ == "__main__":
    args = sys.argv[1:]
    main(args[0] if args else "normal", [float(a) for a in args[1:]])
