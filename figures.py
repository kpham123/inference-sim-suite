#!/usr/bin/env python3
"""Figures for the rack design bench section of the post, drawn from the models' own outputs.
usage: figures.py OUT_DIR [CFD_WORK_DIR]    (CFD_WORK_DIR defaults to ~/sim-tools/m5cfd, from m5_cfd.py --work)
SVGs use fixed light colours with a white background because the site shows images on white.
"""
import json
import math
import os
import struct
import sys
import zlib

import m3_network as m3
import m4_rack_power as m4
import m6_coolant_loop as m6
import m7_reliability as m7
import m8_serviceability as m8
import target as T

INK, MUTED, GRID, BLUE, ORANGE, GREEN, RED = "#1f2328", "#667085", "#e5e7eb", "#2563eb", "#d97706", "#0a8a0a", "#c93434"


def svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" font-family="system-ui,-apple-system,sans-serif" font-size="12">'
            f'<rect width="{w}" height="{h}" fill="#fff"/>{body}</svg>\n')


def text(x, y, s, anchor="start", size=12, fill=INK, weight="normal", rot=None):
    t = f' transform="rotate({rot} {x} {y})"' if rot else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{size}" fill="{fill}" font-weight="{weight}"{t}>{s}</text>'


class Axes:
    def __init__(self, w, h, xr, yr, xlog=False, ylog=False, l=58, r=16, t=14, b=44):
        self.w, self.h, self.xr, self.yr, self.xlog, self.ylog, self.l, self.r, self.t, self.b = w, h, xr, yr, xlog, ylog, l, r, t, b

    def sx(self, v):
        a, b = self.xr
        f = (math.log(v / a) / math.log(b / a)) if self.xlog else (v - a) / (b - a)
        return self.l + f * (self.w - self.l - self.r)

    def sy(self, v):
        a, b = self.yr
        f = (math.log(v / a) / math.log(b / a)) if self.ylog else (v - a) / (b - a)
        return self.h - self.b - f * (self.h - self.t - self.b)

    def frame(self, xticks, yticks, xlabel, ylabel, xfmt=str, yfmt=str):
        s = ""
        for v in yticks:
            s += f'<line x1="{self.l}" x2="{self.w - self.r}" y1="{self.sy(v):.1f}" y2="{self.sy(v):.1f}" stroke="{GRID}"/>' + text(self.l - 6, self.sy(v) + 4, yfmt(v), "end", 11, MUTED)
        for v in xticks:
            s += f'<line x1="{self.sx(v):.1f}" x2="{self.sx(v):.1f}" y1="{self.t}" y2="{self.h - self.b}" stroke="{GRID}"/>' + text(self.sx(v), self.h - self.b + 16, xfmt(v), "middle", 11, MUTED)
        s += text((self.l + self.w - self.r) / 2, self.h - 6, xlabel, "middle", 12, MUTED)
        s += text(14, (self.t + self.h - self.b) / 2, ylabel, "middle", 12, MUTED, rot=-90)
        return s


def net_astra(t, out):
    with open(os.path.join(T.HERE, "m3_astra_results.json")) as f:
        runs = json.load(f)["runs"]
    ax = Axes(520, 380, (10, 400), (10, 400), True, True, l=62)
    s = ax.frame([10, 20, 50, 100, 200, 400], [10, 20, 50, 100, 200, 400], "Arithmetic, microseconds", "ASTRA-sim, microseconds", str, str)
    s += f'<line x1="{ax.sx(10):.1f}" y1="{ax.sy(10):.1f}" x2="{ax.sx(400):.1f}" y2="{ax.sy(400):.1f}" stroke="{MUTED}" stroke-dasharray="5 4"/>' + text(ax.sx(120), ax.sy(150), "equal", "start", 11, MUTED)
    worst = 0
    for r in runs:
        n = r["chips"]
        a = m3.allreduce_s(r["bytes"], n, r["link_gib_s"] * 1.073741824 / 2, 2 * (n - 1) * 2 * r["hop_ns"] / 1000, 1.0) * 1e6
        b = r["astra_ns"] / 1000
        worst = max(worst, abs(a / b - 1))
        s += f'<circle cx="{ax.sx(a):.1f}" cy="{ax.sy(b):.1f}" r="5" fill="{BLUE}" fill-opacity=".8"/>'
    write(out, "net-astra.svg", svg(520, 380, s))
    return worst


