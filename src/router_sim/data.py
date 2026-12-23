from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


REQUEST_REQUIRED = {"arrival_s", "input_tokens", "output_tokens"}
CARBON_REQUIRED = {"timestamp", "region", "carbon_gco2_per_kwh"}


def load_config(path: str | Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    if not cfg.get("regions"):
        raise ValueError("Config must contain at least one region.")
    return cfg


def load_requests(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = REQUEST_REQUIRED - set(df.columns)
    if missing:
        raise ValueError(f"Request file is missing columns: {sorted(missing)}")
    df = df.copy()
    for col in ["arrival_s", "input_tokens", "output_tokens"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["arrival_s", "input_tokens", "output_tokens"])
    df = df[(df["arrival_s"] >= 0) & (df["input_tokens"] >= 0) & (df["output_tokens"] >= 0)]
    df["input_tokens"] = df["input_tokens"].astype(int)
    df["output_tokens"] = df["output_tokens"].astype(int)
    if "request_id" not in df.columns:
        df["request_id"] = range(len(df))
    return df.sort_values(["arrival_s", "request_id"], kind="stable").reset_index(drop=True)


def load_carbon(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = CARBON_REQUIRED - set(df.columns)
    if missing:
        raise ValueError(f"Carbon file is missing columns: {sorted(missing)}")
    df = df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
    df["carbon_gco2_per_kwh"] = pd.to_numeric(df["carbon_gco2_per_kwh"], errors="coerce")
    df = df.dropna(subset=["timestamp", "carbon_gco2_per_kwh", "region"])
    df = df[df["carbon_gco2_per_kwh"] >= 0]
    return df.sort_values(["region", "timestamp"]).reset_index(drop=True)


def carbon_at(carbon: pd.DataFrame, region: str, timestamp: pd.Timestamp, stale_minutes: int = 0) -> float:
    """Return latest known carbon intensity no later than timestamp - staleness."""
    cut = timestamp - pd.Timedelta(minutes=stale_minutes)
    rows = carbon[(carbon["region"] == region) & (carbon["timestamp"] <= cut)]
    if rows.empty:
        if not (carbon["region"] == region).any():
            raise ValueError(f"No carbon data found for region '{region}'.")
        raise ValueError(
            f"No carbon observation for region '{region}' exists at or before "
            f"the decision cutoff {cut.isoformat()}; refusing future-data fallback."
        )
    return float(rows.iloc[-1]["carbon_gco2_per_kwh"])


def carbon_at_actual_start(carbon: pd.DataFrame, region: str, timestamp: pd.Timestamp) -> float:
    """Realized carbon signal at execution start (not the possibly stale observation used by the policy)."""
    return carbon_at(carbon, region, timestamp, stale_minutes=0)


def load_azure_trace(raw_path: str | Path, output_path: str | Path, max_requests: int | None = None) -> int:
    """Convert Microsoft's Azure LLM trace columns to the simulator's standard request CSV."""
    p = Path(raw_path)
    if p.suffix.lower() == ".parquet":
        raw = pd.read_parquet(p)
    else:
        raw = pd.read_csv(p)
    aliases = {c.lower(): c for c in raw.columns}
    def find(*names: str) -> str:
        for name in names:
            if name.lower() in aliases:
                return aliases[name.lower()]
        raise ValueError(f"Could not find any of these columns in trace: {names}. Found: {list(raw.columns)}")
    timestamp_col = find("TIMESTAMP", "timestamp", "invocation_time")
    input_col = find("ContextTokens", "context_tokens", "input_tokens")
    output_col = find("GeneratedTokens", "generated_tokens", "output_tokens")
    # Azure timestamp fields are normally parseable date strings. If an export stores
    # numeric Unix time, infer the unit from its magnitude instead of treating it as ns.
    ts_raw = raw[timestamp_col]
    if pd.api.types.is_numeric_dtype(ts_raw):
        finite = pd.to_numeric(ts_raw, errors="coerce").dropna()
        magnitude = float(finite.abs().median()) if not finite.empty else 0.0
        unit = "ns" if magnitude >= 1e17 else "us" if magnitude >= 1e14 else "ms" if magnitude >= 1e11 else "s"
        raw[timestamp_col] = pd.to_datetime(ts_raw, unit=unit, utc=True, errors="coerce")
    else:
        raw[timestamp_col] = pd.to_datetime(ts_raw, utc=True, errors="coerce")
    raw[input_col] = pd.to_numeric(raw[input_col], errors="coerce")
    raw[output_col] = pd.to_numeric(raw[output_col], errors="coerce")
    raw = raw.dropna(subset=[timestamp_col, input_col, output_col])
    raw = raw[(raw[input_col] >= 0) & (raw[output_col] >= 0)].sort_values(timestamp_col)
    if max_requests:
        raw = raw.head(max_requests)
    if raw.empty:
        raise ValueError("No valid requests remain after preprocessing.")
    t0 = raw[timestamp_col].iloc[0]
    result = pd.DataFrame({
        "request_id": range(len(raw)),
        "arrival_s": (raw[timestamp_col] - t0).dt.total_seconds().astype(float),
        "input_tokens": raw[input_col].astype(int),
        "output_tokens": raw[output_col].astype(int),
        "timestamp_utc": raw[timestamp_col].astype(str),
    })
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(out, index=False)
    return len(result)
