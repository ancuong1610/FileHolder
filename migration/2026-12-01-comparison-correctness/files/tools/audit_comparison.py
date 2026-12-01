"""Audit one saved comparison for systematic extraction/comparison errors.

Reads ``comparison_result.json``, ``{old,new}_document_structured.json`` and
``table_comparison_result.json`` of one output folder. Prints numbers and record IDs only,
never document text, so the report can leave the approved environment.

Usage:
    python tools/audit_comparison.py <output dir> [--json report.json]

Checks (each is a symptom of a known error class, not proof of a wrong change):
- one_sided_verbatim: ADDED/DELETED texts (>= 8 words) found unchanged and as often on the
  other side, with the reason the counterpart was not compared (table, ...).
- recurring_lines: lines repeated once per page on >= 30 % of pages that became changes
  (page furniture that was not recognised).
- hidden_table_text: share of paragraph words represented only through DI tables, and
  how many logical tables the table comparison matched.
- blocks_crossing_headings: change blocks with a later member heading of another section.
- modified_same_text: MODIFIED records whose texts are equal after layout folding.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from document_compare.phase1.matching.impact import glyph_fold  # noqa: E402
from document_compare.phase1.stages.s14_canonical_result import _inside, _section_tree  # noqa: E402
from document_compare.phase1.structure.furniture import furniture_key_text  # noqa: E402

MIN_WORDS = 8
_WRAP = re.compile(r"-\s+(?=[a-zäöüß])")
_SPACE = re.compile(r"\s+")
_DIGITS = re.compile(r"\d+")


def norm(text: str | None) -> str:
    return _SPACE.sub(" ", _WRAP.sub("", glyph_fold(text or ""))).strip().casefold()


def load(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def audit(out: Path) -> dict:
    result = load(out / "comparison_result.json")
    docs = {side: load(out / f"{side}_document_structured.json")["document"] for side in ("old", "new")}
    report: dict = {"statistics": {k: result["statistics"].get(k) for k in (
        "changes", "change_type_counts", "change_blocks", "review_queue", "moves", "table_changes")}}

    elements = {s: sorted(docs[s]["elements"], key=lambda e: e.get("reading_order") or 0) for s in docs}
    by_id = {s: {e["element_id"]: e for e in elements[s]} for s in docs}
    membership = {s: (docs[s].get("structure_evidence") or {}).get("membership", {}).get("by_element", {})
                  for s in docs}
    in_change: dict[tuple[str, str], str] = {}
    for change in result["changes"]:
        for side in ("old", "new"):
            if change.get(side):
                in_change[(side, change[side]["element_id"])] = change["change_id"]

    # ---- one-sided texts present verbatim on the other side ----
    def own_text(element):
        # A prose layout table's text is represented by its paragraphs, so the table itself is skipped.
        if element["element_type"] == "table" and (element.get("table_layout") or {}).get("kind") == "prose_layout":
            return ""
        return norm(element.get("text"))
    text_of = {s: [own_text(e) for e in elements[s]] for s in docs}
    stream = {s: " || ".join(t for e, t in zip(elements[s], text_of[s]) if e["element_type"] != "table")
              for s in docs}
    # Cell text of compared tables only; a prose layout table is compared through its paragraphs.
    table_stream = {s: " || ".join(norm(" ".join(c.get("text") or "" for c in ((e.get("table") or {}).get("cells") or [])))
                                   for e in elements[s] if e["element_type"] == "table"
                                   and (e.get("table_layout") or {}).get("kind") != "prose_layout") for s in docs}
    reasons: Counter = Counter()
    suspects = defaultdict(list)
    for change in result["changes"]:
        kind = change["change_type"]
        if kind not in ("ADDED", "DELETED"):
            continue
        side, other = ("old", "new") if kind == "DELETED" else ("new", "old")
        text = norm(change[side].get("text"))
        if len(text.split()) < MIN_WORDS:
            continue
        own = stream[side].count(text) + table_stream[side].count(text)
        found_par = stream[other].count(text)
        found_tab = table_stream[other].count(text)
        if found_par + found_tab < own or not (found_par + found_tab):
            continue
        counterpart = next((e for e, t in zip(elements[other], text_of[other]) if text in t), None)
        if counterpart is None:
            reason = "counterpart_spans_several_elements"
        elif counterpart.get("represented_by_table_id") or counterpart["element_type"] == "table":
            reason = "counterpart_only_in_table"
        elif (other, counterpart["element_id"]) in in_change:
            reason = "counterpart_is_part_of_other_change"
        else:
            category = (membership[other].get(counterpart["element_id"]) or {}).get("category")
            reason = f"counterpart_membership_{category}" if category not in (None, "section") \
                else "counterpart_matched_elsewhere_or_unexplained"
        reasons[(kind, reason)] += 1
        suspects[reason].append(change["change_id"])
    report["one_sided_verbatim"] = {
        "total": sum(reasons.values()),
        "by_reason": {f"{k[0]}:{k[1]}": v for k, v in sorted(reasons.items())},
        "change_ids": {k: v for k, v in suspects.items()},
    }

    # ---- recurring page lines that became changes ----
    recurring = []
    for side in docs:
        pages = len(docs[side]["pages"])
        groups = defaultdict(list)
        for element in elements[side]:
            if element["element_type"] == "table":
                continue
            key = _DIGITS.sub("#", furniture_key_text(element.get("normalized_text") or element.get("text") or ""))
            if key:
                groups[key].append(element)
        for key, group in groups.items():
            page_set = {e.get("primary_page") for e in group}
            if len(page_set) < max(5, 0.3 * pages) or len(page_set) != len(group):
                continue
            changed = [in_change[(side, e["element_id"])] for e in group if (side, e["element_id"]) in in_change]
            if changed:
                recurring.append({"side": side, "pages": len(page_set), "chars": len(key),
                                  "changes": len(changed), "first_change_ids": changed[:5]})
    report["recurring_lines"] = {"groups": len(recurring), "changes": sum(r["changes"] for r in recurring),
                                 "detail": recurring}

    # ---- text represented only through tables ----
    hidden = {}
    for side in docs:
        words = lambda e: len((e.get("text") or "").split())  # noqa: E731
        paragraphs = [e for e in elements[side] if e["element_type"] != "table"]
        in_tables = [e for e in paragraphs if e.get("represented_by_table_id")]
        hidden[side] = {"paragraphs": len(in_tables),
                        "word_share_pct": round(100 * sum(map(words, in_tables)) / max(1, sum(map(words, paragraphs))), 1),
                        "tables": sum(e["element_type"] == "table" for e in elements[side])}
    table_path = out / "table_comparison_result.json"
    if table_path.is_file():
        stats = load(table_path).get("statistics") or {}
        hidden["table_comparison"] = {k: stats.get(k) for k in (
            "old_logical_tables", "new_logical_tables", "matched_logical_tables", "unresolved_table_review_groups")}
    report["hidden_table_text"] = hidden

    # ---- blocks that run into another section (a subsection of the block's own section is fine) ----
    headings = {s: {e["element_id"] for e in elements[s] if e["element_type"] in ("heading", "title")} for s in docs}
    tree = {s: _section_tree(out, s) for s in docs}
    changes = {c["change_id"]: c for c in result["changes"]}
    crossing = []
    for block in result.get("change_blocks") or []:
        side = block.get("side")
        section_of, parent_of = tree.get(side, ({}, {}))
        member_ids = [((changes.get(cid) or {}).get(side) or {}).get("element_id") for cid in block["change_ids"]]
        start = section_of.get(member_ids[0]) if member_ids else None
        if any(eid in headings.get(side, ()) and not _inside(section_of.get(eid), start, parent_of)
               for eid in member_ids[1:]):
            crossing.append(block["block_id"])
    report["blocks_crossing_headings"] = {"count": len(crossing), "block_ids": crossing}

    # ---- MODIFIED without a text difference after layout folding ----
    same = [c for c in result["changes"] if c["change_type"] == "MODIFIED"
            and norm(c["old"].get("text")) == norm(c["new"].get("text"))]
    # Labelled editorial/non_content is correct (e.g. hyphenation); content would be a false alarm.
    report["modified_same_text"] = {
        "count": len(same),
        "by_impact": dict(Counter((c.get("impact") or {}).get("level") for c in same)),
        "change_ids": [c["change_id"] for c in same if (c.get("impact") or {}).get("level") == "content"],
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--json", type=Path, help="also write the full report (IDs, numbers) as JSON")
    args = parser.parse_args()
    report = audit(args.output_dir)
    if args.json:
        args.json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    short = json.loads(json.dumps(report))
    for section in ("one_sided_verbatim",):
        short[section].pop("change_ids", None)
    short["recurring_lines"].pop("detail", None)
    short["blocks_crossing_headings"]["block_ids"] = short["blocks_crossing_headings"]["block_ids"][:10]
    short["modified_same_text"]["change_ids"] = short["modified_same_text"]["change_ids"][:10]
    print(json.dumps(short, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
