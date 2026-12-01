# Migration: comparison correctness (layout tables, pervasive furniture, section blocks, edited splits)

For the work PC branch `phase1_improvement`. Brings the comparison logic from the
review-findings state (`5aaa61c`: page-break splits, title-path tree merge, no
"Wichtig") to commit `a3cd8cb`. Delivered inside the **ZIP download** of branch
`claude/dreamy-mendel-qdkmxx`. Plan, numbers and reasoning:
`docs/plans/2026-12-01-comparison-correctness.md`.

22 files: 18 modified, 4 added (see `changed-files.txt`). No new dependency, no
schema version change, no API change. The agent/LangGraph work is **not** part of
this package and is not needed.

## What it fixes (measured on the real MaRisk pair)

| Fix | Effect |
|---|---|
| F1 Stage 03/10: two-/three-column running text that DI reads as a table is compared through its paragraphs | AT 4.1 points 5–8 detected; text never compared 22.4 %/14.9 % → 1.9 %/2.5 % |
| F2 furniture: a line on ≥ 90 % of pages, once per page, at one edge is page furniture | 122 false deletions (logo caption) → 0 |
| F3 Stage 14: a block never spans two sections; a block opened by a heading is named by it | AT 4 no longer shown under AT 3; 62 → 0 |
| F4 Stage 09/11: split/merge with edits → one reviewed group; paragraph extended/shortened → one reviewed modification | verbatim "added/deleted" 57 → 15 |
| Viewer: German review reasons for the new cases | — |
| `tools/audit_comparison.py` | numbers-and-IDs audit of any saved result |

## Step 0 — prerequisite

The branch has the review-findings fixes (page-break skip in `s09_movement.py`:
`load_page_break_orders` exists; title-path merge in `viewer/outline.py`:
`_title_paths` exists). Commit or stash local work first.

## Step 1 — apply

```bash
git status
python <unzipped>/migration/2026-12-01-comparison-correctness/apply_migration.py --repo .
python <unzipped>/migration/2026-12-01-comparison-correctness/apply_migration.py --repo . --apply
```

The first call only reports. Files equal to the base are replaced, other files are
merged 3-way keeping local edits; line endings are kept.

## Conflict rules

- `phase2/ui/texts.py`, `phase2/viewer/locations.py`: keep the work-PC version and
  add the new review-reason texts / `_PRIORITY_REASONS` block.
- `tests/integration/test_harness.py`: only the Knowledge Transfer hash changes. If
  the work-PC Knowledge Transfer differed before, compute the hash of the merged file.
- `tests/phase1/test_structure_changes.py`: keep both sides (the new classes are
  `EditedResegmentationTest` and the import of the two new functions).
- Phase 1 stage files: take the package version unless the work PC changed them.

## Step 2 — verify

```bash
python -m compileall -q src tests tools
python tools/harness/validate.py
$env:PYTHONPATH="src"; python -m unittest discover -s tests -t .
```

No new failures compared with the run before applying.

## Step 3 — check on the real jobs (copy, loopback only)

```powershell
Copy-Item -Recurse "workspace/jobs/4f27ed7a3008" "workspace/rerun-marisk"
$env:CRR_RUN_LLM="mock"; $env:LLM_PROVIDER="mock"
python -m document_compare run --root "workspace/rerun-marisk" --from-stage 02 --to-stage 15
python tools/audit_comparison.py "workspace/rerun-marisk/output"
```

Expected for MaRisk (identical in the off-site replay): 1348 changes, 118 blocks,
`recurring_lines.changes` 0, `blocks_crossing_headings.count` 0,
`hidden_table_text` 1.9 / 2.5 %, `one_sided_verbatim.total` 15. Stage 13 with the
real model only changes advisory opinions, not these counts' basis.

Then do the same for the **STEP2 EBA** job and send the audit output (numbers and
IDs only). STEP2 has real data tables (field/status columns) that must stay tables:
check `hidden_table_text.table_comparison` and the reviewer's cases by page.

**Tested off-site.** Simulated branch = pre-agent state (`3663b4e`) plus the
review-findings fixes applied by hand. Dry run: 16 replaced, 4 added, 2 merged
clean, 0 conflicts. Suite 1151 → 1174 tests with the same 6 environment-only
failures. A fresh 02–15 run of the real MaRisk job on the simulated branch is
identical to the reference result (all counts and record hashes).
