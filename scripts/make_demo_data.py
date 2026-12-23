"""Generate clearly synthetic data for a smoke test only. Do not report these as real results."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

parser = argparse.ArgumentParser()
parser.add_argument("--requests", type=int, default=2500)
parser.add_argument("--days", type=int, default=2)
parser.add_argument("--output", default="data/demo")
args = parser.parse_args()

out = Path(args.output); out.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(2026)
# Bursty on/off arrival process: busy and quiet windows alternate.
t = 0.0
arrivals = []
while len(arrivals) < args.requests:
    window = int(t // 1800) % 4
    rate = 1.8 if window in (0, 1) else 0.55  # requests/second; deliberately synthetic
    t += rng.exponential(1.0 / rate)
    arrivals.append(t)
arrivals = np.array(arrivals)
arrivals -= arrivals[0]
inputs = np.clip(rng.lognormal(mean=np.log(850), sigma=0.8, size=args.requests), 32, 12000).astype(int)
outputs = np.clip(rng.lognormal(mean=np.log(240), sigma=0.75, size=args.requests), 16, 3000).astype(int)
base = pd.Timestamp("2025-01-01T00:00:00Z")
req = pd.DataFrame({
    "request_id": np.arange(args.requests),
    "arrival_s": arrivals,
    "input_tokens": inputs,
    "output_tokens": outputs,
    "timestamp_utc": [(base + pd.Timedelta(seconds=float(s))).isoformat() for s in arrivals],
})
req.to_csv(out / "requests_demo_SYNTHETIC.csv", index=False)

regions = ["region_alpha", "region_beta", "region_gamma"]
carbon = []
carbon_start = base - pd.Timedelta(minutes=180)
for i in range(args.days * 24 * 4 + 12):
    ts = carbon_start + pd.Timedelta(minutes=15 * i)
    hour = ts.hour + ts.minute / 60.0
    day_phase = 2 * np.pi * (hour / 24.0)
    vals = [245 + 65 * np.sin(day_phase - 1.0) + 15 * np.sin(i / 13),
            155 + 45 * np.sin(day_phase + 0.8) + 18 * np.cos(i / 11),
            330 + 55 * np.cos(day_phase - 0.2) + 12 * np.sin(i / 17)]
    for region, val in zip(regions, vals):
        carbon.append({"timestamp": ts.isoformat(), "region": region, "carbon_gco2_per_kwh": max(20, val)})
pd.DataFrame(carbon).to_csv(out / "carbon_demo_SYNTHETIC.csv", index=False)
print(f"Created {len(req):,} synthetic requests and {len(carbon):,} synthetic carbon rows in {out}")
print("IMPORTANT: Synthetic smoke-test data only. Do not report these outputs as empirical research results.")
