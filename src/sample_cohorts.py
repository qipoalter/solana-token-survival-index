#!/usr/bin/env python3
"""Solana Token Survival Index - cohort sampler.

Methodology locked 12 Dec 2026 after live testing, audited the same evening
(see docs/AUDIT-2026-12-12.md):
- Megafilter only supports pool_created_at_desc, and Solana indexes ~2,000 new
  pools/hour, so a wide age window sampled from page 1 only reaches the
  youngest edge. Instead we sample 1-hour windows starting at each target age
  (0, 1, 6, 24, 72, 168h) with pages spread across the window.
- Unit is a token: pools are deduplicated by address, then grouped by base
  token. Reserve uses the token's largest sampled pool (conservative,
  comparable with the first locked snapshot); volume/transactions are summed
  across the token's sampled pools, so a token trading in a smaller pool is
  not falsely counted as dead.
- "Dead" is measured primarily by activity: zero transactions in the last
  24h. That is only comparable for age >= 24h, so pct_no_tx24 is null for
  younger cohorts instead of a misleading 0. Reserve thresholds (<$1,000
  thin, <$100 drained) are liquidity proxies, reported separately.
- Missing fields are excluded from that metric's denominator and counted in
  n_missing; they are never silently coerced to zero.
- Megafilter has no GT Score field; it is not reported.
- API key handling: if COINGECKO_API_KEY is set, requests go directly to
  CoinGecko with that header; otherwise the local Muse connector helper is
  used (dev only). The key is never printed, logged, or written to disk.
"""
import argparse
import collections
import datetime
import json
import math
import os
import pathlib
import statistics
import subprocess
import time
import urllib.parse
import urllib.request

HELPER = "/home/hatch/workspace/custom-connectors/custom.coingecko/bin/coingecko.py"
API_BASE = "https://pro-api.coingecko.com"
# (label, window start hour, window end hour) - 1-hour windows at target ages
COHORTS = [("<1 jam", 0, 1), ("1 jam", 1, 2), ("6 jam", 6, 7),
           ("24 jam", 24, 25), ("3 hari", 72, 73), ("7 hari", 168, 169)]
# Page size is 20; older windows hold far fewer indexed pools, so the spread
# is denser at the front than the first locked snapshot (1/10/25/50/75/100).
PAGES = [1, 5, 10, 20, 35, 50, 75, 100]
RETRIES = 3
TIMEOUT_S = 60


def _fetch_once(path):
    """One megafilter request. Raises on transport or API-level errors."""
    key = os.environ.get("COINGECKO_API_KEY")
    if key:
        req = urllib.request.Request(
            API_BASE + path, headers={"x-cg-pro-api-key": key,
                                      "accept": "application/json"})
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    else:
        out = subprocess.check_output(
            ["python3", HELPER, path], text=True, timeout=TIMEOUT_S,
            stderr=subprocess.PIPE)
        payload = json.loads(out)
    if not isinstance(payload, dict) or "data" not in payload:
        # An error payload must never be mistaken for an empty page.
        raise RuntimeError(f"unexpected API payload keys: "
                           f"{sorted(payload) if isinstance(payload, dict) else type(payload)}")
    return payload["data"]


def get_page(params):
    q = urllib.parse.urlencode(params)
    path = f"/api/v3/onchain/pools/megafilter?{q}"
    last_err = None
    for attempt in range(RETRIES):
        try:
            return _fetch_once(path)
        except Exception as err:  # retry transient failures, then fail loud
            last_err = err
            if attempt < RETRIES - 1:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"megafilter request failed after {RETRIES} tries: {last_err}")


