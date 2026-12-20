"""Score the repurposing screen against known repurposing successes.

    python benchmark/run_repurpose.py            # every case
    python benchmark/run_repurpose.py --limit 3  # a quick check

Rules are fixed in REPURPOSE_RUBRIC.md, committed before this ever ran.
Scoring is mechanical: nothing here is judged by hand.
"""
from __future__ import annotations

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from tppgen import repurpose  # noqa: E402
from tppgen.clients import clinicaltrials, opentargets  # noqa: E402

MAX_TARGETS = 15      # fixed by the rubric
PER_TARGET = 10
MAX_STUDIES = 300
RANKED_CUTOFF = 25    # below this a reader would plausibly stop
DEEP_TARGETS = 50     # only to classify a miss, never to score a hit


def rank_of(drug: str, result: dict) -> int | None:
    want = drug.strip().lower()
    for i, c in enumerate(result.get("candidates") or [], start=1):
        if repurpose.canonical(c) == want or (c.get("drug") or "").lower() == want:
            return i
    return None


def classify_miss(drug: str, disease: dict, studies: list[dict]) -> str:
    """Why the screen missed: mechanically, from the records, not by judgement."""
    # Widen the target cut-off first: does the drug appear if more of the
    # disease's targets are screened?
    deep = repurpose.screen(disease, studies, opentargets.target_drugs,
                            max_targets=DEEP_TARGETS, per_target=PER_TARGET, blind=drug)
    if rank_of(drug, deep):
        return "target_not_in_top_n"
    # Then lift the per-target cap. A drug can act on a screened target and still
    # be cut, because only the first `per_target` drugs on that target are kept.
    # That is the screen's own filter losing a real candidate, and it is a
    # different failure from the record not linking the drug at all.
    uncapped = repurpose.screen(disease, studies, opentargets.target_drugs,
                                max_targets=MAX_TARGETS, per_target=1000, blind=drug)
    if rank_of(drug, uncapped):
        return "cut_by_per_target_cap"
    try:
        info = opentargets.drug_targets(drug)
    except Exception:
        return "drug_not_on_target"
    drug_targets = set(info.get("targets") or {})
    if not drug_targets:
        return "drug_not_on_target"
    disease_targets = {t.get("id") for t in (disease.get("top_targets") or [])}
    return "drug_not_on_target" if drug_targets & disease_targets else "no_shared_target"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()

    cases = list(csv.DictReader((HERE / "repurposing_cases.csv").open()))[: args.limit]
    rows = []
    for n, case in enumerate(cases, start=1):
        drug, efo = case["drug"], case["efo_id"]
        print(f"[{n}/{len(cases)}] {drug} -> {case['disease']}", flush=True)
        row = {**case, "score": "", "rank": "", "n_candidates": "", "miss_reason": "", "note": ""}
        try:
            disease = opentargets.disease_detail(efo)
            if not disease.get("name"):
                raise ValueError("disease id resolves to nothing")
            try:
                studies = list(clinicaltrials.studies(disease["name"], max_studies=MAX_STUDIES))
            except Exception as exc:
                studies = []
                row["note"] = f"trials unavailable: {exc}"
            result = repurpose.screen(disease, studies, opentargets.target_drugs,
                                      max_targets=MAX_TARGETS, per_target=PER_TARGET, blind=drug)
            row["n_candidates"] = len(result["candidates"])
            r = rank_of(drug, result)
            if r is None:
                row["score"] = "missed"
                row["miss_reason"] = classify_miss(drug, disease, studies)
            else:
                row["rank"] = r
                row["score"] = "found" if r <= RANKED_CUTOFF else "found, not ranked"
        except Exception as exc:
            row["score"] = "unscorable"
            row["note"] = str(exc)[:200]
        print(f"      {row['score']}{' #' + str(row['rank']) if row['rank'] else ''}"
              f"{' (' + row['miss_reason'] + ')' if row['miss_reason'] else ''}", flush=True)
        rows.append(row)

    out = HERE / "repurpose_scores.csv"
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    scored = [r for r in rows if r["score"] != "unscorable"]
    found = [r for r in scored if r["score"] == "found"]
    ranks = sorted(int(r["rank"]) for r in found)
    reasons = {}
    for r in scored:
        if r["miss_reason"]:
            reasons[r["miss_reason"]] = reasons.get(r["miss_reason"], 0) + 1
    print(f"\n{len(found)}/{len(scored)} found in the top {RANKED_CUTOFF}")
    if ranks:
        print(f"median rank {ranks[len(ranks)//2]}, worst {ranks[-1]}, "
              f"{sum(1 for x in ranks if x <= 10)} in the top 10")
    for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]):
        print(f"  {k}: {v}")
    print(f"\nWritten to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
