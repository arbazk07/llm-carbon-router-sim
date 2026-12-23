from __future__ import annotations

import time
from datetime import timedelta
from typing import Any

import numpy as np
import pandas as pd
import numpy as np

from .data import carbon_at, carbon_at_actual_start
from .policies import Candidate, choose_region


POLICIES = [
    "round_robin", "latency_first", "queue_first", "carbon_first", "carbon_first_slo",
    "weighted_hybrid", "constrained_hybrid", "hybrid_no_carbon", "hybrid_no_queue",
    "hybrid_no_latency_guard", "hybrid_uniform_energy"
]


def _service_ms(input_tokens: float, output_tokens: float, region: dict[str, Any], jitter: float = 1.0) -> float:
    # Transparent proxy model. Calibrate these coefficients with measured serving data if available.
    return max(1.0, (input_tokens * region["prefill_ms_per_token"] +
                      output_tokens * region["decode_ms_per_token"]) * jitter)


def _energy_kwh(input_tokens: float, output_tokens: float, region: dict[str, Any], energy_model: str = "request") -> float:
    if energy_model == "uniform":
        return 0.0001
    e_in = input_tokens / 1000.0 * region["energy_kwh_per_1k_input_tokens"]
    e_out = output_tokens / 1000.0 * region["energy_kwh_per_1k_output_tokens"]
    return e_in + e_out


