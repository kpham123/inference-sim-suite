#!/usr/bin/env python3
"""Model 8 has nothing public to check against. These only hold its arithmetic and its link to model 7."""
import unittest

import m7_reliability as m7
import m8_serviceability as m8
import target as T


class Service(unittest.TestCase):
    def setUp(self):
        self.t = T.load("normal")
        self.s, self.r = self.t["serviceability"], self.t["reliability"]

    def test_shares_add_to_one(self):
        self.assertAlmostEqual(sum(m8.mix(self.s).values()), 1)

    def test_default_is_consistent_with_model_7(self):
        self.assertAlmostEqual(m8.on_site_hours(self.s), self.r["repair_hours_spare_on_site"], delta=0.7)
        self.assertAlmostEqual(m8.repair_hours(self.s, self.r["vendor_return_share"]), m7.repair_hours(self.r), delta=1.0)

    def test_a_tray_is_faster(self):
        self.assertLess(m8.on_site_hours(self.s, "tray"), m8.on_site_hours(self.s, "cabled"))

    def test_one_failure_by_hand(self):
        # 90 response + 10 drain + 30 diagnose + 90 swap + 30 burn-in
        self.assertEqual(m8.minutes(self.s, "accelerator"), 250)

    def test_durations_are_marked_assumed(self):
        self.assertIn("serviceability.swap_min_cabled", self.t.assumed)


if __name__ == "__main__":
    unittest.main()
