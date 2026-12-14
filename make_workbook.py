#!/usr/bin/env python3
"""Builds the verification workbook: every input with its source, and each model's equations as live spreadsheet formulas.
One-way: the YAML targets are the source of truth; this file only reads them. The sheet is a convenience for readers who
prefer a spreadsheet and a validation surface for the formulas behind the site's sliders. check_workbook.py recalculates it
and compares every checked cell with the Python models.

usage: make_workbook.py [target] [out.xlsx]      (needs openpyxl: uv run --with openpyxl python3 make_workbook.py)
"""
import json
import math
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName

import target as T

INPUT_FILL = PatternFill("solid", fgColor="E8F0FE")
HEAD_FILL = PatternFill("solid", fgColor="DDDDDD")
BOLD = Font(bold=True)
WRAP = Alignment(wrap_text=True, vertical="top")

name = sys.argv[1] if len(sys.argv) > 1 else "normal"
out = sys.argv[2] if len(sys.argv) > 2 else f"sim-suite-{name}.xlsx"

raw = T._merge(T.read("_shared"), T.read(name))
t = T.load(name)
wb = Workbook()
CHECKS = []          # (sheet, cell, expected python value, label)


def ident(*parts):
    return "_".join(str(p).replace(" ", "_").replace(".", "_").replace("-", "_") for p in parts).lower()


def define(label, sheet, cell):
    ref = f"'{sheet}'!${cell[0]}${cell[1:]}" if cell[1:].isdigit() and len(cell[0]) == 1 else f"'{sheet}'!{cell}"
    wb.defined_names[label] = DefinedName(label, attr_text=ref)


# ---------------------------------------------------------------- README
ws = wb.active
ws.title = "README"
readme = [
    "Simulation suite workbook: " + str(t.get("product", name)),
    "",
    "What this is: every input to the models with its source, and each model's equations as live formulas. Change a blue cell on the Inputs sheet and every model sheet recalculates.",
    "It is a convenience for people who prefer a spreadsheet and a way to check the formulas that power the sliders on the site. It is not an editing surface for the site: the site's numbers come from the code and are checked by tests.",
    "Verified: a test recalculates this workbook and compares each cell marked 'checked' with the Python model at the default inputs. A check column on every model sheet says what the Python model returned.",
    "Status column on Inputs: published (a public source), assumed (my number, with why) or scenario (a choice of case, not a fact).",
    "Left out: the CFD case (OpenFOAM) is not in this workbook; its results are on the site.",
    "Code: https://github.com/ (public export of infra-lab/sim-suite; link added when the export exists).",
]
for i, line in enumerate(readme, 1):
    ws.cell(i, 1, line).alignment = WRAP
ws["A1"].font = Font(bold=True, size=14)
ws.column_dimensions["A"].width = 120

# ---------------------------------------------------------------- Inputs
wi = wb.create_sheet("Inputs")
wi.append(["Name", "Value", "Status", "Source or why", "Group"])
for c in wi[1]:
    c.font = BOLD
    c.fill = HEAD_FILL
SECTIONS = ("workload", "baseline_rack", "economics", "product_rack", "power", "reliability", "coolant", "network", "serviceability", "airflow")
ROW = {}


def add_input(label, value, source, group, row_key=None):
    status = "assumed" if str(source).startswith("assumed:") else ("scenario" if source == "scenario" else "published")
    wi.append([label, value, status, str(source).replace("assumed: ", ""), group])
    r = wi.max_row
    wi.cell(r, 2).fill = INPUT_FILL
    define(label, "Inputs", f"B{r}")
    ROW[label] = r
    return r


for sec in SECTIONS:
    node = raw.get(sec, {})
    for k, v in node.items():
        if not (isinstance(v, dict) and "value" in v and "source" in v):
            continue
        val, src = v["value"], v["source"]
        if isinstance(val, list):
            first = None
            for i, x in enumerate(val, 1):
                r = add_input(ident(sec, k, i), x, src, sec)
                first = first or r
            last = wi.max_row
            wb.defined_names[ident(sec, k, "range")] = DefinedName(ident(sec, k, "range"), attr_text=f"'Inputs'!$B${first}:$B${last}")
        elif isinstance(val, dict):
            for kk, x in val.items():
                add_input(ident(sec, k, kk), x, src, sec)
        else:
            add_input(ident(sec, k), val, src, sec)
wi.column_dimensions["A"].width = 38
wi.column_dimensions["B"].width = 14
wi.column_dimensions["C"].width = 11
wi.column_dimensions["D"].width = 90
wi.column_dimensions["E"].width = 16
wi.freeze_panes = "A2"


def new_sheet(title, intro):
    s = wb.create_sheet(title)
    s["A1"] = intro
    s["A1"].font = BOLD
    s["A1"].alignment = WRAP
    s.merge_cells("A1:F1")
    s.row_dimensions[1].height = 60
    return s


