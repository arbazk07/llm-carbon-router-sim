"""Generate publication figures directly from results/heldout_final/metrics_all_runs.csv."""
from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import pandas as pd

HERE = Path(__file__).resolve().parent
CSV = HERE.parent / "results" / "heldout_final" / "metrics_all_runs.csv"
df = pd.read_csv(CSV)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8.7,
    "axes.titlesize": 9.5,
    "axes.labelsize": 8.5,
    "xtick.labelsize": 7.8,
    "ytick.labelsize": 7.8,
    "legend.fontsize": 7.6,
    "figure.dpi": 160,
    "savefig.dpi": 320,
})

def save(fig, name):
    fig.savefig(HERE / "figures" / name, bbox_inches="tight", facecolor="white")
    plt.close(fig)

# Figure 1: Wide, properly proportioned canvas so labels sit cleanly inside boxes
fig, ax = plt.subplots(figsize=(9.6, 2.55))
ax.set_xlim(0, 14.4)
ax.set_ylim(0, 3.3)
ax.axis("off")

boxes = [
    (0.15, 1.55, 2.40, 1.12, "Azure LLM Trace\nArrival timestamps &\ntoken counts"),
    (2.95, 1.55, 2.45, 1.12, "Preprocessing\nUTC alignment &\nwindow selection"),
    (5.78, 1.55, 2.45, 1.12, "Request Estimates\nPrefill/decode time,\nenergy & queue wait"),
    (8.61, 1.55, 2.45, 1.12, "Policy Decision\nCapacity, 7.4s SLO &\ncarbon-age score"),
    (11.44, 1.55, 2.68, 1.12, "Held-Out Replay\n8,671 requests across\n6 windows & 3 seeds"),
]
for x, y, w, h, label in boxes:
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.05,rounding_size=0.08",
        facecolor="#edf3f8", edgecolor="#2b5470", linewidth=1.2,
    ))
    ax.text(x + w / 2, y + h / 2, label, ha="center", va="center", fontsize=8.0, linespacing=1.25, color="#122636")

for cur, nxt in zip(boxes, boxes[1:]):
    x, y, w, h, _ = cur
    ax.add_patch(FancyArrowPatch(
        (x + w + 0.07, y + h / 2), (nxt[0] - 0.07, y + h / 2),
        arrowstyle="-|>", mutation_scale=12, color="#2b5470", linewidth=1.15,
    ))

ax.add_patch(FancyBboxPatch(
    (4.30, 0.22), 5.95, 0.74, boxstyle="round,pad=0.05,rounding_size=0.08",
    facecolor="#fbf5e6", edgecolor="#8a7130", linewidth=1.1,
))
ax.text(
    7.275, 0.59,
    "Electricity Maps: 15-min operational carbon series\n(US-CAL-CISO, TEX-ERCO, MIDA-PJM; staleness 0-180 min)",
    ha="center", va="center", fontsize=7.2, linespacing=1.24, color="#3b2f10",
)
ax.add_patch(FancyArrowPatch(
    (7.275, 1.01), (7.275, 1.49), arrowstyle="-|>", mutation_scale=11, color="#8a7130", linewidth=1.05,
))

ax.add_patch(FancyBboxPatch(
    (11.30, 0.22), 2.80, 0.74, boxstyle="round,pad=0.05,rounding_size=0.08",
    facecolor="#f3f4f6", edgecolor="#555555", linewidth=1.05,
))
ax.text(
    12.70, 0.59, "396-run metrics,\npaired bootstrap & ablations",
    ha="center", va="center", fontsize=7.2, linespacing=1.24, color="#1f2937",
)
ax.add_patch(FancyArrowPatch(
    (12.70, 1.49), (12.70, 1.01), arrowstyle="-|>", mutation_scale=11, color="#555555", linewidth=1.05,
))
save(fig, "architecture.png")

