"""Profile a prepared requests.csv before selecting service/SLO assumptions."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd

parser = argparse.ArgumentParser()
parser.add_argument("--requests", required=True, help="Prepared request CSV with arrival_s, input_tokens, output_tokens")
parser.add_argument("--output", default="results/trace_profile.json")
args = parser.parse_args()

df = pd.read_csv(args.requests).sort_values("arrival_s")
required = {"arrival_s", "input_tokens", "output_tokens"}
if not required.issubset(df.columns):
    raise SystemExit(f"Missing columns: {sorted(required - set(df.columns))}")
delta = df["arrival_s"].diff().dropna()
span = max(float(df.arrival_s.max() - df.arrival_s.min()), 1e-9)
profile = {
    "requests": int(len(df)),
    "trace_duration_seconds": span,
    "average_arrival_rate_per_second": float(len(df) / span),
    "interarrival_seconds": {str(q): float(delta.quantile(q)) for q in [0.01, 0.05, 0.5, 0.95, 0.99]} if len(delta) else {},
    "input_tokens": {str(q): float(df.input_tokens.quantile(q)) for q in [0.0, 0.5, 0.9, 0.95, 0.99, 1.0]},
    "output_tokens": {str(q): float(df.output_tokens.quantile(q)) for q in [0.0, 0.5, 0.9, 0.95, 0.99, 1.0]},
    "requests_per_minute_peak_5min_window": float(df.set_index(pd.to_timedelta(df.arrival_s, unit="s")).resample("5min").size().max() / 5.0),
    "note": "Descriptive profile only. Use it to calibrate the arrival-load and latency/SLO scenarios; it is not an experimental result."
}
out = Path(args.output); out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(profile, indent=2), encoding="utf-8")
print(json.dumps(profile, indent=2))
print(f"Saved: {out}")
