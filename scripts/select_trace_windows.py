"""Extract daily typical-load and peak-load chronological windows for calibration/evaluation."""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--requests", required=True, help="Canonical processed Azure request CSV")
parser.add_argument("--profile", default="results/azure_trace_quality.json")
parser.add_argument("--calibration-through", default="2024-05-15", help="Last UTC date assigned to calibration")
parser.add_argument("--warmup-seconds", type=int, default=60)
parser.add_argument("--evaluation-seconds", type=int, default=30)
parser.add_argument("--calibration-output", default="data/interim/requests_calibration_windows.csv")
parser.add_argument("--evaluation-output", default="data/processed/requests_evaluation_windows.csv")
parser.add_argument("--manifest", default="results/selected_windows_manifest.json")
parser.add_argument("--chunksize", type=int, default=500_000)
args = parser.parse_args()

profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))
calibration_through = pd.Timestamp(args.calibration_through, tz="UTC")
windows = []
for day, daily in sorted(profile["typical_and_peak_five_minute_buckets_by_day"].items()):
    date = pd.Timestamp(day, tz="UTC")
    split = "calibration" if date <= calibration_through else "evaluation"
    for regime, key in [("typical", "typical_bucket_utc"), ("peak", "peak_bucket_utc")]:
        start = pd.to_datetime(daily[key], utc=True)
        windows.append({
            "window_id": f"{date:%Y%m%d}_{regime}",
            "date_utc": f"{date:%Y-%m-%d}",
            "split": split,
            "workload_regime": regime,
            "start_utc": start.isoformat(),
            "warmup_start_utc": (start - pd.Timedelta(seconds=args.warmup_seconds)).isoformat(),
            "end_utc": (start + pd.Timedelta(seconds=args.evaluation_seconds)).isoformat(),
            "warmup_seconds": args.warmup_seconds,
            "evaluation_seconds": args.evaluation_seconds,
            "matched_rows": 0,
            "evaluation_rows": 0,
        })

outputs = {
    "calibration": Path(args.calibration_output),
    "evaluation": Path(args.evaluation_output),
}
for path in outputs.values():
    if path.exists():
        raise SystemExit(f"Refusing to overwrite existing window sample: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")
written_rows = {"calibration": 0, "evaluation": 0}
first_write = {"calibration": True, "evaluation": True}

for chunk in pd.read_csv(args.requests, chunksize=args.chunksize):
    timestamps = pd.to_datetime(chunk["timestamp_utc"], format="mixed", utc=True)
    for window in windows:
        start = pd.to_datetime(window["start_utc"], utc=True)
        warmup_start = pd.to_datetime(window["warmup_start_utc"], utc=True)
        end = pd.to_datetime(window["end_utc"], utc=True)
        mask = (timestamps >= warmup_start) & (timestamps < end)
        if not mask.any():
            continue
        selected = chunk.loc[mask].copy()
        selected["window_id"] = window["window_id"]
        selected["workload_regime"] = window["workload_regime"]
        selected["split"] = window["split"]
        selected["evaluation"] = (timestamps.loc[mask] >= start).to_numpy()
        selected["window_warmup_seconds"] = window["warmup_seconds"]
        selected["window_evaluation_seconds"] = window["evaluation_seconds"]
        # Each sampled window is replayed independently, beginning at t=0 with
        # its warmup requests. Keep timestamp_utc unchanged for carbon alignment.
        selected["arrival_s"] = (timestamps.loc[mask] - warmup_start).dt.total_seconds().to_numpy()
        window["matched_rows"] += len(selected)
        window["evaluation_rows"] += int(selected["evaluation"].sum())
        split = window["split"]
        selected.to_csv(outputs[split], mode="a", index=False, header=first_write[split])
        first_write[split] = False
        written_rows[split] += len(selected)

if not windows or any(w["matched_rows"] == 0 for w in windows):
    for path in outputs.values():
        path.unlink(missing_ok=True)
    raise SystemExit("One or more planned windows contained no requests; no valid sample was produced.")

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()

manifest = {
    "source_requests": args.requests,
    "source_profile": args.profile,
    "split_rule": f"UTC dates through {args.calibration_through} for calibration; later dates for held-out evaluation",
    "window_rule": "For each day, choose the 5-minute bucket closest to that day's median request count (typical) and its maximum-count bucket (peak). Keep 60 seconds before each bucket start as warmup and evaluate the first 30 seconds from bucket start.",
    "warmup_rows_are_excluded_from_summary_metrics": True,
    "load_stress_preserves_each_request_source_timestamp": True,
    "windows": windows,
    "outputs": {
        split: {"path": str(path), "rows": written_rows[split], "sha256": sha256(path)}
        for split, path in outputs.items()
    },
    "evaluation_request_rows": {
        split: sum(w["evaluation_rows"] for w in windows if w["split"] == split)
        for split in outputs
    },
}
manifest_path = Path(args.manifest)
manifest_path.parent.mkdir(parents=True, exist_ok=True)
manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
print(json.dumps(manifest, indent=2))
