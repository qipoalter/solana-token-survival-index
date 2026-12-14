#!/usr/bin/env python3
"""Offline tests for the Survival Index sampler (no network, no API key)."""
import datetime
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
import sample_cohorts as sc  # noqa: E402


def pool(addr, token, reserve, vol, buys, sells, dex="pump-fun",
         created="2026-12-11T00:00:00Z", fdv="2000"):
    return {"id": addr,
            "attributes": {"address": addr, "reserve_in_usd": reserve,
                           "fdv_usd": fdv, "pool_created_at": created,
                           "volume_usd": {"h24": vol},
                           "transactions": {"h24": {"buys": buys, "sells": sells}}},
            "relationships": {"base_token": {"data": {"id": token}},
                              "dex": {"data": {"id": dex}}}}


class TestAggregation(unittest.TestCase):
    def test_token_activity_summed_reserve_max(self):
        pools = [pool("a", "T1", "1000", "0", 0, 0),
                 pool("b", "T1", "100", "50", 3, 2, dex="pumpswap")]
        tokens, seen = sc.aggregate_tokens(pools)
        self.assertEqual(seen, 2)
        self.assertEqual(len(tokens), 1)
        # Trading in the small pool means the token is NOT dead.
        self.assertEqual(tokens[0]["tx24"], 5)
        self.assertEqual(tokens[0]["vol24_usd"], 50.0)
        self.assertEqual(tokens[0]["reserve_usd"], 1000.0)

    def test_duplicate_pool_address_counted_once(self):
        p = pool("a", "T1", "1000", "10", 1, 1)
        tokens, seen = sc.aggregate_tokens([p, dict(p)])
        self.assertEqual(seen, 1)
        self.assertEqual(tokens[0]["tx24"], 2)

    def test_missing_never_becomes_zero(self):
        tokens, _ = sc.aggregate_tokens(
            [pool("a", "T1", None, None, None, None)])
        self.assertIsNone(tokens[0]["reserve_usd"])
        self.assertIsNone(tokens[0]["vol24_usd"])
        self.assertIsNone(tokens[0]["tx24"])


class TestStats(unittest.TestCase):
    def test_pct_excludes_missing_from_denominator(self):
        value, denom, missing = sc.pct([0, 5, None], lambda t: t == 0)
        self.assertEqual((value, denom, missing), (50.0, 2, 1))

    def test_wilson_ci_bounds(self):
        lo, hi = sc.wilson_ci(80, 100)
        self.assertTrue(70 < lo < 80 < hi < 88)
        self.assertIsNone(sc.wilson_ci(0, 0))

    def test_young_cohort_no_tx_is_null_not_zero(self):
        now = datetime.datetime(2026, 12, 12, tzinfo=datetime.timezone.utc)
        tokens, seen = sc.aggregate_tokens(
            [pool("a", "T1", "1000", "0", 0, 0,
                  created="2026-12-11T23:30:00Z")])
        young = sc.summarize("<1 jam", 0, 1, tokens, seen, [1], now)
        self.assertIsNone(young["pct_no_tx24"])
        old = sc.summarize("24 jam", 24, 25, tokens, seen, [1], now)
        self.assertEqual(old["pct_no_tx24"], 100.0)
        self.assertEqual(old["pct_alive_24h"], 0.0)


if __name__ == "__main__":
    unittest.main()
