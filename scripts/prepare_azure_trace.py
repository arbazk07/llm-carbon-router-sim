import argparse
from router_sim.data import load_azure_trace

parser = argparse.ArgumentParser(description="Convert Azure LLM inference trace to simulator request format.")
parser.add_argument("--input", required=True, help="Downloaded Azure LLM trace CSV or Parquet file")
parser.add_argument("--output", default="data/requests.csv")
parser.add_argument("--max-requests", type=int, default=None)
args = parser.parse_args()
count = load_azure_trace(args.input, args.output, args.max_requests)
print(f"Prepared {count:,} requests -> {args.output}")
