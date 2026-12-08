# Tools

Repository maintenance utilities, separate from the product runtime.

- [harness/validate.py](harness/validate.py) — read-only structural validation of
  the coding-agent harness. Run `python tools/harness/validate.py` from the
  repository root. See [harness/README.md](harness/README.md) for the checks and
  exit codes.

- [audit_comparison.py](audit_comparison.py) — read-only audit of one saved
  comparison for known error classes (unrecognised page furniture, text compared
  only through tables, one-sided texts found verbatim on the other side, blocks
  across sections). Run `python tools/audit_comparison.py <output dir>
  [--json report.json]`. It prints numbers and record IDs only, never document
  text, so the report can be shared outside the approved environment.

No tool here installs clients, fetches URLs, executes documented commands or
changes product data.