def net_share(t, out):
    n = t["network"]
    speed = t["workload"]["speed_tok_s"]
    ax = Axes(560, 380, (2, 30), (0, 1.6), True, False, l=62)
    s = ax.frame([2, 4, 8.8, 16, 30], [0, 0.4, 0.8, 1.2, 1.6], "All-reduce latency, microseconds", "Share of each token's time on the network", lambda v: f"{v:g}", lambda v: f"{v:.0%}")
    s += f'<rect x="{ax.l}" y="{ax.t}" width="{ax.w - ax.l - ax.r}" height="{ax.sy(1) - ax.t:.1f}" fill="{RED}" fill-opacity=".07"/>' + text(ax.w - ax.r - 6, ax.t + 16, "over 100%: the speed cannot be reached", "end", 11, RED)
    for bw, col in ((100, RED), (450, ORANGE), (900, BLUE), (1800, GREEN)):
        pts = []
        for i in range(41):
            lat = 2 * (30 / 2) ** (i / 40)
            pts.append((lat, m3.share(n, speed, link_gb_s=bw, latency_us=lat)))
        path = " ".join(f"{ax.sx(x):.1f},{ax.sy(min(y, 1.6)):.1f}" for x, y in pts)
        s += f'<polyline points="{path}" fill="none" stroke="{col}" stroke-width="2.2"/>'
        s += f'<line x1="{ax.l + 12}" x2="{ax.l + 32}" y1="{ax.t + 14 + 16 * [100, 450, 900, 1800].index(bw):.0f}" y2="{ax.t + 14 + 16 * [100, 450, 900, 1800].index(bw):.0f}" stroke="{col}" stroke-width="2.4"/>' + text(ax.l + 38, ax.t + 18 + 16 * [100, 450, 900, 1800].index(bw), f"{bw} GB/s link", "start", 11, col, "bold")
    s += f'<line x1="{ax.sx(n["latency_us"]):.1f}" x2="{ax.sx(n["latency_us"]):.1f}" y1="{ax.t}" y2="{ax.h - ax.b}" stroke="{MUTED}" stroke-dasharray="4 3"/>' + text(ax.sx(n["latency_us"]) + 4, ax.h - ax.b - 6, "8.8 us in-switch reduction", "start", 11, MUTED)
    ring = m3.share(n, speed, latency_us=n["ring_latency_us"], efficiency=n["ring_efficiency"])
    s += f'<circle cx="{ax.sx(n["ring_latency_us"]):.1f}" cy="{ax.sy(ring):.1f}" r="5" fill="none" stroke="{INK}" stroke-width="2"/>' + text(ax.sx(n["ring_latency_us"]) - 8, ax.sy(ring) + 16, "ring: 24.0 us, 900 GB/s", "end", 11, INK)
    write(out, "net-share.svg", svg(560, 380, s))


