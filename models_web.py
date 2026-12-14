#!/usr/bin/env python3
"""The five models as live widgets for the post (template/models_app.js). Defaults come from targets/_shared.yaml and normal.yaml.
usage: models_web.py --js FILE [--images-base /blog/<slug>]"""
import argparse
import json
import os

import m8_serviceability as m8
import target as T

HERE = os.path.dirname(os.path.abspath(__file__))


def data(base=""):
    t = T.load("normal")
    with open(os.path.join(HERE, "m5_cfd_results.json")) as fh:
        cfd = json.load(fh)
    sv = t["serviceability"]
    hands = {d: m8.on_site_hours(sv, d, response=0) for d in ("cabled", "tray")}
    plain = lambda sec: {k: v for k, v in t[sec].items() if not isinstance(v, (str, dict)) or k == "cdu_name"}
    cool = dict(plain("coolant"))
    return dict(network=plain("network"), airflow=plain("airflow"), reliability=plain("reliability"), serviceability=dict(response_min=sv["response_min"], vendor_wait_h=sv["vendor_wait_h"]),
                hands_h=hands, coolant=cool, power=plain("power"),
                cfd=dict(cases={k: {f: v[f] for f in ("cells", "pressure_pa", "through_heatsinks", "rise_k", "rise_1d_k")} for k, v in cfd["cases"].items()},
                         images=dict(speed=base + "/cfd-speed.png", temperature=base + "/cfd-temperature.png")))


def script(base=""):
    with open(os.path.join(HERE, "template", "models_app.js"), encoding="utf-8") as f:
        app = f.read()
    blob = json.dumps(data(base)).replace("</", "<\\/")
    js = "(function () {\n" + app + "\nmountModels(" + blob + ");\n})();\n"
    return js.encode("ascii", "backslashreplace").decode("ascii")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--js")
    a.add_argument("--images-base", default="")
    args = a.parse_args()
    out = script(args.images_base)
    if args.js:
        open(args.js, "w", encoding="ascii").write(out)
        print("wrote", args.js)
