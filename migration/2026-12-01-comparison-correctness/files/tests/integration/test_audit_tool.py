"""The comparison audit tool runs on a real pipeline output and reports numbers and IDs only."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from document_compare.phase1.pipeline.cli import run_demo

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "audit_comparison.py"


class AuditToolTest(unittest.TestCase):
    def test_audit_runs_on_synthetic_demo_and_prints_no_document_text(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "demo"
            run_demo("internal_policy_report", root)
            output = root / "output"
            report_path = Path(folder) / "audit.json"
            completed = subprocess.run(
                [sys.executable, str(TOOL), str(output), "--json", str(report_path)],
                capture_output=True, text=True, cwd=ROOT, check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            for key in ("statistics", "one_sided_verbatim", "recurring_lines", "hidden_table_text",
                        "blocks_crossing_headings", "modified_same_text"):
                self.assertIn(key, report)
            self.assertEqual(report["blocks_crossing_headings"]["count"], 0)
            result = json.loads((output / "comparison_result.json").read_text(encoding="utf-8"))
            texts = {(change.get(side) or {}).get("text") for change in result["changes"] for side in ("old", "new")}
            for text in filter(None, texts):
                if len(text) > 20:
                    self.assertNotIn(text, completed.stdout)
                    self.assertNotIn(text, report_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
