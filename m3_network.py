#!/usr/bin/env python3
"""Model 3, chip-to-chip network: how much of each token's time goes to the chips talking to each other.
Arithmetic here; m3_astra.py runs the same all-reduce in ASTRA-sim as a cross-check.

Decides: tensor or expert parallel, how many chips can share a model at a speed, and what link latency and
bandwidth that needs.
Checked against: all-reduce measured on 8 B200 GPUs (https://arxiv.org/abs/2606.05951), with and without in-switch
reduction. Each latency and bandwidth efficiency pair is taken from that measurement, so matching it is calibration. test_m3.py also checks the ring
arithmetic against ASTRA-sim's run (m3_astra_results.json).
Cannot tell you: the target chip's own collective latency (none is published), congestion, anything across
switches, or whether compute can overlap the communication.
usage: m3_network.py [target]
"""
import sys

import target as T


def allreduce_s(bytes_, n, link_gb_s, latency_us, efficiency):
    """One all-reduce across n chips: a fixed latency plus 2(n-1)/n of the message over the link."""
    if n < 2:
        return 0.0
    return latency_us * 1e-6 + 2 * (n - 1) / n * bytes_ / (link_gb_s * 1e9 * efficiency)


def alltoall_s(bytes_, n, link_gb_s, latency_us, efficiency):
    """Each chip sends (n-1)/n of its data away."""
    if n < 2:
        return 0.0
    return latency_us * 1e-6 + (n - 1) / n * bytes_ / (link_gb_s * 1e9 * efficiency)


def per_token_s(net, mapping="tensor", **over):
    """Communication time for one decode step: two exchanges per layer."""
    c = dict(net, **over)
    message = c["batch"] * c["hidden"] * c["bytes"]
    one = (allreduce_s if mapping == "tensor" else alltoall_s)(message, c["group_chips"], c["link_gb_s"], c["latency_us"], c["efficiency"])
    return 2 * c["layers"] * one


def share(net, speed, mapping="tensor", **over):
    """Share of the time per token (1/speed) spent communicating. 1 or more means the speed cannot be reached."""
    return per_token_s(net, mapping, **over) * speed


def throughput_factor(net, speed, link_gb_s, latency_us):
    """Throughput with this link over throughput with the default link, at the same speed per user:
    the time left for the chip to work, over what was left before."""
    before = 1 - share(net, speed)
    after = 1 - share(net, speed, link_gb_s=link_gb_s, latency_us=latency_us)
    return max(after, 0.02) / max(before, 0.02)


def main(name):
    t = T.load(name)
    n = t["network"]
    speed = t["workload"]["speed_tok_s"]
    print(f"Decode on a 70B-class model, batch {n['batch']}, at {speed} tokens/s per user ({1000 / speed:.1f} ms per token)")
    print(f"{'chips':>6} {'tensor parallel':>16} {'expert parallel':>16}")
    for chips in (2, 4, 8, 16, 64):
        a = share(n, speed, group_chips=chips)
        b = share(n, speed, "expert", group_chips=chips)
        print(f"{chips:6} {a:15.0%} {b:15.0%}")
    print(f"\nShare of token time on the network, {n['group_chips']} chips, by link:")
    lats = (2, 4, 8.8, 24)
    print(f"{'GB/s':>6}" + "".join(f"{x:>8} us" for x in lats))
    for bw in (100, 450, 900, 1800):
        print(f"{bw:6}" + "".join(f"{share(n, speed, link_gb_s=bw, latency_us=x):10.0%} " for x in lats))
    ring = share(n, speed, latency_us=n["ring_latency_us"], efficiency=n["ring_efficiency"])
    print(f"\nWith the ring algorithm (24.0 us, lower bandwidth efficiency) on the 900 GB/s link: {ring:.0%}")
    print("Over 100% means the speed cannot be reached. The link figures are NVIDIA's, not the target's.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "normal")
