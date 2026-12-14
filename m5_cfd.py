#!/usr/bin/env python3
"""Model 5 in three dimensions: one 4U air-cooled server in OpenFOAM, writing m5_cfd_results.json.

Eight accelerator heatsinks side by side as porous blocks, a host heat load ahead of them, air in the front and
out the back. Two cases: "gaps" leaves room beside and above the heatsinks; "ducted" fills the cross section.
Power and airflow come from the target file and model 5; the geometry and the heatsink resistance are assumed.

Decides: how much air goes around the heatsinks instead of through them, which a one-dimensional model cannot say.
Checked against: conservation only (air in equals air out, heat in equals the air's temperature rise) and the
one-dimensional model's rise. NOT validated against any server, and one mesh: no mesh-convergence study.
Cannot tell you: fan behaviour, heatsink temperature, board components, radiation.

Install (no sudo): micromamba create -p ~/sim-tools/mm/of -c conda-forge openfoam
Paths: MICROMAMBA (default ~/sim-tools/mm/bin/micromamba), OF_ENV (default ~/sim-tools/mm/of).
usage: m5_cfd.py [target] [--cells-x N]
"""
import argparse
import json
import os
import re
import subprocess
import tempfile

import m5_airflow as m5
import target as T

MM = os.environ.get("MICROMAMBA", os.path.expanduser("~/sim-tools/mm/bin/micromamba"))
ENV = os.environ.get("OF_ENV", os.path.expanduser("~/sim-tools/mm/of"))
HS_X = (0.35, 0.50)       # heatsinks, metres from the front
HOST_X = (0.12, 0.22)     # drives and host parts ahead of them
SINKS = 8
GAP_CASE = dict(width_share=0.72, height=0.12)     # assumed: heatsink 40 mm wide on a 56 mm pitch, 120 mm tall


def head(cls, obj):
    return f"FoamFile {{ version 2.0; format ascii; class {cls}; object {obj}; }}\n"