class Table:
    """Rows of: label | value formula | equation in words | Python check. Extra columns for what-if cases."""

    def __init__(self, s, row=3, cols=1, heads=None):
        self.s, self.r, self.cols = s, row, cols
        s.cell(row, 1, "Quantity").font = BOLD
        for j in range(cols):
            s.cell(row, 2 + j, (heads or ["Value"])[j]).font = BOLD
        s.cell(row, 2 + cols, "Equation").font = BOLD
        s.cell(row, 3 + cols, "Python at default (checked)").font = BOLD
        for c in range(1, 4 + cols):
            s.cell(row, c).fill = HEAD_FILL
        s.column_dimensions["A"].width = 44
        for j in range(cols):
            s.column_dimensions[get_column_letter(2 + j)].width = 16
        s.column_dimensions[get_column_letter(2 + cols)].width = 80
        s.column_dimensions[get_column_letter(3 + cols)].width = 24
        self.r += 1

    def section(self, text):
        self.s.cell(self.r, 1, text).font = BOLD
        self.r += 1

    def row(self, label, formulas, equation, py=None, fmt=None, local=None):
        """formulas: one formula per column; {r} is replaced by this row. Returns the cell addresses."""
        if not isinstance(formulas, list):
            formulas = [formulas]
        self.s.cell(self.r, 1, label)
        addrs = []
        for j, f in enumerate(formulas):
            c = self.s.cell(self.r, 2 + j, f.replace("{r}", str(self.r)) if isinstance(f, str) else f)
            if fmt:
                c.number_format = fmt
            addrs.append(c.coordinate)
        eq = self.s.cell(self.r, 2 + self.cols, equation)
        eq.alignment = WRAP
        if py is not None:
            pys = py if isinstance(py, list) else [py]
            shown = ", ".join(f"{p:.6g}" if isinstance(p, (int, float)) else str(p) for p in pys)
            self.s.cell(self.r, 3 + self.cols, shown)
            for a, p in zip(addrs, pys):
                if p is not None and not isinstance(p, str):
                    CHECKS.append((self.s.title, a, float(p), label))
        self.r += 1
        return addrs


# ---------------------------------------------------------------- Model 3: network
import m3_network as m3

n = t["network"]
speed = t["workload"]["speed_tok_s"]
s = new_sheet("M3 Network", "Model 3, chip-to-chip network: the share of each token's time spent on all-reduce between the chips. Latency, link speed and efficiency are NVIDIA's B200 measurement, used for every chip because no vendor here publishes its own.")
tb = Table(s, cols=3, heads=["Default (in-switch)", "Latency doubled", "Ring algorithm"])
lat = ["network_latency_us", "2*network_latency_us", "network_ring_latency_us"]
eff = ["network_efficiency", "network_efficiency", "network_ring_efficiency"]
tb.row("Speed per user, tokens/s", ["=workload_speed_tok_s"] * 3, "Scenario input.", [speed] * 3)
tb.row("Time per token, ms", ["=1000/workload_speed_tok_s"] * 3, "1000 / speed.", [1000 / speed] * 3, "0.00")
tb.row("Message per all-reduce, bytes", ["=network_batch*network_hidden*network_bytes"] * 3, "batch x hidden size x bytes per value.", [n["batch"] * n["hidden"] * n["bytes"]] * 3, "#,##0")
rows_ar = tb.row("One all-reduce, microseconds", [f"=1e6*({lat[j]}*1e-6+2*(network_group_chips-1)/network_group_chips*{get_column_letter(2 + j)}{tb.r - 1}/(network_link_gb_s*1e9*{eff[j]}))" for j in range(3)],
                 "latency + 2(n-1)/n x message / (link speed x efficiency). n is the number of chips sharing the model.",
                 [m3.allreduce_s(n["batch"] * n["hidden"] * n["bytes"], n["group_chips"], n["link_gb_s"], l, e) * 1e6 for l, e in
                  ((n["latency_us"], n["efficiency"]), (2 * n["latency_us"], n["efficiency"]), (n["ring_latency_us"], n["ring_efficiency"]))], "0.00")
tb.row("Network time per token, ms", [f"=2*network_layers*{get_column_letter(2 + j)}{tb.r - 1}/1000" for j in range(3)],
       "two all-reduces per layer x layers x one all-reduce.",
       [m3.per_token_s(n, "tensor", **kw) * 1000 for kw in ({}, {"latency_us": 2 * n["latency_us"]}, {"latency_us": n["ring_latency_us"], "efficiency": n["ring_efficiency"]})], "0.000")
shares = tb.row("Share of the token spent on the network", [f"={get_column_letter(2 + j)}{tb.r - 1}/{get_column_letter(2 + j)}{tb.r - 4}" for j in range(3)],
                "network time / time per token. 1 or more means the speed cannot be reached.",
                [m3.share(n, speed, "tensor", **kw) for kw in ({}, {"latency_us": 2 * n["latency_us"]}, {"latency_us": n["ring_latency_us"], "efficiency": n["ring_efficiency"]})], "0.0%")
tb.row("Share left for compute", [f"=1-{c}" for c in ("B{}".format(tb.r - 1), "C{}".format(tb.r - 1), "D{}".format(tb.r - 1))], "1 - network share.",
       [1 - m3.share(n, speed, "tensor", **kw) for kw in ({}, {"latency_us": 2 * n["latency_us"]}, {"latency_us": n["ring_latency_us"], "efficiency": n["ring_efficiency"]})], "0.0%")
tb.row("Cost per token against the default", [f"=1/(C{tb.r - 1}/B{tb.r - 1})" if j == 1 else (f"=1/({'D'}{tb.r - 1}/B{tb.r - 1})" if j == 2 else "=1") for j in range(3)],
       "The chip works only in the time the network leaves, so cost per token scales as 1 / (compute share / default compute share). Doubled latency at 200 tokens/s gives about 1.77.",
       [1.0, 1 / m3.throughput_factor(n, speed, n["link_gb_s"], 2 * n["latency_us"]),
        (1 - m3.share(n, speed)) / (1 - m3.share(n, speed, latency_us=n["ring_latency_us"], efficiency=n["ring_efficiency"]))], "0.00")

