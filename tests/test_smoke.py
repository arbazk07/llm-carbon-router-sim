from pathlib import Path
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from router_sim.data import carbon_at, load_carbon, load_config, load_requests
from router_sim.preprocessing import preprocess_azure_trace
from router_sim.carbon_sources import electricity_maps_rows
from router_sim.simulator import simulate
from router_sim.policies import Candidate, choose_region
from router_sim.metrics import summarize
from router_sim.experiments import run_experiments


def test_each_policy_routes_requests():
    req = pd.DataFrame({
        "request_id": [1, 2, 3],
        "arrival_s": [0.0, 0.2, 0.4],
        "input_tokens": [100, 200, 300],
        "output_tokens": [50, 100, 80],
        "timestamp_utc": ["2025-01-01T00:00:00Z"] * 3,
    })
    carbon = pd.DataFrame([
        {"timestamp": pd.Timestamp("2025-01-01T00:00:00Z"), "region": name, "carbon_gco2_per_kwh": v}
        for name, v in [("region_alpha", 250), ("region_beta", 120), ("region_gamma", 300)]
    ])
    cfg = load_config(ROOT / "config/regions.json")
    out = simulate(req, carbon, cfg, "constrained_hybrid")
    assert len(out) == 3
    assert out["region"].isin([r["region"] for r in cfg["regions"]]).all()
    assert out["response_latency_ms"].ge(0).all()


def test_carbon_lookup_never_uses_a_future_observation():
    carbon = pd.DataFrame([
        {"timestamp": pd.Timestamp("2025-01-01T00:00:00Z"), "region": "region_alpha", "carbon_gco2_per_kwh": 250},
        {"timestamp": pd.Timestamp("2025-01-01T00:15:00Z"), "region": "region_alpha", "carbon_gco2_per_kwh": 120},
    ])
    decision_time = pd.Timestamp("2025-01-01T00:20:00Z")
    assert carbon_at(carbon, "region_alpha", decision_time, stale_minutes=15) == 250


def test_simulator_rejects_missing_stale_history_instead_of_looking_ahead():
    req = pd.DataFrame({
        "request_id": [1],
        "arrival_s": [0.0],
        "input_tokens": [100],
        "output_tokens": [50],
        "timestamp_utc": ["2025-01-01T00:00:00Z"],
    })
    carbon = pd.DataFrame([
        {"timestamp": pd.Timestamp("2025-01-01T00:00:00Z"), "region": name, "carbon_gco2_per_kwh": 250}
        for name in ["region_alpha", "region_beta", "region_gamma"]
    ])
    cfg = load_config(ROOT / "config/regions.json")
    try:
        simulate(req, carbon, cfg, "constrained_hybrid", stale_minutes=15)
    except ValueError as exc:
        assert "refusing future-data fallback" in str(exc)
    else:
        raise AssertionError("Expected missing historical carbon to be rejected")


def test_simulator_applies_staleness_cutoff_in_nanoseconds():
    req = pd.DataFrame({
        "request_id": [1],
        "arrival_s": [1200.0],
        "input_tokens": [100],
        "output_tokens": [50],
        "timestamp_utc": ["2025-01-01T00:20:00Z"],
    })
    carbon = pd.DataFrame([
        {"timestamp": pd.Timestamp(ts), "region": region, "carbon_gco2_per_kwh": value}
        for region in ["region_alpha", "region_beta", "region_gamma"]
        for ts, value in [("2025-01-01T00:00:00Z", 250), ("2025-01-01T00:15:00Z", 120)]
    ])
    cfg = load_config(ROOT / "config/regions.json")
    out = simulate(req, carbon, cfg, "constrained_hybrid", stale_minutes=15)
    assert out.loc[0, "observed_carbon_gco2_per_kwh"] == 250


def test_load_scaling_preserves_original_carbon_timestamp_per_request():
    req = pd.DataFrame({
        "request_id": [1, 2],
        "arrival_s": [0.0, 600.0],
        "input_tokens": [1, 1],
        "output_tokens": [1, 1],
        "timestamp_utc": ["2025-01-01T00:00:00Z", "2025-01-01T00:10:00Z"],
    })
    carbon = pd.DataFrame([
        {"timestamp": pd.Timestamp(ts), "region": region, "carbon_gco2_per_kwh": value}
        for region in ["region_alpha", "region_beta", "region_gamma"]
        for ts, value in [("2025-01-01T00:00:00Z", 250), ("2025-01-01T00:10:00Z", 100)]
    ])
    cfg = load_config(ROOT / "config/regions.json")
    out = simulate(req, carbon, cfg, "constrained_hybrid", load_factor=2.0)
    assert out["observed_carbon_gco2_per_kwh"].tolist() == [250, 100]
    assert out["arrival_s"].tolist() == [0.0, 300.0]


def test_sampled_windows_replay_with_independent_queue_state():
    req = pd.DataFrame({
        "request_id": [1, 2, 3, 4],
        "arrival_s": [0.0, 0.0, 0.1, 0.1],
        "input_tokens": [100, 100, 100, 100],
        "output_tokens": [100, 100, 100, 100],
        "timestamp_utc": ["2025-01-01T00:00:00Z"] * 4,
        "window_id": ["a", "b", "a", "b"],
        "evaluation": [False, False, True, True],
    })
    carbon = pd.DataFrame([
        {"timestamp": pd.Timestamp("2025-01-01T00:00:00Z"), "region": name,
         "carbon_gco2_per_kwh": value}
        for name, value in [("region_alpha", 250), ("region_beta", 120), ("region_gamma", 300)]
    ])
    cfg = load_config(ROOT / "config/regions.json")
    out = simulate(req, carbon, cfg, "round_robin", seed=7)
    eval_rows = out[out.evaluation]
    assert len(eval_rows) == 2
    # Each episode has the same relative request timing and starts with empty queues.
    assert eval_rows["wait_ms"].tolist() == [0.0, 0.0]


