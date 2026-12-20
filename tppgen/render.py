"""Render the draft as one self-contained HTML page."""
from __future__ import annotations

import html
import json
from datetime import date

from . import fields

BAND_LABEL = {
    "filled": "Drafted from public data",
    "benchmark": "Benchmark — current therapy",
    "gap": "Gap — you must supply this",
}

CSS = """
*{box-sizing:border-box}
body{margin:0;font:16px/1.6 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Helvetica,sans-serif;
     color:#15181d;background:#f6f7f9}
.wrap{max-width:860px;margin:0 auto;padding:48px 24px 96px}
main.wrap{padding-bottom:0}footer.wrap{padding-top:0}
h1{font-size:30px;line-height:1.25;margin:0 0 6px;letter-spacing:-.02em}
.sub{color:#5c6470;margin:0 0 28px;font-size:15px}
.ratio{display:flex;gap:8px;margin:0 0 36px;flex-wrap:wrap}
.pill{font-size:12.5px;padding:5px 11px;border-radius:999px;border:1px solid;font-weight:500}
.pill.filled{color:#15603a;border-color:#a9d9bf;background:#eaf7f0}
.pill.benchmark{color:#8a5a04;border-color:#f0d29a;background:#fdf6e7}
.pill.gap{color:#4b5563;border-color:#d7dbe0;background:#f0f2f4}
h2{font-size:13px;text-transform:uppercase;letter-spacing:.07em;color:#6b7280;
   margin:40px 0 12px;font-weight:600}
.field{background:#fff;border:1px solid #e3e6ea;border-radius:10px;padding:16px 18px;margin:0 0 10px}
.field.gap{background:#fbfcfd;border-style:dashed}
.flabel{font-weight:600;font-size:15px;margin:0 0 4px;display:flex;justify-content:space-between;
        align-items:baseline;gap:12px}
.band{font-size:11px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;text-align:right}
.band.filled{color:#15603a}.band.benchmark{color:#8a5a04}.band.gap{color:#6b7280}
.val{margin:0;font-size:14.5px;color:#262b33;word-break:break-word}
.note{margin:6px 0 0;font-size:13px;color:#6b7280;font-style:italic}
.cites{margin:8px 0 0;font-size:12.5px;color:#6b7280;display:flex;flex-wrap:wrap;gap:2px 10px}
.cites a{color:#2a5db0;text-decoration:none}
.cites a:hover{text-decoration:underline}
.tscroll{overflow-x:auto}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e3e6ea;
      border-radius:10px;overflow:hidden;font-size:13.5px}
th{text-align:left;background:#f0f2f5;padding:9px 12px;font-size:12px;text-transform:uppercase;
   letter-spacing:.05em;color:#5c6470}
td{padding:9px 12px;border-top:1px solid #eef0f3;vertical-align:top}
td a{color:#2a5db0;text-decoration:none}
.limits{margin-top:44px;padding:20px 22px;background:#fff;border:1px solid #e3e6ea;border-radius:10px}
.limits h3{margin:0 0 10px;font-size:14px}
.limits li{font-size:13.5px;color:#434a55;margin-bottom:6px}
footer,.more{margin-top:36px;font-size:12.5px;color:#5f6672}
.more{margin-top:10px}
"""

LIMITS = [
    "This tool drafts; it does not decide. Every drafted field is a starting point to revise.",
    "Seven fields cannot be filled from public data at all. They are named rather than invented.",
    "Public data skews toward success: registries and labels over-represent trials that read out "
    "well and drugs that were approved. A benchmark built only on those sets the bar in the wrong place.",
    "Registry data is self-reported and sometimes stale; endpoint wording is inconsistent across sponsors.",
    "No proprietary, internal or confidential data is used. Public APIs only.",
]


def _esc(x) -> str:
    return html.escape(str(x)) if x is not None else ""


def _field_html(f: dict) -> str:
    cites = "".join(
        f'<a href="{_esc(c.get("url"))}" target="_blank" rel="noopener">{_esc(c.get("name") or c.get("nct_id") or "source")}</a>'
        for c in f.get("citations", []) if c.get("url")
    )
    body = f'<p class="val">{_esc(f["value"])}</p>' if f.get("value") else ""
    note = f'<p class="note">{_esc(f["note"])}</p>' if f.get("note") else ""
    return f"""<div class="field {f['band']}">
  <p class="flabel"><span>{_esc(f['label'])}</span><span class="band {f['band']}">{BAND_LABEL[f['band']]}</span></p>
  {body}{note}
  {f'<p class="cites">{cites}</p>' if cites else ''}
</div>"""


