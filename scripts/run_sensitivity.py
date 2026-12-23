"""Run one-factor-at-a-time model sensitivity cases on held-out trace windows."""
import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from router_sim.experiments import run_experiments
from router_sim.data import load_config

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--requests", required=True)
parser.add_argument("--carbon", required=True)
parser.add_argument("--config", default="config/regions.json")
parser.add_argument("--output", default="results/heldout_sensitivity")
args = parser.parse_args()

base = load_config(args.config)
variants = [
    ("service_fast_0.8", {"type": "service", "factor": 0.8}),
    ("service_slow_1.2", {"type": "service", "factor": 1.2}),
    ("rtt_low_0.8", {"type": "rtt", "factor": 0.8}),
    ("rtt_high_1.2", {"type": "rtt", "factor": 1.2}),
    ("workers_low_0.8", {"type": "workers", "factor": 0.8}),
    ("workers_high_1.2", {"type": "workers", "factor": 1.2}),
    ("energy_alpha_low_beta_high", {"type": "energy", "factors": {"region_alpha": 0.8, "region_beta": 1.2}}),
    ("energy_alpha_high_beta_low", {"type": "energy", "factors": {"region_alpha": 1.2, "region_beta": 0.8}}),
]
output = Path(args.output)
configs_dir = output / "configs"
configs_dir.mkdir(parents=True, exist_ok=True)
manifest = {
    "run_label": "held_out_sensitivity",
    "scope": "One-factor-at-a-time robustness checks on the frozen held-out windows; do not use to retune weights or SLO.",
    "uncertainty_range": "±20% stress scenarios; these are transparent sensitivity bounds, not confidence intervals or measured hardware uncertainty.",
    "base_config": args.config,
    "requests": args.requests,
    "carbon": args.carbon,
    "policies": ["constrained_hybrid", "latency_first", "carbon_first_slo"],
    "staleness_minutes": [0, 180],
    "load_factors": [0.05, 0.16],
    "seeds": [7, 21, 42],
    "variants": [],
}

for index, (name, change) in enumerate(variants, start=1):
    cfg = copy.deepcopy(base)
    kind = change["type"]
    if kind == "service":
        for region in cfg["regions"]:
            region["prefill_ms_per_token"] *= change["factor"]
            region["decode_ms_per_token"] *= change["factor"]
    elif kind == "rtt":
        for region in cfg["regions"]:
            region["rtt_ms"] = round(region["rtt_ms"] * change["factor"], 3)
    elif kind == "workers":
        for region in cfg["regions"]:
            region["workers"] = max(1, round(region["workers"] * change["factor"]))
    elif kind == "energy":
        for region in cfg["regions"]:
            factor = change["factors"].get(region["region"], 1.0)
            region["energy_kwh_per_1k_input_tokens"] *= factor
            region["energy_kwh_per_1k_output_tokens"] *= factor
    config_path = configs_dir / f"{name}.json"
    config_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    run_dir = output / name
    expected_runs = len(manifest["staleness_minutes"]) * len(manifest["load_factors"]) * len(manifest["seeds"]) * len(manifest["policies"])
    existing_runs = len(list((run_dir / "request_level").glob("*.csv.gz"))) if run_dir.exists() else 0
    if existing_runs == expected_runs and (run_dir / "metrics_summary.csv").exists():
        print(f"Sensitivity case {index}/{len(variants)} already complete; skipping: {name}", flush=True)
        if not any(v["name"] == name for v in manifest["variants"]):
            manifest["variants"].append({"name": name, "change": change, "config": str(config_path),
                                          "run_dir": str(run_dir), "summary_rows": 12})
        (output / "sensitivity_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        continue
    if existing_runs:
        print(f"Sensitivity case {index}/{len(variants)} has {existing_runs}/{expected_runs} files; "
              f"replaying the full deterministic case: {name}", flush=True)
    summary = run_experiments(
        args.requests, args.carbon, str(config_path), str(run_dir),
        stale_values=[0, 180], load_factors=[0.05, 0.16], seeds=[7, 21, 42],
        policies=manifest["policies"], run_label=f"sensitivity_{name}",
    )
    manifest["variants"] = [v for v in manifest["variants"] if v["name"] != name]
    manifest["variants"].append({"name": name, "change": change, "config": str(config_path),
                                  "run_dir": str(run_dir), "summary_rows": len(summary)})
    (output / "sensitivity_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Sensitivity case {index}/{len(variants)} complete: {name}", flush=True)

print(f"Completed {len(variants)} one-factor sensitivity variants -> {output}")
