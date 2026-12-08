"""Evidence cards come from the saved result, not from model text: offline."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from document_compare.__main__ import main as cli
from document_compare.phase2.agent import evidence
from document_compare.phase2.workflow.saved_workspace import SavedWorkspaceGateway


class EvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory(prefix="evidence ")
        root = Path(cls.temp.name) / "demo"
        cli(["demo", "--fixture", "crr3", "--root", str(root)])
        cls.gateway = SavedWorkspaceGateway(root)
        cls.job = cls.gateway.job_id

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def _changes(self):
        page = self.gateway.search(self.job, query="", kind="change")
        return [{"kind": "change", "record_id": i["record_id"]} for i in page["returned"]]

    def test_cards_carry_the_stored_old_and_new_text(self):
        cited = self._changes()
        cards = evidence.build_evidence(self.gateway, self.job, cited)
        self.assertEqual([c["record_id"] for c in cards], [c["record_id"] for c in cited])
        for card in cards:
            stored = self.gateway.details(self.job, "change", card["record_id"])["change"]
            for side in ("old", "new"):
                text = " ".join(((stored.get(side) or {}).get("text") or "").split())
                self.assertEqual(card[f"{side}_text"], text[:evidence.TEXT_LIMIT].rstrip() + (" …" if len(text) > evidence.TEXT_LIMIT else ""))
            self.assertIn("needs_review", card)
            self.assertIn("pages", card)

    def test_non_change_kinds_get_a_minimal_card_and_unknown_ids_are_dropped(self):
        cards = evidence.build_evidence(self.gateway, self.job, [
            {"kind": "table", "record_id": "TABLE-CHANGE-00001"},
            {"kind": "change", "record_id": "CHANGE-999999"},
            {"kind": "change"}, "not a dict",
        ])
        self.assertEqual(cards, [{"record_id": "TABLE-CHANGE-00001", "kind": "table"}])

    def test_card_count_is_bounded(self):
        cited = self._changes() * 4
        self.assertLessEqual(len(evidence.build_evidence(self.gateway, self.job, cited)), evidence.MAX_CARDS)

    def test_reader_truncated_text_is_marked(self):
        long = {"old": {"text": "a " * 300, "text_truncated": True}, "new": {"text": "kurz"}}
        self.assertTrue(evidence._side_text(long, "old").endswith(" …"))
        self.assertEqual(evidence._side_text(long, "new"), "kurz")


if __name__ == "__main__":
    unittest.main()
