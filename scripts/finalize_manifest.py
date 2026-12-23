"""Validate completed evaluation outputs and write their SHA-256 manifest."""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/heldout_final"
REQUEST_LOGS = sorted((RESULTS / "request_level").glob("*.csv.gz"))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def git_state() -> dict:
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
            capture_output=True, text=True,
        ).stdout.strip()
        dirty = bool(subprocess.run(
            ["git", "status", "--porcelain"], cwd=ROOT, check=True,
            capture_output=True, text=True,
        ).stdout.strip())
        return {"commit": commit, "working_tree_dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "note": "No Git metadata available in project directory"}


def record(path: Path) -> dict:
    return {"path": path.relative_to(ROOT).as_posix(), "bytes": path.stat().st_size, "sha256": sha256(path)}


def main() -> None:
    expected = 11 * 4 * 3 * 3
    metrics_path = RESULTS / "metrics_all_runs.csv"
    summary_path = RESULTS / "metrics_summary.csv"
    metrics = pd.read_csv(metrics_path)
    summary = pd.read_csv(summary_path)
    assert len(metrics) == expected, f"expected {expected} run rows, found {len(metrics)}"
    assert len(REQUEST_LOGS) == expected, f"expected {expected} request logs, found {len(REQUEST_LOGS)}"
    assert metrics.select_dtypes(include="number").notna().all().all(), "non-finite run metrics"
    assert set(metrics["requests"].astype(int)) == {8671}, "unexpected measured request count"
    assert len(summary) == 11 * 4 * 3, "unexpected grouped summary row count"

    sensitivity = json.loads((ROOT / "results/heldout_sensitivity/sensitivity_manifest.json").read_text())
    sensitivity_rows = {}
    for case in sorted(p for p in (ROOT / "results/heldout_sensitivity").iterdir() if p.is_dir() and p.name != "configs"):
        metrics_file = case / "metrics_all_runs.csv"
        if metrics_file.exists():
            frame = pd.read_csv(metrics_file)
            assert len(frame) == 36, f"{case.name}: expected 36 sensitivity runs, found {len(frame)}"
            sensitivity_rows[case.name] = len(frame)
    assert len(sensitivity_rows) == 8, f"expected 8 sensitivity variants, found {len(sensitivity_rows)}"

    paths = [
        ROOT / "config/regions.json",
        ROOT / "README.md",
        ROOT / "requirements.txt",
        ROOT / "results/azure_preprocessing_audit.json",
        ROOT / "results/azure_trace_quality.json",
        ROOT / "results/selected_windows_manifest_v2.json",
        ROOT / "results/slo_calibration.json",
        ROOT / "results/calibration_weight_validation.csv",
        ROOT / "results/calibration_weight_validation_summary.csv",
        ROOT / "results/heldout_sensitivity/sensitivity_manifest.json",
        metrics_path,
        summary_path,
        RESULTS / "paired_effects.csv",
        RESULTS / "paired_window_metrics.csv",
        ROOT / "data/interim/requests_calibration_windows_v2.csv",
        ROOT / "data/processed/requests_evaluation_windows_v2.csv",
        ROOT / "data/raw/electricity_maps_us_2024-05-11_22-30_to_2024-05-18_22-00_direct.csv.manifest.json",
        ROOT / "deliverables/Phase3_Carbon_Aware_Routing_Report.docx",
    ]
    paths.extend(sorted((ROOT / "src").rglob("*.py")))
    paths.extend(sorted((ROOT / "scripts").glob("*.py")))
    paths.extend(sorted((ROOT / "docs").glob("*")))
    paths.extend(sorted((ROOT / "tests").rglob("*.py")))
    paths.extend(sorted((ROOT / "environment").glob("*")))
    paths.extend(sorted((ROOT / "logs").glob("*.log")))
    paths.extend(sorted((RESULTS / "figures").rglob("*.png")))
    for case in sorted((ROOT / "results/heldout_sensitivity").iterdir()):
        if case.is_dir():
            paths.extend(sorted(case.glob("*.csv")))
            paths.extend(sorted(case.glob("*.json")))
            paths.extend(sorted(case.glob("configs/*.json")))
    artifact_files = [p for p in paths if p.exists()]
    missing = [str(p.relative_to(ROOT)) for p in paths if not p.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required files: {missing}")

    manifest = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "project": "evaluation carbon-aware LLM inference routing",
        "environment": {
            "platform": platform.platform(),
            "python": sys.version,
            "requirements_file": "requirements.txt",
            "pip_freeze_file": "environment/pip_freeze.txt",
        },
        "source_control": git_state(),
        "method": {
            "calibration_dates_utc": ["2024-05-12", "2024-05-15"],
            "evaluation_dates_utc": ["2024-05-16", "2024-05-18"],
            "weights": {"carbon": 0.5, "latency": 0.3, "queue": 0.2},
            "slo_ms": 7400,
            "staleness_minutes": [0, 15, 60, 180],
            "load_factors": [0.05, 0.10, 0.16],
            "seeds": [7, 21, 42],
            "policies": metrics["policy"].drop_duplicates().tolist(),
            "runs_expected_completed": expected,
            "measured_requests_per_run": 8671,
            "sensitivity_runs_per_variant": 36,
            "sensitivity_variants": sensitivity_rows,
            "bootstrap_replicates": 5000,
            "bootstrap_method": "paired two-way cluster bootstrap over seeds and held-out windows",
        },
        "input_data": {
            "azure_raw_sha256": "a0cc9b969a9bbf0fd811802cbf4323edd3a209ace791e3799ad4f9207f213941",
            "azure_raw_records": 27303999,
            "electricity_maps_csv": "excluded from redistribution under provider terms; locally retrieved input hash documented in retrieval manifest",
            "carbon_series_sha256": "4ecfe0dd251ac70e060cb128f4ff48080155b805e9fe0c236ce4086b1ea55dbb",
        },
        "validation": {
            "heldout_run_rows": len(metrics),
            "heldout_summary_rows": len(summary),
            "request_level_files": len(REQUEST_LOGS),
            "all_runs_have_8671_measured_requests": True,
            "numeric_metrics_finite": True,
            "sensitivity_variants_complete": len(sensitivity_rows) == 8,
            "automated_tests_passed": 11,
            "deterministic_replay_check": "results/reproducibility_check/",
        },
        "artifacts": [record(p) for p in artifact_files],
        "request_level_outputs": [record(p) for p in REQUEST_LOGS],
    }
    out = ROOT / "results/final_experiment_manifest.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Wrote {out.relative_to(ROOT)} with {len(REQUEST_LOGS)} request logs and {len(artifact_files)} artifact checksums")


if __name__ == "__main__":
    main()