def simulate(requests: pd.DataFrame, carbon: pd.DataFrame, config: dict[str, Any], policy: str,
             stale_minutes: int = 0, load_factor: float = 1.0, seed: int = 7,
             energy_model: str = "request") -> pd.DataFrame:
    """Replay one trace through a set of parallel region workers using FCFS worker queues."""
    # Selected trace windows are separate episodes. Reset queues and policy state
    # per episode; otherwise overlapping local arrival clocks would mix windows.
    if "window_id" in requests and requests["window_id"].nunique(dropna=False) > 1:
        runs = [simulate(group.sort_values(["arrival_s", "request_id"], kind="stable"),
                         carbon, config, policy, stale_minutes, load_factor, seed, energy_model)
                for _, group in requests.groupby("window_id", sort=False, dropna=False)]
        out = pd.concat(runs, ignore_index=True)
        out.attrs["policy_decision_seconds"] = sum(r.attrs.get("policy_decision_seconds", 0.0) for r in runs)
        out.attrs["policy_decision_seconds_evaluation"] = sum(
            r.attrs.get("policy_decision_seconds_evaluation", 0.0) for r in runs
        )
        return out
    rng = np.random.default_rng(seed)
    regions = config["regions"]
    # Carbon CSVs from the API use grid-zone identifiers, while policy labels can
    # remain readable aliases. Map configured zone -> region alias when possible.
    carbon = carbon.copy()
    available_carbon_regions = set(carbon["region"].astype(str).unique())
    for region_cfg in regions:
        alias = str(region_cfg["region"])
        zone = str(region_cfg.get("zone", alias))
        if alias not in available_carbon_regions and zone in available_carbon_regions:
            carbon.loc[carbon["region"].astype(str) == zone, "region"] = alias
            available_carbon_regions.add(alias)
    names = [r["region"] for r in regions]
    if set(names) - set(carbon["region"].unique()):
        raise ValueError(f"Carbon data missing regions: {sorted(set(names) - set(carbon['region'].unique()))}")
    carbon_index = {}
    for name in names:
        part = carbon[carbon["region"] == name].sort_values("timestamp")
        carbon_index[name] = (
            pd.to_datetime(part["timestamp"], utc=True)
            .astype("datetime64[ns, UTC]").astype("int64").to_numpy(),
            part["carbon_gco2_per_kwh"].astype(float).to_numpy(),
        )

    def lookup_ci(region_name: str, when: pd.Timestamp, stale: int = 0) -> float:
        ts_array, val_array = carbon_index[region_name]
        cutoff_ns = (when - pd.Timedelta(minutes=stale)).value
        pos = int(np.searchsorted(ts_array, cutoff_ns, side="right") - 1)
        if pos < 0:
            raise ValueError(
                f"No carbon observation for region '{region_name}' exists at or before "
                f"{when - pd.Timedelta(minutes=stale)}; refusing future-data fallback. "
                "Extend the carbon series earlier than the workload decision time."
            )
        return float(val_array[pos])
    worker_available = {r["region"]: [0.0] * int(r["workers"]) for r in regions}
    region_map = {r["region"]: r for r in regions}
    records = []
    rr_index = 0
    if "timestamp_utc" in requests.columns and len(requests):
        first_timestamp = pd.to_datetime(requests["timestamp_utc"].iloc[0], utc=True)
        first_arrival_s = float(requests["arrival_s"].iloc[0])
        trace_origin = first_timestamp - pd.Timedelta(seconds=first_arrival_s)
    else:
        trace_origin = pd.Timestamp("2025-01-01T00:00:00Z")
    policy_time_total = 0.0
    policy_time_evaluation = 0.0
    if "timestamp_utc" in requests.columns and len(requests):
        source_timestamps = pd.to_datetime(requests["timestamp_utc"], format="mixed", utc=True).array
        request_iterator = zip(requests.itertuples(index=False), source_timestamps)
    else:
        request_iterator = ((req, None) for req in requests.itertuples(index=False))
    for req, source_timestamp in request_iterator:
        req_s = float(req.arrival_s) / max(load_factor, 1e-9)
        # Load stress compresses request arrivals, but exogenous carbon is looked
        # up at each request's original trace timestamp to preserve trace alignment.
        if source_timestamp is not None:
            req_ts = source_timestamp
        else:
            req_ts = trace_origin + pd.Timedelta(seconds=req_s)
        is_evaluation = bool(getattr(req, "evaluation", True))
        start_decision = time.perf_counter()
        candidates: list[Candidate] = []
        input_tokens = float(req.input_tokens)
        output_tokens = float(req.output_tokens)
        for region in regions:
            name = region["region"]
            availability = worker_available[name]
            next_worker = min(range(len(availability)), key=lambda i: availability[i])
            start_s = max(req_s, availability[next_worker])
            wait_ms = max(0.0, (start_s - req_s) * 1000.0)
            # Small deterministic service variation avoids unrealistically identical completion times.
            jitter = float(rng.lognormal(mean=0.0, sigma=0.04))
            service_ms = _service_ms(input_tokens, output_tokens, region, jitter)
            predicted_latency = float(region["rtt_ms"]) + wait_ms + service_ms
            energy = _energy_kwh(input_tokens, output_tokens, region, energy_model)
            observed_ci = lookup_ci(name, req_ts, stale_minutes)
            estimated_co2 = energy * observed_ci
            busy_workers = sum(1 for x in availability if x > req_s)
            queue_pressure = min(1.0, (busy_workers / max(1, len(availability))) + wait_ms / max(1.0, wait_ms + service_ms))
            max_wait = float(region.get("max_predicted_wait_ms", float("inf")))
            feasible_capacity = wait_ms <= max_wait
            candidates.append(Candidate(name, predicted_latency, wait_ms, queue_pressure,
                                        energy, observed_ci, estimated_co2,
                                        predicted_latency <= float(config.get("slo_ms", 2500)), feasible_capacity))
        chosen = choose_region(policy, candidates, config.get("weights", {}), rr_index, energy_model)
        decision_seconds = time.perf_counter() - start_decision
        policy_time_total += decision_seconds
        if is_evaluation:
            policy_time_evaluation += decision_seconds
        rr_index += 1

        region = region_map[chosen.region]
        availability = worker_available[chosen.region]
        worker_idx = min(range(len(availability)), key=lambda i: availability[i])
        actual_start_s = max(req_s, availability[worker_idx])
        # Reuse predicted sampled service time to keep the selected candidate's estimate and realization aligned.
        actual_service_ms = max(1.0, chosen.predicted_latency_ms - float(region["rtt_ms"]) - chosen.wait_ms)
        completion_s = actual_start_s + actual_service_ms / 1000.0
        availability[worker_idx] = completion_s
        start_ts = req_ts + pd.Timedelta(seconds=actual_start_s - req_s)
        actual_ci = lookup_ci(chosen.region, start_ts, 0)
        energy = _energy_kwh(input_tokens, output_tokens, region, energy_model)
        actual_co2_g = energy * actual_ci
        response_ms = float(region["rtt_ms"]) + (completion_s - req_s) * 1000.0
        slo_ms = float(getattr(req, "slo_ms", config.get("slo_ms", 2500)))
        window_id = str(getattr(req, "window_id", "full_trace"))
        default_warmup = 60.0 if window_id != "full_trace" else 0.0
        default_evaluation = 30.0 if window_id != "full_trace" else 0.0
        records.append({
            "request_id": getattr(req, "request_id", len(records)),
            "timestamp_utc": req_ts.isoformat(),
            "window_id": window_id,
            "window_warmup_seconds": float(getattr(req, "window_warmup_seconds", default_warmup)),
            "window_evaluation_seconds": float(getattr(req, "window_evaluation_seconds", default_evaluation)),
            "workload_regime": str(getattr(req, "workload_regime", "unlabeled")),
            "evaluation": is_evaluation,
            "policy": policy,
            "stale_minutes": stale_minutes,
            "load_factor": load_factor,
            "region": chosen.region,
            "arrival_s": req_s,
            "input_tokens": int(req.input_tokens),
            "output_tokens": int(req.output_tokens),
            "predicted_latency_ms": chosen.predicted_latency_ms,
            "rtt_ms": float(region["rtt_ms"]),
            "wait_ms": chosen.wait_ms,
            "queue_pressure": chosen.queue_pressure,
            "service_ms": actual_service_ms,
            "response_latency_ms": response_ms,
            "slo_ms": slo_ms,
            "slo_violation": response_ms > slo_ms,
            "observed_carbon_gco2_per_kwh": chosen.observed_carbon,
            "actual_carbon_gco2_per_kwh": actual_ci,
            "energy_kwh_estimate": energy,
            "estimated_operational_co2_g": actual_co2_g,
            "feasible_slo_at_decision": chosen.feasible_slo,
            "decision": "fallback" if not chosen.feasible_slo or not chosen.feasible_capacity else "feasible",
            "completion_s": completion_s,
        })
    out = pd.DataFrame(records)
    out.attrs["policy_decision_seconds"] = policy_time_total
    out.attrs["policy_decision_seconds_evaluation"] = policy_time_evaluation
    return out
