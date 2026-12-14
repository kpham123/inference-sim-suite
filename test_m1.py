#!/usr/bin/env python3
"""Gate for model 1. Every target file must reproduce its vendor's own statements and source every number.
The statements are the vendor's words, not the plotted coordinates the curve is built from."""
import glob
import os
import unittest

import m1_capacity_cost as m1
import target as T

ALL = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(T.HERE, "targets", "*.yaml")) if not os.path.basename(p).startswith("_"))
# Files with only a compare block feed the plot, not a memo; test_compare.py checks their sources.
NAMES = [n for n in ALL if "performance" in T.read(n)]


class EveryTarget(unittest.TestCase):
    def test_loads_with_every_number_sourced(self):
        for n in NAMES:
            T.load(n)

    def test_reproduces_vendor_statements(self):
        for n in NAMES:
            results = m1.check_statements(T.load(n))
            self.assertTrue(results, f"{n}: no vendor statement to check against")
            for says, got, want, ok in results:
                self.assertTrue(ok, f"{n}: {says}: model {got}, stated {want}")


class Normal(unittest.TestCase):
    def setUp(self):
        self.t = T.load("normal")

    def test_matches_the_published_memo(self):
        # the table in https://kismetlabs.xyz/blog/stop-buying-flops/ : speed, product MW, baseline MW, product $, baseline $
        for s, kmw, gmw, kc, gc in ((100, 11, 4, 2.88, 0.54), (160, 20, 19, 3.32, 1.63), (200, 26, 56, 3.49, 3.75),
                                    (300, 44, None, 4.02, None), (400, 66, None, 4.45, None), (500, 89, None, 4.83, None)):
            o = m1.run(self.t, speed=s)
            self.assertEqual((round(o["product"]["mw"]), round(o["product"]["cost"], 2)), (kmw, kc))
            if gmw is None:
                self.assertIsNone(o["baseline"])
            else:
                self.assertEqual((round(o["baseline"]["mw"]), round(o["baseline"]["cost"], 2)), (gmw, gc))

    def test_parity_price_makes_costs_equal(self):
        price = m1.run(self.t)["parity_price"]
        o = m1.run(self.t, product={"price_usd": price})
        self.assertAlmostEqual(o["product"]["cost"], o["baseline"]["cost"], places=6)


class SinglePoints(unittest.TestCase):
    """A company with a few published numbers and no curve. Made-up numbers, used only here."""
    def setUp(self):
        n = lambda v: {"value": v, "source": "assumed: test fixture"}
        raw = T.read("_shared")
        raw.update(company="Fixture", product="Fixture rack",
                   product_rack=dict(name="x", power_kw=n(50), price_usd=n(1e6), pue=n(1.3)),
                   performance=dict(kind="points", source="https://example.com", product=[{"speed": 200, "tok_s_per_mw": 100000}]))
        self.t = T.build(raw)

    def test_published_speed_only(self):
        self.assertIsNotNone(m1.run(self.t, speed=200)["product"])
        self.assertIsNone(m1.run(self.t, speed=150)["product"])

    def test_speed_without_throughput_sizes_nothing(self):
        self.t["performance"]["product"] = [{"speed": 200}]
        self.assertIsNone(m1.run(self.t, speed=200)["product"])

    def test_no_price_means_no_cost(self):
        del self.t["product_rack"]["price_usd"]
        k = m1.run(self.t, speed=200)["product"]
        self.assertIsNone(k["cost"])
        self.assertGreater(k["racks"], 0)

    def test_no_baseline_means_no_comparison(self):
        o = m1.run(self.t, speed=200)
        self.assertIsNone(o["baseline"])
        self.assertNotIn("parity_price", o)

    def test_unsourced_number_is_refused(self):
        raw = dict(company="x", performance={"source": "https://example.com"}, product_rack={"power_kw": {"value": 1}})
        with self.assertRaises(ValueError):
            T.build(raw)


if __name__ == "__main__":
    unittest.main()
