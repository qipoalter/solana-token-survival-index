# Solana Token Survival Index

**Most new Solana tokens stop trading long before their liquidity disappears.**

Across four method-locked snapshots (12–13 Dec 2026) from CoinGecko's Onchain
megafilter, the share of sampled Solana tokens with **zero transactions in the
prior 24 hours** was:

| Token age | No tx in prior 24h (mean) | Snapshot range | Snapshots |
|---|---|---|---|
| 24 hours | **45.1%** | 31.1–54.5% | 4 |
| 3 days | **92.4%** | 80.5–99.4% | 4 |
| 7 days | **97.8%** | 92.3–100% | 4 |

Median reserve stayed near **$1.1–1.3k at every age**, so reserve alone is a
weak survival signal: death shows up as activity stopping, not liquidity
vanishing. Every figure is reported as mean + range across snapshots — never a
single snapshot's number — because each age point was born in a different hour
and the 24-hour cohort in particular swings widely.

Open `index.html` for the one-page dashboard (no build step, no dependencies).
It is written in plain language first — one headline, three big numbers — with
the depth underneath: an activity-death curve with snapshot-range bands, an
interactive "Explore it yourself" panel (toggle four metrics across six age
cohorts, with range whiskers and exact-value tooltips), a DEX/launchpad
distribution panel (pump.fun dominates at every age, computed from the same
four locked snapshots), the full cohort table, and method/limitations.

![Dashboard headline and three key numbers](docs/screenshots/dashboard-headline.svg)
![Activity-death curve with snapshot ranges](docs/screenshots/dashboard-curve.svg)
![Interactive explore panel](docs/screenshots/dashboard-explore.svg)

## Method

- Source: CoinGecko Onchain `/onchain/pools/megafilter`, Solana, 1-hour age
  windows starting at 0, 1, 6, 24, 72 and 168 hours, pages spread across each
  window (`src/sample_cohorts.py`, reads `COINGECKO_API_KEY` from the
  environment — the key is never written to disk or printed).
- Unit is the token: pools deduplicated per base token, volume/transactions
  summed across that token's sampled pools, reserve taken from its largest
  sampled pool.
- "No transaction in prior 24h" is only comparable at age ≥ 24h; younger
  cohorts report `null`, not 0.
- Missing values are excluded from denominators, never treated as zero.
- Four locked-method snapshots are aggregated by `src/aggregate_snapshots.py`
  into `data/summary.json` / `data/summary.csv`; one earlier wide-window
  snapshot is excluded and listed there.

## Limitations

- Indexed megafilter sample, not a census of every token born; pools that
  leave the index are not counted.
- Cross-section by age point, not the same tokens followed longitudinally.
- Each age point was born in a different hour/day; birth-hour market
  conditions affect the numbers (hence mean + range).
- Reserve is a liquidity proxy, not a rug/scam verdict.

## Reproduce

```bash
python3 src/aggregate_snapshots.py          # rebuild data/summary.{json,csv}
python3 -m unittest discover -s tests       # 6 offline tests
COINGECKO_API_KEY=... python3 src/sample_cohorts.py   # fresh snapshot (Analyst+)
```

Built for Superteam Long Tail — Analytics, Data & Media (CoinGecko data).
