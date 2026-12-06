"""Prepare two identical independent, label-hidden policy review sheets.

Usage: python evaluation/prepare_human_review.py [output_dir]
No human annotations are created. Both reviewers see the complete structured
input, not the oracle, model output route, or other reviewer's labels.
"""
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent


def main(output):
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
    fields = ["case_id", "split", "item_group_id", "description", "case_input_json", "reviewer_route", "reviewer_reason", "active_seconds_optional"]
    output.mkdir(parents=True, exist_ok=True)
    for reviewer in ("A", "D"):
        with (output / f"reviewer_{reviewer}_blind.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            for case in cases:
                case_id = case.get("case_id", case["claim_id"])
                # Exclude labels and any descriptive grouping categories that give
                # away the answer. Preserve trusted facts, visual scores and errors.
                inputs = {k: v for k, v in case.items() if k not in {"expected_route", "expected_reasons", "reference_route", "reference_reasons", "category", "split", "item_group_id", "case_id", "description"}}
                writer.writerow({"case_id": case_id, "split": case["split"], "item_group_id": case["item_group_id"],
                                 "description": case.get("description", ""), "case_input_json": json.dumps(inputs, ensure_ascii=False, sort_keys=True)})


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "human_review")
