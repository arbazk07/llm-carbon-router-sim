"""Paired calibration/held-out comparisons with seed-by-window cluster bootstrap."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--run-dir", required=True, help="Experiment directory containing request_level/ and run_metadata.json")
parser.add_argument("--proposed", default="constrained_hybrid")
parser.add_argument("--baselines", nargs="+", default=[
    "round_robin", "latency_first", "queue_first", "carbon_first", "carbon_first_slo", "weighted_hybrid",
    "hybrid_no_carbon", "hybrid_no_queue", "hybrid_no_latency_guard", "hybrid_uniform_energy",
])
parser.add_argument("--output", default=None)
parser.add_argument("--bootstrap", type=int, default=5000)
parser.add_argument("--seed", type=int, default=20261114)
args = parser.parse_args()

run_dir = Path(args.run_dir)
raw_dir = run_dir / "request_level"
metadata_path = run_dir / "run_metadata.json"
metadata = __import__("json").loads(metadata_path.read_text(encoding="utf-8"))
seeds = list(metadata["seeds"])
staleness_values = list(metadata["staleness_minutes"])
load_values = list(metadata["load_factors"])
policies = list(metadata["policies"])
if args.proposed not in policies:
    raise SystemExit(f"Proposed policy {args.proposed!r} is absent from run metadata")
baselines = [p for p in args.baselines if p in policies]
if not baselines:
    raise SystemExit("None of the requested baselines occur in the experiment run")

metrics = {
    "co2_g_per_1000_output_tokens": lambda d: 1000.0 * d.estimated_operational_co2_g.sum() / max(d.output_tokens.sum(), 1),
    "co2_g_per_request": lambda d: d.estimated_operational_co2_g.mean(),
    "mean_latency_ms": lambda d: d.response_latency_ms.mean(),
    "p95_latency_ms": lambda d: d.response_latency_ms.quantile(0.95),
    "p99_latency_ms": lambda d: d.response_latency_ms.quantile(0.99),
    "slo_violation_rate": lambda d: d.slo_violation.mean(),
    "throughput_requests_per_second": lambda d: len(d) / max(
        d.completion_s.max() - float(d.get("window_warmup_seconds", pd.Series([60.0])).iloc[0]) /
        max(float(d.load_factor.iloc[0]), 1e-9), 1e-9),
    "goodput_requests_per_second": lambda d: (~d.slo_violation).sum() / max(
        d.completion_s.max() - float(d.get("window_warmup_seconds", pd.Series([60.0])).iloc[0]) /
        max(float(d.load_factor.iloc[0]), 1e-9), 1e-9),
    "mean_queue_wait_ms": lambda d: d.wait_ms.mean(),
}

def file_path(policy, stale, load, seed):
    return raw_dir / f"{policy}_stale{stale}_load{load}_seed{seed}.csv.gz"

cache = {}
def read_window_metrics(policy, stale, load, seed):
    key = (policy, stale, load, seed)
    if key in cache:
        return cache[key]
    path = file_path(*key)
    if not path.exists():
        raise SystemExit(f"Missing per-request run file: {path}")
    df = pd.read_csv(path)
    df = df[df.evaluation.astype(bool)]
    values = {}
    for window_id, part in df.groupby("window_id", sort=True):
        values[str(window_id)] = {name: float(fn(part)) for name, fn in metrics.items()}
    cache[key] = values
    return values

rng = np.random.default_rng(args.seed)
rows = []
window_details = []
for stale in staleness_values:
    for load in load_values:
        for baseline in baselines:
            paired = {}
            window_ids = None
            for seed in seeds:
                proposed_values = read_window_metrics(args.proposed, stale, load, seed)
                baseline_values = read_window_metrics(baseline, stale, load, seed)
                if proposed_values.keys() != baseline_values.keys():
                    raise SystemExit(f"Window mismatch for {args.proposed} vs {baseline}, seed={seed}")
                if window_ids is None:
                    window_ids = sorted(proposed_values)
                elif window_ids != sorted(proposed_values):
                    raise SystemExit("Different held-out windows across seeds")
                for window in window_ids:
                    for metric in metrics:
                        a = proposed_values[window][metric]
                        b = baseline_values[window][metric]
                        window_details.append({
                            "proposed_policy": args.proposed, "baseline_policy": baseline,
                            "stale_minutes": stale, "load_factor": load, "seed": seed,
                            "window_id": window, "metric": metric,
                            "proposed_value": a, "baseline_value": b,
                            "paired_difference": a - b,
                        })
                        paired.setdefault(metric, {}).setdefault(seed, {})[window] = a - b

            n_seed, n_window = len(seeds), len(window_ids)
            boot_seed_indices = rng.integers(0, n_seed, size=(args.bootstrap, n_seed))
            boot_window_indices = rng.integers(0, n_window, size=(args.bootstrap, n_window))
            for metric, by_seed in paired.items():
                cube = np.array([[by_seed[seed][window] for window in window_ids] for seed in seeds])
                baseline_cube = np.array([
                    [read_window_metrics(baseline, stale, load, seed)[window][metric] for window in window_ids]
                    for seed in seeds
                ])
                if args.bootstrap:
                    boot = np.empty(args.bootstrap, dtype=float)
                    for i in range(args.bootstrap):
                        boot[i] = cube[np.ix_(boot_seed_indices[i], boot_window_indices[i])].mean()
                    ci_low, ci_high = np.quantile(boot, [0.025, 0.975])
                else:
                    ci_low = ci_high = float("nan")
                flat = cube.ravel()
                rows.append({
                    "proposed_policy": args.proposed, "baseline_policy": baseline,
                    "stale_minutes": stale, "load_factor": load, "metric": metric,
                    "n_paired_windows": n_window, "n_seeds": n_seed, "n_paired_units": len(flat),
                    "mean_paired_difference_proposed_minus_baseline": float(flat.mean()),
                    "median_paired_difference": float(np.median(flat)),
                    "mean_percent_difference_vs_baseline": (
                        float(100.0 * cube.mean() / abs(baseline_cube.mean()))
                        if abs(baseline_cube.mean()) > 1e-12 else float("nan")
                    ),
                    "paired_cohens_dz": float(flat.mean() / flat.std(ddof=1)) if flat.std(ddof=1) else 0.0,
                    "cluster_bootstrap_95ci_low": float(ci_low),
                    "cluster_bootstrap_95ci_high": float(ci_high),
                    "bootstrap_method": "Two-way paired cluster bootstrap: resample seeds and windows with replacement; compute differences within matched policy/seed/window cells.",
                })

out_path = Path(args.output) if args.output else run_dir / "paired_effects.csv"
out_path.parent.mkdir(parents=True, exist_ok=True)
pd.DataFrame(rows).to_csv(out_path, index=False)
pd.DataFrame(window_details).to_csv(out_path.with_name("paired_window_metrics.csv"), index=False)
print(f"Saved {len(rows)} paired effect rows to {out_path}")
print(pd.DataFrame(rows).to_string(index=False))