# expert parallel, by chip count
s2 = s
tb.r += 1
tb.section("Share of token time by chip count (default link)")
for chips in (2, 4, 8, 16, 64):
    msg = "network_batch*network_hidden*network_bytes"
    tp = f"=2*network_layers*(network_latency_us*1e-6+2*({chips}-1)/{chips}*{msg}/(network_link_gb_s*1e9*network_efficiency))*workload_speed_tok_s"
    ep = f"=2*network_layers*(network_latency_us*1e-6+({chips}-1)/{chips}*{msg}/(network_link_gb_s*1e9*network_efficiency))*workload_speed_tok_s"
    tb.row(f"{chips} chips, tensor parallel", tp, "2 x layers x (latency + 2(n-1)/n x message / (link x efficiency)) x speed.", m3.share(n, speed, group_chips=chips), "0.0%")
    tb.row(f"{chips} chips, expert parallel", ep, "Each chip sends (n-1)/n of its data away: latency + (n-1)/n x message / (link x efficiency).", m3.share(n, speed, "expert", group_chips=chips), "0.0%")

# ---------------------------------------------------------------- Model 4: rack power
import m4_rack_power as m4

p = t["power"]
rack = t["product_rack"]
s = new_sheet("M4 Rack power", "Model 4, rack power: shelf count by redundancy rule, bus current, busbar rating and the loss in the shared path, at the published rack power and at a what-if size.")
tb = Table(s, cols=2, heads=["Published rack", "What-if (edit me)"])
kws = [rack["power_kw"], 60]
tb.row("Rack power, kW", ["=product_rack_power_kw", 60], "Published figure; the second column is your own what-if (the 60 kW size is not published).", kws, "0.0")
o = [m4.run(t, k) for k in kws]
col = lambda j: get_column_letter(2 + j)
base = tb.r - 1
tb.row("Shelves, no spare", [f"=ROUNDUP({col(j)}{base}/power_shelf_kw_n0,0)" for j in range(2)], "ceil(rack kW / shelf kW at N).", [x["shelves"]["no spare"] for x in o], "0")
tb.row("Shelves, one spare supply per shelf", [f"=ROUNDUP({col(j)}{base}/power_shelf_kw_n1,0)" for j in range(2)], "ceil(rack kW / shelf kW with one supply failed).", [x["shelves"]["one spare supply per shelf"] for x in o], "0")
tb.row("Shelves, one spare shelf", [f"=ROUNDUP({col(j)}{base}/power_shelf_kw_n0,0)+1" for j in range(2)], "no-spare count + 1.", [x["shelves"]["one spare shelf"] for x in o], "0")
tb.row("Shelves, two feeds each able to carry the rack", [f"=ROUNDUP({col(j)}{base}/power_shelf_kw_nn,0)" for j in range(2)], "ceil(rack kW / shelf kW with half the supplies).", [x["shelves"]["two feeds, each able to carry the rack"] for x in o], "0")
tb.row("Bus current at the bus voltage, A", [f"={col(j)}{base}*1000/power_bus_volts" for j in range(2)], "rack W / bus volts.", [x["low"]["amps"] for x in o], "#,##0")
amps = tb.r - 1
tb.row("Smallest listed busbar that carries it, A", [f"=IF(COUNTIF(power_busbar_amps_range,\">=\"&{col(j)}{amps})=0,0,_xlfn.MINIFS(power_busbar_amps_range,power_busbar_amps_range,\">=\"&{col(j)}{amps}))" for j in range(2)],
       "lowest rating in the list at or above the current (0 means none listed).", [x["busbar"] or 0 for x in o], "#,##0")
tb.row("Busbar loading", [f"=IF({col(j)}{tb.r - 1}=0,\"none\",{col(j)}{amps}/{col(j)}{tb.r - 1})" for j in range(2)], "current / rating.", [x["low"]["amps"] / x["busbar"] if x["busbar"] else None for x in o], "0%")
tb.row("Loss in the shared path, W", [f"={col(j)}{amps}^2*power_path_mohm/1000" for j in range(2)], "current squared x path resistance.", [x["low"]["loss_w"] for x in o], "0")
tb.row("Same rack at the high voltage, A", [f"={col(j)}{base}*1000/power_high_volts" for j in range(2)], "rack W / 800 V.", [x["high"]["amps"] for x in o], "#,##0.0")
tb.row("Same rack at the high voltage, loss W", [f"=({col(j)}{base}*1000/power_high_volts)^2*power_path_mohm/1000" for j in range(2)], "same resistance, much lower current.", [x["high"]["loss_w"] for x in o], "0.00")
tb.row("Conversion loss in the shelves, kW", [f"={col(j)}{base}/power_efficiency-{col(j)}{base}" for j in range(2)], "input power - output power at the shelf efficiency.", [x["shelf_loss_kw"] for x in o], "0.0")
tb.row("Synchronized load step, kW", [f"={col(j)}{base}*power_step_fraction" for j in range(2)], "rack kW x share that steps together.", [x["step"]["swing_kw"] for x in o], "0.0")
tb.row("Storage to flatten the step, kJ", [f"={col(j)}{base}*power_step_fraction*power_step_duty*(1-power_step_duty)*power_step_period_s" for j in range(2)], "swing x duty x (1 - duty) x period.", [x["step"]["flatten_kj"] for x in o], "0.0")
tb.row("Chips' share of rack power", ["=product_rack_chips*product_rack_chip_tdp_w/1000/product_rack_power_kw", None], "chips x chip watts / rack W.", [o[0]["chip_share"], None], "0.0%")

