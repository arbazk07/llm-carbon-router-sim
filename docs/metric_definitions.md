# Metric Definitions

All reported simulation values are modeled, not production measurements.

| Metric | Definition | Unit |
|---|---|---|
| Estimated operational energy | Sum of per-request estimated inference energy from input/output token coefficients | kWh |
| Estimated operational CO2e | Sum of estimated request energy × direct, flow-traced zone carbon intensity at simulated execution start | g CO2e |
| CO2e/request | Estimated operational CO2e divided by measured evaluation requests | g CO2e/request |
| CO2e/1,000 output tokens | Estimated operational CO2e × 1,000 divided by measured generated tokens | g CO2e/1,000 tokens |
| End-to-end response latency | Network RTT + queue wait + modeled service time; completion latency per evaluation request | ms; report mean, median, P95, P99 |
| RTT | Mean end-to-end latency minus queue wait and service time, or the configured RTT for each selected region | ms |
| Queue wait | Worker-availability wait at the chosen region before service starts | ms; report mean, P95, maximum |
| SLO violation rate | Fraction of evaluation requests with response latency greater than 7,400 ms | fraction (also express as %) |
| Throughput | All completed evaluation requests divided by the sum of simulated evaluation durations, measured from each window's evaluation boundary through its last completion (including completion tail) | requests/s |
| Goodput | SLO-compliant evaluation completions divided by the same simulated duration | requests/s |
| Routing decision overhead | Wall-clock time for per-request candidate construction, estimates and region selection, averaged over evaluated requests; exclude warmup | ms/request |
| Queue instability | Inspect P95/max queue wait, latency tail and goodput under increasing offered load. No request is dropped; severe wait growth is reported explicitly. | ms and requests/s |

Carbon accounting uses `energy_kwh_estimate × carbon_gco2_per_kwh`. The provider data are direct operational generation factors and are flow traced (consumption-based), at 15-minute granularity. Network energy, embodied emissions, cooling, and cache migration are excluded. Therefore label the result **estimated compute-only operational CO2e**, not a full-footprint estimate.

During initial reporting, the summary table contained CO2e, latency, queue wait, goodput, and decision overhead. Gate 8 review added total estimated energy, median latency, RTT/service decomposition, P95 queue wait, and total throughput. These additional summary metrics are rebuilt from the saved request-level runs; routing decisions and request-level results are unchanged.
