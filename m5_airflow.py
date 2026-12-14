#!/usr/bin/env python3
"""Model 5, airflow, one air-cooled server in one dimension. m5_cfd.py runs the same server in OpenFOAM.

Decides: airflow per server and rack, what the fans draw, and how much power a chip may have before it runs hot.
Checked against: the airflow NVIDIA documents for DGX H100, 1,105 CFM at 10.2 kW
(https://kismetlabs.xyz/blog/power-and-liquid-cooling/). That checks the heat balance only.
Cannot tell you: the fan and heatsink numbers, which are assumptions; hot spots; what happens when a fan fails.
usage: m5_airflow.py [target]
"""
import sys

import target as T

RHO, CP = 1.2, 1005.0          # air, kg/m3 and J/kg K
CFM = 2118.88                  # per m3/s
DESIGN_RISE = 15.0             # K; the fan and heatsink assumptions are stated at this flow


def flow(watts, rise):
    """m3/s of air that carries `watts` at this temperature rise."""
    return watts / (RHO * CP * rise)


def fan_watts(watts, rise, a):
    """Fan power: pressure grows with flow squared, so power grows with flow cubed."""
    design = flow(watts, DESIGN_RISE)
    q = flow(watts, rise)
    return q * a["fan_pa"] * (q / design) ** 2 / a["fan_efficiency"]


def chip_temp(chip_w, rise, a):
    """Air reaching the chip, plus the chip's power through the heatsink; the air side improves with flow^0.8."""
    r = a["r_fixed"] + a["r_air"] * (rise / DESIGN_RISE) ** 0.8
    return a["inlet_c"] + a["preheat_k"] + rise / 2 + chip_w * r


def chip_limit_w(rise, a):
    """Highest chip power that stays at the temperature limit."""
    base = chip_temp(0, rise, a)
    return (a["chip_limit_c"] - base) / (chip_temp(1, rise, a) - base)


def rack_power_factor(server_w, rise, a):
    """Server power at this air rise over power at the design rise: only the fans change."""
    return 1 + (fan_watts(server_w, rise, a) - fan_watts(server_w, DESIGN_RISE, a)) / server_w


def main(name):
    t = T.load(name)
    a, r = t["airflow"], t["product_rack"]
    servers = r.get("servers") or r["chips"] // r["chips_per_node"]
    server_w = r["power_kw"] * 1000 / servers
    chip_w = r.get("chip_tdp_w")
    print(f"{t['product']}: {server_w / 1000:.1f} kW per server, {servers} per rack"
          + ("" if r["cooling"] == "air" else " (not air cooled)"))
    print(f"{'air rise':>9} {'CFM/server':>11} {'CFM/rack':>9} {'face m/s':>9} {'fans W':>7} {'fans share':>11}" + (f" {'chip C':>7}" if chip_w else ""))
    w, h, _ = a["server_m"]
    for rise in (10, 12.5, 15, 20, 25):
        q = flow(server_w, rise)
        fan = fan_watts(server_w, rise, a)
        print(f"{rise:7g} K {q * CFM:11,.0f} {q * CFM * servers:9,.0f} {q / (w * h):9.1f} {fan:7.0f} {fan / server_w:11.1%}"
              + (f" {chip_temp(chip_w, rise, a):7.0f}" if chip_w else ""))
    if chip_w:
        print(f"\nAt a 15 K rise a chip may draw up to {chip_limit_w(15, a):.0f} W before passing {a['chip_limit_c']} C; the published figure is {chip_w} W.")
    else:
        print("\nNo chip power is published, so chip temperature is not estimated.")
    print("Only the heat balance is checked. Fan and heatsink figures are assumptions.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "normal")