def _num(value):
    """Float or None. Missing/unparseable stays missing, never becomes 0."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 2) if xs else None


def quantile(xs, q):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    pos = q * (len(xs) - 1)
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return round(xs[int(pos)], 2)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (pos - lo), 2)


def pct(rows, pred):
    """Percent over non-missing rows; returns (pct, denominator, n_missing)."""
    present = [r for r in rows if r is not None]
    if not present:
        return None, 0, len(rows)
    return (round(100 * sum(1 for r in present if pred(r)) / len(present), 1),
            len(present), len(rows) - len(present))


def wilson_ci(successes, n, z=1.96):
    """95% Wilson interval for a proportion, as percentages."""
    if not n:
        return None
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [round(100 * max(0.0, centre - half), 1),
            round(100 * min(1.0, centre + half), 1)]


def aggregate_tokens(pools):
    """Group sampled pools into tokens.

    Reserve/FDV/DEX come from the largest-reserve pool; 24h volume and
    transactions are summed across the token's sampled pools (None only if
    every sampled pool is missing the field).
    """
    by_address = {}
    for pool in pools:  # pagination shifts can repeat a pool across pages
        addr = pool.get("attributes", {}).get("address") or pool.get("id")
        if addr:
            by_address[addr] = pool
    tokens = {}
    for pool in by_address.values():
        rel = pool.get("relationships", {})
        token_id = ((rel.get("base_token") or {}).get("data") or {}).get("id")
        if not token_id:
            continue
        attrs = pool.get("attributes", {})
        reserve = _num(attrs.get("reserve_in_usd"))
        vol24 = _num((attrs.get("volume_usd") or {}).get("h24"))
        tx = (attrs.get("transactions") or {}).get("h24") or {}
        buys, sells = _num(tx.get("buys")), _num(tx.get("sells"))
        tx24 = None if buys is None and sells is None else (buys or 0) + (sells or 0)
        entry = tokens.setdefault(token_id, {
            "reserve_usd": None, "fdv_usd": None, "dex": None,
            "vol24_usd": None, "tx24": None, "pools_sampled": 0,
            "pool_created_at": attrs.get("pool_created_at")})
        entry["pools_sampled"] += 1
        if reserve is not None and (entry["reserve_usd"] is None
                                    or reserve > entry["reserve_usd"]):
            entry["reserve_usd"] = reserve
            entry["fdv_usd"] = _num(attrs.get("fdv_usd"))
            entry["dex"] = ((rel.get("dex") or {}).get("data") or {}).get("id")
            entry["pool_created_at"] = attrs.get("pool_created_at")
        if vol24 is not None:
            entry["vol24_usd"] = (entry["vol24_usd"] or 0) + vol24
        if tx24 is not None:
            entry["tx24"] = (entry["tx24"] or 0) + tx24
    return list(tokens.values()), len(by_address)


def summarize(label, lo, hi, tokens, pools_seen, pages_nonempty, fetched_at):
    reserves = [t["reserve_usd"] for t in tokens]
    vol24 = [t["vol24_usd"] for t in tokens]
    tx24 = [t["tx24"] for t in tokens]
    ages = sorted(
        (fetched_at - datetime.datetime.fromisoformat(
            t["pool_created_at"].replace("Z", "+00:00"))).total_seconds() / 3600
        for t in tokens if t["pool_created_at"])
    dex = collections.Counter(t["dex"] for t in tokens if t["dex"])
    comparable = lo >= 24  # 24h activity window fits inside the token's life
    p_no_tx, n_tx, miss_tx = pct(tx24, lambda t: t == 0)
    p_vol, n_vol, miss_vol = pct(vol24, lambda v: v < 10)
    p_res1k, n_res, miss_res = pct(reserves, lambda r: r < 1000)
    p_res100, _, _ = pct(reserves, lambda r: r < 100)
    alive = [t for t in tokens if t["tx24"] is not None and t["vol24_usd"] is not None]
    return {
        "cohort": label,
        "age_window_hours": [lo, hi],
        "fetched_at_utc": fetched_at.isoformat(),
        "sample_tokens": len(tokens),
        "pools_seen_unique": pools_seen,
        "pages_nonempty": pages_nonempty,
        "age_sample_min_h": round(ages[0], 2) if ages else None,
        "age_sample_max_h": round(ages[-1], 2) if ages else None,
        "median_reserve_usd": med(reserves),
        "p25_reserve_usd": quantile(reserves, 0.25),
        "p75_reserve_usd": quantile(reserves, 0.75),
        "median_fdv_usd": med([t["fdv_usd"] for t in tokens]),
        "pct_reserve_under_1000": p_res1k,
        "pct_reserve_under_100": p_res100,
        "pct_vol24_under_10": p_vol,
        "pct_vol24_under_10_ci95": wilson_ci(
            sum(1 for v in vol24 if v is not None and v < 10), n_vol),
        # null (not 0) when the cohort is younger than the 24h window
        "pct_no_tx24": p_no_tx if comparable else None,
        "pct_no_tx24_ci95": (wilson_ci(
            sum(1 for t in tx24 if t is not None and t == 0), n_tx)
            if comparable else None),
        "pct_alive_24h": (round(100 * sum(
            1 for t in alive if t["tx24"] > 0 and t["vol24_usd"] >= 10)
            / len(alive), 1) if comparable and alive else None),
        "median_vol24_usd": med(vol24),
        "median_tx24_active": med([t for t in tx24 if t]),
        "n_missing": {"reserve": miss_res, "vol24": miss_vol, "tx24": miss_tx},
        "top_dex": [[name, count, round(100 * count / len(tokens), 1)]
                    for name, count in dex.most_common(5)] if tokens else [],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", help="output JSON path (default: data/cohort-sample-<utc>.json)")
    args = parser.parse_args()

    started = datetime.datetime.now(datetime.timezone.utc)
    result = {
        "fetched_at_utc": started.isoformat(),
        "method": ("1h windows at target ages, pages 1/5/10/20/35/50/75/100, "
                   "dedupe pools by address, unit=token (reserve=max pool, "
                   "vol/tx summed across sampled pools), missing excluded"),
        "cohorts": [],
    }
    for label, lo, hi in COHORTS:
        pools, pages_nonempty = [], []
        for p in PAGES:
            page = get_page(dict(networks="solana", sort="pool_created_at_desc",
                                 page=p, pool_created_hour_min=lo,
                                 pool_created_hour_max=hi))
            if page:
                pages_nonempty.append(p)
                pools.extend(page)
        fetched_at = datetime.datetime.now(datetime.timezone.utc)
        tokens, pools_seen = aggregate_tokens(pools)
        cohort = summarize(label, lo, hi, tokens, pools_seen,
                           pages_nonempty, fetched_at)
        result["cohorts"].append(cohort)
        print(json.dumps(cohort, ensure_ascii=False))

    if args.out:
        out = pathlib.Path(args.out)
    else:
        out = (pathlib.Path(__file__).parent.parent / "data"
               / f"cohort-sample-{started:%Y%m%d-%H%M%S}Z.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print("saved", out)


if __name__ == "__main__":
    main()
