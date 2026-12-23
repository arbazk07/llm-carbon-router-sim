import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from router_sim.experiments import run_experiments
from router_sim.simulator import POLICIES

parser = argparse.ArgumentParser(description="Run carbon-aware LLM routing experiments.")
parser.add_argument("--requests", required=True)
parser.add_argument("--carbon", required=True)
parser.add_argument("--config", default=str(ROOT / "config/regions.json"))
parser.add_argument("--output", default=str(ROOT / "results/run_01"))
parser.add_argument("--staleness", nargs="+", type=int, default=[0, 15, 60, 180])
parser.add_argument("--loads", nargs="+", type=float, default=[1.0, 1.5, 2.0])
parser.add_argument("--seeds", nargs="+", type=int, default=[7, 21, 42])
parser.add_argument("--policies", nargs="+", default=POLICIES)
parser.add_argument("--run-label", default="unspecified", help="e.g. calibration or held_out_evaluation")
args = parser.parse_args()
summary = run_experiments(args.requests, args.carbon, args.config, args.output,
                          args.staleness, args.loads, args.seeds, args.policies, args.run_label)
print(summary.to_string(index=False))
print(f"\nSaved results to: {args.output}")
