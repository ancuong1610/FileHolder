# Review findings (MR "phase1_improvement"): hidden changes, page-break splits, tree merge

**Status:** ACTIVE (R1–R3 done; R4–R6 open, need work-PC evidence)
**Prepared:** 2026-12-01
**Evidence basis:** reviewer comments on MaRisk and STEP2 EBA results (screenshots,
change IDs only); code inspection of Stage 06/07/09 and the Phase 2 viewer/UI;
synthetic probes. No real document text was available off-site.

## 1. Goal and scope

Fix the causes of the reviewer's most severe finding (MaRisk AT 4.1 points
"not detected") and of unchanged text reported as deleted/modified at the
start or end of a page, without changing any thresholds or the result schema.

**In scope:** default UI view, "Wichtig" display, outline section merge, Stage 09
paragraph split/merge across page furniture.

**Out of scope (recorded as R4–R6):** derived-furniture limits, Stage 07
candidate retrieval, single-character "normalization" findings.

## 2. Findings and decisions

| ID | Finding | Root cause (evidence) | Decision |
|---|---|---|---|
| R1 | AT 4.1 added points missing; "Wichtig" incomplete | Default view was "Wichtige Änderungen" = content **and** priority high. One-sided text is high only when ≤ 40 words with a modal/negation/condition/number/date/reference signal (`impact.py`). Longer points were hidden and not counted. Reproduced with synthetic items. | Default view is "Alle inhaltlichen Änderungen". The "Wichtig" badge, preset and legend text are removed from the UI. `impact.priority` stays in the result; the API still accepts `preset=important`. |
| R2 | Findings under the wrong section; deleted items under old headings | `outline._build_tree` merged every OLD section into the **first** NEW section with the same title. Old "AT 4.1 / Erläuterungen" was shown under "AT 3.2 / Erläuterungen". Reproduced. | Merge by title path (title + known parents' titles); fall back to title-only merge when the title is unique in both documents. Old-only sections are labelled "(nur Alt)"; a caption explains that deleted findings sit under the old heading. |
| R3 | No wording change, but deleted/modified at page start/end (STEP2 CHANGE-000576, -000133; MaRisk multi-page paragraphs) | `detect_paragraph_resegmentation` required directly consecutive reading orders. Footer, page number and header between two parts broke the group. Reproduced. | Only page furniture may lie between parts: DI header/footer/page number/footnote and Stage 05 layout/derived furniture. Any other gap still ends the group. Same section, 2–4 parts and ≤ 1 page distance remain. Needs a Stage 09+ re-run. |
| R4 | STEP2 running header/footer reported as changes | Hypotheses: "EBA CLEARING Classification: Confidential" has 41 characters (limit 40); the STEP2 header exceeds 5 words; occurrences outside the top/bottom 20 % band (rotated table pages) are dropped from the group. | Open. Verify element roles, edge band and page angle on the work PC before changing `furniture.py`. |
| R5 | CHANGE-000024 wrong counterpart with repeated headings | R2 explains the display part. Stage 07 retrieves candidates by heading **text** (`recent_anchor_keys`), capped at 40, so repeated subheadings can pull in other sections. | Open. Re-check after R2 on the work PC; change retrieval only with evidence. |
| R6 | CHANGE-000029 / -000063 "single character differs" | Unknown without the text. | Open. Inspect the differing characters on the work PC. |

## 3. File / interface map

| File | Task |
|---|---|
| `src/document_compare/phase2/ui/texts.py`, `ui/review.py` | R1, R2 (label, caption) |
| `src/document_compare/phase2/agent/help_de.py`, `agent/prompts.py` | R1 (help text no longer names the removed view) |
| `src/document_compare/phase2/viewer/outline.py` | R2 |
| `src/document_compare/phase1/stages/s09_movement.py` | R3 (`load_page_break_orders`, `skippable_orders`) |
| `tests/phase2/test_ui_smoke.py`, `tests/phase2/test_viewer_outline.py` | R1, R2 |
| `tests/phase1/test_structure_changes.py` (`PageBreakResegmentationTest`) | R3 |
| `docs/contracts/view-endpoints.md`, `ui/README.md`, Knowledge Transfer (+ hash pin) | R1–R3 |

## 4. Verification

- Off-site: full suite and `tools/harness/validate.py`; new tests fail on the
  previous code for R2 and R3.
- Work PC: open the MaRisk job, view "Alle inhaltlichen Änderungen", check
  AT 4.1 points 5–8 and the "Erläuterungen" sections. Re-run stages 09–15 for
  both pairs and compare counts of `paragraph_resegmentation` groups and of the
  reported change IDs (CHANGE-000576, -000133, -000584…586).

## 5. Ledger

| Task | Release | State | Evidence |
|---|---|---|---|
| R1 | RELEASED | DONE | `test_default_preset_lists_all_content_regardless_of_priority`, presets tests |
| R2 | RELEASED | DONE | 3 new outline tests (2 fail on previous code), `test_old_only_section_is_labelled_in_the_tree` |
| R3 | RELEASED | DONE | `PageBreakResegmentationTest` (6) |
| R4–R6 | — | OPEN | need work-PC evidence |
