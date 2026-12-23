"""Create latency CDF and explicit ablation views from saved held-out outputs."""
import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--run-dir", required=True)
parser.add_argument("--output", default=None)
args = parser.parse_args()
run_dir = Path(args.run_dir)
out = Path(args.output) if args.output else run_dir / "figures/diagnostics"
out.mkdir(parents=True, exist_ok=True)
raw = run_dir / "request_level"
policies = ["constrained_hybrid", "latency_first", "carbon_first_slo", "hybrid_no_carbon",
            "hybrid_no_queue", "hybrid_no_latency_guard", "hybrid_uniform_energy"]

for stale, load, label in [(0, 0.05, "low_fresh"), (180, 0.16, "high_stale")]:
    fig, ax = plt.subplots(figsize=(9, 6))
    for policy in policies:
        arrays = []
        for seed in [7, 21, 42]:
            path = raw / f"{policy}_stale{stale}_load{load}_seed{seed}.csv.gz"
            df = pd.read_csv(path)
            df = df[df.evaluation.astype(bool)]
            arrays.append(df.response_latency_ms.to_numpy(dtype=float))
        values = np.sort(np.concatenate(arrays))
        cdf = np.arange(1, len(values) + 1) / len(values)
        ax.plot(values / 1000.0, cdf, label=policy.replace("_", " "), linewidth=1.5)
    ax.axvline(7.4, color="black", linestyle="--", linewidth=1, label="7.4 s SLO")
    ax.set_xscale("log")
    ax.set_xlabel("End-to-end response latency (s, log scale)")
    ax.set_ylabel("Empirical cumulative fraction")
    ax.set_title(f"Held-out latency CDF | {label.replace('_', ' ')} | 6 windows × 3 seeds")
    ax.grid(alpha=0.25); ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout(); fig.savefig(out / f"latency_cdf_{label}.png", dpi=180); plt.close(fig)

summary = pd.read_csv(run_dir / "metrics_summary.csv")
ablation_policies = ["constrained_hybrid", "hybrid_no_carbon", "hybrid_no_queue",
                     "hybrid_no_latency_guard", "hybrid_uniform_energy"]
for load in [0.05, 0.10, 0.16]:
    sub = summary[(summary.load_factor == load) & (summary.stale_minutes == 0) &
                  summary.policy.isin(ablation_policies)].copy()
    sub["policy_label"] = sub.policy.str.replace("_", " ")
    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    for ax, metric, title, ylabel in [
        (axes[0], "co2_g_per_1000_output_tokens", "Operational emissions", "g CO2e / 1,000 output tokens"),
        (axes[1], "p95_latency_ms", "P95 latency", "ms (log scale)"),
        (axes[2], "slo_violation_rate", "SLO violations", "fraction of requests"),
    ]:
        ordered = sub.sort_values(metric)
        ax.barh(ordered.policy_label, ordered[metric])
        ax.set_title(title); ax.set_xlabel(ylabel); ax.grid(axis="x", alpha=0.25)
        if metric == "p95_latency_ms": ax.set_xscale("log")
    fig.suptitle(f"Held-out ablations | fresh signal | load factor={load}")
    fig.tight_layout(); fig.savefig(out / f"ablation_load_{load}.png", dpi=180); plt.close(fig)
print(f"Diagnostic figures saved to {out}")