def _table_html(rows: list[dict], limit: int = 40) -> str:
    head = ("<thead><tr><th scope=\"col\">Type</th><th scope=\"col\">Name</th><th scope=\"col\">Sponsor</th>"
            "<th scope=\"col\">Stage</th><th scope=\"col\">Status / mechanism</th></tr></thead>")
    body = ""
    for r in rows[:limit]:
        name = _esc(r.get("name"))
        if r.get("url"):
            name = f'<a href="{_esc(r["url"])}" target="_blank" rel="noopener">{name}</a>'
        body += (f"<tr><td>{_esc(r.get('kind'))}</td><td>{name}</td>"
                 f"<td>{_esc(r.get('sponsor'))}</td><td>{_esc(r.get('phase'))}</td>"
                 f"<td>{_esc(r.get('status'))}</td></tr>")
    more = f"<p class=\"more\">Showing {min(limit, len(rows))} of {len(rows)} records.</p>" if len(rows) > limit else ""
    return f'<section class="tscroll" tabindex="0" aria-label="Competitive landscape table"><table>{head}<tbody>{body}</tbody></table></section>{more}'


def render(disease: str, drafted: list[dict], competitors: list[dict]) -> str:
    counts = {b: sum(1 for f in drafted if f["band"] == b) for b in ("filled", "benchmark", "gap")}
    sections = ""
    for section in fields.SECTIONS:
        items = [f for f in drafted if f["section"] == section]
        if not items:
            continue
        sections += f"<h2>{_esc(section)}</h2>" + "".join(_field_html(f) for f in items)

    limits = "".join(f"<li>{_esc(x)}</li>" for x in LIMITS)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Draft TPP — {_esc(disease)}</title><style>{CSS}</style></head>
<body><main class="wrap">
<h1>Draft Target Product Profile</h1>
<p class="sub">{_esc(disease)} · generated {date.today().isoformat()} from public sources</p>
<div class="ratio">
  <span class="pill filled">{counts['filled']} drafted</span>
  <span class="pill benchmark">{counts['benchmark']} benchmarked</span>
  <span class="pill gap">{counts['gap']} gaps</span>
