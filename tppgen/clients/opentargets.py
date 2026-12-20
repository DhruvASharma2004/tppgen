"""Open Targets Platform GraphQL API. CC0, no key, one endpoint.

Used for two things: resolving free text to an EFO/MONDO term, and pulling
mechanism and known-drug context for that disease.
"""
from __future__ import annotations

import re

from ._http import request
from .. import cache

ENDPOINT = "https://api.platform.opentargets.org/api/v4/graphql"

SEARCH_QUERY = """
query DiseaseSearch($q: String!) {
  search(queryString: $q, entityNames: ["disease"], page: {index: 0, size: 8}) {
    hits { id name description }
  }
}
"""

DISEASE_QUERY = """
query DiseaseDetail($efoId: String!) {
  disease(efoId: $efoId) {
    id
    name
    description
    therapeuticAreas { id name }
    drugAndClinicalCandidates {
      count
      rows {
        maxClinicalStage
        drug {
          id
          name
          drugType
          mechanismsOfAction {
            uniqueActionTypes
            rows { mechanismOfAction actionType targetName }
          }
        }
      }
    }
    associatedTargets(page: {index: 0, size: 15}) {
      rows { score datatypeScores { id score } target { id approvedSymbol approvedName } }
    }
  }
}
"""


TARGET_DRUGS_QUERY = """
query TargetDrugs($id: String!) {
  target(ensemblId: $id) {
    id
    approvedSymbol
    drugAndClinicalCandidates {
      count
      rows {
        maxClinicalStage
        drug {
          id
          name
          drugType
          maximumClinicalStage
          parentMolecule { id name }
          mechanismsOfAction { rows { mechanismOfAction actionType } }
        }
        diseases { disease { id name } }
      }
    }
  }
}
"""


def _gql(query: str, variables: dict) -> dict:
    payload = {"query": query, "variables": variables}
    cached = cache.get("opentargets", payload)
    if cached is not None:
        return cached
    data = request("POST", ENDPOINT, json=payload)
    if "errors" in data:
        raise RuntimeError(f"Open Targets rejected the query: {data['errors']}")
    result = data.get("data", {})
    cache.put("opentargets", payload, result)
    return result


def search_disease(text: str) -> list[dict]:
    """Candidate ontology terms for free text. The user confirms one before anything runs."""
    hits = _gql(SEARCH_QUERY, {"q": text}).get("search", {}).get("hits", []) or []
    return [
        {
            "id": h.get("id"),
            "name": h.get("name"),
            "description": (h.get("description") or "")[:200],
            "url": f"https://platform.opentargets.org/disease/{h.get('id')}",
        }
        for h in hits
    ]


_ROMAN = {"i": 4, "ii": 3, "iii": 2, "iv": 1}


def pretty_stage(stage: str | None) -> str:
    """APPROVAL -> Approved, PHASE_2_3 -> Phase 2/3."""
    t = (stage or "").strip()
    if not t:
        return "Unknown"
    if t.upper().startswith("APPROV"):
        return "Approved"
    if t.upper().startswith(("PHASE", "EARLY_PHASE")):
        parts = [p for p in t.upper().replace("EARLY_PHASE", "EARLY PHASE").split("_") if p]
        nums = [p for p in parts if p.isdigit()]
        head = "Early phase" if t.upper().startswith("EARLY") else "Phase"
        return f"{head} {'/'.join(nums)}" if nums else head
    return t.replace("_", " ").capitalize() if t.isupper() else t


def stage_rank(stage: str | None) -> int:
    """Map a clinical stage to a sort rank, 0 = approved.

    Open Targets spells this field inconsistently across releases ("Approved",
    "Phase IV", "Phase 4", a bare "4"), so parse rather than match a fixed table.
    """
    t = (stage or "").strip().lower()
    if not t:
        return 9
    if "approv" in t or "market" in t:
        return 0
    token = t.replace("phase", "").strip()
    if token in _ROMAN:
        return _ROMAN[token]
    for digit, rank in (("4", 1), ("3", 2), ("2", 3), ("1", 4)):
        if digit in token:
            return rank
    return 9


