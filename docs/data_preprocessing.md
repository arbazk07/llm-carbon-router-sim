# Azure Conversation Trace Preprocessing

## Input and observed schema

The raw source is Microsoft's Azure LLM inference 2024 Conversation CSV. Its observed columns are `TIMESTAMP`, `ContextTokens`, and `GeneratedTokens`; timestamps contain explicit UTC offsets. The raw file is retained unchanged under `data/raw/`.

## Filtering rules fixed before transformation

For each row, retain it only when:

1. `TIMESTAMP` parses as an aware datetime and can be normalized to UTC.
2. Both token fields parse as finite numeric values.
3. Both token counts are nonnegative integers.

Valid zero token counts are retained. Tied timestamps are retained in source order. No content, model identity, region, energy, or GPU behavior is inferred. The source chronology is checked across chunks; an out-of-order chunk causes preprocessing to stop rather than silently reorder records.

## Canonical output

The streaming transform writes `request_id`, `arrival_s`, `input_tokens`, `output_tokens`, and `timestamp_utc`. Request IDs are assigned sequentially after filtering. `arrival_s` is relative to the first retained source timestamp. Timestamps are emitted in UTC with microsecond precision. The transform writes a machine-readable audit with source/output byte counts and SHA-256 values, row counts by exclusion reason, retained count, and chronology endpoints. Raw and processed files remain separate.

## Observed initial profile

The full raw trace has 27,303,999 data rows. With mixed-format datetime parsing, the chunked inspection found no invalid timestamps, nonnumeric, negative, fractional, or zero token counts; it found 555 adjacent tied-timestamp transitions, no backward timestamp transitions, and no exact duplicate request rows in chronological order. The canonical transform therefore retained every source row. An initial inspection pass using format inference misclassified 164 timestamps; that profile was superseded, the parser was corrected, and the final scan and preprocessing audit agree. The exact audit is stored at `results/azure_trace_quality.json` and `results/azure_preprocessing_audit.json`.

The source file contains 27.3 million requests, which is too large for an unoptimized per-request simulator experiment matrix. Do not downsample randomly. First prepare the complete normalized dataset, then choose and document contiguous chronological windows based on load/burst profiles and runtime pilots. Keep the same selected window set for all policies. Choose the windows and load multipliers before held-out evaluation; no final evaluation result is produced by this profile.
