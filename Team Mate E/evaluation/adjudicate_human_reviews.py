"""Compile independent human labels without inventing agreement or adjudication.

python evaluation/adjudicate_human_reviews.py A.csv D.csv output_directory
Outputs raw label agreement and an adjudication sheet. A disagreement is never
resolved automatically; an actual adjudicator must fill its two blank fields.
"""
from collections import Counter
import csv
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
ROUTES = {"auto_approve", "review"}


def load(path, expected):
    rows = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            k = row["case_id"]
            if k in rows or k not in expected:
                raise ValueError(f"Duplicate or unexpected case ID: {k}")
            route = row["reviewer_route"].strip()
            reason = row["reviewer_reason"].strip()
            if route not in ROUTES or not reason:
                raise ValueError(f"{path}: {k} requires a genuine route and reason")
            seconds = row.get("active_seconds_optional", "").strip()
            if seconds:
                value = float(seconds)
                if not math.isfinite(value) or value < 0:
                    raise ValueError(f"Invalid measured seconds for {k}")
            rows[k] = (route, reason, seconds)
    if set(rows) != expected:
        raise ValueError(f"{path}: missing independent labels {sorted(expected - rows.keys())}")
    return rows


def main(a_path, d_path, output):
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
    ids = {c.get("case_id", c["claim_id"]) for c in cases}
    a, d = load(a_path, ids), load(d_path, ids)
    rows = []
    for k in sorted(ids):
        same = a[k][0] == d[k][0]
        rows.append({"case_id": k, "route_A": a[k][0], "reason_A": a[k][1], "seconds_A": a[k][2],
                     "route_D": d[k][0], "reason_D": d[k][1], "seconds_D": d[k][2],
                     "route_agrees": same, "adjudicated_route": "", "adjudication_reason": ""})
    n = len(rows)
    observed = sum(row["route_agrees"] for row in rows) / n
    ca, cd = Counter(v[0] for v in a.values()), Counter(v[0] for v in d.values())
    expected = sum(ca[r] * cd[r] / n**2 for r in ROUTES)
    result = {"case_count": n, "route_agreement_count": sum(row["route_agrees"] for row in rows),
              "route_agreement_rate": observed, "cohens_kappa": (observed-expected)/(1-expected) if expected < 1 else None,
              "disagreement_case_ids": [row["case_id"] for row in rows if not row["route_agrees"]],
              "status": "independent_labels_compiled_adjudication_pending", "human_origin": "supplied reviewer CSVs; verify authorship separately"}
    output.mkdir(parents=True, exist_ok=True)
    with (output / "adjudication.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    (output / "agreement.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2], Path(sys.argv[3]))
