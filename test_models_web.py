#!/usr/bin/env python3
"""The widgets' JavaScript against the Python models they port."""
import copy
import json
import os
import shutil
import subprocess
import unittest

import m3_network as m3
import m4_rack_power as m4
import m5_airflow as m5
import m6_coolant_loop as m6
import m7_reliability as m7
import m8_serviceability as m8
import models_web
import target as T

HERE = os.path.dirname(os.path.abspath(__file__))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Models(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = T.load("normal")
        cls.d = models_web.data()
        code = (f"const m=require({json.dumps(os.path.join(HERE, 'template', 'models_app.js'))}).M;let s='';process.stdin.on('data',c=>s+=c).on('end',()=>{{const i=JSON.parse(s);"
                "console.log(JSON.stringify(i.cases.map(([f,k])=>m[f](i.d,k))))})")
        cls.cases = [("net", dict(speed=200, chips=8, link=900, latency=8.8, eff=0.93)), ("net", dict(speed=120, chips=4, link=450, latency=24, eff=0.774)),
                     ("air", dict(rack_kw=40, servers=8, rise=15, chip_w=350, fan_pa=500, r_air=0.07)), ("air", dict(rack_kw=60, servers=6, rise=20, chip_w=500, fan_pa=700, r_air=0.05)),
                     ("rel", dict(fleet=800, mult=1, chips=8, response=90, vendor_share=0.3, vendor_wait=68, tray=False)),
                     ("rel", dict(fleet=1600, mult=5, chips=8, response=300, vendor_share=0.5, vendor_wait=200, tray=True)),
                     ("cool", dict(kw=60, share=0.8, rise=10, cdu_lpm=1800, cdu_kpa=198, header_m=50, racks=100)), ("cool", dict(kw=100, share=0.9, rise=8, cdu_lpm=1200, cdu_kpa=244, header_m=120, racks=250)),
                     ("power", dict(kw=40, volts=50, mohm=0.1)), ("power", dict(kw=250, volts=800, mohm=0.3))]
        out = subprocess.run(["node", "-e", code], input=json.dumps(dict(d=cls.d, cases=cls.cases)), capture_output=True, text=True, check=True).stdout
        cls.js = json.loads(out)

    def close(self, got, want, msg):
        self.assertAlmostEqual(got, want, places=7, msg=msg)

    def test_network(self):
        for (f, k), r in zip(self.cases, self.js):
            if f != "net":
                continue
            n = self.t["network"]
            self.close(r["share"], m3.share(n, k["speed"], group_chips=k["chips"], link_gb_s=k["link"], latency_us=k["latency"], efficiency=k["eff"]), str(k))

    def test_airflow(self):
        for (f, k), r in zip(self.cases, self.js):
            if f != "air":
                continue
            a = dict(self.t["airflow"], fan_pa=k["fan_pa"], r_air=k["r_air"])
            w = k["rack_kw"] * 1000 / k["servers"]
            self.close(r["cfm_server"], m5.flow(w, k["rise"]) * m5.CFM, str(k))
            self.close(r["fan_w"], m5.fan_watts(w, k["rise"], a), str(k))
            self.close(r["chip_c"], m5.chip_temp(k["chip_w"], k["rise"], a), str(k))
            self.close(r["limit_w"], m5.chip_limit_w(k["rise"], a), str(k))

    def test_reliability(self):
        r_ = self.t["reliability"]
        for (f, k), r in zip(self.cases, self.js):
            if f != "rel":
                continue
            hands = m8.on_site_hours(self.t["serviceability"], "tray" if k["tray"] else "cabled", response=0)
            repair = k["response"] / 60 + hands + k["vendor_share"] * k["vendor_wait"]
            self.close(r["repair_h"], repair, str(k))
            x = k["mult"] * (k["chips"] * r_["chip_failures_per_year"] + r_["server_failures_per_year"]) / 8760 * repair
            q = x / (1 + x)
            n = k["fleet"]
            self.assertEqual(r["anywhere"], m7.spares(n, q, r_["full_capacity_target"]), str(k))
            racks = max(1, round(n / 8))
            self.assertEqual(r["locked"], m7.pooled_spares(racks, 8, q, r_["full_capacity_target"]), str(k))

    def test_coolant(self):
        for (f, k), r in zip(self.cases, self.js):
            if f != "cool":
                continue
            t = copy.deepcopy(self.t)
            c = t["coolant"]
            c["liquid_share"], c["rise_k"], c["cdu_lpm"], c["cdu_kpa"], c["header_m"] = k["share"], k["rise"], k["cdu_lpm"], k["cdu_kpa"], k["header_m"]
            o = m6.run(t, kw=k["kw"], racks=k["racks"])
            self.close(r["rack_lpm"], o["rack_lpm"], str(k))
            self.assertEqual((r["by_heat"], r["by_flow"], r["per_cdu"], r["cdus"]), (o["by_heat"], o["by_flow"], o["per_cdu"], o["cdus"]), str(k))
            self.close(r["header_kpa"], o["header_kpa"], str(k))
            self.close(r["margin_kpa"], o["margin_kpa"], str(k))

    def test_power(self):
        for (f, k), r in zip(self.cases, self.js):
            if f != "power":
                continue
            p = dict(self.t["power"], path_mohm=k["mohm"])
            s = m4.shelves(k["kw"], p)
            b = m4.bus(k["kw"], k["volts"], p)
            self.assertEqual((r["none"], r["spare_supply"], r["spare_shelf"], r["two_feeds"]), tuple(s.values()), str(k))
            self.close(r["amps"], b["amps"], str(k))
            self.close(r["loss_w"], b["loss_w"], str(k))
            self.assertEqual(r["rating"], m4.busbar(b["amps"], p))


if __name__ == "__main__":
    unittest.main()
