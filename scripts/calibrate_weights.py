"""Evaluate a coarse constrained-hybrid weight grid on calibration data only."""
import argparse
import itertools
import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from router_sim.data import load_carbon, load_config, load_requests
from router_sim.metrics import summarize
from router_sim.simulator import simulate

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--requests", required=True)
parser.add_argument("--carbon", required=True)
parser.add_argument("--config", default="config/regions.json")
parser.add_argument("--output", default="results/calibration_weight_sweep.csv")
parser.add_argument("--staleness", nargs="+", type=int, default=[0, 60, 180])
parser.add_argument("--loads", nargs="+", type=float, default=[0.05, 0.10, 0.16])
parser.add_argument("--seed", type=int, default=7)
parser.add_argument("--seeds", nargs="+", type=int, default=None,
                    help="Optional multiple seeds for candidate validation; overrides --seed")
parser.add_argument("--step", type=float, default=0.2)
parser.add_argument("--weight-tuples", nargs="+", default=None,
                    help="Optional explicit tuples as carbon,latency,queue; each must sum to 1")
args = parser.parse_args()

if not (0 < args.step <= 1):
    raise SystemExit("--step must be > 0 and <= 1")
requests = load_requests(args.requests)
carbon = load_carbon(args.carbon)
base_config = load_config(args.config)
if args.weight_tuples:
    values = [tuple(float(x) for x in raw.split(",")) for raw in args.weight_tuples]
    if any(len(v) != 3 or any(x < 0 for x in v) or abs(sum(v) - 1) > 1e-8 for v in values):
        raise SystemExit("Every --weight-tuples entry must be three nonnegative comma-separated values summing to 1")
else:
    values = []
    n_steps = int(round(1 / args.step))
    for ci in range(n_steps + 1):
        for li in range(n_steps + 1 - ci):
            qi = n_steps - ci - li
            candidate = (round(ci / n_steps, 8), round(li / n_steps, 8), round(qi / n_steps, 8))
            values.append(candidate)
    # Retain the starter's actual provisional tuple as an explicit comparison.
    values.append((0.5, 0.3, 0.2))
values = list(dict.fromkeys(values))

out_path = Path(args.output)
out_path.parent.mkdir(parents=True, exist_ok=True)
partial_path = out_path.with_suffix(out_path.suffix + ".partial")
partial_path.unlink(missing_ok=True)
rows = []
seeds = args.seeds if args.seeds is not None else [args.seed]
total = len(values) * len(args.staleness) * len(args.loads) * len(seeds)
started = time.perf_counter()
for weight_index, (wc, wl, wq) in enumerate(values, start=1):
    config = json.loads(json.dumps(base_config))
    config["weights"] = {"carbon": wc, "latency": wl, "queue": wq}
    for stale, load, seed in itertools.product(args.staleness, args.loads, seeds):
        run = simulate(requests, carbon, config, "constrained_hybrid", stale, load, seed)
        row = summarize(run)
        row.update({
            "weight_carbon": wc, "weight_latency": wl, "weight_queue": wq,
            "seed": seed, "evaluation_scope": "calibration_only",
        })
        rows.append(row)
    pd.DataFrame(rows).to_csv(partial_path, index=False)
    print(f"weight tuple {weight_index}/{len(values)} complete; "
          f"{len(rows)}/{total} scenarios; elapsed {time.perf_counter()-started:.1f}s", flush=True)

df = pd.DataFrame(rows)
df.to_csv(out_path, index=False)
partial_path.unlink(missing_ok=True)
print(f"Saved {len(df)} calibration-only scenario rows to {out_path}")
print(df.groupby(["weight_carbon", "weight_latency", "weight_queue"], as_index=False).agg(
    mean_co2_g_per_1000_output_tokens=("co2_g_per_1000_output_tokens", "mean"),
    mean_p95_latency_ms=("p95_latency_ms", "mean"),
    mean_slo_violation_rate=("slo_violation_rate", "mean"),
    mean_queue_wait_ms=("mean_queue_wait_ms", "mean"),
).to_string(index=False))
