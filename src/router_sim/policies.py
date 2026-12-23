from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class Candidate:
    region: str
    predicted_latency_ms: float
    wait_ms: float
    queue_pressure: float
    estimated_energy_kwh: float
    observed_carbon: float
    estimated_co2_g: float
    feasible_slo: bool
    feasible_capacity: bool


def _minmax(values: list[float]) -> list[float]:
    lo, hi = min(values), max(values)
    if hi - lo < 1e-12:
        return [0.0 for _ in values]
    return [(v - lo) / (hi - lo) for v in values]


def choose_region(policy: str, candidates: list[Candidate], weights: dict[str, float], rr_index: int = 0,
                  energy_model: str = "request") -> Candidate:
    if not candidates:
        raise ValueError("No region candidates supplied.")
    if policy == "round_robin":
        return candidates[rr_index % len(candidates)]
    if policy == "latency_first":
        return min(candidates, key=lambda c: c.predicted_latency_ms)
    if policy == "queue_first":
        return min(candidates, key=lambda c: (c.wait_ms, c.queue_pressure, c.predicted_latency_ms))
    if policy == "carbon_first":
        return min(candidates, key=lambda c: c.estimated_co2_g)
    if policy == "carbon_first_slo":
        feasible = [c for c in candidates if c.feasible_slo and c.feasible_capacity]
        pool = feasible or candidates
        return min(pool, key=lambda c: c.estimated_co2_g)
    if policy in {"weighted_hybrid", "constrained_hybrid", "hybrid_no_carbon", "hybrid_no_queue", "hybrid_no_latency_guard", "hybrid_uniform_energy"}:
        pool = candidates
        if policy == "constrained_hybrid":
            feasible = [c for c in candidates if c.feasible_slo and c.feasible_capacity]
            if not feasible:
                # Preserve availability, but use the documented least-latency
                # fallback when every region violates the committed filters.
                return min(candidates, key=lambda c: c.predicted_latency_ms)
            pool = feasible
        wc = weights.get("carbon", 0.5)
        wl = weights.get("latency", 0.3)
        wq = weights.get("queue", 0.2)
        if policy in {"hybrid_no_carbon"}:
            wc = 0.0
        if policy in {"hybrid_no_queue"}:
            wq = 0.0
        if policy == "hybrid_no_latency_guard":
            # Same score as the constrained hybrid, but no feasibility filter.
            pass
        if energy_model == "uniform" or policy == "hybrid_uniform_energy":
            carbon_values = [c.observed_carbon for c in pool]
        else:
            carbon_values = [c.estimated_co2_g for c in pool]
        c_norm = _minmax(carbon_values)
        l_norm = _minmax([c.predicted_latency_ms for c in pool])
        q_norm = _minmax([c.queue_pressure for c in pool])
        total_w = wc + wl + wq
        if total_w <= 0:
            return min(pool, key=lambda c: c.predicted_latency_ms)
        scores = [(wc * c_norm[i] + wl * l_norm[i] + wq * q_norm[i]) / total_w for i in range(len(pool))]
        return pool[min(range(len(pool)), key=lambda i: scores[i])]
    raise ValueError(f"Unknown policy: {policy}")
