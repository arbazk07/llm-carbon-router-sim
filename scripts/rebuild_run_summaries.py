"""Rebuild complete run summaries from saved request-level gzip CSVs."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from router_sim.metrics import summarize

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--run-dir", required=True)
args = parser.parse_args()
run_dir = Path(args.run_dir)
raw_dir = run_dir / "request_level"
old_runs = pd.read_csv(run_dir / "metrics_all_runs.csv")
overhead = {
    (str(row.policy), int(row.stale_minutes), float(row.load_factor), int(row.seed)):
        float(row.decision_overhead_ms_per_request)
    for row in old_runs.itertuples(index=False)
}
pattern = re.compile(r"^(.*)_stale(\d+)_load([^_]+)_seed(\d+)\.csv\.gz$")
rows = []
files = sorted(raw_dir.glob("*.csv.gz"))
for index, path in enumerate(files, start=1):
    match = pattern.match(path.name)
    if not match:
        raise SystemExit(f"Unrecognized run file name: {path.name}")
    policy, stale, load, seed = match.groups()
    key = (policy, int(stale), float(load), int(seed))
    if key not in overhead:
        raise SystemExit(f"Run metadata row missing for {key}")
    requests = pd.read_csv(path)
    n_eval = int(requests["evaluation"].astype(bool).sum())
    requests.attrs["policy_decision_seconds_evaluation"] = overhead[key] * n_eval / 1000.0
    metrics = summarize(requests)
    metrics["seed"] = int(seed)
    rows.append(metrics)
    if index % 50 == 0 or index == len(files):
        print(f"Summarized {index}/{len(files)} request logs", flush=True)

metrics = pd.DataFrame(rows)
grouped = metrics.groupby(["policy", "stale_minutes", "load_factor"], as_index=False).agg(
    requests=("requests", "mean"),
    total_operational_co2_g_mean=("total_operational_co2_g", "mean"),
    total_operational_co2_g_std=("total_operational_co2_g", "std"),
    co2_g_per_request=("co2_g_per_request", "mean"),
    co2_g_per_1000_output_tokens=("co2_g_per_1000_output_tokens", "mean"),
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
metrics.to_csv(run_dir / "metrics_all_runs.csv", index=False)
grouped.to_csv(run_dir / "metrics_summary.csv", index=False)
metadata_path = run_dir / "run_metadata.json"
metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
metadata["summary_rebuilt_from_request_logs_utc"] = datetime.now(timezone.utc).isoformat()
metadata["summary_rebuild_note"] = (
    "Added energy, median latency, RTT/service decomposition, P95 queue wait, and throughput. "
    "Window throughput uses the 60-second warmup boundary divided by load factor; request-level outcomes were unchanged."
)
metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
print(f"Rebuilt {len(metrics)} run rows and {len(grouped)} grouped summary rows in {run_dir}")
