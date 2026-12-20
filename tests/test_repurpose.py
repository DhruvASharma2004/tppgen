"""Offline tests for the repurposing screen. No network: the target lookup is injected."""
import unittest

from tppgen import repurpose


DISEASE = {
    "id": "MONDO_0000001",
    "name": "example myopathy",
    "url": "https://platform.opentargets.org/disease/MONDO_0000001",
    "top_targets": [
        {"id": "ENSG_A", "symbol": "AAA", "score": 0.9,
         "evidence": [{"type": "genetic association", "score": 0.9}]},
        {"id": "ENSG_B", "symbol": "BBB", "score": 0.4,
         "evidence": [{"type": "literature", "score": 0.6}]},
    ],
}


def drug(name, stage="APPROVAL", diseases=(), parent=None):
    return {"drug": name, "parent": parent, "drug_id": name, "type": "Small molecule",
            "mechanisms": [f"{name} inhibitor"], "stage": "Approved" if stage == "APPROVAL" else stage,
            "rank": 0 if stage == "APPROVAL" else 3,
            "diseases": [{"id": i, "name": n} for i, n in diseases], "url": None}


class TestScreen(unittest.TestCase):
    def fetch(self, mapping):
        return lambda tid: mapping.get(tid, [])

    def test_drug_studied_in_this_disease_is_not_a_candidate(self):
        f = self.fetch({"ENSG_A": [drug("ALPHA", diseases=[("MONDO_0000001", "example myopathy")])]})
        r = repurpose.screen(DISEASE, [], f)
        self.assertEqual([], [c["drug"] for c in r["candidates"]])
        self.assertEqual(["ALPHA"], [c["drug"] for c in r["already_studied"]])

    def test_same_disease_by_name_counts_as_studied(self):
        """A parent or child term is the same indication for this purpose."""
        f = self.fetch({"ENSG_A": [drug("ALPHA", diseases=[("MONDO_9", "example myopathy type 1")])]})
        r = repurpose.screen(DISEASE, [], f)
        self.assertEqual(["ALPHA"], [c["drug"] for c in r["already_studied"]])

    def test_trial_in_this_indication_moves_drug_out_of_candidates(self):
        f = self.fetch({"ENSG_A": [drug("ALPHA", diseases=[("MONDO_X", "other disease")])]})
        studies = [{"nct_id": "NCT1", "url": "u", "phase": "PHASE2", "status": "COMPLETED",
                    "interventions": [{"type": "DRUG", "name": "Alpha 50 mg"}]}]
        r = repurpose.screen(DISEASE, studies, f)
        self.assertEqual([], r["candidates"])
        self.assertEqual("1 trial(s) in this indication", r["already_studied"][0]["studied_as"])

    def test_salt_forms_fold_into_one_drug(self):
        f = self.fetch({"ENSG_A": [drug("ALPHA", diseases=[("MONDO_X", "other")]),
                                   drug("ALPHA HYDROCHLORIDE", diseases=[("MONDO_X", "other")],
                                        parent="ALPHA")]})
        r = repurpose.screen(DISEASE, [], f)
        self.assertEqual(["ALPHA"], [c["drug"] for c in r["candidates"]])

    def test_per_target_cap_keeps_one_target_from_flooding(self):
        many = [drug(f"D{i}", diseases=[("MONDO_X", "other")]) for i in range(30)]
        r = repurpose.screen(DISEASE, [], self.fetch({"ENSG_A": many}), per_target=5)
        self.assertEqual(5, len(r["candidates"]))

    def test_approved_rank_above_clinical_stage(self):
        f = self.fetch({"ENSG_A": [drug("CLIN", stage="Phase 2", diseases=[("MONDO_X", "other")]),
                                   drug("APPR", diseases=[("MONDO_X", "other")])]})
        r = repurpose.screen(DISEASE, [], f)
        self.assertEqual(["APPR", "CLIN"], [c["drug"] for c in r["candidates"]])
        self.assertEqual(["APPR"], [c["drug"] for c in r["approved_candidates"]])

    def test_precedent_names_same_target_drugs_already_tried_here(self):
        f = self.fetch({"ENSG_A": [drug("TRIED", diseases=[("MONDO_0000001", "example myopathy")]),
                                   drug("NEW", diseases=[("MONDO_X", "other")])]})
        r = repurpose.screen(DISEASE, [], f)
        self.assertEqual(["TRIED"], r["candidates"][0]["precedent"])

    def test_drug_hitting_more_targets_ranks_above_one_hitting_fewer(self):
        """Mechanistic overlap is real evidence; alphabetical order is not."""
        f = self.fetch({"ENSG_A": [drug("ZEBRA", diseases=[("X", "other")]),
                                   drug("APPLE", diseases=[("X", "other")])],
                        "ENSG_B": [drug("ZEBRA", diseases=[("X", "other")])]})
        r = repurpose.screen(DISEASE, [], f)
        self.assertEqual(["ZEBRA", "APPLE"], [c["drug"] for c in r["candidates"]])

    def test_indications_are_listed_and_deduplicated(self):
        f = self.fetch({"ENSG_A": [drug("ALPHA", diseases=[("X", "other"), ("Y", "other"),
                                                           ("Z", "second")])]})
        r = repurpose.screen(DISEASE, [], f)
        self.assertEqual(["other", "second"], r["candidates"][0]["indications"])

    def test_undrugged_targets_are_reported(self):
        r = repurpose.screen(DISEASE, [], self.fetch({"ENSG_B": [drug("BETA", diseases=[("X", "o")])]}))
        self.assertEqual(["AAA"], [t["symbol"] for t in r["undrugged_targets"]])

    def test_one_failing_target_does_not_lose_the_screen(self):
        def f(tid):
            if tid == "ENSG_A":
                raise RuntimeError("API down")
            return [drug("BETA", diseases=[("X", "other")])]
        r = repurpose.screen(DISEASE, [], f)
        self.assertEqual(["BETA"], [c["drug"] for c in r["candidates"]])
        self.assertEqual(1, len(r["failed_targets"]))

    def test_no_duplicate_target_rows_per_drug(self):
        twice = [drug("ALPHA", diseases=[("X", "other")]), drug("ALPHA", diseases=[("X", "other")])]
        r = repurpose.screen(DISEASE, [], self.fetch({"ENSG_A": twice}))
        self.assertEqual(1, len(r["candidates"][0]["targets"]))


if __name__ == "__main__":
    unittest.main()
