from __future__ import annotations

import numpy as np
import pandas as pd


def summarize(run: pd.DataFrame) -> dict:
    if "evaluation" in run.columns:
        run = run[run["evaluation"].astype(bool)]
    if run.empty:
        return {"requests": 0}
    lat = run["response_latency_ms"].to_numpy(dtype=float)
    out_tokens = float(run["output_tokens"].sum())
    carbon = float(run["estimated_operational_co2_g"].sum())
    energy = float(run["energy_kwh_estimate"].sum())
    is_windowed = "window_id" in run and not run["window_id"].eq("full_trace").all()
    if is_windowed:
        def episode_duration(part):
            warmup = float(part["window_warmup_seconds"].iloc[0]) if "window_warmup_seconds" in part else 60.0
            load = float(part["load_factor"].iloc[0])
            evaluation_start_s = warmup / max(load, 1e-9)
            return max(float(part["completion_s"].max() - evaluation_start_s), 0.0)
        spans = run.groupby("window_id", dropna=False).apply(episode_duration, include_groups=False)
        duration = max(float(spans.sum()), 1e-9)
    else:
        duration = max(float(run["completion_s"].max() - run["arrival_s"].min()), 1e-9)
    n = len(run)
    good = int((~run["slo_violation"]).sum())
    return {
        "policy": str(run["policy"].iloc[0]),
        "stale_minutes": int(run["stale_minutes"].iloc[0]),
        "load_factor": float(run["load_factor"].iloc[0]),
        "requests": n,
        "total_operational_co2_g": carbon,
        "co2_g_per_request": carbon / n,
        "co2_g_per_1000_output_tokens": carbon * 1000.0 / max(out_tokens, 1.0),
        "total_operational_energy_kwh": energy,
        "energy_kwh_per_request": energy / n,
        "mean_latency_ms": float(np.mean(lat)),
        "p50_latency_ms": float(np.percentile(lat, 50)),
        "p95_latency_ms": float(np.percentile(lat, 95)),
        "p99_latency_ms": float(np.percentile(lat, 99)),
        # Response latency is RTT + queue wait + service time; this recovers
        # network RTT even for archived runs created before explicit rtt_ms output.
        "mean_rtt_ms": float((run["response_latency_ms"] - run["wait_ms"] - run["service_ms"]).mean()),
        "mean_service_ms": float(run["service_ms"].mean()),
        "slo_violation_rate": float(run["slo_violation"].mean()),
        "throughput_requests_per_second": n / duration,
        "goodput_requests_per_second": good / duration,
        "mean_queue_wait_ms": float(run["wait_ms"].mean()),
        "p95_queue_wait_ms": float(np.percentile(run["wait_ms"].to_numpy(dtype=float), 95)),
        "max_queue_wait_ms": float(run["wait_ms"].max()),
        "fallback_rate": float((run["decision"] == "fallback").mean()),
        "decision_overhead_ms_per_request": 1000.0 * float(
            run.attrs.get("policy_decision_seconds_evaluation", run.attrs.get("policy_decision_seconds", 0.0))
        ) / n,
    }
