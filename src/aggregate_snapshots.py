#!/usr/bin/env python3
"""Aggregate locked-method snapshots into mean + range per cohort.

The dashboard must not show a single snapshot's number: each age point is a
cohort born at a different hour, so figures swing between snapshots. This
script reads every data/cohort-sample-*.json whose method is the locked
1-hour-window method (the early wide-window snapshot is excluded and listed),
and writes data/summary.json + data/summary.csv with, per cohort and metric:
mean, min, max, and the number of snapshots behind it.
"""
import csv
import json
import pathlib
import statistics

ROOT = pathlib.Path(__file__).parent.parent
METRICS = ["sample_tokens", "median_reserve_usd", "pct_reserve_under_1000",
           "pct_reserve_under_100", "pct_vol24_under_10", "pct_no_tx24",
           "pct_alive_24h", "median_vol24_usd"]


def load_snapshots(data_dir):
    used, excluded = [], []
    for path in sorted(data_dir.glob("cohort-sample-*.json")):
        snap = json.loads(path.read_text())
        if "1h windows" in (snap.get("method") or ""):
            used.append((path.name, snap))
        else:
            excluded.append(path.name)
    return used, excluded


def aggregate(used):
    by_cohort = {}
    for _name, snap in used:
        for cohort in snap["cohorts"]:
            by_cohort.setdefault(cohort["cohort"], []).append(cohort)
    summary = {}
    for label, rows in by_cohort.items():
        entry = {"snapshots": len(rows), "metrics": {}}
        for metric in METRICS:
            # Pre-audit snapshots stored pct_no_tx24=0 for cohorts younger
            # than 24h; that 0 is not comparable and must not be averaged.
            values = [r[metric] for r in rows if r.get(metric) is not None
                      and not (metric in ("pct_no_tx24", "pct_alive_24h")
                               and (r.get("age_window_hours") or [0])[0] < 24)]
            if values:
                entry["metrics"][metric] = {
                    "mean": round(statistics.mean(values), 2),
                    "min": min(values), "max": max(values),
                    "n_snapshots": len(values)}
        summary[label] = entry
    return summary


def main():
    data_dir = ROOT / "data"
    used, excluded = load_snapshots(data_dir)
    summary = {
        "snapshots_used": [name for name, _ in used],
        "snapshots_excluded_not_locked_method": excluded,
        "cohorts": aggregate(used),
    }
    (data_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False))
    with open(data_dir / "summary.csv", "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["cohort", "metric", "mean", "min", "max", "n_snapshots"])
        for label, entry in summary["cohorts"].items():
            for metric, stats in entry["metrics"].items():
                writer.writerow([label, metric, stats["mean"], stats["min"],
                                 stats["max"], stats["n_snapshots"]])
    print(f"used {len(used)} snapshot(s), excluded {excluded}")
    print(json.dumps(summary["cohorts"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
