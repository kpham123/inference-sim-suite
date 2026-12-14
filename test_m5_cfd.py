#!/usr/bin/env python3
"""The stored OpenFOAM run: it must conserve air and heat. That is all it is checked for."""
import json
import os
import unittest

import target as T


class Cfd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(T.HERE, "m5_cfd_results.json")) as f:
            cls.cases = json.load(f)["cases"]

    def test_air_in_equals_air_out(self):
        for name, c in self.cases.items():
            self.assertAlmostEqual(c["flow_out_m3s"] / c["flow_in_m3s"], 1, delta=0.005, msg=name)

    def test_heat_in_equals_temperature_rise(self):
        for name, c in self.cases.items():
            self.assertAlmostEqual(c["rise_k"] / c["rise_1d_k"], 1, delta=0.03, msg=name)

    def test_gaps_let_air_around_the_heatsinks(self):
        self.assertAlmostEqual(self.cases["ducted"]["through_heatsinks"], 1, delta=0.05)
        self.assertLess(self.cases["gaps"]["through_heatsinks"], self.cases["ducted"]["through_heatsinks"])


if __name__ == "__main__":
    unittest.main()
