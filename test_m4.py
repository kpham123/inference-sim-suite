#!/usr/bin/env python3
"""Model 4 against the shelf datasheet's own figures and hand arithmetic."""
import unittest

import m4_rack_power as m4
import target as T


class Power(unittest.TestCase):
    def setUp(self):
        self.t = T.load("normal")
        self.p = self.t["power"]

    def test_shelf_ratings_agree_with_their_parts(self):
        # six 5.5 kW supplies; N+1 leaves five, N+N leaves three
        self.assertEqual(self.p["shelf_kw_n0"], 6 * 5.5)
        self.assertEqual(self.p["shelf_kw_n1"], 5 * 5.5)
        self.assertEqual(self.p["shelf_kw_nn"], 3 * 5.5)

    def test_shelf_current_matches_published_660_amps(self):
        self.assertAlmostEqual(m4.bus(33, 50, self.p)["amps"], 660)

    def test_loss_matches_the_published_post_example(self):
        # simulation post: 120 kW at 50 V is 2,400 A; 0.1 milliohm drops 0.24 V and makes 576 W
        b = m4.bus(120, 50, self.p)
        self.assertAlmostEqual(b["amps"], 2400)
        self.assertAlmostEqual(b["drop_v"], 0.24)
        self.assertAlmostEqual(b["loss_w"], 576)

    def test_forty_kw_rack(self):
        o = m4.run(self.t, 40)
        self.assertEqual(list(o["shelves"].values()), [2, 2, 3, 3])
        self.assertEqual(o["busbar"], 1400)
        self.assertFalse(o["needs_high_volts"])

    def test_surviving_a_lost_shelf_really_carries_the_load(self):
        for kw in (20, 40, 60, 100):
            n = m4.shelves(kw, self.p)["one spare shelf"]
            self.assertGreaterEqual((n - 1) * self.p["shelf_kw_n0"], kw)

    def test_current_beyond_every_busbar_is_reported(self):
        self.assertIsNone(m4.busbar(5000, self.p))


if __name__ == "__main__":
    unittest.main()
