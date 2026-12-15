# 2026-12-15d: meaningful review queue + LLM evaluator input fix

Apply after `2026-12-15-agent-furniture-briefing`, `2026-12-15b-digest-steps-bu-qa`
and `2026-12-15c-positional-pairing`. The three source files here are identical
on the agent and main branches.

## What changes (9 files)
| File | Change |
|---|---|
| `src/.../phase1/matching/residual_proposals.py` | (1) Pair-check budget 200 per residual (min 1,000) instead of 1,000 per document, so the search no longer stops after a few pages. (2) A counterpart is "plausible" only with real word overlap (Dice >= 0.5, or >= 80% of the smaller side's words), or when it is the single residual in the same exact-anchor gap. (3) Residuals sharing no rare word, context or gap are reported as `unindexed` and no longer make the search "incomplete". |
| `src/.../phase1/stages/s12_packets.py` | Evaluator packets carry each text once (derived copies and identical token diffs only when they differ). Before, triple copies forced every text down to 150 or 40 characters. |
| `src/.../phase1/stages/s13_llm_evaluator.py` | Four prompt lines on reading evidence (routing reasons are not artifact evidence; hyphenation/list labels are noise; split fragments are artifacts; differing words inside the shared span are real). Stage 13 stays advisory. |
| 5 test files | Updated to the fixture READMEs, which declare the demo additions/deletions "accepted". |
| `docs/contracts/phase1-matching.md` | Residual proposal contract. |

## Measured on the Mac (mock LLM unless stated)
| | before | after |
|---|---|---|
| public regulation pair: changes needing review | 1249 / 1350 | 617 |
| confidential spec pair: changes needing review | 1849 / 1894 | 725 |
| stress test (known truth): true ADDED/DELETED accepted | 0 / 170 | 162 / 170 |
| stress test: wrong ADDED/DELETED accepted | 0 | 1 (of 5) |
| stress test: recall | unchanged | unchanged |
| ADDED/DELETED whose text exists equally often on the other side | review | still review (53 and 10) |
| Stage 13 with a real model (Gemini, public pair, 155 packets): real changes found | 43 / 108 | 101 / 108 |
| Stage 13: UNCERTAIN | 104 | 30 |

## Steps (repo root, PowerShell)
```
python <PKG>\apply_changes.py .            # dry run, expect 9 lines "ok"
python <PKG>\apply_changes.py . --apply
$env:PYTHONPATH="src"; python -m unittest discover -s tests/phase1 -t . 2>&1 | Select-String "^(FAIL|ERROR):|^Ran"
python -m unittest discover -s tests/phase2 -t . 2>&1 | Select-String "^(FAIL|ERROR):|^Ran"
python -m unittest discover -s tests/integration -t . 2>&1 | Select-String "^(FAIL|ERROR):|^Ran"
```
Only your known failures may remain. Undo: `python <PKG>\apply_changes.py . --reverse --apply`.

## Check on a real job (copy first)
Rerun a copied job from stage 09 (`--from-stage 09 --to-stage 15`) and compare the
review count in the UI. To try Stage 13 with the real model on an approved document:
`$env:CRR_RUN_LLM="real"` and rerun from stage 12.

## Not covered
- Not run on the work PC, and Stage 13 not run with the TIA model.
- No Neon audit of the residual change (Gemini quota); evidence is the stress truth,
  fixture READMEs and the before/after counts above.
