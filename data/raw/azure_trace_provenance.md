# Azure 2024 Conversation Trace Provenance

## Source and license

- Dataset: Azure LLM inference trace 2024, Conversation asset (`AzureLLMInferenceTrace_conv_1week.csv`).
- Official dataset description: https://github.com/Azure/AzurePublicDataset/blob/master/AzureLLMInferenceDataset2024.md
- Official release: https://github.com/Azure/AzurePublicDataset/releases/tag/dataset-llm-2024
- Download URL: https://github.com/Azure/AzurePublicDataset/releases/download/dataset-llm-2024/AzureLLMInferenceTrace_conv_1week.csv
- Official description says traces were collected May 10–19, 2024 and documents `TIMESTAMP` (invocation time), `ContextTokens`, and `GeneratedTokens`. The actual timestamp coverage and row-level schema are pending local inspection.
- License: CC-BY Attribution. The Microsoft dataset description requests citation of Jovan Stojkovic et al., “DynamoLLM: Designing LLM Inference Clusters for Performance and Energy Efficiency,” HPCA 2025. Preserve attribution in the study report and any redistribution.
- Source page verification date: 2026-11-13.
- Official response headers advertised content length: 1,135,195,393 bytes.
- Local retrieval completed: 2026-11-13 via the official release URL; HTTP 200.
- Local file size: 1,135,195,393 bytes (matches advertised content length).
- SHA-256: `a0cc9b969a9bbf0fd811802cbf4323edd3a209ace791e3799ad4f9207f213941`.
- Observed source CSV header: `TIMESTAMP,ContextTokens,GeneratedTokens`.
- Observed full-file coverage: 27,303,999 raw data rows; valid timestamp range `2024-05-12T00:00:00.001163+00:00` through `2024-05-18T23:59:59.995460+00:00`, a seven-day span. The released “1week” asset is seven days in this file; its span is narrower than the description's broad May 10–19 collection dates.

## Local retrieval status

- Local filename: `AzureLLMInferenceTrace_conv_1week.csv`.
- Retrieval date: 2026-11-13 (complete).
- Completed byte count: 1,135,195,393.
- SHA-256: `a0cc9b969a9bbf0fd811802cbf4323edd3a209ace791e3799ad4f9207f213941`.
- Immutable raw file: retained unchanged at this path; transformations write to `data/processed/`.
- Redistribution: subject to CC-BY attribution and confirmation that the released file remains covered by the stated license.

The exact timestamps were inspected before defining evaluation windows. Parsing uses mixed-format support because source rows vary in fractional-second formatting. The file has 555 adjacent equal-timestamp transitions and no backward timestamp transitions or exact duplicate records in time order. All 27,303,999 rows have parseable timestamps and numeric, nonnegative, integral token fields; no rows are excluded by the documented preprocessing rules.
