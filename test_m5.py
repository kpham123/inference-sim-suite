#!/usr/bin/env python3
"""Model 5: the heat balance against a documented server; the rest is arithmetic on assumptions."""
import unittest

import m5_airflow as m5
import target as T


class Air(unittest.TestCase):
    def setUp(self):
        self.a = T.load("normal")["airflow"]

    def test_dgx_h100_airflow(self):
        # 10.2 kW and a documented 1,105 CFM imply a 16 K rise, inside the usual 10 to 20 K
        rise = 10200 / (m5.RHO * m5.CP * 1105 / m5.CFM)
        self.assertTrue(15 < rise < 17, rise)
        self.assertAlmostEqual(m5.flow(10200, 15) * m5.CFM / 1105, 1, delta=0.1)

    def test_rack_flow_matches_the_brief(self):
        self.assertAlmostEqual(m5.flow(40000, 15) * m5.CFM, 4685, delta=15)

    def test_fan_power_goes_with_flow_cubed(self):
        self.assertAlmostEqual(m5.fan_watts(5000, 7.5, self.a) / m5.fan_watts(5000, 15, self.a), 8)

    def test_chip_limit_is_where_the_temperature_meets_the_limit(self):
        w = m5.chip_limit_w(15, self.a)
        self.assertAlmostEqual(m5.chip_temp(w, 15, self.a), self.a["chip_limit_c"])

    def test_design_flow_changes_nothing(self):
        self.assertEqual(m5.rack_power_factor(5000, 15, self.a), 1)
        self.assertGreater(m5.rack_power_factor(5000, 10, self.a), 1)


if __name__ == "__main__":
    unittest.main()
