from __future__ import annotations

import pandas as pd


def electricity_maps_rows(payload: dict, requested_zone: str) -> list[dict]:
    """Normalize documented Electricity Maps v4 past-range response rows."""
    series = payload.get("data")
    if not isinstance(series, list):
        # Keep compatibility with older API response shapes, but prefer v4's data array.
        series = payload.get("history")
    if not isinstance(series, list):
        raise ValueError("Electricity Maps response must contain a list in 'data'.")

    rows = []
    for item in series:
        timestamp = item.get("datetime")
        value = item.get("carbonIntensity")
        if timestamp is None or value is None:
            continue
        rows.append({
            "timestamp": pd.to_datetime(timestamp, utc=True, errors="raise").isoformat(),
            "region": str(item.get("zone") or requested_zone),
            "carbon_gco2_per_kwh": float(value),
            "emission_factor_type": item.get("emissionFactorType"),
            "flow_traced": item.get("flowTraced"),
            "is_estimated": item.get("isEstimated"),
            "temporal_granularity": item.get("temporalGranularity") or payload.get("temporalGranularity"),
        })
    return rows