def test_constrained_hybrid_uses_least_latency_fallback_when_none_feasible():
    candidates = [
        Candidate("carbon_clean", 6000.0, 4000.0, 0.8, 0.001, 20.0, 0.02, False, False),
        Candidate("fastest", 5000.0, 1000.0, 0.3, 0.001, 400.0, 0.4, False, False),
    ]
    chosen = choose_region("constrained_hybrid", candidates,
                           {"carbon": 1.0, "latency": 0.0, "queue": 0.0})
    assert chosen.region == "fastest"


def test_summary_reports_throughput_separately_from_goodput():
    run = pd.DataFrame({
        "evaluation": [True, True], "response_latency_ms": [100.0, 300.0],
        "output_tokens": [10, 10], "estimated_operational_co2_g": [0.01, 0.02],
        "energy_kwh_estimate": [0.0001, 0.0002], "rtt_ms": [30.0, 40.0],
        "service_ms": [70.0, 160.0], "queue_pressure": [0.0, 0.3],
        "completion_s": [62.0, 63.0], "arrival_s": [60.0, 61.0],
        "window_id": ["calibration_window", "calibration_window"],
        "slo_violation": [False, True], "policy": ["test", "test"],
        "stale_minutes": [0, 0], "load_factor": [1.0, 1.0],
        "wait_ms": [0.0, 100.0], "decision": ["feasible", "fallback"],
    })
    result = summarize(run)
    assert result["throughput_requests_per_second"] == 2 / 3
    assert result["goodput_requests_per_second"] == 1 / 3


def test_experiment_runner_writes_compressed_request_level_output(tmp_path):
    request_path = tmp_path / "requests.csv"
    pd.DataFrame({
        "request_id": [1, 2], "arrival_s": [0.0, 0.1],
        "input_tokens": [10, 20], "output_tokens": [5, 6],
        "timestamp_utc": ["2025-01-01T00:00:00Z"] * 2,
    }).to_csv(request_path, index=False)
    carbon_path = tmp_path / "carbon.csv"
    pd.DataFrame([
        {"timestamp": "2025-01-01T00:00:00Z", "region": zone, "carbon_gco2_per_kwh": 200}
        for zone in ["US-CAL-CISO", "US-TEX-ERCO", "US-MIDA-PJM"]
    ]).to_csv(carbon_path, index=False)
    out_dir = tmp_path / "run"
    run_experiments(str(request_path), str(carbon_path), str(ROOT / "config/regions.json"),
                    str(out_dir), stale_values=[0], load_factors=[1.0], seeds=[7], policies=["round_robin"])
    raw_path = out_dir / "request_level/round_robin_stale0_load1.0_seed7.csv.gz"
    assert raw_path.exists()
    assert len(pd.read_csv(raw_path)) == 2
    assert "throughput_requests_per_second" in pd.read_csv(out_dir / "metrics_summary.csv").columns


def test_azure_preprocessing_is_chunked_audited_and_preserves_ties(tmp_path):
    source = tmp_path / "raw.csv"
    source.write_text(
        "TIMESTAMP,ContextTokens,GeneratedTokens\n"
        "2024-05-12 00:00:00.001163+00:00,100,10\n"
        "not-a-timestamp,100,10\n"
        "2024-05-12 00:00:00.001163+00:00,200,20\n"
        "2024-05-12 00:00:01+00:00,300,30\n",
        encoding="utf-8",
    )
    output = tmp_path / "processed.csv"
    audit_path = tmp_path / "audit.json"
    audit = preprocess_azure_trace(source, output, audit_path, chunksize=2)
    processed = pd.read_csv(output)
    assert audit["counts"] == {
        "raw_rows": 4,
        "invalid_timestamp_rows": 1,
        "invalid_token_rows_among_valid_timestamps": 0,
        "negative_token_rows": 0,
        "nonintegral_token_rows": 0,
        "processed_rows": 3,
    }
    assert processed["request_id"].tolist() == [0, 1, 2]
    assert processed["timestamp_utc"].iloc[0] == processed["timestamp_utc"].iloc[1]


def test_electricity_maps_v4_documented_past_range_shape_is_normalized():
    payload = {
        "zone": "US-CAL-CISO",
        "temporalGranularity": "15_minutes",
        "data": [{
            "zone": "US-CAL-CISO",
            "carbonIntensity": 318,
            "datetime": "2024-05-19T03:00:00.000Z",
            "emissionFactorType": "lifecycle",
            "flowTraced": True,
            "isEstimated": False,
            "temporalGranularity": "15_minutes",
        }],
    }
    rows = electricity_maps_rows(payload, "fallback-zone")
    assert rows == [{
        "timestamp": "2024-05-19T03:00:00+00:00",
        "region": "US-CAL-CISO",
        "carbon_gco2_per_kwh": 318.0,
        "emission_factor_type": "lifecycle",
        "flow_traced": True,
        "is_estimated": False,
        "temporal_granularity": "15_minutes",
    }]