def disease_detail(efo_id: str) -> dict:
    disease = _gql(DISEASE_QUERY, {"efoId": efo_id}).get("disease") or {}
    cand = (disease.get("drugAndClinicalCandidates") or {}).get("rows") or []
    targets = (disease.get("associatedTargets") or {}).get("rows") or []


    known: list[dict] = []
    seen_drugs: set[str] = set()
    for row in cand:
        drug = row.get("drug") or {}
        dname = drug.get("name")
        if not dname or dname.lower() in seen_drugs:
            continue
        seen_drugs.add(dname.lower())
        moa_rows = ((drug.get("mechanismsOfAction") or {}).get("rows")) or []
        first = moa_rows[0] if moa_rows else {}
        known.append(
            {
                "drug": drug.get("name"),
                "type": drug.get("drugType"),
                "mechanism": first.get("mechanismOfAction"),
                "action_type": first.get("actionType"),
                "phase": pretty_stage(row.get("maxClinicalStage")),
                "rank": stage_rank(row.get("maxClinicalStage")),
                "target": first.get("targetName"),
            }
        )

    # Score each drug against the disease's top associated targets. Many drugs
    # trialled in a disease treat its complications rather than the disease
    # itself (antibiotics in cystic fibrosis), and those should not be presented
    # as the disease's mechanism.
    def _words(text: str) -> set[str]:
        return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 2}

    # Exact symbols (CFTR) and the word sets of each target's full name. A
    # mechanism string usually spells the target out ("cystic fibrosis
    # transmembrane conductance regulator"), so a symbol match alone never
    # fires; word overlap against the full name catches it.
    symbols: set[str] = set()
    name_words: list[set[str]] = []
    for r in targets[:5]:
        t = r.get("target") or {}
        if t.get("approvedSymbol"):
            symbols.add(t["approvedSymbol"].lower())
        if t.get("approvedName"):
            ws = _words(t["approvedName"])
            if ws:
                name_words.append(ws)

    for entry in known:
        blob = f"{entry.get('mechanism') or ''} {entry.get('target') or ''}"
        tokens = _words(blob)
        hit = any(sym in tokens for sym in symbols)
        if not hit:
            for ws in name_words:
                if len(ws & tokens) / len(ws) >= 0.6:
                    hit = True
                    break
        entry["on_target"] = hit

    # Most advanced first; within a stage, drugs acting on the disease's own
    # targets ahead of those treating its complications.
    known.sort(key=lambda d: (d["rank"], not d["on_target"], d["drug"] or ""))

    return {
        "id": disease.get("id"),
        "name": disease.get("name"),
        "description": disease.get("description"),
        "therapeutic_areas": [t.get("name") for t in (disease.get("therapeuticAreas") or [])],
        "known_drugs": known,
        "top_targets": [
            {
                "id": (r.get("target") or {}).get("id"),
                "symbol": (r.get("target") or {}).get("approvedSymbol"),
                "name": (r.get("target") or {}).get("approvedName"),
                "score": round(r.get("score") or 0, 3),
                "evidence": [
                    {"type": (d.get("id") or "").replace("_", " "), "score": round(d.get("score") or 0, 2)}
                    for d in sorted(r.get("datatypeScores") or [],
                                    key=lambda d: -(d.get("score") or 0))[:3]
                ],
            }
            for r in targets
        ],
        "url": f"https://platform.opentargets.org/disease/{disease.get('id')}" if disease.get("id") else None,
    }


def target_drugs(ensembl_id: str) -> list[dict]:
    """Every drug and clinical candidate acting on one target, with the diseases it was studied in.

    This is the raw material for the repurposing screen: a drug already approved
    somewhere, acting on a target this disease is associated with, is a candidate
    worth a human reading. The diseases list is what rules out the ones already
    tried here.
    """
    target = _gql(TARGET_DRUGS_QUERY, {"id": ensembl_id}).get("target") or {}
    out = []
    for row in (target.get("drugAndClinicalCandidates") or {}).get("rows") or []:
        drug = row.get("drug") or {}
        if not drug.get("name"):
            continue
        moa = [m.get("mechanismOfAction") for m in
               ((drug.get("mechanismsOfAction") or {}).get("rows") or []) if m.get("mechanismOfAction")]
        diseases = [d.get("disease") for d in (row.get("diseases") or []) if d.get("disease")]
        stage = drug.get("maximumClinicalStage") or row.get("maxClinicalStage")
        parent = drug.get("parentMolecule") or {}
        out.append(
            {
                "drug": drug.get("name"),
                "parent": parent.get("name"),
                "drug_id": drug.get("id"),
                "type": drug.get("drugType"),
                "mechanisms": moa,
                "stage": pretty_stage(stage),
                "rank": stage_rank(stage),
                "diseases": [{"id": d.get("id"), "name": d.get("name")} for d in diseases],
                "url": f"https://platform.opentargets.org/drug/{drug.get('id')}" if drug.get("id") else None,
            }
        )
    return out


def drug_targets(name: str) -> dict:
    """The targets one drug acts on, looked up by name.

    Used by the repurposing benchmark to tell apart the two ways a screen can
    miss a drug: the drug shares no target with the disease at all, or it does
    and the screen did not reach that target.
    """
    hits = (_gql(
        "query S($q: String!) { search(queryString: $q, entityNames: [\"drug\"]) "
        "{ hits { id name } } }", {"q": name}).get("search") or {}).get("hits") or []
    match = next((h for h in hits if (h.get("name") or "").lower() == name.lower()), None) \
        or (hits[0] if hits else None)
    if not match:
        return {"id": None, "name": None, "targets": []}
    drug = _gql(
        "query D($id: String!) { drug(chemblId: $id) { name mechanismsOfAction "
        "{ rows { targets { id approvedSymbol } } } } }", {"id": match["id"]}).get("drug") or {}
    targets = {}
    for row in ((drug.get("mechanismsOfAction") or {}).get("rows") or []):
        for t in row.get("targets") or []:
            if t.get("id"):
                targets[t["id"]] = t.get("approvedSymbol")
    return {"id": match["id"], "name": drug.get("name") or match.get("name"), "targets": targets}
