# Carbon-Aware Routing Simulator for Interactive LLM Inference

Can a lightweight request router cut LLM inference carbon emissions across regions without wrecking tail latency when traffic arrives in bursts and grid-carbon telemetry is three hours old?

I built this discrete-event trace simulator with **Muhammad Taha Ehtisham** at FAST-NUCES to test that question against real arrival spikes instead of smooth Poisson toy traffic. Rather than assuming infinite cloud autoscale, we replayed **8,671 held-out requests** from Microsoft's 27.3M-row **Azure LLM Inference Trace (May 2024)** across three modeled U.S. grid zones (`US-CAL-CISO`, `TEX-ERCO`, `MIDA-PJM`) paired with 15-minute operational carbon series from **Electricity Maps**.

Full manuscript and figures live in [`paper/main.pdf`](paper/main.pdf) ([LaTeX source](paper/main.tex)).

---

## What Broke (and What Actually Held Up) Across 396 Runs

We crossed **11 routing policies**, **4 carbon-signal staleness ages** (`0`, `15`, `60`, and `180` minutes), **3 load levels** (`~40%`, `~80%`, and `~120%` of aggregate worker capacity), and **3 random seeds**.

Three results stood out right away:

| Offered Load | Policy | CO2e / 1k Output Tokens (g) | Mean Run P95 (s) | Mean Run P99 (s) | SLO Violations (>7.4s) |
| :--- | :--- | ---: | ---: | ---: | ---: |
| **Low (~40%)** | Constrained Hybrid (`0.5C + 0.3L + 0.2Q`) | **0.0557** | 7.30 | 10.93 | 4.56% |
| **Low (~40%)** | Latency First | 0.0855 | 7.17 | 11.00 | 4.62% |
| **Medium (~80%)** | Constrained Hybrid | **0.0685** | 7.67 | 11.49 | 5.53% |
| **Medium (~80%)** | Latency First | 0.0860 | 7.65 | 11.42 | 5.54% |
| **High (~120%)** | Constrained Hybrid | 0.0863 | 200.57 | 214.37 | 77.06% |
| **High (~120%)** | Latency First | 0.0901 | 199.39 | 213.12 | 77.14% |

1. **Queue pressure beats fresh carbon data.** Dropping the queue-pressure term (`0.2 -> 0`) at low load pushed modeled carbon down to `0.0253 g/1k tokens`, then immediately piled every burst onto the greenest region and blew P95 latency up to **873.80 seconds** (`78.09%` SLO failures). Meanwhile, feeding our queue-aware hybrid **180-minute-old** carbon readings barely moved emissions (`0.0678` -> `0.0705 g` at medium load) or P95 (`7.65` -> `7.70 s`).
2. **Token-aware service estimation isn't optional.** Replacing prompt/output token service estimates with a flat per-request average drove low-load P95 to **426.48 seconds** (`48.87%` violations) because long decode requests clogged "clean" workers silently.
3. **Routing can't fake missing GPUs.** Once offered load hit `120%` (`factor 0.16`), every single policy collapsed past `200 s` P95. Smart weights help between `40%` and `80%` utilization. Past saturation, only shedding load or adding replicas works.

---

## Repository Layout

- `src/router_sim/`: discrete-event worker-queue simulator, 11 routing policies & ablations, carbon staleness indexing, and paired bootstrap metrics.
- `config/regions.json`: regional RTTs, worker counts, prefill/decode rates, and per-token kWh coefficients.
- `scripts/`: Azure trace preprocessing, chronological window selection, SLO/weight calibration, sensitivity sweeps, and paired cluster bootstrap analysis.
- `data/demo/`: synthetic request and carbon series so you can run the entire pipeline and test suite offline in seconds (raw Electricity Maps series aren't redistributed under academic access terms; SHA-256 provenance records sit in `data/raw/`).
- `results/heldout_final/`: complete 396-run held-out summary CSVs (`metrics_all_runs.csv`, paired bootstrap confidence intervals, and run metadata).
- `paper/`: Springer Nature two-column LaTeX source (`main.tex`, `references.bib`), `make_figures.py`, and compiled PDF.

---

## Quick Start & Reproducing Figures

Install dependencies and run the smoke test suite (uses the bundled synthetic traces out of the box):

```bash
python -m pip install -r requirements.txt
python -m pytest -q
```

Regenerate all three manuscript figures directly from the 396-run held-out CSV (`results/heldout_final/metrics_all_runs.csv`):

```bash
python paper/make_figures.py
```

To replay the full Azure + Electricity Maps pipeline from raw data:
1. Download `AzureLLMInferenceTrace_conv.csv` from [Microsoft Azure Public Dataset (LLM 2024)](https://github.com/Azure/AzurePublicDataset/releases/tag/dataset-llm-2024).
2. Fetch 15-minute operational carbon intensity for `US-CAL-CISO`, `TEX-ERCO`, and `MIDA-PJM` (May 11–18, 2024) via `scripts/fetch_electricity_maps.py`, then execute `scripts/select_trace_windows.py` and `scripts/run_experiments.py`.

---

## Authors & Citation

Built by **Muhammad Arbaz Khan** ([@arbazk07](https://github.com/arbazk07)) in collaboration with co-author **Muhammad Taha Ehtisham** at the Department of Artificial Intelligence, FAST-NUCES, Islamabad.

Released under the [MIT License](LICENSE).
