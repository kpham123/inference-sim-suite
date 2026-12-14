#!/usr/bin/env python3
"""The comparison plot against model 1, and the page's JavaScript against the Python."""
import json
import os
import shutil
import subprocess
import unittest

import compare
import m1_capacity_cost as m1
import target as T


class Compare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = compare.data()
        cls.p = {p["id"]: p for p in cls.d["processors"]}

    def test_agrees_with_model_1(self):
        # same inputs, no spares: cost ratio must match model 1 (which rounds up to whole racks)
        o = m1.run(T.load("normal"), speed=200, users=2_000_000)
        want = o["product"]["cost"] / o["baseline"]["cost"]
        b = compare.at_speed(self.p["normal"], 200)
        got = (b["capex"] + b["energy"])
        self.assertAlmostEqual(got / want, 1, delta=0.02)

    def test_published_ratios_come_back_when_nothing_is_changed(self):
        b = compare.at_speed(self.p["amd"], 62)
        self.assertAlmostEqual(b["x"], 0.436)
        self.assertAlmostEqual(1 / (b["capex"] + b["energy"]), 0.677)

    def test_claim_needed_is_the_break_even(self):
        for p in self.d["processors"]:
            r = compare.place(self.d, p)
            at = compare.place(self.d, p, own={"claim": r["claim_needed"]})
            self.assertAlmostEqual(at["cost"], 1 - self.d["knobs"]["margin"], msg=p["id"])

    def test_knobs_move_the_point_the_right_way(self):
        p = self.p["normal"]
        base = compare.place(self.d, p)["cost"]
        self.assertGreater(compare.place(self.d, p, own={"claim": 0.5})["cost"], base)
        self.assertGreater(compare.place(self.d, p, own={"fail": 10})["cost"], base)
        self.assertGreater(compare.place(self.d, p, {"locked": True})["cost"], base)
        self.assertGreater(compare.place(self.d, p, {"nv_price": 0.7})["cost"], base)
        self.assertGreater(compare.place(self.d, p, {"pue_air": 1.8})["cost"], base)
        self.assertGreater(compare.place(self.d, p, own={"latency_us": 20})["cost"], base)     # model 3
        self.assertGreater(compare.place(self.d, p, {"air_rise": 9})["cost"], base)            # model 5
        self.assertGreater(compare.place(self.d, p, {"vendor_wait_h": 300})["cost"], base)     # model 8
        self.assertLess(compare.place(self.d, p, {"tray": True, "fail": 10})["cost"], compare.place(self.d, p, {"fail": 10})["cost"] + 1e-12)

    def test_nothing_is_shown_outside_published_speeds(self):
        self.assertIsNone(compare.place(self.d, self.p["amd"], {"speed": 200}))
        self.assertIsNotNone(compare.place(self.d, self.p["cerebras"], {"speed": 200}))

    def test_cooling_design_moves_energy_only(self):
        p = self.p["normal"]            # published air cooled
        base = compare.place(self.d, p)["cost"]
        liquid = compare.place(self.d, p, {"cooling": "liquid"})["cost"]
        immersion = compare.place(self.d, p, {"cooling": "immersion"})["cost"]
        self.assertLess(immersion, liquid)
        self.assertLess(liquid, base)
        self.assertLess((base - immersion) / base, 0.05)     # energy is a small share of cost per token
        self.assertAlmostEqual(compare.place(self.d, p, {"cooling": "air"})["cost"], base)

    def test_facility_numbers_for_published_racks(self):
        f = self.p["normal"]["facility"]
        self.assertEqual((f["rack_kw"], f["chip_w"]), (40, 350))
        self.assertGreater(f["air_cfm"], 3000)
        self.assertGreaterEqual(f["racks_per_cdu"], 1)
        self.assertIsNone(self.p["positron"]["facility"])

    def test_restating_makes_old_comparisons_harder(self):
        p = self.p["positron"]
        self.assertGreater(compare.place(self.d, p)["cost"], compare.place(self.d, p, {"restate": False})["cost"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_javascript_matches_python(self):
        cases = [({}, {}), ({"speed": 100, "claim": 0.6, "restate": False}, {"price": 1.7, "latency_us": 20}),
                 ({"locked": True, "fail": 5, "vendor_wait_h": 240, "tray": True, "response_min": 300, "air_rise": 9, "fleet": 1600,
                   "pue_air": 1.6, "energy": 3, "nv_price": 0.8}, {"fail": 3, "claim": 0.4, "link_gb_s": 200}),
                 ({"cooling": "immersion", "pue_immersion": 1.1}, {}), ({"cooling": "air", "air_rise": 20}, {}), ({"cooling": "liquid"}, {}),
                 ({"fleet": 4000, "fail": 10, "vendor_share": 1, "vendor_wait_h": 336, "response_min": 720, "locked": True}, {"fail": 10}), ({}, {"latency_us": 60})]
        js = os.path.join(compare.TEMPLATE, "scatter_math.js")
        code = (f"const m=require({json.dumps(js)});let s='';process.stdin.on('data',c=>s+=c).on('end',()=>{{const i=JSON.parse(s);"
                "console.log(JSON.stringify(i.cases.map(([k,o])=>i.d.processors.map(p=>m.place(i.d,p,k,o)))))})")
        out = subprocess.run(["node", "-e", code], input=json.dumps(dict(d=self.d, cases=cases)), capture_output=True, text=True, check=True).stdout
        for (k, o), row in zip(cases, json.loads(out)):
            for p, got in zip(self.d["processors"], row):
                want = compare.place(self.d, p, k, o)
                if want is None:
                    self.assertIsNone(got)
                    continue
                for key in ("x", "cost", "claim_needed", "spares", "nv_spares", "network", "repair_h"):
                    self.assertAlmostEqual(got[key], want[key], places=9, msg=f"{p['id']} {key} {k}")
                self.assertEqual(got["verdict"], want["verdict"])
                self.assertEqual(got["unreachable"], want["unreachable"])


if __name__ == "__main__":
    unittest.main()