# ---------------------------------------------------------------- Model 5: airflow (arithmetic)
import m5_airflow as m5

a = t["airflow"]
servers = rack["servers"]
server_w = rack["power_kw"] * 1000 / servers
s = new_sheet("M5 Airflow", "Model 5, airflow arithmetic for one server: air needed, fan power and chip temperature at a range of air temperature rises. Only the heat balance is checked against a published figure (the DGX H100 guide); fan and heatsink numbers are assumptions. The OpenFOAM case is not in this workbook.")
rises = (10, 12.5, 15, 20, 25)
tb = Table(s, cols=5, heads=[f"{r} K rise" for r in rises])
tb.row("Air temperature rise, K", list(rises), "Edit to try other rises.", list(rises), "0.0")
rr = tb.r - 1
tb.row("Server power, W", ["=product_rack_power_kw*1000/product_rack_servers"] * 5, "rack W / servers per rack.", [server_w] * 5, "#,##0")
sw = tb.r - 1
q = [m5.flow(server_w, r) for r in rises]
tb.row("Air flow, m3/s", [f"={col(j)}{sw}/(1.2*1005*{col(j)}{rr})" for j in range(5)], "watts / (air density 1.2 x specific heat 1005 x rise).", q, "0.0000")
qr = tb.r - 1
tb.row("Air flow per server, CFM", [f"={col(j)}{qr}*2118.88" for j in range(5)], "m3/s x 2118.88.", [x * m5.CFM for x in q], "#,##0")
tb.row("Air flow per rack, CFM", [f"={col(j)}{qr}*2118.88*product_rack_servers" for j in range(5)], "per server x servers.", [x * m5.CFM * servers for x in q], "#,##0")
design = m5.flow(server_w, m5.DESIGN_RISE)
tb.row("Fan power per server, W", [f"={col(j)}{qr}*airflow_fan_pa*({col(j)}{qr}/({col(2)}{qr}))^2/airflow_fan_efficiency" for j in range(5)],
       "flow x pressure x (flow / flow at the 15 K design rise)^2 / fan efficiency; pressure grows with flow squared, so power grows with flow cubed. The third column must stay the 15 K design case.",
       [m5.fan_watts(server_w, r, a) for r in rises], "0")
tb.row("Fans' share of server power", [f"={col(j)}{tb.r - 1}/{col(j)}{sw}" for j in range(5)], "fan power / server power.", [m5.fan_watts(server_w, r, a) / server_w for r in rises], "0.0%")
chip_w = rack["chip_tdp_w"]
tb.row("Chip temperature, C", [f"=airflow_inlet_c+airflow_preheat_k+{col(j)}{rr}/2+product_rack_chip_tdp_w*(airflow_r_fixed+airflow_r_air*({col(j)}{rr}/15)^0.8)" for j in range(5)],
       "inlet + preheat from other parts + half the air rise + chip watts x (fixed resistance + air-side resistance x (rise/15)^0.8).", [m5.chip_temp(chip_w, r, a) for r in rises], "0.0")
tb.row("Highest chip power at the limit, W", [f"=(airflow_chip_limit_c-(airflow_inlet_c+airflow_preheat_k+{col(j)}{rr}/2))/(airflow_r_fixed+airflow_r_air*({col(j)}{rr}/15)^0.8)" for j in range(5)],
       "(temperature limit - base temperature) / total thermal resistance.", [m5.chip_limit_w(r, a) for r in rises], "0")

# ---------------------------------------------------------------- Model 6: coolant loop
import m6_coolant_loop as m6

