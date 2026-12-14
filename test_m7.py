#!/usr/bin/env python3
"""Model 7 against closed forms, a Monte Carlo, and the public fleet data its rates come from."""
import unittest

import m7_reliability as m7
import target as T


class Reliability(unittest.TestCase):
    def setUp(self):
        self.t = T.load("normal")
        self.r = self.t["reliability"]

    def test_default_rates_reproduce_the_llama3_run(self):
        # 16,384 GPUs in 2,048 servers for 54 days: 58.7% of 419 GPU-caused, 21 host parts + 32 unplanned maintenance
        years = 54 / 365
        self.assertAlmostEqual(16384 * years * self.r["chip_failures_per_year"], 0.587 * 419, delta=3)
        self.assertAlmostEqual(2048 * years * self.r["server_failures_per_year"], 53, delta=1)

    def test_opt_fleet_saw_about_five_times_these_rates(self):
        # 992 GPUs in 124 servers; over 100 hosts cycled out in 2 months (at least 35 manual restarts)
        predicted = (992 * self.r["chip_failures_per_year"] + 124 * self.r["server_failures_per_year"]) / 6
        self.assertTrue(4 < 100 / predicted < 7, 100 / predicted)

    def test_down_share_matches_the_published_post(self):
        # simulation post: 0.8 events per node-year with a 4 h repair gives 99.963% availability
        r = dict(self.r, chip_failures_per_year=0.1, server_failures_per_year=0.0, vendor_return_share=0.0)
        self.assertAlmostEqual(1 - m7.down_share(8, r), 0.99963, places=5)

    def test_binomial_tail_by_hand(self):
        self.assertAlmostEqual(m7.tail(2, 0.1, 0), 0.19)
        self.assertAlmostEqual(m7.tail(2, 0.1, 1), 0.01)
        self.assertEqual(m7.tail(2, 0.1, 2), 0.0)

    def test_monte_carlo_agrees_with_the_binomial(self):
        needed, extra, mttr, rate = 100, 3, 24.0, 1 / 1500
        q = rate * mttr / (1 + rate * mttr)
        want = 1 - m7.tail(needed + extra, q, extra)
        got = m7.simulate(needed, extra, rate, mttr, 2_000_000, seed=7)
        self.assertAlmostEqual(got, want, delta=0.01)

    def test_spares_are_the_fewest_that_meet_the_target(self):
        s = m7.spares(800, 0.02, 0.99)
        self.assertLessEqual(m7.tail(800 + s, 0.02, s), 0.01)
        self.assertGreater(m7.tail(800 + s - 1, 0.02, s - 1), 0.01)

    def test_locked_spares_cost_more_than_shared(self):
        o = m7.run(self.t)
        self.assertGreater(o["spares_per_rack_locked"], o["spares_shared"])

    def test_blast_radius(self):
        self.assertEqual(m7.blast(1, 8), (1, 8))       # one chip still takes its server out for repair
        self.assertEqual(m7.blast(64, 8), (8, 64))
        o = m7.run(self.t)
        lost = [g["lost"] for g in o["groups"]]
        self.assertEqual(lost, sorted(lost))

    def test_works_for_the_second_company(self):
        self.assertEqual(m7.server(T.load("sambanova")), (8, 2))


class Bisect(unittest.TestCase):
    def test_bisection_matches_counting_up(self):
        import random
        rng = random.Random(7)
        for _ in range(300):
            n = rng.choice([8, 18, 64, 200, 800])
            q = rng.choice([0.0005, 0.003, 0.01, 0.05, 0.12])
            self.assertEqual(m7.spares(n, q, 0.99), m7.spares_linear(n, q, 0.99), (n, q))


if __name__ == "__main__":
    unittest.main()
