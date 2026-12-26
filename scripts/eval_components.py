"""Explicitly limited parser/retrieval regression, no browser/HTTP/whole-task runner."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aftercare.evaluation import write_report  # noqa: E402

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="output/component-evaluation.json")
    args = parser.parse_args()
    result = write_report(args.output)
    print(f"Offline component checks: {result['scenario_families']} synthetic families; {len(result['failures'])} failures")
    raise SystemExit(bool(result["failures"]))
