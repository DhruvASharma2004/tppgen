# Repurposing-screen benchmark — result

Run 2026-12-20 against Open Targets and ClinicalTrials.gov as they stood that day.
Rules fixed in `REPURPOSE_RUBRIC.md` (v1.1) and committed before the first run.
Raw scores in `repurpose_scores.csv`. Reproduce with `python benchmark/run_repurpose.py`.

## The question

Twenty drugs that really were repurposed into a second disease. For each, the record of
that success is hidden from the screen, and it is asked: would this drug have been on
the table beforehand?

## Headline

**10 of 20 appear in the screen's candidates where a reader would see them** (top 25).
Median rank 6. Seven of the ten land in the top 10. Worst hit: 19.

Two more appear far down the list (bupropion at 54, naltrexone at 52) and are scored as
misses: a candidate nobody scrolls to is not a candidate.

## Why the other eight missed

| Reason | n | Cases |
|---|---|---|
| `no_shared_target` — the drug and the disease share no target in Open Targets | 5 | minoxidil, methotrexate, rituximab, colchicine, metformin |
| `cut_by_per_target_cap` — acts on a screened target, dropped by the screen's own ten-per-target limit | 2 | aspirin, ketamine |
| `drug_not_on_target` — the target is screened, but no drug-target link connects them | 1 | dimethyl fumarate |

The first row is the honest core of this benchmark. Minoxidil was found because
hypertension patients grew hair. Methotrexate and rituximab arrived in rheumatoid
arthritis from oncology by clinical observation. No screen built on shared targets can
reach those, and none should claim it could. They are in the case list precisely so the
number includes them.

Set them aside and the screen finds **10 of the 15 cases where shared-target evidence
exists at all**, with 2 more buried deep in the list.

## What this says about the screen

Two of the eight misses are the screen's own fault, not the data's. The per-target cap
keeps a promiscuous target from flooding the list, and it cost aspirin and ketamine:
both act on a target that was screened, and both sat below that target's tenth drug.
Uncapped they appear at ranks 135 and 113 — so lifting the cap would not have helped a
reader either. The cap is doing its job; what it reveals is that ranking inside a
crowded target is the weak part of the screen, not target selection.

The hits are ranked well. Where the screen finds a known success it usually puts it near
the top: thalidomide, hydroxychloroquine, topiramate and fingolimod all come first,
amantadine second.

## Limits of this number

- **It is an upper bound.** Open Targets' evidence today includes work published
  *because* each repurposing succeeded. Hiding the drug-disease record does not hide
  that. A screen run in 2005 would have scored lower, and there is no way from here to
  say how much.
- Twenty cases is a small sample, chosen by the author as well-documented successes.
  It is not a random draw from the space of repurposing attempts.
- Nothing here measures the candidates the screen produces that nobody has tried. There
  is no public ground truth for those, and this benchmark does not invent one.
- A hit means the drug appeared on a list. It does not mean the screen understood why
  it would work, or that a reader would have picked it out of thirty others.
- Open Targets changes between releases; a rerun on a later one will not reproduce these
  numbers exactly.
