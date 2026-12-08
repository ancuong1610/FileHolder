# Migration: Phase 2 agent — evidence cards, robust planner, QA scorecard

Brings the Phase 2 chat agent from `5ce0bdb` (equal to `a3cd8cb` + public setup
files) to the agent/evidence state. 18 files: 14 modified, 4 added (see
`changed-files.txt`). No new dependency, no Phase 1 change, no schema change.
The HTTP `/chat` response and stream `final` event gain one additive field,
`evidence`. Mac-only test tooling (OpenRouter) is **not** included.

## What changes for the user

| Change | Effect |
|---|---|
| Evidence cards in the chat | Every answer shows up to 6 cited records as cards: ID, change type, status badge (Prüfung/Akzeptiert), Alt/Neu text with page, word edits, "Im Viewer öffnen" |
| Shorter answers | Single finding about 100 words, lists about 6 bullets; full text lives in the cards, not the prose |
| Robust planner | Tolerates a code fence, two JSON objects, a missing `action`; one retry on a prose reply instead of failing the turn |
| Counting rule + reader warning | Counts come from `summarize.counts`; a `TABLE_*` search without `kind=table` returns a warning instead of a silent 0 |
| `tools/agent_qa.py` | QA scorecard: agent vs. the same model without tools, with claim-level checks (status, page, numbers, counts) and verbatim-quote checks |

Measured on a synthetic workspace, 5 runs with the company model family: agent
79/80, no-tool baseline 35/80, claims 186/186 correct, quotes 72/73 verbatim.
This proves tool use and grounding, not accuracy on real documents — that is
exactly what Step 3 measures.

## Step 0 — prerequisite (30 s)

The work PC has the comparison-correctness package (`tools/audit_comparison.py`
exists). Commit or stash local work first: `git status` is clean.

## Step 1 — apply (1 min)

```powershell
git status
python "<unzipped>\migration\2026-12-08-agent-evidence-and-qa\apply_migration.py" --repo .
python "<unzipped>\migration\2026-12-08-agent-evidence-and-qa\apply_migration.py" --repo . --apply
```

Expected report: `replaced` 14 (or fewer + `merged_clean`), `added` 4,
`merged_with_conflicts` 0. Rehearsed on this Mac against the work-PC base with
every file converted to CRLF and a local edit in `texts.py`: 13 replaced,
1 merged clean, 4 added, line endings kept; a second `--apply` reports
everything as already applied and writes nothing (files with unresolved conflict
markers are never merged again).

Conflict rule (only if reported): keep the work-PC side and add the package's new
lines; `phase2/agent/tia_client.py` is not touched by this package.

## Step 2 — verify (1 min)

```powershell
python -m compileall -q src tests tools
python tools/harness/validate.py
$env:PYTHONPATH="src"; python -m unittest discover -s tests/phase2 -t .
$env:PYTHONPATH="src"; python -m unittest discover -s tests -t .
```

Phase 2 must be all OK (416 tests on the Mac). Full suite: no new failures compared
with before applying. Known environment-only failures that are **not** caused by
this package: `test_redline_render_function_and_output_unchanged` (font/hash),
`test_ambiguous_fixture_baseline_...` (needs `git show HEAD`), and the
`PublicSetupTest`/`BootstrapTest` checks if the work PC keeps its own
`.env.example`/`requirements.txt`.

Offline self-test of the QA tool (no network):

```powershell
$env:PYTHONPATH="src"; python -m document_compare demo --fixture crr3 --root "workspace\qa demo"
$env:PYTHONPATH="src"; python tools/agent_qa.py --workspace "workspace\qa demo" --provider oracle --out workspace\agent_qa_selftest
```

Expected: both systems `accuracy: 1.0`, `claim_problems: 0`, `errors: 0`.

## Step 3 — QA on a real job with the company model (5–10 min)

Uses TIA (`TIA_API_KEY`, `LLM_MODEL` from `.env`, internal SDK) inside the approved
environment. `--workspace` is the folder that contains
`output\comparison_result.json` of a finished Phase 1 run.

```powershell
$env:PYTHONPATH="src"; python tools/agent_qa.py --workspace "workspace\<job folder>" --provider tia --out workspace\agent_qa_real
```

Read `workspace\agent_qa_real\scorecard.md`. Good result: agent accuracy clearly
above baseline, `hallucinated_id_answers` 0, `claim_problems` 0 or near 0,
`errors` 0.

Data rule: `scorecard.md` contains answer text from the real documents — it stays
on the work PC. `scorecard.json` contains only counts, accuracy and the workspace
folder name; that is what may be reported back (rename the folder in it if the
name itself is confidential).

## Step 4 — UI check (3 min)

The evidence cards are in the Streamlit reviewer (two terminals; set `PYTHONPATH`
in each one, PowerShell does not share it between terminals):

```powershell
$env:PYTHONPATH="src"; python -m uvicorn document_compare.phase2.api.service:app --host 127.0.0.1 --port 8321
$env:PYTHONPATH="src"; python -m streamlit run src/document_compare/phase2/ui/app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

Open a finished job under "Auftrag öffnen" (`workspace\jobs\<job_id>`), go to
"Vergleichsassistent" and ask three questions. Each answer must be short and show
"Belege aus dem Vergleich" cards:

1. `Wie viele Änderungen gibt es insgesamt?`
2. `Was sind die wichtigsten Änderungen?`
3. `Was hat sich bei <a CHANGE-ID from the viewer> geändert?`

"Im Viewer öffnen" on a card jumps to that record.

## If something fails

Report back: the command, the last 20 lines of output (no document text), and
`scorecard.json`. Typical small fixes: a wording rule in `phase2/agent/prompts.py`
or a regex in `tools/agent_qa.py`; neither touches Phase 1 or saved results.