def case_files(w, h, depth, speed, host_w, chip_w, resistance, gaps, nx, inlet_c):
    ny, nz = 64, 22
    pitch = w / SINKS
    sink_w = pitch * (GAP_CASE["width_share"] if gaps else 1.0)
    sink_h = GAP_CASE["height"] if gaps else h
    boxes = [(i, (i * pitch + (pitch - sink_w) / 2, i * pitch + (pitch + sink_w) / 2)) for i in range(SINKS)]
    per_k = lambda watts: watts / (m5.RHO * m5.CP)        # heat as K m3/s
    zone_sets = [("host", (HOST_X[0], 0, 0), (HOST_X[1], w, h))] + [
        (f"sink{i}", (HS_X[0], y0, 0), (HS_X[1], y1, sink_h)) for i, (y0, y1) in boxes]
    topo = "".join(f"""    {{ name {n}Set; type cellSet; action new; source boxToCell; box ({a[0]} {a[1]} {a[2]}) ({b[0]} {b[1]} {b[2]}); }}
    {{ name {n}; type cellZoneSet; action new; source setToCellZone; set {n}Set; }}
""" for n, a, b in zone_sets)
    porous = "".join(f"""porosity{i}
{{
    type explicitPorositySource;
    explicitPorositySourceCoeffs
    {{
        selectionMode cellZone; cellZone sink{i}; type DarcyForchheimer;
        d (0 0 0); f ({resistance:.1f} {resistance * 20:.1f} {resistance:.1f});
        coordinateSystem {{ origin (0 0 0); e1 (1 0 0); e2 (0 1 0); }}
    }}
}}
""" for i in range(SINKS))
    heat = "".join(f"""            heat_{n}
            {{
                type scalarSemiImplicitSource; selectionMode cellZone; cellZone {n}; volumeMode absolute;
                sources {{ T ({per_k(host_w if n == "host" else chip_w):.6f} 0); }}
            }}
""" for n, _, _ in zone_sets)
    flux = lambda patch, op, fields, weight="": f"""    {patch}_{op}
    {{
        type surfaceFieldValue; libs (fieldFunctionObjects); regionType patch; name {patch};
        operation {op}; {weight}fields ({fields}); writeFields false; writeControl onEnd;
    }}
"""
    zones = "".join(f"""    {n}_U
    {{
        type volFieldValue; libs (fieldFunctionObjects); regionType cellZone; name {n};
        operation volAverage; fields (U); writeFields false; writeControl onEnd;
    }}
""" for n, _, _ in zone_sets[1:])

    walls = lambda body: f"walls {{ {body} }}"

    def field(name, cls, dims, internal, inlet, outlet, wall):
        return head(cls, name) + f"dimensions {dims};\ninternalField uniform {internal};\nboundaryField\n{{\n    inlet {{ {inlet} }}\n    outlet {{ {outlet} }}\n    {walls(wall)}\n}}\n"

    zg = "type zeroGradient;"
    files = {
        "system/blockMeshDict": head("dictionary", "blockMeshDict") + f"""scale 1;
vertices ((0 0 0) ({depth} 0 0) ({depth} {w} 0) (0 {w} 0) (0 0 {h}) ({depth} 0 {h}) ({depth} {w} {h}) (0 {w} {h}));
blocks (hex (0 1 2 3 4 5 6 7) ({nx} {ny} {nz}) simpleGrading (1 1 1));
boundary
(
    inlet {{ type patch; faces ((0 4 7 3)); }}
    outlet {{ type patch; faces ((1 2 6 5)); }}
    walls {{ type wall; faces ((0 1 5 4) (3 7 6 2) (0 3 2 1) (4 5 6 7)); }}
);
""",
        "system/topoSetDict": head("dictionary", "topoSetDict") + "actions\n(\n" + topo + ");\n",
        "system/controlDict": head("dictionary", "controlDict") + f"""application simpleFoam;
startFrom startTime; startTime 0; stopAt endTime; endTime 800; deltaT 1;
writeControl timeStep; writeInterval 800; writeFormat ascii; writePrecision 8;
functions
{{
    T
    {{
        type scalarTransport; libs (solverFunctionObjects); field T; schemesField T; writeControl writeTime;
        nCorr 0; resetOnStartUp false; alphaD 1.4; alphaDt 1.4;
        fvOptions
        {{
{heat}        }}
    }}
{flux("inlet", "sum", "phi")}{flux("outlet", "sum", "phi")}{flux("outlet", "weightedAverage", "T", "weightField phi; ")}{flux("inlet", "areaAverage", "p")}{zones}}}
""",
        "system/fvSchemes": head("dictionary", "fvSchemes") + """ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; }
divSchemes
{
    default none;
    div(phi,U) bounded Gauss linearUpwind grad(U);
    div(phi,k) bounded Gauss upwind;
    div(phi,epsilon) bounded Gauss upwind;
    div(phi,T) bounded Gauss limitedLinear 1;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes { default corrected; }
""",
        "system/fvSolution": head("dictionary", "fvSolution") + """solvers
{
    p { solver GAMG; smoother GaussSeidel; tolerance 1e-8; relTol 0.05; }
    "(U|k|epsilon)" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-8; relTol 0.1; }
    T { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-9; relTol 0.1; }
}
SIMPLE { consistent yes; nNonOrthogonalCorrectors 0; }
relaxationFactors { equations { U 0.8; "(k|epsilon)" 0.6; T 0.95; } }
""",
        "constant/transportProperties": head("dictionary", "transportProperties") + "transportModel Newtonian;\nnu 1.6e-5;\n",
        "constant/turbulenceProperties": head("dictionary", "turbulenceProperties") + "simulationType RAS;\nRAS { RASModel kEpsilon; turbulence on; printCoeffs off; }\n",
        "constant/fvOptions": head("dictionary", "fvOptions") + porous,
        "0/U": field("U", "volVectorField", "[0 1 -1 0 0 0 0]", f"({speed:.4f} 0 0)", f"type fixedValue; value uniform ({speed:.4f} 0 0);",
                     "type pressureInletOutletVelocity; value uniform (0 0 0);", "type noSlip;"),
        "0/p": field("p", "volScalarField", "[0 2 -2 0 0 0 0]", "0", zg, "type fixedValue; value uniform 0;", zg),
        "0/T": field("T", "volScalarField", "[0 0 0 1 0 0 0]", inlet_c, f"type fixedValue; value uniform {inlet_c};", zg, zg),
        "0/k": field("k", "volScalarField", "[0 2 -2 0 0 0 0]", "0.05", "type fixedValue; value uniform 0.05;", zg, "type kqRWallFunction; value uniform 0.05;"),
        "0/epsilon": field("epsilon", "volScalarField", "[0 2 -3 0 0 0 0]", "0.2", "type fixedValue; value uniform 0.2;", zg, "type epsilonWallFunction; value uniform 0.2;"),
        "0/nut": field("nut", "volScalarField", "[0 2 -1 0 0 0 0]", "0", "type calculated; value uniform 0;", "type calculated; value uniform 0;", "type nutkWallFunction; value uniform 0;"),
    }
    return files, boxes, sink_w, sink_h


