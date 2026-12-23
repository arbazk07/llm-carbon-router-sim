from __future__ import annotations

from pathlib import Path
import json

import pandas as pd

from .data import load_carbon, load_config, load_requests
from .metrics import summarize
from .simulator import POLICIES, simulate


def run_experiments(request_path: str, carbon_path: str, config_path: str, output_dir: str,
                    stale_values=(0, 15, 60, 180), load_factors=(1.0, 1.5, 2.0), seeds=(7, 21, 42),
                    policies=POLICIES, run_label="unspecified") -> pd.DataFrame:
    req = load_requests(request_path)
    carbon = load_carbon(carbon_path)
    config = load_config(config_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    metric_rows = []
    raw_dir = out_dir / "request_level"
    raw_dir.mkdir(exist_ok=True)
    total_runs = len(stale_values) * len(load_factors) * len(seeds) * len(policies)
    completed_runs = 0
    for stale in stale_values:
        for load in load_factors:
            for seed in seeds:
                for policy in policies:
                    run = simulate(req, carbon, config, policy, int(stale), float(load), int(seed))
                    metric_rows.append({**summarize(run), "seed": seed})
                    run.to_csv(raw_dir / f"{policy}_stale{stale}_load{load}_seed{seed}.csv.gz",
                               index=False, compression="gzip")
                    completed_runs += 1
                    print(f"Completed {completed_runs}/{total_runs}: {policy}, stale={stale}m, "
                          f"load={load}, seed={seed}", flush=True)
    metrics = pd.DataFrame(metric_rows)
    metrics.to_csv(out_dir / "metrics_all_runs.csv", index=False)
    grouped = metrics.groupby(["policy", "stale_minutes", "load_factor"], as_index=False).agg(
        requests=("requests", "mean"),
        total_operational_co2_g_mean=("total_operational_co2_g", "mean"),
        total_operational_co2_g_std=("total_operational_co2_g", "std"),
        total_operational_energy_kwh_mean=("total_operational_energy_kwh", "mean"),
        energy_kwh_per_request=("energy_kwh_per_request", "mean"),
        mean_latency_ms=("mean_latency_ms", "mean"),
        p50_latency_ms=("p50_latency_ms", "mean"),
        p95_latency_ms=("p95_latency_ms", "mean"),
        p99_latency_ms=("p99_latency_ms", "mean"),
        mean_rtt_ms=("mean_rtt_ms", "mean"),
        mean_service_ms=("mean_service_ms", "mean"),
        slo_violation_rate=("slo_violation_rate", "mean"),
        throughput_requests_per_second=("throughput_requests_per_second", "mean"),
        goodput_requests_per_second=("goodput_requests_per_second", "mean"),
        mean_queue_wait_ms=("mean_queue_wait_ms", "mean"),
        p95_queue_wait_ms=("p95_queue_wait_ms", "mean"),
        max_queue_wait_ms=("max_queue_wait_ms", "mean"),
        decision_overhead_ms_per_request=("decision_overhead_ms_per_request", "mean"),
    )
    grouped.to_csv(out_dir / "metrics_summary.csv", index=False)
    metadata = {
        "request_source": str(request_path),
        "carbon_source": str(carbon_path),
        "config": str(config_path),
        "staleness_minutes": list(stale_values),
        "load_factors": list(load_factors),
        "seeds": list(seeds),
        "policies": list(policies),
        "request_level_compression": "gzip",
        "run_label": run_label,
        "warning": "Estimated compute-only operational CO2e. Energy coefficients and service times must be calibrated or reported as assumptions. Network energy and embodied carbon are excluded.",
    }
    (out_dir / "run_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return grouped
