from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd


REQUIRED_AZURE_COLUMNS = {"TIMESTAMP", "ContextTokens", "GeneratedTokens"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def preprocess_azure_trace(
    input_path: str | Path,
    output_path: str | Path,
    audit_path: str | Path,
    chunksize: int = 500_000,
) -> dict:
    """Stream a raw Azure LLM CSV into chronological canonical request CSV."""
    source = Path(input_path)
    output = Path(output_path)
    audit_file = Path(audit_path)
    header = pd.read_csv(source, nrows=0).columns.tolist()
    missing = REQUIRED_AZURE_COLUMNS - set(header)
    if missing:
        raise ValueError(f"Azure trace is missing columns: {sorted(missing)}")
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite processed data: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    audit_file.parent.mkdir(parents=True, exist_ok=True)

    counts = {
        "raw_rows": 0,
        "invalid_timestamp_rows": 0,
        "invalid_token_rows_among_valid_timestamps": 0,
        "negative_token_rows": 0,
        "nonintegral_token_rows": 0,
        "processed_rows": 0,
    }
    first_time = None
    last_time = None
    first_output = True
    with output.open("w", encoding="utf-8", newline="") as stream:
        for chunk in pd.read_csv(source, usecols=list(REQUIRED_AZURE_COLUMNS), chunksize=chunksize):
            counts["raw_rows"] += len(chunk)
            times = pd.to_datetime(chunk["TIMESTAMP"], format="mixed", utc=True, errors="coerce")
            input_tokens = pd.to_numeric(chunk["ContextTokens"], errors="coerce")
            output_tokens = pd.to_numeric(chunk["GeneratedTokens"], errors="coerce")
            time_ok = times.notna()
            finite = np.isfinite(input_tokens) & np.isfinite(output_tokens)
            numeric_ok = time_ok & finite
            negative = numeric_ok & ((input_tokens < 0) | (output_tokens < 0))
            fractional = numeric_ok & ~negative & ((input_tokens % 1 != 0) | (output_tokens % 1 != 0))
            keep = numeric_ok & ~negative & ~fractional
            counts["invalid_timestamp_rows"] += int((~time_ok).sum())
            counts["invalid_token_rows_among_valid_timestamps"] += int((time_ok & ~finite).sum())
            counts["negative_token_rows"] += int(negative.sum())
            counts["nonintegral_token_rows"] += int(fractional.sum())

            kept_times = times.loc[keep].reset_index(drop=True)
            if kept_times.empty:
                continue
            if first_time is None:
                first_time = kept_times.iloc[0]
            if (kept_times.diff().dropna() < pd.Timedelta(0)).any():
                raise ValueError("Valid request timestamps are out of order within a source chunk.")
            if last_time is not None and kept_times.iloc[0] < last_time:
                raise ValueError("Valid request timestamps move backward across source chunks.")
            last_time = kept_times.iloc[-1]

            kept_inputs = input_tokens.loc[keep].reset_index(drop=True).astype("int64")
            kept_outputs = output_tokens.loc[keep].reset_index(drop=True).astype("int64")
            ids = np.arange(counts["processed_rows"], counts["processed_rows"] + len(kept_times), dtype=np.int64)
            canonical = pd.DataFrame({
                "request_id": ids,
                "arrival_s": (kept_times - first_time).dt.total_seconds().astype(float),
                "input_tokens": kept_inputs,
                "output_tokens": kept_outputs,
                "timestamp_utc": kept_times.dt.strftime("%Y-%m-%dT%H:%M:%S.%f+00:00"),
            })
            canonical.to_csv(stream, index=False, header=first_output)
            first_output = False
            counts["processed_rows"] += len(canonical)

    excluded = sum(counts[key] for key in [
        "invalid_timestamp_rows", "invalid_token_rows_among_valid_timestamps",
        "negative_token_rows", "nonintegral_token_rows",
    ])
    if counts["raw_rows"] != counts["processed_rows"] + excluded:
        output.unlink(missing_ok=True)
        raise RuntimeError(f"Row accounting does not reconcile: {counts}")
    if counts["processed_rows"] == 0:
        output.unlink(missing_ok=True)
        raise ValueError("No valid rows remain after preprocessing.")

    audit = {
        "source_file": str(source),
        "source_sha256": _sha256(source),
        "source_bytes": source.stat().st_size,
        "source_columns": header,
        "output_file": str(output),
        "output_sha256": _sha256(output),
        "output_bytes": output.stat().st_size,
        "canonical_columns": ["request_id", "arrival_s", "input_tokens", "output_tokens", "timestamp_utc"],
        "filtering_rule": "Keep rows with a parseable timestamp and finite, nonnegative, integer input/output token counts; preserve chronological order and tied timestamps.",
        "timestamp_timezone": "UTC (source timestamps include explicit UTC offsets)",
        "arrival_origin_utc": first_time.isoformat(),
        "last_timestamp_utc": last_time.isoformat(),
        "counts": counts,
        "row_count_reconciles": True,
    }
    audit_file.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    return audit