</div>
{sections}
<h2>Competitive landscape</h2>
{_table_html(competitors)}
<div class="limits"><h3>What this draft is not</h3><ul>{limits}</ul></div>
</main>
<footer class="wrap">Sources: ClinicalTrials.gov · openFDA · Open Targets · PubMed · FDA OOPD.
Generated by tppgen. Not medical, regulatory or investment advice.</footer>
</body></html>"""


REPURPOSE_LIMITS = [
    "A shortlist to read, not a prediction. Nothing here says a drug works in this disease.",
    "A drug is listed because its target is associated with the disease in public evidence. "
    "Association is not causation, and a target that matters in biology may not be druggable in a patient.",
    "The screen cannot see pharmacokinetics: whether the drug reaches the tissue, at what dose, "
    "or what it would do there. Nor can it see safety in this population.",
    "Public evidence is uneven. Well-studied targets dominate; a disease with little genetic evidence "
    "returns little, and that silence is about the literature, not about the biology.",
    "Drugs already studied in this indication are listed separately. That list is as useful as the "
    "candidates: it shows what has been tried, and sometimes why it stopped.",
    "Order: approved before clinical-stage, then drugs whose target already has something tried "
    "in this indication, then strength of evidence, then how many of the disease's targets the drug "
    "hits. Past that the order is alphabetical, and alphabetical is not a ranking.",
    "The 'studied for' column lists the diseases Open Targets records for this drug acting on "
    "this target. It is not the drug's full label: a drug can be approved for more than is shown, "
    "and 'not listed for this target' means the record is silent, not that the drug is unused. "
    "Read it as a plausibility check \u2014 a channel blocker studied only in eye surgery is a "
    "different proposition from one taken by mouth \u2014 and check the label before acting on it.",
    "Each target contributes a limited number of drugs, so one promiscuous target cannot flood the "
    "list. A fuller list per target is one query away in Open Targets.",
    "No proprietary, internal or confidential data is used. Public APIs only.",
]


def _evidence_label(ev: list[dict]) -> str:
    return ", ".join(f"{e['type']} {e['score']}" for e in ev[:3])


def _cand_rows(rows: list[dict], limit: int, show_studied: bool = False) -> str:
    body = ""
    for r in rows[:limit]:
        name = _esc(r.get("drug"))
        if r.get("url"):
            name = f'<a href="{_esc(r["url"])}" target="_blank" rel="noopener">{name}</a>'
        tgt = "".join(
            f'<a href="{_esc(t["url"])}" target="_blank" rel="noopener">{_esc(t["symbol"])}</a> '
            f'<span class="dim">{t["score"]}</span><br>' for t in r.get("targets", [])[:3])
        ev = _evidence_label((r.get("targets") or [{}])[0].get("evidence") or [])
        ind = r.get("indications") or []
        shown = "; ".join(ind[:3]) + (f" +{len(ind) - 3} more" if len(ind) > 3 else "")
        last = (f'<td>{_esc(r.get("studied_as") or "")}</td>' if show_studied
                else f'<td>{_esc(", ".join(r.get("precedent") or []) or "none")}</td>')
        body += (f"<tr><td>{name}</td><td>{_esc(shown or 'not listed for this target')}</td>"
                 f"<td>{_esc(r.get('stage'))}</td><td>{tgt}</td>"
                 f"<td>{_esc(ev)}</td>{last}</tr>")
    head = ("<thead><tr><th scope=\"col\">Drug</th><th scope=\"col\">Studied for, via this target</th>"
            "<th scope=\"col\">Furthest stage</th><th scope=\"col\">Target (association)</th>"
            "<th scope=\"col\">Evidence behind the target link</th>"
            f"<th scope=\"col\">{'Already studied as' if show_studied else 'Same target, already tried here'}</th></tr></thead>")
    more = (f'<p class="more">Showing {min(limit, len(rows))} of {len(rows)}.</p>'
            if len(rows) > limit else "")
    label = "Drugs already studied in this indication" if show_studied else "Repurposing candidates"
    return (f'<section class="tscroll" tabindex="0" aria-label="{label}">'
            f'<table>{head}<tbody>{body}</tbody></table></section>{more}')


def render_repurpose(result: dict, limit: int = 40) -> str:
    """One self-contained page: candidates, what was already tried, and the targets screened."""
    cands = result.get("candidates") or []
    approved = result.get("approved_candidates") or []
    already = result.get("already_studied") or []
    targets = result.get("targets") or []

    trows = "".join(
        f'<tr><td>{_esc(t.get("symbol"))}</td><td>{_esc(t.get("name"))}</td>'
        f'<td>{_esc(t.get("score"))}</td><td>{_esc(_evidence_label(t.get("evidence") or []))}</td>'
        f'<td>{_esc(t.get("n_drugs"))}</td></tr>' for t in targets)
    thead = ("<thead><tr><th scope=\"col\">Target</th><th scope=\"col\">Name</th>"
             "<th scope=\"col\">Association</th><th scope=\"col\">Evidence</th>"
             "<th scope=\"col\">Drugs found</th></tr></thead>")

    empty = ('<div class="field gap"><p class="val">No candidate passed the screen. '
             'For most rare diseases this is the honest answer: the associated targets have no '
             'drugs against them yet.</p></div>')
    limits = "".join(f"<li>{_esc(x)}</li>" for x in REPURPOSE_LIMITS)
    disease = result.get("disease") or result.get("disease_id") or ""
    nodrug = result.get("undrugged_targets") or []
    undrugged = ""
    if nodrug:
        names = ", ".join(_esc(t.get("symbol")) for t in nodrug)
        undrugged = (f'<div class="field gap"><p class="flabel"><span>No drug exists against '
                     f'{len(nodrug)} of the screened targets</span></p>'
                     f'<p class="val">{names}</p><p class="note">These sit at or near the top of the '
                     f'association list, so the candidates below act on lower-ranked targets. '
                     f'For most rare diseases the causal gene has no drug at all, and that is the '
                     f'finding, not a failure of the screen.</p></div>')
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Repurposing screen — {_esc(disease)}</title><style>{CSS}
.dim{{color:#8a919b}}</style></head>
<body><main class="wrap">
<h1>Drug-repurposing screen</h1>
<p class="sub">{_esc(disease)} · generated {date.today().isoformat()} from public sources</p>
<div class="ratio">
  <span class="pill filled">{len(approved)} approved elsewhere</span>
  <span class="pill benchmark">{len(cands) - len(approved)} clinical-stage</span>
  <span class="pill gap">{len(already)} already studied here</span>
</div>
{undrugged}
<h2>Candidates — act on an associated target, not yet studied here</h2>
{_cand_rows(cands, limit) if cands else empty}
<h2>Already studied in this indication</h2>
{_cand_rows(already, limit, show_studied=True) if already else
 '<div class="field gap"><p class="val">No drug in Open Targets or ClinicalTrials.gov has been studied here.</p></div>'}
<h2>Targets screened</h2>
<section class="tscroll" tabindex="0" aria-label="Targets screened"><table>{thead}<tbody>{trows}</tbody></table></section>
<div class="limits"><h3>What this screen is not</h3><ul>{limits}</ul></div>
</main>
<footer class="wrap">Sources: Open Targets · ClinicalTrials.gov.
Generated by tppgen. Not medical, regulatory or investment advice.</footer>
</body></html>"""
