"""Chunked schema, quality, chronology, and workload profiling for Azure LLM traces."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--input", required=True, help="Raw Azure trace CSV")
parser.add_argument("--output", default="results/azure_trace_quality.json")
parser.add_argument("--chunksize", type=int, default=500_000)
args = parser.parse_args()

source = Path(args.input)
header = pd.read_csv(source, nrows=0).columns.tolist()
required = {"TIMESTAMP", "ContextTokens", "GeneratedTokens"}
if not required.issubset(header):
    raise SystemExit(f"Missing required columns {sorted(required - set(header))}; found {header}")

raw_rows = 0
invalid_timestamp = 0
invalid_token_rows = 0
negative_token_rows = 0
nonintegral_token_rows = 0
zero_input = 0
zero_output = 0
backward_transitions = 0
duplicate_timestamps = 0
exact_duplicate_rows = 0
previous_timestamp = None
previous_key = None
first_timestamp = None
last_timestamp = None
token_arrays = {"input": [], "output": []}
interarrival_arrays = []
five_minute_counts: dict[str, int] = {}
daily_counts: dict[str, int] = {}

for chunk in pd.read_csv(source, usecols=list(required), chunksize=args.chunksize):
    raw_rows += len(chunk)
    timestamps = pd.to_datetime(chunk["TIMESTAMP"], format="mixed", utc=True, errors="coerce")
    inputs = pd.to_numeric(chunk["ContextTokens"], errors="coerce")
    outputs = pd.to_numeric(chunk["GeneratedTokens"], errors="coerce")
    timestamp_ok = timestamps.notna()
    numeric_ok = inputs.notna() & outputs.notna()
    invalid_timestamp += int((~timestamp_ok).sum())
    invalid_token_rows += int((timestamp_ok & ~numeric_ok).sum())
    numeric_valid = timestamp_ok & numeric_ok
    negative = numeric_valid & ((inputs < 0) | (outputs < 0))
    negative_token_rows += int(negative.sum())
    valid = numeric_valid & ~negative
    fractional = valid & ((inputs % 1 != 0) | (outputs % 1 != 0))
    nonintegral_token_rows += int(fractional.sum())
    zero_input += int((valid & (inputs == 0)).sum())
    zero_output += int((valid & (outputs == 0)).sum())

    valid_times = timestamps.loc[valid].reset_index(drop=True)
    valid_inputs = inputs.loc[valid].reset_index(drop=True)
    valid_outputs = outputs.loc[valid].reset_index(drop=True)
    if valid_times.empty:
        continue

    if first_timestamp is None:
        first_timestamp = valid_times.iloc[0]
    diffs = valid_times.diff().dt.total_seconds()
    if previous_timestamp is not None:
        first_delta = (valid_times.iloc[0] - previous_timestamp).total_seconds()
        if first_delta < 0:
            backward_transitions += 1
        interarrival_arrays.append(np.array([first_delta], dtype=np.float64))
        if first_delta == 0:
            duplicate_timestamps += 1
    backward_transitions += int((diffs.dropna() < 0).sum())
    duplicate_timestamps += int((diffs.dropna() == 0).sum())
    interarrival_arrays.append(diffs.dropna().to_numpy(dtype=np.float64))

    chunk_keys = pd.DataFrame({
        "timestamp": valid_times,
        "input": valid_inputs,
        "output": valid_outputs,
    })
    exact_duplicate_rows += int(chunk_keys.duplicated().sum())
    first_key = (valid_times.iloc[0].value, valid_inputs.iloc[0], valid_outputs.iloc[0])
    if previous_key == first_key:
        exact_duplicate_rows += 1
    previous_key = (valid_times.iloc[-1].value, valid_inputs.iloc[-1], valid_outputs.iloc[-1])
    previous_timestamp = valid_times.iloc[-1]
    last_timestamp = valid_times.iloc[-1]

    token_arrays["input"].append(valid_inputs.to_numpy(dtype=np.float64))
    token_arrays["output"].append(valid_outputs.to_numpy(dtype=np.float64))
    buckets = valid_times.dt.floor("5min").value_counts()
    for bucket, count in buckets.items():
        key = bucket.isoformat()
        five_minute_counts[key] = five_minute_counts.get(key, 0) + int(count)
    days = valid_times.dt.floor("D").value_counts()
    for day, count in days.items():
        key = day.isoformat()
        daily_counts[key] = daily_counts.get(key, 0) + int(count)


def quantiles(values: np.ndarray, qs: list[float]) -> dict[str, float]:
    if values.size == 0:
        return {}
    return {str(q): float(np.quantile(values, q)) for q in qs}


inputs_all = np.concatenate(token_arrays["input"]) if token_arrays["input"] else np.array([])
outputs_all = np.concatenate(token_arrays["output"]) if token_arrays["output"] else np.array([])
interarrivals = np.concatenate(interarrival_arrays) if interarrival_arrays else np.array([])
five_minute_values = np.array(list(five_minute_counts.values()), dtype=np.int64)
valid_rows = int(inputs_all.size)
daily_bucket_profiles = {}
for day in sorted({key[:10] for key in five_minute_counts}):
    pairs = [(key, value) for key, value in five_minute_counts.items() if key.startswith(day)]
    median_count = float(np.median([value for _, value in pairs]))
    typical_bucket, typical_count = min(pairs, key=lambda item: (abs(item[1] - median_count), item[0]))
    daily_bucket_profiles[day] = {
        "bucket_count": len(pairs),
        "median_requests_per_five_minutes": median_count,
        "typical_bucket_utc": typical_bucket,
        "typical_bucket_requests": typical_count,
        "peak_bucket_utc": max(pairs, key=lambda item: item[1])[0],
        "peak_bucket_requests": max(value for _, value in pairs),
    }
profile = {
    "source_file": str(source),
    "columns": header,
    "raw_rows": raw_rows,
    "valid_rows": valid_rows,
    "invalid_timestamp_rows": invalid_timestamp,
    "invalid_token_rows_among_valid_timestamps": invalid_token_rows,
    "negative_token_rows_among_numeric_timestamp_rows": negative_token_rows,
    "nonintegral_token_rows": nonintegral_token_rows,
    "zero_input_token_rows": zero_input,
    "zero_output_token_rows": zero_output,
    "backward_timestamp_transitions": backward_transitions,
    "duplicate_timestamp_transitions": duplicate_timestamps,
    "exact_duplicate_rows_in_time_order": exact_duplicate_rows,
    "first_valid_timestamp_utc": first_timestamp.isoformat() if first_timestamp is not None else None,
    "last_valid_timestamp_utc": last_timestamp.isoformat() if last_timestamp is not None else None,
    "trace_duration_seconds": (last_timestamp - first_timestamp).total_seconds() if first_timestamp is not None else None,
    "input_token_quantiles": quantiles(inputs_all, [0, .5, .9, .95, .99, 1]),
    "output_token_quantiles": quantiles(outputs_all, [0, .5, .9, .95, .99, 1]),
    "input_tokens_mean": float(inputs_all.mean()) if inputs_all.size else None,
    "output_tokens_mean": float(outputs_all.mean()) if outputs_all.size else None,
    "interarrival_seconds_quantiles": quantiles(interarrivals, [.01, .05, .5, .95, .99]),
    "peak_requests_per_five_minutes": max(five_minute_counts.values(), default=0),
    "peak_five_minute_bucket_utc": max(five_minute_counts, key=five_minute_counts.get) if five_minute_counts else None,
    "requests_per_five_minutes_quantiles": quantiles(five_minute_values.astype(np.float64), [0, .5, .9, .95, .99, 1]),
    "requests_per_day": daily_counts,
    "peak_five_minute_bucket_by_day": {
        day: {"bucket_utc": bucket, "requests": count}
        for day in sorted({key[:10] for key in five_minute_counts})
        for bucket, count in [max(
            ((key, value) for key, value in five_minute_counts.items() if key.startswith(day)),
            key=lambda item: item[1],
        )]
    },
    "typical_and_peak_five_minute_buckets_by_day": daily_bucket_profiles,
    "filtering_applied": False,
    "note": "Inspection only; no rows were filtered or written to a processed file.",
}
output = Path(args.output)
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(profile, indent=2), encoding="utf-8")
print(json.dumps(profile, indent=2))
print(f"Saved inspection report: {output}")
