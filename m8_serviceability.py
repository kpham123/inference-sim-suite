#!/usr/bin/env python3
"""Model 8, serviceability: hours a server is out per repair, by what failed. Feeds model 7's repair time.

Decides: whether a cable-free tray is worth designing, and what the spares model should use for repair time.
Checked against: NOTHING. No public repair times exist. The mix of what fails is from the Llama 3 run
(https://arxiv.org/abs/2407.21783); every duration is an assumption in targets/_shared.yaml.
Cannot tell you: real repair times, queueing when several fail at once, or the time to find an intermittent fault.
usage: m8_serviceability.py [target]
"""
import sys

import target as T
import m7_reliability as m7

PARTS = ("accelerator", "host_parts", "reboot_only")


def minutes(s, part, design="cabled", response=None):
    """Alert to back in service for one failure of this kind, part on the shelf."""
    swap = s[f"swap_min_{design}"][part]
    return (s["response_min"] if response is None else response) + s["drain_min"] + s["diagnose_min"] + swap + s["burn_in_min"]


def mix(s):
    total = sum(s[p] for p in PARTS)
    return {p: s[p] / total for p in PARTS}


def on_site_hours(s, design="cabled", response=None):
    return sum(w * minutes(s, p, design, response) for p, w in mix(s).items()) / 60


def repair_hours(s, vendor_share, design="cabled", response=None, vendor_wait=None):
    """Mean hours out per failure: on-site work, plus the wait for the share whose part is not on the shelf."""
    wait = s["vendor_wait_h"] if vendor_wait is None else vendor_wait
    return on_site_hours(s, design, response) + vendor_share * wait


def main(name):
    t = T.load(name)
    s, r = t["serviceability"], t["reliability"]
    print("UNVALIDATED: durations are assumptions; only the mix of failures is published.")
    print(f"{'what failed':14} {'share':>6} {'cabled server':>14} {'cable-free tray':>16}")
    for p, w in mix(s).items():
        print(f"{p.replace('_', ' '):14} {w:6.0%} {minutes(s, p) / 60:12.1f} h {minutes(s, p, 'tray') / 60:14.1f} h")
    per, per_rack = m7.server(t)
    n = per_rack * r["fleet_racks"]
    for design in ("cabled", "tray"):
        h = repair_hours(s, r["vendor_return_share"], design)
        x = (per * r["chip_failures_per_year"] + r["server_failures_per_year"]) / 8760 * h
        print(f"\n{design}: {h:.1f} h mean with {r['vendor_return_share']:.0%} waiting for the vendor; "
              f"{m7.spares(n, x / (1 + x), r['full_capacity_target'])} spare servers in {n}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "normal")
