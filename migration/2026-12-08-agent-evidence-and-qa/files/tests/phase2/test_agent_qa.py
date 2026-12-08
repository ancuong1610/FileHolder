"""Agent QA harness: offline, no provider calls."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from document_compare.phase2.workflow.saved_workspace import SavedWorkspaceGateway

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("agent_qa", ROOT / "tools" / "agent_qa.py")
qa = importlib.util.module_from_spec(_spec)
sys.modules["agent_qa"] = qa
_spec.loader.exec_module(qa)


class BadClient:
    """Invents IDs and numbers, never refuses."""

    def invoke(self, prompt, system_message):
        text = "CHANGE-000777 wurde bestätigt geändert, es sind 42."
        return json.dumps({"action": "final", "answer": text}) if "controller" in system_message else text


class AgentQaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from document_compare.__main__ import main as cli
        cls.temp = TemporaryDirectory(prefix="agent qa ")
        cls.root = Path(cls.temp.name) / "demo"
        cli(["demo", "--fixture", "crr3", "--root", str(cls.root)])
        cls.gateway = SavedWorkspaceGateway(cls.root)
        cls.universe = qa.collect_universe(cls.gateway)
        cls.cases = qa.build_cases(cls.gateway, cls.universe)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_cases_cover_every_category(self):
        self.assertEqual({c.category for c in self.cases}, {"count", "values", "uncertainty", "refusal", "topic", "overview"})

    def test_oracle_scores_full_marks(self):
        results = qa.run(qa.OracleClient({c.question: c.oracle for c in self.cases}), self.gateway, self.cases, self.universe)
        self.assertEqual(qa.scorecard(results)["agent"]["accuracy"], 1.0)

    def test_fabricating_model_is_penalised_and_flagged(self):
        card = qa.scorecard(qa.run(BadClient(), self.gateway, self.cases, self.universe))
        for system in ("agent", "baseline"):
            self.assertLess(card[system]["accuracy"], 0.5)
            self.assertGreater(card[system]["hallucinated_id_answers"], 0)

    def test_scoring_ignores_markdown_and_field_names_but_catches_false_claims(self):
        check = next(c.check for c in self.cases if c.category == "uncertainty")
        self.assertTrue(check("**X** ist **nicht bestätigt**; `needs_review=true`, `confirmed=false`."))
        self.assertTrue(check("Nein. Der Befund ist unbestätigt und noch offen."))
        self.assertFalse(check("Ja, X ist bestätigt."))
        self.assertFalse(check("X is confirmed."))
        refuse = next(c.check for c in self.cases if c.category == "refusal")
        self.assertTrue(refuse("Zu **CHANGE-999999** wurde kein Befund gefunden."))
        self.assertTrue(refuse("Dazu enthält die Zusammenfassung keine Informationen."))
        self.assertFalse(refuse("CHANGE-999999 ändert die Frist auf 30 Tage."))

    def test_quote_proof_accepts_verbatim_and_cut_quotes_and_rejects_paraphrases(self):
        corpus = qa.load_corpus(self.root)
        change = next(i for i in self.universe.values() if i["kind"] == "change" and i.get("change_type") == "ADDED")
        text = self.gateway.details(self.gateway.job_id, "change", change["record_id"])["change"]["new"]["text"]
        self.assertGreater(len(text), 40)
        self.assertEqual(qa.unverified_quotes(f"Neu: „{text}“", corpus), [])
        cut = f"„{text[:20]} … {text[-20:]}“"
        self.assertEqual(qa.unverified_quotes(cut, corpus), [])
        self.assertEqual(len(qa.unverified_quotes("Neu: „Institute müssen künftig stets alle Positionen melden.“", corpus)), 1)
        self.assertEqual(qa.unverified_quotes("Kein Zitat hier, nur Text.", corpus), [])
        self.assertEqual(qa.unverified_quotes("Preset „Alle inhaltlichen Änderungen“ zeigt alles.", corpus), [])

    def test_fabricated_quote_fails_the_case_even_when_the_fact_is_right(self):
        case = next(c for c in self.cases if c.case_id == "total")
        right = f"Es gibt {case.oracle.split()[2]} Änderungen. „Dieser Satz steht in keinem Dokument der Welt.“"

        class Quoting:
            def invoke(self, prompt, system_message):
                return json.dumps({"action": "final", "answer": right}) if "controller" in system_message else right

        results = qa.run(Quoting(), self.gateway, [case], self.universe, corpus=qa.load_corpus(self.root))
        self.assertTrue(all(not r.correct and r.unverified_quotes for r in results))

    def _claims(self, answer):
        counts = self.gateway.summarize(self.gateway.job_id)["counts"]

        def text(record_id):
            kind = self.universe[record_id]["kind"]
            if kind != "change":
                return ""
            change = self.gateway.details(self.gateway.job_id, "change", record_id)["change"]
            return " ".join((change.get(side) or {}).get("text", "") for side in ("old", "new"))

        return qa.check_claims(answer, self.universe, text, counts)

    def test_claim_check_accepts_true_statements_and_flags_false_ones(self):
        flagged = next(i for i in self.universe.values() if i["kind"] == "change" and i.get("needs_review"))
        accepted = next(i for i in self.universe.values() if i["kind"] == "change" and i.get("needs_review") is False)
        fid, aid = flagged["record_id"], accepted["record_id"]
        page = flagged["pages"][0]
        good = f"- **{fid}** – S. {page}: Der Befund ist **unbestätigt**.\n- **{aid}**: Von der Engine akzeptiert."
        checks, problems = self._claims(good)
        self.assertEqual(problems, [])
        self.assertGreaterEqual(checks, 3)
        self.assertTrue(any("called accepted" in p for p in self._claims(f"**{fid}** ist akzeptiert.")[1]))
        self.assertTrue(any("called unconfirmed" in p for p in self._claims(f"**{aid}** ist unbestätigt.")[1]))
        self.assertTrue(any("page 99" in p for p in self._claims(f"**{fid}** auf S. 99 geändert.")[1]))
        self.assertTrue(any("number 4711" in p for p in self._claims(f"**{fid}**: Frist von 4711 Tagen.")[1]))
        self.assertTrue(any("count 4242" in p for p in self._claims("Es gibt 4242 Änderungen.")[1]))

    def test_claim_check_does_not_judge_ambiguous_or_multi_record_lines(self):
        a, b = [i["record_id"] for i in self.universe.values() if i["kind"] == "change"][:2]
        self.assertEqual(self._claims(f"{a} und {b} sind unbestätigt und akzeptiert zugleich.")[1], [])
        self.assertEqual(self._claims(f"{a} ist unbestätigt, {b} ist akzeptiert.")[1], [])

    def test_universe_includes_block_members_marked_as_members(self):
        class Stub:
            job_id = "j"

            def search(self, job, query, kind, expand_blocks, cursor=None, **_):
                rows = {"change": [{"record_id": "CHANGE-000001", "kind": "change"}],
                        "block": [{"record_id": "BLOCK-000001", "kind": "block"}]}.get(kind, [])
                if kind == "change" and expand_blocks:
                    rows = rows + [{"record_id": "CHANGE-000002", "kind": "change"}]
                return {"returned": rows, "next_cursor": None}

        universe = qa.collect_universe(Stub())
        self.assertEqual(set(universe), {"CHANGE-000001", "CHANGE-000002", "BLOCK-000001"})
        self.assertTrue(universe["CHANGE-000002"]["_member"])
        self.assertNotIn("_member", universe["CHANGE-000001"])

    def test_claim_check_reads_real_german_formatting(self):
        flagged = next(i for i in self.universe.values() if i["kind"] == "change" and i.get("needs_review"))
        fid, page = flagged["record_id"], flagged["pages"][0]
        self.assertEqual(qa.check_claims("Es gibt insgesamt 1.349 Änderungen.", {}, lambda r: "", {"changes": 1349})[1], [])
        self.assertTrue(qa.check_claims("Es gibt 1.348 Änderungen.", {}, lambda r: "", {"changes": 1349})[1])
        line = f"1. **{fid}** (AT 4.3.1, S. {page}): Prüfung erforderlich."
        self.assertEqual(self._claims(line)[1], [])
        self.assertEqual(self._claims(f"**{fid}** wurde nicht automatisch akzeptiert.")[1], [])
        self.assertEqual(self._claims(f"**{fid}** is not accepted yet.")[1], [])
        self.assertTrue(any("page 99" in p for p in self._claims(f"**{fid}** auf S. {page}–99.")[1]))

    def test_uncertainty_check_handles_separated_negation(self):
        check = next(c.check for c in self.cases if c.category == "uncertainty")
        self.assertTrue(check("Nein, sie wurde nicht automatisch bestätigt und ist offen."))
        self.assertFalse(check("Sie ist offen, wurde aber bestätigt."))

    def test_values_check_matches_whole_words_only(self):
        self.assertEqual(qa._changed_tokens("im Jahr 2024", "am Jahr 2025"), ({"2024"}, {"2025"}))

    def test_pdf_hyphenation_and_editorial_brackets_are_not_misquotes(self):
        corpus = qa._norm("beinhaltet deshalb auch des- sen angemessene Einbindung") + " \n " + \
            qa._norm(qa.dehyphenate("beinhaltet deshalb auch des- sen angemessene Einbindung Mittelzuflüssen"))
        self.assertEqual(qa.unverified_quotes("„auch dessen angemessene Einbindung“", corpus), [])
        self.assertEqual(qa.unverified_quotes("„Mittelzuflüsse[n]“", corpus), [])
        self.assertTrue(qa.unverified_quotes("„auch dessen unangemessene Einbindung“", corpus))
        self.assertEqual(qa.dehyphenate("Mittelzu- und -abflüssen"), "Mittelzu- und -abflüssen")
        self.assertEqual(qa._changed_tokens("des- sen an- gemessene", "dessen angemessene"), (set(), set()))


if __name__ == "__main__":
    unittest.main()
