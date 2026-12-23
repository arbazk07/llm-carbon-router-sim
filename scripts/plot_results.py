import argparse
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

parser = argparse.ArgumentParser()
parser.add_argument("--summary", required=True, help="metrics_summary.csv")
parser.add_argument("--output", default="results/figures")
parser.add_argument("--load", type=float, default=None, help="Load factor to plot; defaults to 1.5 or the lowest available")
args = parser.parse_args()

out = Path(args.output); out.mkdir(parents=True, exist_ok=True)
df = pd.read_csv(args.summary)
# Keep the first plots focused: show policies under one representative load factor.
load = args.load if args.load is not None else (1.5 if 1.5 in df["load_factor"].unique() else sorted(df["load_factor"].unique())[0])
if load not in set(df["load_factor"].unique()):
    raise SystemExit(f"Load factor {load} not found in summary: {sorted(df['load_factor'].unique())}")
sub = df[df["load_factor"] == load]
for stale in sorted(sub["stale_minutes"].unique()):
    s = sub[sub["stale_minutes"] == stale]
    for metric, label, filename in [
        ("total_operational_co2_g_mean", "Estimated operational CO2e (g)", "carbon"),
        ("p95_latency_ms", "P95 response latency (ms)", "p95_latency"),
        ("slo_violation_rate", "SLO violation rate", "slo_violations"),
    ]:
        fig, ax = plt.subplots(figsize=(10, 6))
        ordered = s.sort_values(metric, ascending=True)
        ax.barh(ordered["policy"], ordered[metric])
        ax.set_yticks(range(len(ordered)), [str(p).replace("_", " ") for p in ordered["policy"]])
        ax.set_xlabel(label); ax.set_ylabel("Routing policy")
        if metric == "p95_latency_ms":
            ax.set_xscale("symlog", linthresh=10_000)
        ax.grid(axis="x", alpha=0.25)
        ax.set_title(f"{label} | carbon signal staleness={stale} min | load factor={load}")
        fig.tight_layout(); fig.savefig(out / f"{filename}_stale{stale}_load{load}.png", dpi=180); plt.close(fig)
# Pareto-style plot at the selected load, one subplot per staleness is not necessary; plot all policies for each age.
for stale in sorted(sub["stale_minutes"].unique()):
    s = sub[sub["stale_minutes"] == stale]
    fig, ax = plt.subplots(figsize=(9, 6))
    points = s.groupby(["p95_latency_ms", "total_operational_co2_g_mean"], as_index=False).agg(
        policies=("policy", lambda names: "\n".join(str(name).replace("_", " ") for name in names))
    )
    ax.scatter(points["p95_latency_ms"], points["total_operational_co2_g_mean"])
    offsets = [(8, 8), (8, -12), (8, 16), (8, -20), (-8, 8), (-8, -12)]
    for i, row in enumerate(points.itertuples()):
        ax.annotate(row.policies, (row.p95_latency_ms, row.total_operational_co2_g_mean),
                    xytext=offsets[i % len(offsets)], textcoords="offset points",
                    ha="left" if offsets[i % len(offsets)][0] > 0 else "right",
                    fontsize=8, arrowprops={"arrowstyle": "-", "color": "0.5", "lw": 0.6})
    ax.set_xscale("log")
    ax.grid(alpha=0.25)
    ax.margins(x=0.18, y=0.22)
    ax.set_xlabel("P95 response latency (ms)"); ax.set_ylabel("Estimated operational CO2e (g)")
    ax.set_title(f"Carbon-latency trade-off | staleness={stale} min | load factor={load}")
    fig.tight_layout(); fig.savefig(out / f"pareto_stale{stale}_load{load}.png", dpi=180); plt.close(fig)
print(f"Figures saved to {out}")