c = t["coolant"]
s = new_sheet("M6 Coolant loop", "Model 6, coolant loop: flow per rack, racks per cooling unit with a spare pump, unit count and the pressure budget. Kelvin is published as air cooled, so liquid figures are a what-if. No loop has been measured; branch balance and transients are not modeled.")
tb = Table(s, cols=2, heads=["40 kW rack", "60 kW rack (what-if)"])
kw2 = [40, 60]
tb.row("Rack power, kW", [40, 60], "Edit to try other sizes.", kw2, "0")
b = tb.r - 1
res = [m6.run(t, k) for k in kw2]
tb.row("Heat to liquid, kW", [f"={col(j)}{b}*coolant_liquid_share" for j in range(2)], "rack kW x share taken by cold plates.", [x["liquid_kw"] for x in res], "0.0")
wet = tb.r - 1
tb.row("Coolant flow per rack, L/min", [f"={col(j)}{wet}/(coolant_density*coolant_cp_kj_kgk*coolant_rise_k)*60000" for j in range(2)], "kW / (density x specific heat x rise) x 60,000 (kg/s to L/min).", [x["rack_lpm"] for x in res], "0.0")
fl = tb.r - 1
tb.row("Racks per unit, limited by rated heat", [f"=INT(coolant_cdu_kw/{col(j)}{wet})" for j in range(2)], "whole racks: unit rating / heat per rack.", [x["by_heat"] for x in res], "0")
tb.row("Racks per unit, limited by pump flow", [f"=INT(coolant_cdu_lpm/{col(j)}{fl})" for j in range(2)], "whole racks: unit flow with a spare pump / flow per rack.", [x["by_flow"] for x in res], "0")
pc = tb.r
tb.row("Racks per unit", [f"=MIN({col(j)}{pc - 2},{col(j)}{pc - 1})" for j in range(2)], "the lower of the two limits.", [x["per_cdu"] for x in res], "0")
tb.row("Racks in the fleet", ["=reliability_fleet_racks"] * 2, "scenario input.", [x["racks"] for x in res], "0")
tb.row("Units needed, one a spare", [f"=ROUNDUP({col(j)}{tb.r - 1}/{col(j)}{pc},0)+1" for j in range(2)], "ceil(racks / racks per unit) + 1.", [x["cdus"] for x in res], "0")
tb.row("Air still needed, CFM", [f"=({col(j)}{b}-{col(j)}{wet})/(1.2*1.005*coolant_air_rise_k)*2118.88" for j in range(2)], "heat that stays in the air / (1.2 x 1.005 x air rise) x 2118.88.", [m6.cfm(k - x["liquid_kw"], c["air_rise_k"]) for k, x in zip(kw2, res)], "#,##0")
tb.row("Header flow, L/min", [f"={col(j)}{pc}*{col(j)}{fl}" for j in range(2)], "racks on one unit x flow per rack.", [x["per_cdu"] * x["rack_lpm"] for x in res], "#,##0")
hf = tb.r - 1
tb.row("Header velocity, m/s", [f"={col(j)}{hf}/60000/(PI()*(coolant_header_mm/1000)^2/4)" for j in range(2)], "flow / pipe cross section.", [m6.friction_kpa(x["per_cdu"] * x["rack_lpm"], c["header_mm"], c["header_m"], c)[1] for x in res], "0.00")
hv = tb.r - 1
tb.row("Reynolds number", [f"=coolant_density*{col(j)}{hv}*(coolant_header_mm/1000)/coolant_viscosity" for j in range(2)], "density x velocity x diameter / viscosity.", None, "#,##0")
tb.row("Friction factor (Swamee-Jain)", [f"=0.25/LOG10(coolant_roughness_mm/coolant_header_mm/3.7+5.74/{col(j)}{tb.r - 1}^0.9)^2" for j in range(2)], "0.25 / log10(roughness/diameter/3.7 + 5.74/Re^0.9)^2.", None, "0.0000")
tb.row("Header loss, kPa", [f"={col(j)}{tb.r - 1}*coolant_header_m/(coolant_header_mm/1000)*coolant_density*{col(j)}{hv}^2/2/1000" for j in range(2)], "Darcy-Weisbach: f x length / diameter x density x velocity^2 / 2.", [m6.friction_kpa(x["per_cdu"] * x["rack_lpm"], c["header_mm"], c["header_m"], c)[0] for x in res], "0.0")
tb.row("Pressure needed, kPa", [f"={col(j)}{tb.r - 1}+coolant_rack_drop_kpa" for j in range(2)], "header loss + rack drop.", [x["need_kpa"] for x in res], "0")
tb.row("Pressure available, kPa", ["=coolant_cdu_kpa"] * 2, "unit's external pressure at that flow.", [c["cdu_kpa"]] * 2, "0")

# ---------------------------------------------------------------- Model 7: reliability
import m7_reliability as m7

r = t["reliability"]
per, per_rack = m7.server(t)
s = new_sheet("M7 Reliability", "Model 7, reliability: how often a server is out, how many spare servers hold the fleet at full capacity, and what one failed chip takes down. Rates come from one H100 training fleet (Meta's Llama 3 run) and are applied to any chip; no target chip publishes its own. Unvalidated for this hardware.")
mults = r["rate_multipliers"]
tb = Table(s, cols=3, heads=[f"{m}x failure rate" for m in mults])
tb.row("Failure-rate multiplier", list(mults), "Edit to try other rates (5x is about what OPT-175B saw).", list(mults), "0.0")
mr = tb.r - 1
tb.row("Chips per server", ["=product_rack_chips/product_rack_servers"] * 3, "chips / servers.", [per] * 3, "0")
cps = tb.r - 1
tb.row("Servers in the fleet", ["=product_rack_servers*reliability_fleet_racks"] * 3, "servers per rack x racks.", [per_rack * r["fleet_racks"]] * 3, "0")
nn = tb.r - 1
tb.row("Mean repair, hours", ["=(1-reliability_vendor_return_share)*reliability_repair_hours_spare_on_site+reliability_vendor_return_share*reliability_repair_hours_vendor_return"] * 3,
       "(1 - share waiting on the vendor) x on-site hours + share x vendor-return hours.", [m7.repair_hours(r)] * 3, "0.0")
mt = tb.r - 1
tb.row("Server failures per hour", [f"={col(j)}{mr}*({col(j)}{cps}*reliability_chip_failures_per_year+reliability_server_failures_per_year)/8760" for j in range(3)], "multiplier x (chips per server x chip rate + server rate) / 8760.", None, "0.000000")
fr = tb.r - 1
tb.row("Share of time a server is out", [f"={col(j)}{fr}*{col(j)}{mt}/(1+{col(j)}{fr}*{col(j)}{mt})" for j in range(3)], "x / (1 + x) where x = failures per hour x mean repair hours.", [m7.down_share(per, r, m) for m in mults], "0.000%")
qq = tb.r - 1
tb.row("Server failures per day, fleet", [f"={col(j)}{mr}*{col(j)}{nn}*({col(j)}{cps}*reliability_chip_failures_per_year+reliability_server_failures_per_year)/365" for j in range(3)], "fleet servers x annual rate / 365.", [m7.run(t, mult=m)["failures_per_day"] for m in mults], "0.0")

