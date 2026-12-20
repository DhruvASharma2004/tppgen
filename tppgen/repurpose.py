"""Drug-repurposing screen on public data.

The question this answers: which drugs that already exist act on a target that
public evidence links to this disease, and have not been tried here yet?

That is a shortlist to read, not a prediction. A drug reaches the list because
of where its target sits in the evidence, never because a model scored it. The
screen cannot see whether the drug reaches the tissue, what it would do at a
tolerable dose, or whether the target matters causally. Those limits are printed
with the results, not buried.

Sources: Open Targets (target-disease associations, drug mechanisms, the
diseases each drug was studied in) and ClinicalTrials.gov (trials in this
indication, to catch what Open Targets has not indexed).
"""
from __future__ import annotations

import re

# A target linked to a disease only by text-mining is a weak starting point: the
# link may be one sentence in one paper. Genetic and somatic-mutation evidence
# is what makes a repurposing candidate worth a read, so each candidate carries
# the evidence types behind its target.
STRONG_EVIDENCE = {"genetic association", "somatic mutation", "known drug", "affected pathway"}

# Open Targets lists a drug under every disease term it was studied in, parents
# included, so an exact id match is not enough: a drug tried in "myotonic
# dystrophy type 1" is not new in "myotonic dystrophy".
GENERIC_WORDS = {"disease", "disorder", "syndrome", "type", "deficiency", "the", "and",
                 "with", "congenital", "familial", "hereditary", "of", "chronic", "acute"}


def canonical(entry: dict) -> str:
    """Salt forms are the same drug: MEXILETINE HYDROCHLORIDE folds into MEXILETINE.

    Open Targets names the parent molecule when it has one; where it does not,
    strip the salt words off the end of the name.
    """
    name = entry.get("parent") or entry.get("drug") or ""
    name = re.sub(r"\s+(hydro(chloride|bromide)|chloride|bromide|sulfate|sulphate|phosphate|"
                  r"acetate|citrate|tartrate|maleate|mesylate|besylate|succinate|fumarate|"
                  r"sodium|potassium|calcium|magnesium|dihydrate|monohydrate|anhydrous)$",
                  "", name.strip(), flags=re.I)
    return name.strip().lower()


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
            if len(w) > 2 and w not in GENERIC_WORDS}


def _same_indication(disease_id: str, disease_words: set[str], entry: dict) -> dict | None:
    """The disease record that makes this drug already-studied here, or None."""
    for d in entry.get("diseases") or []:
        if d.get("id") == disease_id:
            return d
        other = _words(d.get("name"))
        if other and disease_words and (other <= disease_words or disease_words <= other):
            return d
    return None


def _trial_hits(drug: str, studies: list[dict]) -> list[dict]:
    """Trials in this indication whose interventions name the drug."""
    needle = (drug or "").lower()
    if len(needle) < 4:
        return []
    hits = []
    for s in studies:
        names = " ".join((i.get("name") or "") for i in s.get("interventions") or []).lower()
        if needle in names:
            hits.append({"nct_id": s.get("nct_id"), "url": s.get("url"), "phase": s.get("phase"),
                         "status": s.get("status")})
    return hits


