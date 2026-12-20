# Repurposing-screen benchmark rubric (v1.1)

Fixed before any run of this benchmark. Committed with a timestamp so the rules cannot
change after the results are seen. Any later change gets a new version number and a
stated reason, and the old numbers stay published.

## Question

A drug that was already approved for one disease later turns out to work in another.
Twenty such cases are listed in `repurposing_cases.csv`. For each one:

**Would the screen have put that drug on the table, before anyone tried it there?**

## How the known answer is hidden

Open Targets today records every one of these drug-disease pairs, so an unblinded run
would score itself. Each case is run with `blind="<drug>"`: the screen is told to treat
that one drug as never studied in that indication, which is the state of the record
before the repurposing happened. Nothing else is changed. The blinding affects one drug
per run and is implemented in `tppgen.repurpose.screen`, not in the benchmark script.

This is an approximation, not a time machine. Target-disease associations in Open
Targets today include evidence published *because* the repurposing worked. Where a
case is carried by that evidence the screen gets credit it would not have earned at the
time, so the hit rate here is an upper bound. This limit is stated with the result, not
once in a footnote.

## Run settings

`max_targets=15`, `per_target=10`, trials capped at 300 per disease. Fixed here; a
different setting is a different benchmark.

## Score categories

Each case gets exactly one score:

- **found**: the blinded drug appears among the screen's candidates.
- **found, not ranked**: it appears, but below rank 25, where a human reader would
  plausibly stop.
- **missed**: it does not appear.
- **unscorable**: the screen could not run (disease id resolves to nothing, API failure).
  Reported separately and excluded from the rate.

A hit counts only if the drug matched is the same molecule, salt forms folded together,
as `tppgen.repurpose.canonical` already does.

## Reported numbers

1. **Hit rate** = found / (found + found-not-ranked + missed).
2. **Rank distribution** of the hits: median and worst rank, and how many landed in the
   top 10.
3. **Why each miss missed**, computed mechanically, not judged, in one of three classes:
   - `target_not_in_top_n`: the drug acts on a target of this disease, but that target
     sits below the screened cut-off.
   - `cut_by_per_target_cap`: the drug acts on a screened target, but that target
     contributed its quota of drugs before reaching it. The screen's own filter lost it.
   - `drug_not_on_target`: Open Targets lists no drug-target link that connects this
     drug to any screened target.
   - `no_shared_target`: the drug and the disease share no target at all in Open Targets.

The third class is the honest one. Many real repurposing successes were found by a
clinician noticing something, not by target biology: minoxidil grew hair on hypertension
patients, and no amount of target evidence predicts that. A screen built on shared
targets cannot find those, and a benchmark that hid it would be worthless. The split
between the three classes is the actual result of this benchmark; the headline rate is
secondary.

## Change log

**v1.1** — added the `cut_by_per_target_cap` miss class. The first run classified three
misses (aspirin, ketamine, dimethyl fumarate) as `drug_not_on_target`. Checking by hand
showed two of them act on a target the screen did screen, and were dropped only because
that target had already contributed its ten drugs. The original class would have blamed
the data for the screen's own filter. **No score changed**: the categories, the run
settings and the headline rate are untouched, and this class only splits an existing
one. The v1 numbers stand as published.

## Procedure

1. This rubric and `repurposing_cases.csv` are committed before any run.
2. `python benchmark/run_repurpose.py` runs every case once and writes
   `benchmark/repurpose_scores.csv` and `benchmark/REPURPOSE_REPORT.md`.
3. Scoring is mechanical: no case is judged by hand, so the run can be repeated by
   anyone with the same code.
4. Open Targets changes between releases. The report records the date and the data
   version, and a rerun on a later release will not reproduce these numbers exactly.

## What this benchmark does not measure

Whether any of these drugs work. Whether the screen's other candidates are any good
(there is no public ground truth for a drug nobody has tried). Whether a ranked
candidate is safe, reaches the tissue, or is worth a trial. It measures one thing:
recall of known successes by shared-target evidence.
