#!/usr/bin/env python3
"""Model 3 against the B200 measurement it is calibrated to, hand arithmetic, and ASTRA-sim's runs."""
import json
import os
import unittest

import m3_network as m3
import target as T


class Network(unittest.TestCase):
    def setUp(self):
        self.n = T.load("normal")["network"]

    def test_calibration_gives_back_the_measurement(self):
        # https://arxiv.org/abs/2606.05951 : 8 B200. Ring: 24.0 us at 64 KiB and 398 GB/s on large messages.
        # In-switch reduction (NVLS): 8.8 us and 479 GB/s.
        n, big = self.n, 1 << 30
        for latency, eff, bandwidth in ((n["ring_latency_us"], n["ring_efficiency"], 398), (n["latency_us"], n["efficiency"], 479)):
            t = m3.allreduce_s(big, 8, 900, latency, eff)
            self.assertAlmostEqual(big / t / 1e9, bandwidth, delta=5)
            self.assertAlmostEqual(m3.allreduce_s(65536, 8, 900, latency, eff) * 1e6, latency, delta=0.3)

    def test_astra_sim_agrees(self):
        # one switch: each ring step crosses two links, and the switch stores the message before sending it on
        with open(os.path.join(T.HERE, "m3_astra_results.json")) as f:
            runs = json.load(f)["runs"]
        self.assertEqual(len(runs), 12)
        for r in runs:
            n = r["chips"]
            latency_us = 2 * (n - 1) * 2 * r["hop_ns"] / 1000
            got = m3.allreduce_s(r["bytes"], n, r["link_gib_s"] * 1.073741824 / 2, latency_us, 1.0)
            self.assertAlmostEqual(got / (r["astra_ns"] * 1e-9), 1, delta=0.06, msg=r)

    def test_one_chip_needs_no_network(self):
        self.assertEqual(m3.per_token_s(self.n, group_chips=1), 0)

    def test_latency_matters_more_than_bandwidth_at_these_message_sizes(self):
        base = m3.share(self.n, 200)
        self.assertGreater(m3.share(self.n, 200, latency_us=17.6) - base, m3.share(self.n, 200, link_gb_s=450) - base)

    def test_default_link_changes_nothing(self):
        self.assertAlmostEqual(m3.throughput_factor(self.n, 200, self.n["link_gb_s"], self.n["latency_us"]), 1)
        self.assertLess(m3.throughput_factor(self.n, 200, self.n["link_gb_s"], 20), 1)


if __name__ == "__main__":
    unittest.main()