def of(case, *cmd):
    r = subprocess.run([MM, "run", "-p", ENV, *cmd, "-case", case], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"{cmd[0]} failed:\n{(r.stdout + r.stderr)[-3000:]}")
    return r.stdout


def last(case, name):
    """Last value a function object wrote."""
    base = os.path.join(case, "postProcessing", name)
    start = sorted(os.listdir(base), key=float)[-1]
    folder = os.path.join(base, start)
    with open(os.path.join(folder, sorted(os.listdir(folder))[-1])) as f:
        line = [x for x in f if not x.startswith("#")][-1]
    return line.split(None, 1)[1].strip()


def run_case(t, gaps, nx, work):
    a, r = t["airflow"], t["product_rack"]
    w, h, depth = a["server_m"]
    server_w = r["power_kw"] * 1000 / r["servers"]
    chips = r["chips"] // r["servers"]
    chip_w = r["chip_tdp_w"]
    host_w = server_w - chips * chip_w
    q = m5.flow(server_w, m5.DESIGN_RISE)
    speed = q / (w * h)
    resistance = a["fan_pa"] / (0.5 * m5.RHO * speed ** 2 * (HS_X[1] - HS_X[0]))    # all of the assumed drop, ducted
    files, boxes, sink_w, sink_h = case_files(w, h, depth, speed, host_w, chip_w, resistance, gaps, nx, a["inlet_c"])
    case = os.path.join(work, "gaps" if gaps else "ducted")
    for path, text in files.items():
        full = os.path.join(case, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)
    of(case, "blockMesh")
    of(case, "topoSet")
    log = of(case, "simpleFoam")
    with open(os.path.join(case, "log.simpleFoam"), "w") as f:
        f.write(log)
    q_in = abs(float(last(case, "inlet_sum")))
    q_out = abs(float(last(case, "outlet_sum")))
    t_out = float(last(case, "outlet_weightedAverage"))
    pressure = float(last(case, "inlet_areaAverage")) * m5.RHO
    ux = [float(re.findall(r"[-+0-9.eE]+", last(case, f"sink{i}_U"))[0]) for i in range(SINKS)]
    cells = nx * 64 * 22
    # frontal area as meshed: count whole cells, as topoSet does (a cell is in if its centre is in the box)
    dy, dz = w / 64, h / 22
    area = lambda y0, y1: sum(y0 <= (j + .5) * dy <= y1 for j in range(64)) * dy * sum((k + .5) * dz <= sink_h for k in range(22)) * dz
    through = [u * area(*box) for u, (_, box) in zip(ux, boxes)]
    return dict(cells=cells, flow_in_m3s=q_in, flow_out_m3s=q_out, heat_w=server_w, outlet_c=t_out, rise_k=t_out - a["inlet_c"],
                rise_1d_k=server_w / (m5.RHO * m5.CP * q_in), pressure_pa=pressure,
                through_heatsinks=sum(through) / q_in, per_heatsink_m3s=through)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("target", nargs="?", default="normal")
    p.add_argument("--cells-x", type=int, default=80)
    p.add_argument("--work")
    args = p.parse_args()
    t = T.load(args.target)
    work = args.work or tempfile.mkdtemp(prefix="m5cfd-")
    out = dict(target=args.target, solver="OpenFOAM v2412 simpleFoam, k-epsilon", cases={})
    for gaps in (False, True):
        res = run_case(t, gaps, args.cells_x, work)
        name = "gaps" if gaps else "ducted"
        out["cases"][name] = res
        print(f"{name:7} {res['cells']:,} cells: air in {res['flow_in_m3s']:.4f} out {res['flow_out_m3s']:.4f} m3/s, rise {res['rise_k']:.2f} K "
              f"(1D {res['rise_1d_k']:.2f}), pressure {res['pressure_pa']:.0f} Pa, {res['through_heatsinks']:.0%} of air through the heatsinks")
    with open(os.path.join(T.HERE, "m5_cfd_results.json"), "w") as f:
        json.dump(out, f, indent=1)
    print("cases in " + work)


if __name__ == "__main__":
    main()
