#!/usr/bin/env python3
"""Model 6 against published figures and the cooling-loop post's arithmetic."""
import unittest

import m6_coolant_loop as m6
import target as T

WATER = dict(density=994, viscosity=0.00072, roughness_mm=0.045)    # near 35 C, as the post uses


class Coolant(unittest.TestCase):
    def setUp(self):
        self.t = T.load("normal")
        self.c = self.t["coolant"]

    def test_water_flow_matches_the_post(self):
        # 422 kW at a 10 K rise: about 610 L/min, 1.44 L/min per kW
        self.assertAlmostEqual(m6.lpm(422, 994, 4.18, 10), 610, delta=8)

    def test_pipe_table_matches_the_post(self):
        for dia, loss, speed in ((62.7, 83, 3.3), (77.9, 28, 2.1), (102.3, 7, 1.2)):
            kpa, v = m6.friction_kpa(610, dia, 50, WATER)
            self.assertAlmostEqual(kpa / loss, 1, delta=0.08)
            self.assertAlmostEqual(v, speed, delta=0.06)

    def test_pg25_flow_near_the_published_1_2_litres_per_kw(self):
        # https://www.electronics-cooling.com/?p=36853 : 1.2 L/min per kW goes with a 12 K rise
        got = m6.lpm(1, self.c["density"], self.c["cp_kj_kgk"], 12)
        self.assertAlmostEqual(got / 1.2, 1, delta=0.10)

    def test_cdu_nameplate_heat_is_out_of_reach_at_this_rise(self):
        # at the N+1 flow and a 10 K rise the pumps carry less than the 1,368 kW rating
        kw = self.c["cdu_lpm"] / m6.lpm(1, self.c["density"], self.c["cp_kj_kgk"], 10)
        self.assertLess(kw, 0.9 * self.c["cdu_kw"])
        o = m6.run(self.t, 60)
        self.assertLess(o["by_flow"], o["by_heat"])

    def test_energy_balance_and_spare(self):
        o = m6.run(self.t, 60, racks=100)
        self.assertAlmostEqual(o["rack_lpm"] / 60000 * self.c["density"] * self.c["cp_kj_kgk"] * self.c["rise_k"], o["liquid_kw"])
        self.assertLessEqual(o["per_cdu"] * o["rack_lpm"], self.c["cdu_lpm"])
        self.assertGreaterEqual((o["cdus"] - 1) * o["per_cdu"], 100)

    def test_all_air_matches_the_brief(self):
        # live brief: about 4,685 CFM for 40 kW at a 15 K rise
        self.assertAlmostEqual(m6.cfm(40, 15), 4685, delta=15)


if __name__ == "__main__":
    unittest.main()