# helper tables: spares by binomial tail
K_MAX = 400
tb.r += 1
tb.section("Spare servers so that the whole fleet is up for the target share of time (binomial tail; helper table below)")
sp_shared_row = tb.r
tb.row("Spares, any spare fits anywhere", [None] * 3, "smallest s with P(more than s of N+s servers down) at or below 1 - target; found in the helper table.", [m7.run(t, mult=m)["spares_shared"] for m in mults], "0")
sp_locked_row = tb.r
tb.row("Spares, each rack keeps its own", [None] * 3, "per-rack spares sized for target^(1/racks), times racks.", [m7.run(t, mult=m)["spares_per_rack_locked"] for m in mults], "0")
tb.r += 1
tb.section("Blast radius of one failed chip, by group size (default rate)")
for g in r["group_chips"]:
    span, chips = m7.blast(g, per)
    tb.row(f"Group of {g} chips: servers it spans", [f"=ROUNDUP({g}/{col(0)}{cps},0)", None, None], "ceil(group chips / chips per server).", [span, None, None], "0")
    tb.row(f"Group of {g} chips: capacity down with no spare", [f"=1-(1-{col(0)}{qq})^{col(0)}{tb.r - 1}", None, None], "1 - (1 - share a server is out)^(servers in the group).", [m7.lost_without_spares(g, per, m7.down_share(per, r)), None, None], "0.00%")

# helper table lives to the right
hr = 3
s.cell(hr, 9, "Helper: tail probabilities by number of spares").font = BOLD
s.cell(hr + 1, 9, "spares s").font = BOLD
heads = []
for j in range(3):
    s.cell(hr + 1, 10 + 2 * j, f"shared tail, {mults[j]}x").font = BOLD
    s.cell(hr + 1, 11 + 2 * j, f"per-rack tail, {mults[j]}x").font = BOLD
for k in range(K_MAX + 1):
    rrow = hr + 2 + k
    s.cell(rrow, 9, k)
    for j in range(3):
        qcell = f"${col(j)}${qq}"
        s.cell(rrow, 10 + 2 * j, f"=1-_xlfn.BINOM.DIST($I{rrow},{col(j)}${nn}+$I{rrow},{qcell},TRUE)")
        s.cell(rrow, 11 + 2 * j, f"=1-_xlfn.BINOM.DIST($I{rrow},product_rack_servers+$I{rrow},{qcell},TRUE)")
last = hr + 2 + K_MAX
for j in range(3):
    sh = get_column_letter(10 + 2 * j)
    lk = get_column_letter(11 + 2 * j)
    s.cell(sp_shared_row, 2 + j, f"=_xlfn.MINIFS($I${hr + 2}:$I${last},{sh}${hr + 2}:{sh}${last},\"<=\"&(1-reliability_full_capacity_target))").number_format = "0"
    s.cell(sp_locked_row, 2 + j, f"=_xlfn.MINIFS($I${hr + 2}:$I${last},{lk}${hr + 2}:{lk}${last},\"<=\"&(1-reliability_full_capacity_target^(1/reliability_fleet_racks)))*reliability_fleet_racks").number_format = "0"

# ---------------------------------------------------------------- Model 8: serviceability
import m8_serviceability as m8

sv = t["serviceability"]
s = new_sheet("M8 Serviceability", "Model 8, serviceability: hours out per failed server, cabled against a cable-free tray. UNVALIDATED: there are no public repair times, so every minute here is an assumption. Only the mix of failures is published (Llama 3 run).")
tb = Table(s, cols=2, heads=["Cabled server", "Cable-free tray"])
tot = "(serviceability_accelerator+serviceability_host_parts+serviceability_reboot_only)"
parts = ("accelerator", "host_parts", "reboot_only")
mixd = m8.mix(sv)
for pn in parts:
    tb.row(f"Share of failures: {pn.replace('_', ' ')}", [f"=serviceability_{pn}/{tot}"] * 2, "interruptions of this kind / all interruptions in the Llama 3 run.", [mixd[pn]] * 2, "0.0%")
hours = []
for pn in parts:
    tb.row(f"Hours out, part on the shelf: {pn.replace('_', ' ')}", [f"=(serviceability_response_min+serviceability_drain_min+serviceability_diagnose_min+serviceability_swap_min_{d}_{pn}+serviceability_burn_in_min)/60" for d in ("cabled", "tray")],
           "(response + drain + diagnose + swap + burn-in minutes) / 60.", [m8.minutes(sv, pn, d) / 60 for d in ("cabled", "tray")], "0.00")
sh0 = tb.r - 3
mx0 = sh0 - 3
tb.row("On-site hours, mix-weighted", [f"=SUMPRODUCT({col(j)}{mx0}:{col(j)}{mx0 + 2},{col(j)}{sh0}:{col(j)}{sh0 + 2})" for j in range(2)], "sum of share x hours.", [m8.on_site_hours(sv, d) for d in ("cabled", "tray")], "0.00")
tb.row("Mean hours out per failure", [f"={col(j)}{tb.r - 1}+reliability_vendor_return_share*serviceability_vendor_wait_h" for j in range(2)], "on-site hours + share waiting for the vendor x vendor wait.", [m8.repair_hours(sv, r["vendor_return_share"], d) for d in ("cabled", "tray")], "0.0")
mh = tb.r - 1
tb.row("Share of time a server is out", [f"=(({per}*reliability_chip_failures_per_year+reliability_server_failures_per_year)/8760*{col(j)}{mh})/(1+({per}*reliability_chip_failures_per_year+reliability_server_failures_per_year)/8760*{col(j)}{mh})" for j in range(2)],
       "x / (1 + x), x = failures per hour x hours out. Chips per server is " + str(per) + ".", None, "0.000%")