def spares(t, out):
    r = t["reliability"]
    per, per_rack = m7.server(t)
    n = r["fleet_racks"] * per_rack
    ax = Axes(560, 340, (1, 10), (0, 0.4), True, False, l=62)
    s = ax.frame([1, 2, 3, 5, 10], [0, 0.1, 0.2, 0.3, 0.4], "Failure rate, multiple of the Llama 3 fleet's", "Spare servers, share of the fleet", lambda v: f"{v:g}x", lambda v: f"{v:.0%}")
    for label, locked, col in (("Rack-local spares only", True, ORANGE), ("Spares go anywhere in the fleet", False, BLUE)):
        pts = []
        for i in range(31):
            m = 10 ** (i / 30)
            q = m7.down_share(per, r, m)
            sp = (m7.pooled_spares(n // per_rack, per_rack, q, r["full_capacity_target"]) if locked else m7.spares(n, q, r["full_capacity_target"])) / n
            pts.append((m, sp))
        s += f'<polyline points="{" ".join(f"{ax.sx(x):.1f},{ax.sy(min(y, 0.4)):.1f}" for x, y in pts)}" fill="none" stroke="{col}" stroke-width="2.4"/>'
        s += text(ax.sx(1.15), ax.sy(pts[0][1]) + (-8 if locked else -8), label, "start", 11, col, "bold")
    write(out, "spares.svg", svg(560, 340, s))


def repair(t, out):
    sv, r = t["serviceability"], t["reliability"]
    mixw = m8.mix(sv)
    rows = []
    for design, name in (("cabled", "Cabled server"), ("tray", "Cable-free tray")):
        swap = sum(w * sv[f"swap_min_{design}"][p] for p, w in mixw.items()) / 60
        rows.append((name, [("Respond", sv["response_min"] / 60, "#93c5fd"), ("Drain", sv["drain_min"] / 60, "#bfdbfe"), ("Diagnose", sv["diagnose_min"] / 60, "#a5b4fc"),
                            ("Swap", swap, ORANGE), ("Burn-in", sv["burn_in_min"] / 60, "#fde68a"), ("Vendor part wait", r["vendor_return_share"] * sv["vendor_wait_h"], RED)]))
    ax = Axes(640, 250, (0, 26), (0, 1), l=130, t=10, b=70)
    s = "".join(f'<line x1="{ax.sx(v):.1f}" x2="{ax.sx(v):.1f}" y1="{ax.t}" y2="{ax.h - ax.b}" stroke="{GRID}"/>' + text(ax.sx(v), ax.h - ax.b + 16, f"{v} h", "middle", 11, MUTED) for v in (0, 5, 10, 15, 20, 25))
    s += text((ax.l + ax.w - ax.r) / 2, ax.h - 4, "Mean hours a failed server is out of service (all durations assumed)", "middle", 12, MUTED)
    for i, (name, parts) in enumerate(rows):
        y, x = 20 + i * 56, ax.l
        s += text(ax.l - 8, y + 20, name, "end", 12, INK, "bold")
        for label, hours, col in parts:
            w = ax.sx(hours) - ax.sx(0)
            s += f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="30" fill="{col}"/>'
            x += w
        s += text(x + 6, y + 20, f"{sum(h for _, h, _ in parts):.1f} h", "start", 12, INK, "bold")
    lx = 14
    for label, _, col in rows[0][1]:
        s += f'<rect x="{lx}" y="{ax.h - 34 - 0}" width="10" height="10" fill="{col}"/>' + text(lx + 14, ax.h - 25, label, "start", 11, INK)
        lx += 14 + 7 * len(label) + 14
    write(out, "repair.svg", svg(640, 250, s))
    return {name: sum(h for _, h, _ in parts) for name, parts in rows}, rows


def coolant(t, out):
    c = t["coolant"]
    sizes = (40, 60, 100, 132)
    ax = Axes(560, 320, (0, 4.5), (0, 80), False, False, l=70, b=60)
    s = "".join(f'<line x1="{ax.l}" x2="{ax.w - ax.r}" y1="{ax.sy(v):.1f}" y2="{ax.sy(v):.1f}" stroke="{GRID}"/>' + text(ax.l - 6, ax.sy(v) + 4, str(v), "end", 11, MUTED) for v in (0, 20, 40, 60, 80))
    s += text(14, (ax.t + ax.h - ax.b) / 2, "Racks per CDU, with a spare pump", "middle", 12, MUTED, rot=-90)
    for i, kw in enumerate(sizes):
        wet = kw * c["liquid_share"]
        by_flow, by_heat = int(c["cdu_lpm"] // m6.lpm(wet, c["density"], c["cp_kj_kgk"], c["rise_k"])), int(c["cdu_kw"] // wet)
        x0 = ax.sx(i + 0.12)
        for j, (v, col, name) in enumerate(((by_flow, BLUE, "pump flow"), (by_heat, "#cbd5e1", "rated heat"))):
            x = x0 + j * 56
            s += f'<rect x="{x:.1f}" y="{ax.sy(v):.1f}" width="52" height="{ax.sy(0) - ax.sy(v):.1f}" fill="{col}"/>' + text(x + 26, ax.sy(v) - 5, str(v), "middle", 12, INK, "bold")
        s += text(x0 + 54, ax.h - ax.b + 18, f"{kw} kW rack", "middle", 12, INK)
    s += f'<rect x="{ax.l + 8}" y="{ax.h - 24}" width="12" height="12" fill="{BLUE}"/>' + text(ax.l + 26, ax.h - 14, "limited by pump flow (what the unit can carry)", "start", 11, INK)
    s += f'<rect x="{ax.l + 290}" y="{ax.h - 24}" width="12" height="12" fill="#cbd5e1"/>' + text(ax.l + 308, ax.h - 14, "rated heat, 4 K approach", "start", 11, INK)
    write(out, "coolant.svg", svg(560, 320, s))


# ---------------------------------------------------------------- CFD plan views as PNG

def read_field(path, vector):
    with open(path) as f:
        lines = f.read().split("\n")
    i = next(k for k, line in enumerate(lines) if line.startswith("internalField"))
    n = int(lines[i + 1])
    rows = lines[i + 3:i + 3 + n]
    if vector:
        return [math.sqrt(sum(float(v) ** 2 for v in row.strip("()").split())) for row in rows]
    return [float(r) for r in rows]


def png(path, pixels, w, h):
    raw = b"".join(b"\x00" + bytes(c for px in pixels[y * w:(y + 1) * w] for c in px) for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


STOPS = [(0.0, (247, 251, 255)), (0.25, (198, 219, 239)), (0.5, (107, 174, 214)), (0.75, (33, 113, 181)), (1.0, (8, 48, 107))]


def colour(f):
    f = min(max(f, 0), 1)
    for (a, ca), (b, cb) in zip(STOPS, STOPS[1:]):
        if f <= b:
            u = (f - a) / (b - a)
            return tuple(int(ca[i] + u * (cb[i] - ca[i])) for i in range(3))
    return STOPS[-1][1]


def cfd(t, work, out):
    import m5_cfd as cfdmod
    a = t["airflow"]
    w, h, depth = a["server_m"]
    nx, ny, nz = 80, 64, 22
    k, scale, gap = 5, 6, 8         # a plan view through the heatsinks, 4.4 cm above the floor
    sink_w = w / 8
    W, H = ny * scale * 2 + gap, nx * scale
    ranges = {}
    for name, vector, lo, hi in (("U", True, 0.0, 6.0), ("T", False, a["inlet_c"], None)):
        panels = [read_field(os.path.join(work, case, "800", name), vector) for case in ("ducted", "gaps")]
        top = hi if hi else max(max(f) for f in panels)
        img = [(255, 255, 255)] * (W * H)
        for p, field in enumerate(panels):
            ox, gaps = p * (ny * scale + gap), p == 1
            sw = sink_w * (cfdmod.GAP_CASE["width_share"] if gaps else 1.0)
            for i in range(nx):
                for j in range(ny):
                    c = colour((field[i + nx * (j + ny * k)] - lo) / (top - lo))
                    for dy in range(scale):
                        for dx in range(scale):
                            img[(i * scale + dy) * W + ox + j * scale + dx] = c
            x0, x1 = int(cfdmod.HS_X[0] / depth * nx * scale), int(cfdmod.HS_X[1] / depth * nx * scale)
            for s_i in range(8):
                c0 = (s_i + 0.5) * sink_w
                y0, y1 = int((c0 - sw / 2) / w * ny * scale), int((c0 + sw / 2) / w * ny * scale)
                for x in range(x0, x1):
                    for y in (y0, y0 + 1, y1 - 2, y1 - 1):
                        img[x * W + ox + y] = (230, 120, 0)
                for y in range(y0, y1):
                    for x in (x0, x0 + 1, x1 - 2, x1 - 1):
                        img[x * W + ox + y] = (230, 120, 0)
        png(os.path.join(out, "cfd-speed.png" if name == "U" else "cfd-temperature.png"), img, W, H)
        ranges[name] = (lo, top)
    return ranges


def write(out, name, content):
    with open(os.path.join(out, name), "w", encoding="utf-8") as f:
        f.write(content)


def main():
    out = sys.argv[1]
    work = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser("~/sim-tools/m5cfd")
    os.makedirs(out, exist_ok=True)
    t = T.load("normal")
    worst = net_astra(t, out)
    net_share(t, out)
    spares(t, out)
    totals, _ = repair(t, out)
    coolant(t, out)
    r = cfd(t, work, out)
    print(f"astra worst gap {worst:.1%}; repair {totals}; cfd ranges {r}")


if __name__ == "__main__":
    main()
