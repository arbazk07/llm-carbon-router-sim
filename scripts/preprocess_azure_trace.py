import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from router_sim.preprocessing import preprocess_azure_trace

parser = argparse.ArgumentParser(description="Stream and normalize the Azure LLM inference trace.")
parser.add_argument("--input", required=True, help="Immutable raw Azure trace CSV")
parser.add_argument("--output", default="data/processed/azure_llm_2024_conversation_requests.csv")
parser.add_argument("--audit", default="results/azure_preprocessing_audit.json")
parser.add_argument("--chunksize", type=int, default=500_000)
args = parser.parse_args()
print(json.dumps(preprocess_azure_trace(args.input, args.output, args.audit, args.chunksize), indent=2))
