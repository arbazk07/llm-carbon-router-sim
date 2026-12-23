# Calibration Diagnostics (Not Held-Out Research Results)

## SLO selection

The user authorized selecting an SLO from calibration data. `scripts/calibrate_slo.py` evaluates 14,137 measured calibration requests. For each request it calculates deterministic service time plus RTT in every region, assumes no queue, selects the fastest modeled region, then takes the empirical P95 and rounds up to the next 100 ms. The raw P95 is 7,331.958 ms and the selected SLO is **7,400 ms**. This is conditional on the starter's unvalidated service coefficients; no real serving latency was measured. See `results/slo_calibration.json`.

## Offered-load levels

The calibration sample averages 58.904 requests/s across eight 30-second evaluation windows. The configured 4/4/6 worker counts and mean calibration token mix imply an aggregate modeled capacity of 7.821 requests/s. Factors 0.05/0.10/0.16 target roughly 38%/75%/121% of that capacity and were used as low/medium/high levels. They are modeled scenarios, not capacities measured from a deployed service.

One calibration-only constrained-hybrid pilot, staleness 0, seed 7, returned:

| Load | Factor | P95 latency | P99 latency | SLO violations | Goodput |
|---|---:|---:|---:|---:|---:|
| Low | 0.05 | 7.38 s | 13.66 s | 4.82% | 2.77 requests/s |
| Medium | 0.10 | 14.26 s | 208.03 s | 6.62% | 4.74 requests/s |
| High | 0.16 | 528.33 s | 1,120.76 s | 12.65% | 2.44 requests/s |

These figures preceded the constrained-policy fallback correction and are retained only as a load-scenario diagnostic. They must not be reported as final policy results. The corrected implementation and weight sweep below are current.

## Weight trade-off sweep

After correcting the documented no-feasible-region fallback, a coarse comparison evaluated six positive weight tuples on calibration data only, one seed, all four staleness values (0/15/60/180 minutes), and all three load levels. Twelve scenario rows were recorded per tuple in `results/calibration_weight_sweep_targets.csv`; aggregated values are in `results/calibration_weight_summary.csv`. The high-load cases dominate the pooled latency averages, so retain the per-load rows when choosing.

| Carbon / latency / queue weights | Mean CO2e g / 1,000 output tokens | Mean scenario P95 | Mean SLO violation |
|---|---:|---:|---:|
| 0.6 / 0.2 / 0.2 | 0.07502 | 124.18 s | 37.11% |
| 0.5 / 0.3 / 0.2 (starter tuple) | 0.07720 | 124.01 s | 37.02% |
| 0.4 / 0.3 / 0.3 | 0.08340 | 123.37 s | 36.45% |
| 0.3 / 0.4 / 0.3 | 0.08588 | 123.04 s | 36.37% |
| 0.4 / 0.4 / 0.2 | 0.08363 | 123.42 s | 36.45% |
| 0.3 / 0.2 / 0.5 | 0.08765 | 123.49 s | 36.42% |

The 0.6/0.2/0.2 tuple has the lowest pooled emissions; 0.3/0.4/0.3 has the lowest pooled P95 and violation rate. The user selected the starter tuple 0.5/0.3/0.2 as the balanced operating point. A follow-up validation repeated the three finalists over all 12 scenarios with seeds 7, 21, and 42 (108 runs); results are in `results/calibration_weight_validation.csv` and per-seed summary in `results/calibration_weight_validation_summary.csv`.

| Carbon / latency / queue weights | Mean CO2e g / 1,000 output tokens | Mean scenario P95 | Mean SLO violation |
|---|---:|---:|---:|
| 0.6 / 0.2 / 0.2 | 0.07504 | 124.26 s | 37.20% |
| 0.5 / 0.3 / 0.2 (selected) | 0.07714 | 124.13 s | 37.02% |
| 0.3 / 0.4 / 0.3 | 0.08584 | 123.24 s | 36.36% |

Paired across the same seed/scenario rows, the carbon-heavy tuple reduced estimated emissions by 3.03% relative to the selected weights, with P95 137 ms higher and violation rate 0.18 percentage points higher. The latency-heavier tuple increased emissions by 11.99%, while lowering P95 by 886 ms and violations by 0.66 points. Seed variation in the per-seed mean estimates was small; this does not account for model uncertainty or provide evidence about real infrastructure. The selected weights are now frozen in `config/regions.json` for held-out evaluation. High-load queues dominate pooled latency; per-load breakdown for the selected weights is recorded in the validation summary and raw CSV.

## Remaining calibration limitations

- Service and energy coefficients and worker counts remain simulation assumptions, not measured hardware properties.
- The current scenario sweep is coarse and uses one seed for tuning. After choosing a trade-off, validate it with multiple calibration seeds, freeze the weights, and then run held-out evaluation.
- The full Cartesian sweep after the fallback correction uses lower load factors justified against modeled capacity; the preliminary sweep that predates the fallback fix is superseded.
