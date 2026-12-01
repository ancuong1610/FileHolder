# Migration: review findings (default view, section merge, page-break splits) on top of `cd469f2`

For the coding agent on the work PC. Brings the work repo from `cd469f2`
(LangGraph agent) to commit `5aaa61c`. Delivered inside the **ZIP download** of
branch `claude/dreamy-mendel-qdkmxx`. Plan and reasoning:
`docs/plans/2026-12-01-review-findings-fixes.md`.

14 files: 13 modified, 1 added (see `changed-files.txt`).

## What it fixes

1. **R1 — hidden changes (MaRisk AT 4.1).** The review screen opened on
   „Wichtige Änderungen“ (content **and** high priority). Added text is high only
   when ≤ 40 words with a signal word, so longer points were hidden and not counted.
   - The default view is now „Alle inhaltlichen Änderungen“.
   - „Wichtig“ (badge, view, legend sentence, help text) is removed from the UI.
   - `impact.priority` stays in the result. The API still accepts `preset=important`.
2. **R2 — findings under the wrong section.** Old sections merged into the *first*
   new section with the same title (e.g. every „Erläuterungen“).
   - Merging now follows the title path, so the parents must match.
   - When the paths differ, a title that is unique in both documents still merges.
   - Old-only sections are labelled „(nur Alt)“. A caption explains that deleted
     findings sit under the old heading.
3. **R3 — unchanged text at the start/end of a page shown as deleted/modified.**
   The Stage 09 split/merge check needed parts in directly consecutive reading
   order. Footer, page number and header between them broke it.
   - Only page furniture may now lie between two parts. That means DI
     header/footer/page number/footnote and Stage 05 layout/derived furniture.
   - Any other gap still ends the group.

R1 and R2 act as soon as the UI restarts. **R3 needs a re-run of stages 09–15**
for a saved job; no new extraction or DI call is needed.

Reader, MCP, API responses and the result schema are unchanged. No new dependency.

## Step 0 — prerequisite

The work repo must contain `cd469f2` (`phase2/agent/observations.py` exists).

## Step 1 — apply

```bash
git status                       # clean, on a new branch
python <unzipped>/migration/2026-12-01-review-findings/apply_migration.py --repo .
python <unzipped>/migration/2026-12-01-review-findings/apply_migration.py --repo . --apply
```

## Conflict rules

- `phase2/ui/texts.py`: keep work-PC texts. Remove the `"important"` preset entry
  and `IMPORTANT`. Add `TREE_SIDE_NOTE` and `OLD_ONLY_SUFFIX`. Drop the last
  legend sentence.
- `tests/integration/test_harness.py`: only the Knowledge Transfer hash changes.
  If the work-PC KT differed before (known checksum difference), compute the hash
  of the merged KT and use that.
- Every other file: take the package version as a whole unless the work PC
  edited it.
- Keep each file's line endings; the script does this.

## Verify

```bash
python -m compileall -q src tests tools
python tools/harness/validate.py
$env:PYTHONPATH="src"; python -m unittest discover -s tests -t .
```

There must be no new failures compared with the run before applying. The new tests are:
- `PageBreakResegmentationTest` (6);
- 3 outline merge tests;
- `test_old_only_section_is_labelled_in_the_tree`;
- `test_default_preset_lists_all_content_regardless_of_priority`.

**Tested off-site.**
- The simulated work PC was a `cd469f2` export with every text file converted to
  CRLF and a local edit in `texts.py`.
- Result: 12 replaced, 1 added, 1 merged_clean (local edit kept), 0 conflicts. No
  file lost CRLF, and every file except `texts.py` equals the package.
- Full suite on the result: 1177 tests with the same 6 environment-only failures
  as the off-site baseline. One shows as an error there only because the
  simulated copy has no git metadata.
- Live check of the real API and Streamlit app with the synthetic demo job:
  - opens on „Alle inhaltlichen Änderungen“;
  - no „Wichtig“ anywhere;
  - the old-heading note is shown.

## Step 2 — check with the reviewer's cases (work PC, loopback only)

1. **MaRisk, no re-run needed for R1/R2.** Open the job.
   - With „Alle inhaltlichen Änderungen“, check AT 4.1 points 5–8 and AT 3.2
     (CHANGE-000024).
   - Check that each „Erläuterungen“ block sits under its own parent section.
2. **STEP2 EBA and MaRisk, R3.** Re-run stages 09–15 into a copy of the workspace.
   - Compare `paragraph_resegmentation` counts before and after.
   - Check whether CHANGE-000576, -000133 and -000584…586 (IDs before the re-run)
     are now grouped as split/merge.
   - Change IDs are renumbered after a re-run, so compare by page and text
     position, not by ID.
3. Still open (need data from the work PC first):
   - R4: running header/footer on STEP2 table pages;
   - R5: Stage 07 retrieval with repeated headings;
   - R6: CHANGE-000029/-000063.

   Report element roles, edge band and page angle for those IDs without
   document text.
