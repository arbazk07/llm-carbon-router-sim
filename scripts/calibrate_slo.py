"""Choose an SLO threshold from calibration-trace modeled service and RTT."""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--requests", required=True, help="Calibration windows CSV with evaluation markers")
parser.add_argument("--config", default="config/regions.json")
parser.add_argument("--output", default="results/slo_calibration.json")
parser.add_argument("--round-up-ms", type=int, default=100)
args = parser.parse_args()

if args.round_up_ms <= 0:
    raise SystemExit("--round-up-ms must be positive")
requests = pd.read_csv(args.requests)
if "evaluation" in requests:
    requests = requests[requests["evaluation"].astype(bool)]
if requests.empty:
    raise SystemExit("No calibration evaluation requests found")
config = json.loads(Path(args.config).read_text(encoding="utf-8"))
region_quantiles = {}
latency = []
for region in config["regions"]:
    response = (
        requests["input_tokens"].to_numpy(dtype=float) * float(region["prefill_ms_per_token"])
        + requests["output_tokens"].to_numpy(dtype=float) * float(region["decode_ms_per_token"])
        + float(region["rtt_ms"])
    )
    latency.append(response)
    region_quantiles[region["region"]] = {
        "p50_ms": float(np.quantile(response, 0.50)),
        "p90_ms": float(np.quantile(response, 0.90)),
        "p95_ms": float(np.quantile(response, 0.95)),
        "p99_ms": float(np.quantile(response, 0.99)),
    }

best_region_no_queue = np.min(np.vstack(latency), axis=0)
quantiles = {
    f"p{int(q * 100)}_ms": float(np.quantile(best_region_no_queue, q))
    for q in (0.50, 0.90, 0.95, 0.99)
}
raw_p95 = quantiles["p95_ms"]
slo_ms = int(math.ceil(raw_p95 / args.round_up_ms) * args.round_up_ms)
result = {
    "method": "For each calibration evaluation request, compute deterministic service time from configured token coefficients plus RTT for each region, assume no queue, select the minimum, take the empirical P95, and round up to the next configured 100 ms.",
    "source_requests": args.requests,
    "config": args.config,
    "evaluation_request_count": int(len(requests)),
    "service_jitter_excluded_for_threshold_calculation": True,
    "queue_excluded_for_threshold_calculation": True,
    "region_no_queue_latency_quantiles_ms": region_quantiles,
    "best_region_no_queue_latency_quantiles_ms": quantiles,
    "raw_p95_ms": raw_p95,
    "round_up_ms": args.round_up_ms,
    "selected_slo_ms": slo_ms,
    "limitation": "This is calibrated to the configured modeled service coefficients, not a measured serving benchmark. Run service/energy sensitivity analyses and disclose this limitation.",
}
output = Path(args.output)
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, indent=2))
