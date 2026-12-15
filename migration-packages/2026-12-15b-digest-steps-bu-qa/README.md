# 2026-12-15b: answer quality, readable chat, Phase 2 docs, BU-question QA

Builds on the `2026-12-15-agent-furniture-briefing` package. Apply that one first
(the edits here anchor on its text; a missing anchor stops the script before it
writes anything).

## What changes (18 files)
| File | Change |
|---|---|
| `src/.../phase2/agent/prompts.py` | Answer playbook rewritten as GATHER (which tools) and WRITE (how the answer reads): first sentence answers the question, plain-language before/after and practical meaning, minor findings in one clause, at most 5 IDs, 60-150 words, no process narration and no repeated review status. Chapter questions read the chapter's own changes (`context`, `expand_blocks`) and judge relevance by meaning. Safety rules kept; rules that *required* caveat text removed. |
| `src/.../phase2/agent/controller.py` | Compaction digest keeps the substance of opened records and the `summarize` counts. A search step event carries the optional `context`. |
| `src/.../phase2/ui/app.py` | Sidebar 22rem (all three tab labels fit), 30rem while the assistant tab is open; calmer text size and line height in chat answers. |
| `src/.../phase2/ui/chat.py`, `texts.py` | Step list while the agent works ("Antwort erstellt . N Schritte . X s"); evidence cards in one collapsed expander "Belege aus dem Vergleich (n)"; taller chat history (560 px). |
| `tests/phase2/test_agent_graph.py`, `test_ui_smoke.py` | Tests for the digest, step `context`, step list and evidence expander. |
| `docs/contracts/view-endpoints.md` | Optional `context` on the `step` stream event. |
| `tools/bu_qa.py` (new) | 100-point QA for the business sample questions (`--provider tia`, `--lang de|en`, `--cases`, `--rescore`). |
| `docs/KnowledgeTransfer Phase 2.md` (new) | Knowledge transfer for API, reader, agent, viewer, UI. |
| `docs/user-guide/README.md` + `images/` (new) | End-user guide with four screenshots (synthetic demo job and public MaRisk). |
| `docs/README.md`, `AGENTS.md` | Links to the two new documents. |

## Steps (repo root, PowerShell)
```
git status --short
python <PKG>\apply_changes.py .            # dry run, expect 18 lines "ok"
python <PKG>\apply_changes.py . --apply
$env:PYTHONPATH="src"; python -m unittest discover -s tests/phase2 -t . 2>&1 | Select-String "^(FAIL|ERROR):|^Ran"
python -m unittest tests.integration.test_architecture
python tools/harness/validate.py
```
Only your known failures may remain. To undo: `python <PKG>\apply_changes.py . --reverse --apply`.

Then open the UI, ask the assistant two or three chapter questions and check that
answers lead with the answer and the evidence sits in the collapsed expander.

## Run the BU QA on this PC
```
python tools/bu_qa.py --workspace <saved workspace> --provider tia --out workspace/bu_qa/run1
python tools/bu_qa.py --workspace <saved workspace> --provider tia --lang en --out workspace/bu_qa/run1-en
```
The two chapters inside `bu_qa.py` (AT 3.1, BTO 2.2.2) are MaRisk. For another
document edit `CHAPTERS` (display title, and the Stage-5 context key
`heading:<lower-case title>`). Scoring is code only; it never calls a model.

## Notes
- If the dry run reports an ERROR for a `test_*.py`, `docs/README.md` or `AGENTS.md`
  edit, your copy differs from the one this was made against; send me the line.
- New text files are created with LF line endings.
- Verified on a rebuilt work-PC-like tree (agent snapshot + merge package + first
  package, CRLF): all `src` anchors apply and the resulting `prompts.py`,
  `controller.py`, `chat.py`, `texts.py`, `app.py` equal the tested Mac files.
  Test and doc anchors were verified on the Mac copy only.