tb.row("Hours saved by the tray per failure", [f"={col(0)}{mh}-{col(1)}{mh}", None], "cabled mean - tray mean.", [m8.repair_hours(sv, r["vendor_return_share"], "cabled") - m8.repair_hours(sv, r["vendor_return_share"], "tray"), None], "0.00")

# ---------------------------------------------------------------- Model 1: capacity and cost
import m1_capacity_cost as m1

perf = raw["performance"]
ax = perf["pixel_axes"]
for k, v in ax.items():
    add_input(ident("performance", k), v, perf["source"], "performance")
pc, bc = m1.curves(t)
sc = new_sheet("M1 Curve", "Vendor's published chart, read from the plotted points. The chart is an SVG, so each point has pixel coordinates; the axis calibration on the Inputs sheet turns them into tokens/s per user and output tokens/s per MW. Edit a pixel value to see how the reading moves.")
hdr = ["Point", "Product x px", "Product y px", "Product speed", "Product tok/s per MW", "", "Baseline x px", "Baseline y px", "Baseline speed", "Baseline tok/s per MW"]
for j, h in enumerate(hdr, 1):
    sc.cell(3, j, h).font = BOLD
    sc.cell(3, j).fill = HEAD_FILL
    sc.column_dimensions[get_column_letter(j)].width = 20
for side_i, (key, c0, curve) in enumerate((("product_px", 2, pc), ("baseline_px", 7, bc))):
    pts = [tuple(map(float, q.split(","))) for q in perf[key].split()]
    for i, (x, y) in enumerate(pts):
        rr_ = 4 + i
        sc.cell(rr_, 1, i + 1)
        sc.cell(rr_, c0, x).fill = INPUT_FILL
        sc.cell(rr_, c0 + 1, y).fill = INPUT_FILL
        X, Y = f"{get_column_letter(c0)}{rr_}", f"{get_column_letter(c0 + 1)}{rr_}"
        sc.cell(rr_, c0 + 2, f"=({X}-performance_x0_px)*performance_x_ref_value/(performance_x_ref_px-performance_x0_px)").number_format = "0.0"
        sc.cell(rr_, c0 + 3, f"=performance_y_ref_value*10^(-({Y}-performance_y_ref_px)/performance_px_per_decade)").number_format = "#,##0"
        CHECKS.append(("M1 Curve", f"{get_column_letter(c0 + 2)}{rr_}", curve[i][0], f"{key} speed {i + 1}"))
        CHECKS.append(("M1 Curve", f"{get_column_letter(c0 + 3)}{rr_}", curve[i][1], f"{key} tok/s per MW {i + 1}"))
    last_ = 4 + len(pts) - 1
    nm = "product" if side_i == 0 else "baseline"
    wb.defined_names[f"curve_{nm}_speed"] = DefinedName(f"curve_{nm}_speed", attr_text=f"'M1 Curve'!${get_column_letter(c0 + 2)}$4:${get_column_letter(c0 + 2)}${last_}")
    wb.defined_names[f"curve_{nm}_tpmw"] = DefinedName(f"curve_{nm}_tpmw", attr_text=f"'M1 Curve'!${get_column_letter(c0 + 3)}$4:${get_column_letter(c0 + 3)}${last_}")
sc.cell(3, 12, "Equation").font = BOLD
sc.cell(4, 12, "speed = (x px - x origin px) x reference speed / (reference x px - origin px). tok/s per MW = reference level x 10^(-(y px - reference y px) / pixels per decade).").alignment = WRAP
sc.column_dimensions["L"].width = 90

s = new_sheet("M1 Capacity and cost", "Model 1, capacity and cost: from the vendor's published throughput per MW, how many MW and racks serve the demand, and the cost per million output tokens against the baseline rack. Throughput is read only from the chart; between plotted points it is interpolated straight in the log of throughput, and outside the plotted speeds it says n/a. The rack price for the product is an assumption (no public price).")
speeds = [100, 160, 200, round(bc[-1][0]), 300, 400, 500]
nsp = len(speeds)
tb = Table(s, cols=nsp, heads=[f"col {i + 1}" for i in range(nsp)])
tb.row("Speed per user, tokens/s", [100, 160, 200, "=ROUND(INDEX(curve_baseline_speed,ROWS(curve_baseline_speed)),0)", 300, 400, 500], "Edit to try other speeds. The fourth column is where the baseline curve ends.", speeds, "0")
sp = tb.r - 1
tb.row("Users", ["=workload_users"] * nsp, "scenario input.", None, "#,##0")
us = tb.r - 1
tb.row("Demand, tokens/s", [f"={col(j)}{sp}*{col(j)}{us}" for j in range(nsp)], "users x speed per user.", None, "#,##0")
dm = tb.r - 1
o = [m1.run(t, speed=x) for x in speeds]


