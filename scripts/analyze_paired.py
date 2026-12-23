"""Paired bootstrap comparison across identical seeds/scenarios."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

parser = argparse.ArgumentParser()
parser.add_argument("--runs", required=True, help="metrics_all_runs.csv")
parser.add_argument("--proposed", default="constrained_hybrid")
parser.add_argument("--baseline", default="latency_first")
parser.add_argument("--output", default="results/paired_comparison.csv")
parser.add_argument("--bootstrap", type=int, default=5000)
args = parser.parse_args()

df = pd.read_csv(args.runs)
metrics = ["total_operational_co2_g", "p95_latency_ms", "p99_latency_ms", "slo_violation_rate", "goodput_requests_per_second"]
keys = ["stale_minutes", "load_factor", "seed"]
a = df[df.policy == args.proposed][keys + metrics]
b = df[df.policy == args.baseline][keys + metrics]
merged = a.merge(b, on=keys, suffixes=("_proposed", "_baseline"))
if merged.empty:
    raise SystemExit("No paired rows found. Check policy names and that both policies used the same seeds/scenarios.")

rows = []
rng = np.random.default_rng(2026)
for (stale, load), group in merged.groupby(["stale_minutes", "load_factor"]):
    for m in metrics:
        diffs = (group[f"{m}_proposed"] - group[f"{m}_baseline"]).to_numpy(dtype=float)
        if len(diffs) < 10:
            # Confidence bounds from very few seeds are unstable; still report the descriptive paired delta.
            lo = hi = float("nan")
        else:
            samples = rng.choice(diffs, size=(args.bootstrap, len(diffs)), replace=True).mean(axis=1)
            lo, hi = np.quantile(samples, [0.025, 0.975])
        rows.append({
            "proposed_policy": args.proposed,
            "baseline_policy": args.baseline,
            "stale_minutes": stale,
            "load_factor": load,
            "metric": m,
            "n_paired_seeds": len(diffs),
            "mean_paired_difference_proposed_minus_baseline": float(np.mean(diffs)),
            "bootstrap_95ci_low": lo,
            "bootstrap_95ci_high": hi,
            "ci_note": "CI omitted when fewer than 10 paired seeds are available; use at least 20-30 seeds for the final evaluation." if len(diffs) < 10 else "Paired bootstrap percentile interval.",
        })

out = Path(args.output); out.parent.mkdir(parents=True, exist_ok=True)
pd.DataFrame(rows).to_csv(out, index=False)
print(pd.DataFrame(rows).to_string(index=False))
print(f"Saved paired comparisons to {out}")
