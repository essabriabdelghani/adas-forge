"""Score a content-addressed P0.4.5 ledger or print its JSON schemas."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.vision.p045_truth import Plan, Predictions, Truth, evaluate


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schemas", action="store_true")
    parser.add_argument("--store", type=Path)
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--split", choices=("development", "validation", "test"), default="development")
    parser.add_argument("--release-test", help="Custodian release of this exact manifest digest")
    args = parser.parse_args()
    if args.schemas:
        report = {cls.__name__: cls.model_json_schema() for cls in (Plan, Predictions, Truth)}
    elif args.store and args.manifest_sha256:
        report = evaluate(args.store, args.manifest_sha256, args.split, test_release=args.release_test)
    else:
        parser.error("Supply --schemas or both --store and --manifest-sha256")
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
