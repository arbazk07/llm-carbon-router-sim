"""Download historical regional carbon intensity from Electricity Maps API v4.
Requires an API token. 15-minute past-range queries are limited to 3 days per call;
this script chunks the requested interval accordingly.
"""
import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
import requests
import pandas as pd
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from router_sim.carbon_sources import electricity_maps_rows

API = "https://api.electricitymaps.com/v4/carbon-intensity/past-range"

parser = argparse.ArgumentParser()
parser.add_argument("--zones", nargs="+", required=True, help="Electricity Maps zone keys")
parser.add_argument("--start", required=True, help="UTC start ISO-8601, e.g. 2024-05-10T00:00:00Z")
parser.add_argument("--end", required=True, help="UTC end ISO-8601")
parser.add_argument("--granularity", choices=["5_minutes", "15_minutes", "hourly"], default="15_minutes")
parser.add_argument("--emission-factor-type", choices=["direct", "lifecycle"], default="direct",
                    help="Electricity Maps factor; direct matches the evaluation operational-emissions boundary")
parser.add_argument("--output", default="data/carbon.csv")
args = parser.parse_args()

token = os.getenv("ELECTRICITY_MAPS_TOKEN")
if not token:
    # Optional project-local secret file; .env is ignored by Git. Parse only the
    # needed variable and never print its value.
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition("=")
            if separator and key.strip() == "ELECTRICITY_MAPS_TOKEN":
                token = value.strip().strip("\"'")
                break
if not token:
    raise SystemExit("Set ELECTRICITY_MAPS_TOKEN in the environment or ignored project .env file. Do not paste API keys into source code or chat.")

start = pd.to_datetime(args.start, utc=True)
end = pd.to_datetime(args.end, utc=True)
if start >= end:
    raise SystemExit("--start must be earlier than --end")
max_days = 3 if args.granularity in {"5_minutes", "15_minutes"} else 10
all_rows = []
for zone in args.zones:
    cursor = start
    while cursor < end:
        chunk_end = min(cursor + pd.Timedelta(days=max_days), end)
        response = requests.get(API, headers={"auth-token": token}, params={
            "zone": zone,
            "start": cursor.isoformat().replace("+00:00", "Z"),
            "end": chunk_end.isoformat().replace("+00:00", "Z"),
            "temporalGranularity": args.granularity,
            "emissionFactorType": args.emission_factor_type,
            "flowTraced": "true",
        }, timeout=60)
        response.raise_for_status()
        payload = response.json()
        all_rows.extend(electricity_maps_rows(payload, zone))
        cursor = chunk_end
        time.sleep(0.15)

if not all_rows:
    raise SystemExit("No carbon records returned. Check zone coverage, token permissions, and date range.")
out = pd.DataFrame(all_rows).drop_duplicates(["timestamp", "region"]).sort_values(["region", "timestamp"])
output_path = Path(args.output)
output_path.parent.mkdir(parents=True, exist_ok=True)
out.to_csv(output_path, index=False)
manifest = {
    "provider": "Electricity Maps",
    "endpoint": API,
    "api_version": "v4",
    "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
    "zones": list(args.zones),
    "requested_start_utc": start.isoformat(),
    "requested_end_utc": end.isoformat(),
    "temporal_granularity": args.granularity,
    "emission_factor_type": args.emission_factor_type,
    "flow_traced": True,
    "row_count": int(len(out)),
    "output_file": str(output_path),
    "notes": "Verify returned per-row factor, flow-tracing, estimation flags, and API/account terms before research use.",
}
manifest_path = output_path.with_suffix(output_path.suffix + ".manifest.json")
manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
print(f"Saved {len(out):,} carbon records -> {output_path}")
print(f"Saved provenance manifest -> {manifest_path}")
