#!/usr/bin/env python3
"""Model 7, reliability, for any target: what one failure takes out, and how many spare servers hold full capacity.

Decides: group size (chips per model copy), spare servers to buy, whether spares may be swapped across racks.
Checked against: closed-form availability, a Monte Carlo of the same fleet (test_m7.py). The default failure rate
reproduces the Llama 3 run it comes from (https://arxiv.org/abs/2407.21783); that is calibration, not validation.
A second public fleet, OPT-175B (https://arxiv.org/abs/2205.01068), cycled out over 100 hosts in two months,
about five times what these rates predict, so every result is also shown at higher rates.
Cannot tell you: the failure rate of the target's chip (none is published), early-life or wear-out failures,
shared causes (one CDU or power shelf taking many servers), or software restarts.
usage: m7_reliability.py [target]
"""
import math
import random
import sys

import target as T

HOURS = 8760.0


def repair_hours(r):
    """Mean hours a failed server is out."""
    s = r["vendor_return_share"]
    return (1 - s) * r["repair_hours_spare_on_site"] + s * r["repair_hours_vendor_return"]


def server(t):
    """(chips per server, servers per rack) from the target file."""
    rack = t["product_rack"]
    if "servers" in rack:
        return rack["chips"] // rack["servers"], rack["servers"]
    if "chips_per_node" in rack:
        return rack["chips_per_node"], rack["chips"] // rack["chips_per_node"]
    raise ValueError("product_rack needs servers or chips_per_node")


def down_share(chips_per_server, r, mult=1.0):
    """Long-run share of time one server is out: any of its chips, or the host, has failed."""
    rate = mult * (chips_per_server * r["chip_failures_per_year"] + r["server_failures_per_year"]) / HOURS
    x = rate * repair_hours(r)
    return x / (1 + x)


def blast(group, per_server):
    """Fixed wiring, one failed chip: (servers per group, chips that stop serving)."""
    span = math.ceil(group / per_server)
    return span, max(span * per_server, per_server)


def lost_without_spares(group, per_server, q):
    """Share of groups down when each group is a fixed set of servers."""
    return 1 - (1 - q) ** blast(group, per_server)[0]


def tail(n, q, k):
    """P(more than k of n servers are down), binomial."""
    if k >= n:
        return 0.0
    # In logs, so a large fleet at a high failure rate does not underflow to zero.
    lt = n * math.log(1 - q)
    terms = [lt]
    for i in range(1, k + 1):
        lt += math.log((n - i + 1) / i * q / (1 - q))
        terms.append(lt)
    top = max(terms)
    below = math.exp(top) * sum(math.exp(t - top) for t in terms)
    return max(0.0, 1 - below)


def spares(needed, q, target):
    """Fewest extra servers so that at least `needed` are up for `target` of the time, any spare fitting any group."""
    ok = lambda s: tail(needed + s, q, s) <= 1 - target
    if ok(0):
        return 0
    lo, hi = 0, 1
    while not ok(hi) and hi < 10 ** 6:
        lo, hi = hi, hi * 2
    while hi - lo > 1:               # the shortfall chance falls as spares are added, so bisect
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if ok(mid) else (mid, hi)
    return hi


def spares_linear(needed, q, target):
    """The same answer by counting up one at a time; the tests check the two agree."""
    s = 0
    while tail(needed + s, q, s) > 1 - target:
        s += 1
    return s


def pooled_spares(domains, per_domain, q, target):
    """Spares when each domain keeps its own and cannot lend them. The whole fleet must be full for `target` of the time."""
    each = spares(per_domain, q, target ** (1 / domains))
    return each * domains


def simulate(needed, extra, rate_per_hour, mttr, hours, seed):
    """Share of time at least `needed` of needed+extra servers are up. Exponential failures and repairs."""
    rng = random.Random(seed)
    n, down, t, short = needed + extra, 0, 0.0, 0.0
    while t < hours:
        fail, fix = (n - down) * rate_per_hour, down / mttr
        dt = rng.expovariate(fail + fix)
        if down > extra:
            short += min(dt, hours - t)
        t += dt
        down += 1 if rng.random() < fail / (fail + fix) else -1
    return 1 - short / hours


def run(t, racks=None, mult=1.0):
    r = t["reliability"]
    per, per_rack = server(t)
    racks = racks or r["fleet_racks"]
    n = racks * per_rack
    q = down_share(per, r, mult)
    groups = []
    for g in r["group_chips"]:
        span, chips = blast(g, per)
        groups.append(dict(group=g, servers=span, blast_chips=chips, lost=lost_without_spares(g, per, q),
                           crosses_rack=g > per * per_rack))
    s = spares(n, q, r["full_capacity_target"])
    return dict(per_server=per, per_rack=per_rack, racks=racks, servers=n, q=q, mttr=repair_hours(r), groups=groups,
                failures_per_day=mult * n * (per * r["chip_failures_per_year"] + r["server_failures_per_year"]) / 365,
                spares_shared=s, spares_per_rack_locked=pooled_spares(racks, per_rack, q, r["full_capacity_target"]))


def main(name):
    t = T.load(name)
    r = t["reliability"]
    o = run(t)
    print(f"{t['product']}: {o['racks']} racks, {o['servers']} servers of {o['per_server']} chips. "
          f"{o['failures_per_day']:.1f} server failures a day, {o['mttr']:.1f} h mean repair, each server out {o['q']:.2%} of the time")
    print("\nOne failure, with each group wired to fixed servers and no spare:")
    print(f"{'group':>6} {'servers':>8} {'chips stopped':>14} {'capacity down':>14}")
    for g in o["groups"]:
        print(f"{g['group']:6} {g['servers']:8} {g['blast_chips']:14} {g['lost']:13.2%}" + ("  spans racks" if g["crosses_rack"] else ""))
    print(f"\nSpare servers to keep all {o['servers']} serving {r['full_capacity_target']:.0%} of the time:")
    print(f"{'failure rate':>13} {'any spare fits anywhere':>24} {'spares stay in their rack':>26}")
    for m in r["rate_multipliers"]:
        x = run(t, mult=m)
        print(f"{m:12g}x {x['spares_shared']:15} ({x['spares_shared'] / x['servers']:.1%}) "
              f"{x['spares_per_rack_locked']:17} ({x['spares_per_rack_locked'] / x['servers']:.1%})")
    print("\nNot validated for this hardware: no failure rate is published for it.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "normal")