def side_rows(label, nm, key, rackp):
    """rackp: prefix of the rack inputs (product_rack or baseline_rack)."""
    curve = pc if nm == "product" else bc
    X, Y = f"curve_{nm}_speed", f"curve_{nm}_tpmw"
    tb.section(label)
    tb.row("Segment of the curve", [f"=IFERROR(MIN(MATCH({col(j)}{sp},{X},1),ROWS({X})-1),1)" for j in range(nsp)], "which pair of plotted points the speed falls between.", None, "0")
    sg = tb.r - 1
    tb.row("Position within the segment", [f"=MIN(MAX(({col(j)}{sp}-INDEX({X},{col(j)}{sg}))/(INDEX({X},{col(j)}{sg}+1)-INDEX({X},{col(j)}{sg})),0),1)" for j in range(nsp)], "(speed - left point) / (right point - left point), kept between 0 and 1.", None, "0.000")
    fr_ = tb.r - 1
    pyv = [m1.at(curve, x, "curve") for x in speeds]
    tb.row("Tokens/s per MW", [f"=IF(OR({col(j)}{sp}<INDEX({X},1)-0.5,{col(j)}{sp}>INDEX({X},ROWS({X}))+0.5),\"n/a\",10^(LOG10(INDEX({Y},{col(j)}{sg}))+{col(j)}{fr_}*(LOG10(INDEX({Y},{col(j)}{sg}+1))-LOG10(INDEX({Y},{col(j)}{sg})))))" for j in range(nsp)],
           "10^(log10 of left level + position x (log10 of right level - log10 of left level)): straight line in the log of throughput.", pyv, "#,##0")
    tp = tb.r - 1
    g = lambda j, f: f"=IF(ISNUMBER({col(j)}{tp}),{f},\"n/a\")"
    tb.row("Facility power needed, MW", [g(j, f"{col(j)}{dm}/{col(j)}{tp}") for j in range(nsp)], "demand / tokens per second per MW.", [x[key]["mw"] if x[key] else None for x in o], "0.0")
    mw = tb.r - 1
    tb.row("Facility power per rack, MW", [f"={rackp}_power_kw*{rackp}_pue/1000"] * nsp, "rack kW x PUE / 1000.", None, "0.0000")
    pr = tb.r - 1
    tb.row("Racks", [g(j, f"ROUNDUP({col(j)}{mw}/{col(j)}{pr}-0.000000001,0)") for j in range(nsp)], "ceil(MW needed / MW per rack).", [x[key]["racks"] if x[key] else None for x in o], "#,##0")
    rk = tb.r - 1
    tb.row("Users per rack", [g(j, f"{col(j)}{us}/({col(j)}{mw}/{col(j)}{pr})") for j in range(nsp)], "users / (MW needed / MW per rack).", [x[key]["users_per_rack"] if x[key] else None for x in o], "0.0")
    tb.row("Million output tokens per year", [f"={col(j)}{dm}*3600*8760*economics_utilization/1e6" for j in range(nsp)], "tokens/s x seconds per year x utilization / 1e6.", [x[key]["mtok"] if x[key] else None for x in o], "#,##0")
    mt = tb.r - 1
    tb.row("Energy cost per year, USD", [g(j, f"{col(j)}{mw}*8760*economics_utilization*economics_energy_usd_mwh") for j in range(nsp)], "MW x hours x utilization x USD per MWh.", [x[key]["energy"] if x[key] else None for x in o], "#,##0")
    en = tb.r - 1
    tb.row("Rack hardware, USD", [g(j, f"{col(j)}{rk}*{rackp}_price_usd") for j in range(nsp)], "racks x price per rack.", [x[key]["capex"] if x[key] else None for x in o], "#,##0")
    cx = tb.r - 1
    tb.row("Cost per million output tokens, USD", [g(j, f"({col(j)}{cx}/economics_life_years+{col(j)}{en})/{col(j)}{mt}") for j in range(nsp)], "(hardware / life in years + energy per year) / million tokens per year.", [x[key]["cost"] if x[key] else None for x in o], "0.00")
    return dict(mw=mw, racks=rk, cost=tb.r - 1, mt=mt, en=en)


P = side_rows("Product rack (Kelvin)", "product", "product", "product_rack")
B = side_rows("Baseline rack (GB300 NVL72)", "baseline", "baseline", "baseline_rack")
tb.section("Comparison")
ok = lambda j: f"AND(ISNUMBER({col(j)}{P['cost']}),ISNUMBER({col(j)}{B['cost']}))"
tb.row("Baseline power / product power", [f"=IF(AND(ISNUMBER({col(j)}{P['mw']}),ISNUMBER({col(j)}{B['mw']})),{col(j)}{B['mw']}/{col(j)}{P['mw']},\"n/a\")" for j in range(nsp)], "how many times less power the product needs.", [x.get("power_ratio") for x in o], "0.00")
tb.row("Product rack price that matches the baseline cost per token, USD", [f"=IF({ok(j)},({col(j)}{B['cost']}*{col(j)}{P['mt']}-{col(j)}{P['en']})*economics_life_years/{col(j)}{P['racks']},\"n/a\")" for j in range(nsp)],
       "(baseline cost per token x million tokens - product energy) x life in years / product racks.", [x.get("parity_price") for x in o], "#,##0")

# ---------------------------------------------------------------- write
wb.save(out)
with open(out + ".checks.json", "w") as f:
    json.dump(CHECKS, f)
print(f"wrote {out}: {len(CHECKS)} checked cells")
