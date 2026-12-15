# 2026-12-15c: position-aware pairing of repeated texts (engine fix)

Builds on `2026-12-15-agent-furniture-briefing` and `2026-12-15b-digest-steps-bu-qa`.
Stage 06/07 originals here are identical on the agent and main branches.

## What changes (8 files)
| File | Change |
|---|---|
| `src/.../phase1/stages/s06_exact_matching.py` | Repeated texts that shared context could not resolve are paired by position: ordered exact matches cut both documents into the same gaps, and inside a gap the copies are aligned like a line diff. Before, they stayed unpaired and became ADDED/DELETED (page-header lines, XML samples, repeated rows). |
| `src/.../phase1/stages/s07_modified_matching.py` | Near-equal similarity (same 0.01 bucket) is decided by position, not by "first in the document". Fixes cross pairs such as A.4.1 old <-> A.3 new. Margin is measured against the best rival. |
| `tests/phase1/test_positional_pairing.py` (new) | Two regressions; both fail on the old engine. |
| `tools/stress_eval.py` (new) | Accuracy with exact ground truth on a real document (mutated copy of a saved `old_document.json`). Numbers only. |
| `tools/probe_ids.py` (new) | Print what a saved result says about given CHANGE/MOVE IDs. |
| `src/.../phase2/ui/app.py` | Sidebar width applies only while expanded; collapsing the sidebar now gives the page its full width. |
| `docs/contracts/phase1-matching.md`, `tools/README.md` | Contract text and tool list. |

## Measured on the Mac (confidential 506-page technical specification pair, mock LLM, local only)
| | old engine | new engine |
|---|---|---|
| stress test seed 7 / 11: false-positive changes | 68 / 146 | 5 / 0 |
| stress: edits on repeated paragraphs found | 15/24, 15/25 | 22/24, 25/25 |
| real spec pair: changes | 2492 | 1894 |
| real spec pair: ADDED/DELETED with the same text equally often on both sides | 693 (31%) | 102 (6%) |
| MaRisk regression | 1348 changes | 1350, 1321 identical |

## Steps (repo root, PowerShell)
```
python <PKG>\apply_changes.py .            # dry run, expect 8 lines "ok"
python <PKG>\apply_changes.py . --apply
$env:PYTHONPATH="src"; python -m unittest discover -s tests/phase1 -t . 2>&1 | Select-String "^(FAIL|ERROR):|^Ran"
python -m unittest discover -s tests/phase2 -t . 2>&1 | Select-String "^(FAIL|ERROR):|^Ran"
python tools/harness/validate.py
```
Only your known failures may remain. Undo: `python <PKG>\apply_changes.py . --reverse --apply`.

## Check on a real job (copy first: stages 05-15 overwrite outputs)
```
Copy-Item -Recurse "workspace\jobs\<job>" "workspace\rerun-<job>"
$env:CRR_RUN_LLM="mock"; $env:LLM_PROVIDER="mock"
python -m document_compare run --root "workspace\rerun-<job>" --from-stage 05 --to-stage 15
python tools/stress_eval.py prepare "workspace\rerun-<job>\output\old_document.json" "workspace\stress-<job>" 7
python -m document_compare run --root "workspace\stress-<job>" --from-stage 04 --to-stage 15
python tools/stress_eval.py score "workspace\stress-<job>"
```
Then open the rerun in the UI and look at the cases you reported (MOVE-000039, CHANGE-000667).

## Not covered
- Not run on the work PC or with the real model.
- No human-labelled ground truth; the stress test is a controlled mutation.
- Known remaining noise on that pair: about 88 header-line changes, 15 moves from TOC pages.
- New text files are created with LF line endings.
