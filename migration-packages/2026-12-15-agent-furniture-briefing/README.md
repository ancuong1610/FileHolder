# 2026-12-15 package: repeated-header furniture fix, briefing playbook, digest, block labels

Applies 22 exact-text edits to 10 files. Each edit must match exactly once, so
nothing in your checkout (for example the `context` search feature) is overwritten.
If any edit does not match, nothing is written. CRLF/LF is preserved. Idempotent.

## What changes
1. `phase1/structure/furniture.py`: recurrence furniture limit 40 chars/5 words -> 100 chars/14 words
   (a 41-character repeated page header was missed by one character). Needs the other
   document to confirm, as before.
2. `phase2/agent/prompts.py`: briefing playbook, clarifying question when scope is unclear,
   no `priority=high` filter for overviews, blocks described from `label`/`preview`.
3. `phase2/agent/controller.py`: compaction keeps a one-line digest per record, not only IDs.
4. `phase2/reader/result_reader.py`: block hits get `label` and `preview` (no model call, not searchable).
5. Tests (4 files) and docs (`phase1-matching.md`, `three-tool-reader.md`).

Not changed: `docs/KnowlesgeTranser Phase 1.md` (SHA-pinned) still says 40 chars/5 words.

## Work PC steps (PowerShell, repo root; <PKG> = this folder)
```
git status --short
```
Expect nothing except the untracked `conflicts.txt`, `merge_*.zip`. Merge must be committed.

```
python <PKG>\apply_changes.py .
```
Dry run. Expect 10 `ok` lines and `Dry run only`. Any `ERROR` line: stop and send it to me.

```
python <PKG>\apply_changes.py . --apply
```

```
$env:PYTHONPATH="src"; python -m unittest discover -s tests/phase2 -t . 2>&1 | Select-String "^(FAIL|ERROR):|^Ran"
python -m unittest discover -s tests/phase1 -t . 2>&1 | Select-String "^(FAIL|ERROR):|^Ran"
```
Only the known failures may remain (Phase 2: 4 symlink WinError 1314, `exact_tools`,
`forwards_context`; Phase 1: `redline_render`, `ambiguous_fixture`).

Undo before committing: `python <PKG>\apply_changes.py . --reverse --apply` (or `git restore .`).

## Smoke checks after the tests (about 15 minutes)
1. Rerun Phase 1 on MaRisk. No block `preview` should contain "Bundesanstalt f" (Bundesanstalt für Finanzdienstleistungsaufsicht).
2. Document with the repeated header: copy the workspace first, then `python -m document_compare run --root "<copy>" --from-stage 05 --to-stage 15`.
   Count changes whose text is that repeated header; ADDED should drop sharply.
3. Ask the agent: "Was hat sich in AT 4.3.4 geaendert?", "wichtigste Aenderungen", and one question
   about a whole added or deleted section. Expect a short briefing, at most 5 IDs, no page-header noise.
4. Rerun the old agent QA set; it must not drop below 14/15.