def screen(disease: dict, studies: list[dict], fetch_target_drugs, max_targets: int = 8,
           per_target: int = 10, blind: str | None = None) -> dict:
    """Rank existing drugs against one disease's associated targets.

    `disease` is opentargets.disease_detail output; `fetch_target_drugs` is
    opentargets.target_drugs (injected so the screen can be tested offline).
    Returns candidates, drugs already studied here, and the targets screened.
    A promiscuous target (a sodium channel binds every local anaesthetic) would
    otherwise flood the list, so each target contributes at most `per_target`.

    `blind` names one drug to treat as never studied in this indication, whatever
    the record says. It exists for the benchmark: to ask whether the screen would
    have surfaced a known repurposing success before anyone tried it, the record
    of it having been tried has to be hidden. It changes nothing else.
    """
    blinded = (blind or "").strip().lower()
    disease_id = disease.get("id") or ""
    disease_words = _words(disease.get("name"))
    targets = [t for t in (disease.get("top_targets") or []) if t.get("id")][:max_targets]

    candidates: dict[str, dict] = {}
    already: dict[str, dict] = {}
    screened: list[dict] = []
    failed: list[str] = []

    for t in targets:
        try:
            rows = fetch_target_drugs(t["id"])
        except Exception as exc:  # one dead target must not lose the whole screen
            failed.append(f"{t.get('symbol')}: {exc}")
            continue
        screened.append({**t, "n_drugs": len(rows)})
        strong = any(e["type"] in STRONG_EVIDENCE for e in t.get("evidence") or [])
        kept = 0
        for row in rows:
            key = canonical(row)
            if not key:
                continue
            here = None if (blinded and key == blinded) else \
                _same_indication(disease_id, disease_words, row)
            bucket = already if here else candidates
            entry = bucket.get(key)
            if entry is None:
                if bucket is candidates and kept >= per_target:
                    continue
                entry = {**row, "drug": (row.get("parent") or row.get("drug")),
                         "targets": [], "studied_as": here.get("name") if here else None,
                         "strong_evidence": False}
                bucket[key] = entry
                if bucket is candidates:
                    kept += 1
            # One drug can appear under a target more than once (several trial
            # records); the target is still one target.
            if t.get("symbol") not in {x["symbol"] for x in entry["targets"]}:
                entry["targets"].append(
                    {"symbol": t.get("symbol"), "score": t.get("score"),
                     "evidence": t.get("evidence") or [],
                     "url": f"https://platform.opentargets.org/evidence/{t['id']}/{disease_id}"})
            entry["strong_evidence"] = entry["strong_evidence"] or strong
            entry["top_score"] = max(entry.get("top_score", 0), t.get("score") or 0)

    # A drug already in trials here is not a candidate, whatever Open Targets
    # has indexed: check the registry too.
    for key, entry in list(candidates.items()):
        if blinded and key == blinded:
            continue
        hits = _trial_hits(entry["drug"], studies)
        if hits:
            entry["trials"] = hits
            entry["studied_as"] = f"{len(hits)} trial(s) in this indication"
            already[key] = candidates.pop(key)

    # A drug already tried here that shares a target is precedent, not a
    # disqualification: it is the strongest public hint that the target is worth
    # attacking in this disease, and it belongs beside the candidates.
    precedent: dict[str, list[str]] = {}
    for e in already.values():
        for t in e.get("targets") or []:
            precedent.setdefault(t["symbol"], []).append(e["drug"])
    for e in candidates.values():
        names = sorted({n for t in e.get("targets") or [] for n in precedent.get(t["symbol"], [])})
        e["precedent"] = names

    # What the drug is actually used for is the fastest plausibility check a
    # reader has: a channel blocker used only as a local anaesthetic reads very
    # differently from one taken daily by mouth. The screen cannot make that
    # judgement, so it shows the indications and lets the reader make it.
    for e in list(candidates.values()) + list(already.values()):
        names = []
        for d in e.get("diseases") or []:
            n = d.get("name")
            if n and n not in names:
                names.append(n)
        e["indications"] = names
        e["n_indications"] = len(names)
        e["n_targets"] = len(e.get("targets") or [])

    def order(e: dict) -> tuple:
        # Approved drugs first (they can be repurposed soonest), then the
        # strength of the target link. No composite score: both are shown.
        # Hitting several of the disease's targets is real mechanistic overlap,
        # so it outranks hitting one. Beyond that the order is alphabetical:
        # nothing in public data ranks two equal candidates honestly.
        return (e.get("rank", 9), not e.get("precedent"), not e.get("strong_evidence"),
                -(e.get("n_targets") or 0), -(e.get("top_score") or 0), e.get("drug") or "")

    ranked = sorted(candidates.values(), key=order)
    return {
        "disease": disease.get("name"),
        "disease_id": disease_id,
        "disease_url": disease.get("url"),
        "targets": screened,
        "candidates": ranked,
        "approved_candidates": [c for c in ranked if c.get("rank") == 0],
        "already_studied": sorted(already.values(), key=order),
        "failed_targets": failed,
        "undrugged_targets": [t for t in screened if not t["n_drugs"]],
        "per_target": per_target,
        "blind": blind,
    }