# Figure 2: Pareto scatter across Low / Medium / High load
labels = {
    "constrained_hybrid": "Constrained hybrid",
    "latency_first": "Latency first",
    "carbon_first_slo": "Carbon first + SLO",
}
colors = {
    "constrained_hybrid": "#1b7a5a",
    "latency_first": "#2e6fbb",
    "carbon_first_slo": "#bd6a2b",
}
markers = {"constrained_hybrid": "o", "latency_first": "s", "carbon_first_slo": "D"}
panel_offsets = {"constrained_hybrid": (5, 5), "latency_first": (5, -11), "carbon_first_slo": (5, 5)}
df["load_label"] = df["load_factor"].map({0.05: "Low", 0.10: "Medium", 0.16: "High"})
selected = (
    df[df["policy"].isin(labels)]
    .groupby(["policy", "load_label"], as_index=False)
    .agg(co2=("co2_g_per_1000_output_tokens", "mean"), p95=("p95_latency_ms", "mean"))
)
fig, axes = plt.subplots(1, 3, figsize=(6.5, 2.5), constrained_layout=True)
for ax, load in zip(axes, ("Low", "Medium", "High")):
    subset = selected[selected["load_label"] == load]
    for _, row in subset.iterrows():
        policy = row["policy"]
        p95_s = row["p95"] / 1000.0
        ax.scatter(row["co2"], p95_s, s=46, marker=markers[policy], color=colors[policy],
                   edgecolor="white", linewidth=0.6, zorder=3)
        offset = (-32, 5) if (load == "High" and policy == "constrained_hybrid") else panel_offsets[policy]
        ax.annotate({"constrained_hybrid": "CH", "latency_first": "LF", "carbon_first_slo": "CF"}[policy],
                    (row["co2"], p95_s), xytext=offset, textcoords="offset points", fontsize=7.2, color="#202020")
    if load != "High":
        ax.axhline(7.4, color="#9b2f2f", linewidth=0.85, linestyle="--", zorder=1)
        ax.text(0.98, 0.06, "7.4 s SLO", transform=ax.transAxes, ha="right", va="bottom", fontsize=6.5, color="#8a2828")
    else:
        ax.text(0.98, 0.06, "all points exceed SLO", transform=ax.transAxes, ha="right", va="bottom", fontsize=6.5, color="#8a2828")
    ax.set_title(f"{load} offered load", pad=5, fontweight="bold")
    ax.set_xlabel("CO2e (g / 1k tokens)")
    ax.grid(alpha=0.22, linewidth=0.65)
    ax.margins(x=0.20, y=0.25)
    ax.ticklabel_format(axis="x", style="plain", useOffset=False)
axes[0].set_ylabel("Mean run-level P95 (s)")
legend_handles = [
    Line2D([0], [0], marker=markers[p], linestyle="", color=colors[p], markerfacecolor=colors[p],
           markersize=5.8, label=labels[p])
    for p in labels
]
fig.legend(handles=legend_handles, loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.14))
save(fig, "pareto.png")

# Figure 3: Staleness sensitivity panels
staleness = (
    df[df["policy"] == "constrained_hybrid"]
    .groupby(["load_factor", "stale_minutes"], as_index=False)
    .agg(co2=("co2_g_per_1000_output_tokens", "mean"), p95=("p95_latency_ms", "mean"))
)
fig, axes = plt.subplots(2, 3, figsize=(6.5, 3.1), sharex="col", constrained_layout=True)
for col, (load, name) in enumerate(((0.05, "Low"), (0.10, "Medium"), (0.16, "High"))):
    subset = staleness[staleness["load_factor"] == load].sort_values("stale_minutes")
    axes[0, col].plot(subset["stale_minutes"], subset["co2"], color="#1b7a5a", marker="o", markersize=3.8, linewidth=1.6)
    axes[1, col].plot(subset["stale_minutes"], subset["p95"] / 1000.0, color="#2e6fbb", marker="o", markersize=3.8, linewidth=1.6)
    if load != 0.16:
        axes[1, col].axhline(7.4, color="#9b2f2f", linewidth=0.85, linestyle="--")
    else:
        axes[1, col].text(0.98, 0.08, "all points exceed SLO", transform=axes[1, col].transAxes,
                          ha="right", va="bottom", fontsize=6.3, color="#8a2828")
    axes[0, col].set_title(f"{name} offered load", pad=5, fontweight="bold")
    axes[1, col].set_xlabel("Signal age (min)")
    for ax in (axes[0, col], axes[1, col]):
        ax.set_xticks([0, 15, 60, 180])
        ax.grid(alpha=0.22, linewidth=0.65)
    axes[1, col].ticklabel_format(axis="y", style="plain", useOffset=False)
axes[0, 0].set_ylabel("Estimated CO2e\n(g / 1k tokens)")
axes[1, 0].set_ylabel("Mean run-level\nP95 latency (s)")
save(fig, "staleness.png")
print("Generated 3 figures cleanly.")
