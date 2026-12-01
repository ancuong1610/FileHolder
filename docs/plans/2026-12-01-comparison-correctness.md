# Comparison correctness: layout tables, pervasive furniture, block sections, edited splits

**Status:** DONE for MaRisk (one real pair); STEP2 EBA re-check open (V2).
**Prepared:** 2026-12-01, follows `2026-12-01-review-findings-fixes.md`.
**Evidence basis:** one real saved job (MaRisk 2024 text and explanations → 2026
circular, 122 → 82 pages) replayed offline from its saved DI output; synthetic tests.
No document text is recorded here; numbers and record IDs only.

## 1. Goal and scope

Make the comparison detect what changed and not report unchanged text as changed,
measured on a real pair, so that the comparison logic does not need to be reopened
for the error classes found in review.

**In scope:** text hidden in DI tables, page lines repeated by one document,
change blocks across sections, paragraph splits/merges with edits, a reusable
audit tool.

**Out of scope:** Stage 07 thresholds, LLM behaviour, real tables (data tables of
contents etc. still compared as tables), document-specific rules.

## 2. Method

1. Reproduce the work-PC result exactly from the saved DI output (stages 02–15
   offline, saved Stage 13 decisions). Achieved: identical statistics and record
   hashes, which also showed the work PC already ran the page-break fix.
2. `tools/audit_comparison.py` measures each error class (numbers and IDs only).
3. One fix per class, each with synthetic tests, re-measured on the real pair.
4. Final check: two fresh full runs (02–15) with different `PYTHONHASHSEED`
   values are identical to each other and to the incremental result.

## 3. Findings and decisions

| ID | Finding (real pair) | Root cause | Decision |
|---|---|---|---|
| F1 | MaRisk AT 4.1 points 5–8 not detected; 22.4 % (old) / 14.9 % (new) of paragraph words never compared | DI reads the two-column layout as tables; their paragraphs were excluded as duplicate table text; the table comparison matched 0 of 27/17 tables | Stage 03 `table_layout`: `prose_layout` tables (≤ 3 columns, ≥ 60 % prose words, ≤ 50 % short cells) are compared through their paragraphs; Stage 10 skips them. Real tables unchanged. |
| F2 | 122 false deletions, one per old page | A logo caption on every old page (no DI role, 47 characters, absent in the new version) failed the 40-character, cross-confirmed recurrence path | New `pervasive_edge` furniture path: ≥ 90 % of pages, once per page, same edge, ≤ 12 words, no heading role, no cross-document confirmation needed. |
| F3 | AT 4 shown under a subsection of AT 3 (`BLOCK-000014`); 62 blocks ran into another section | Blocks were cut only by surviving elements; the anchor was the heading before the block | A changed heading that is not a subsection of the run's section starts a new block; a block opened by a heading is named by it. |
| F4 | Paragraphs merged/split *and* edited showed as unrelated deletions and additions | Split/merge detection required unchanged wording; pairing rejected large length differences | Stage 09: verbatim in-order parts form one reviewed `paragraph_split/merge` group (also extending an adjacent existing pair); a paragraph found verbatim in one longer paragraph becomes a reviewed `CONTAINED-REVIEW` modification. |

Guiding rule kept: nothing is hidden. New groupings are always review items; a
dropped title stays its own change.

## 4. Results on the real pair (work-PC result → final)

| Measure | Before | After |
|---|---|---|
| AT 4.1 points 5, 6, 7, 8 | not detected | ADDED, MODIFIED, ADDED, ADDED |
| Paragraph words compared only via unmatched tables (old / new) | 22.4 % / 14.9 % | 1.9 % / 2.5 % |
| Tables left to table comparison (old / new), collective review groups | 27 / 17, 3 | 3 / 7 (tables of contents, data), 0 |
| Changes from unrecognised repeated page lines | 122 | 0 |
| Blocks running into another section | 62 | 0 |
| MODIFIED pairings | 215 | 309 |
| ADDED/DELETED although the text exists verbatim on the other side | 57 | 15 |
| Changes / review queue | 1349 / 523 | 1348 / 782 |

The review queue grows because about 630 previously hidden paragraphs are now
compared and blocks no longer absorb other sections. The remaining 15 one-sided
cases are ambiguous (several hosts) or not adjacent to their counterpart; they
stay visible by design.

## 5. Verification

- Full suite: 1200 tests, the same six environment-only failures as before.
- New tests: `test_prose_layout_tables` (8), `PervasiveEdgeFurnitureTest` (4),
  two block tests, `EditedResegmentationTest` (7), review-reason priority,
  `test_audit_tool`.
- Determinism: two fresh full runs with different hash seeds are identical.
- UI: the real job shows 14 findings in the first AT 4.1 subsection
  (was 2), points 5–10 included.

## 6. Open

| ID | Item |
|---|---|
| V1 | Re-run the MaRisk job on the work PC (stages 02–15 from the cached DI) and run `tools/audit_comparison.py` on it; numbers should match section 4. |
| V2 | Run the STEP2 EBA pair the same way. It has real data tables (3+ columns, short cells) that must stay tables; check the audit and the reviewer's change IDs. |
| V3 | Stage 07 retrieval by heading text (repeated subheadings) and the single-character findings (CHANGE-000029/-000063 on STEP2) need STEP2 data. |

## 7. Ledger

| Task | State | Evidence |
|---|---|---|
| Audit tool | DONE | `tools/audit_comparison.py`, `test_audit_tool` |
| F1 | DONE | AT 4.1 detected; hidden words 22.4 % → 1.9 % |
| F2 | DONE | 122 → 0 |
| F3 | DONE | 62 → 0 blocks across sections |
| F4 | DONE | one-sided verbatim 37 → 15 |
| V1–V3 | OPEN | need work-PC runs |
