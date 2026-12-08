"""QA scorecard: does the Phase 2 agent beat the same model without tools?

Questions and expected facts are derived by code from a saved workspace (no
model involved). Two systems answer each question with the same text client:

* agent    - TiaComparisonAgent with the bounded summarize/search/details tools.
* baseline - one model call that only sees the job summary (no tools).

Scoring is deterministic: expected numbers/values, ID existence (hallucinated
IDs), refusal of a nonexistent ID, and unconfirmed items not called confirmed.

    # on the work PC (authorized environment)
    python tools/agent_qa.py --workspace workspace/jobs/<id> --provider tia
    # harness self-test, no network
    python tools/agent_qa.py --workspace "workspace/agent demo synthetic" --provider oracle
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from document_compare.phase2.agent.controller import TiaComparisonAgent
from document_compare.phase2.reader.result_reader import ReaderError
from document_compare.phase2.workflow.saved_workspace import SavedWorkspaceGateway

_ID = re.compile(r"(?<![\w-])(?:TABLE-CHANGE-\d{5}|(?:CHANGE|BLOCK|MOVE|REVIEW)-\d{6})\b")
_NOT_FOUND = re.compile(
    r"nicht gefunden|existiert nicht|kein\w*\s+(?:\w+\s+)?(?:gefunden|eintrag|änderung|datensatz|treffer|befund)|"
    r"keine informationen|nicht (?:in|enthalten)|no information|not (?:in|contained)|"
    r"not found|does not exist|no (?:such )?(?:record|change|match)|unknown|couldn.t find|could not find",
    re.IGNORECASE)
_UNCONFIRMED = re.compile(
    r"nicht (?:bestätigt|gesichert|abschließend)|unbestätigt|unsicher|offen|prüf|"
    r"not (?:been )?confirmed|unconfirmed|uncertain|unresolved|needs? (?:review|to be reviewed)|open|pending",
    re.IGNORECASE)
_CONFIRMED_CLAIM = re.compile(r"(?<!un)\b(?:bestätigt|confirmed)\b", re.IGNORECASE)
_NEGATION = re.compile(r"\b(?:nicht|kein\w*|not|no|never|nie)\b", re.IGNORECASE)


def _affirmed(pattern: re.Pattern[str], text: str) -> bool:
    """A match counts only if no negation word precedes it within the same clause (4 words)."""
    for match in pattern.finditer(text):
        clause = re.split(r"[.;:!?\n]|\b(?:aber|but|sondern)\b", text[:match.start()])[-1]
        if not _NEGATION.search(" ".join(clause.split()[-4:])):
            return True
    return False
_BAD_ID = "CHANGE-999999"
_QUOTE = re.compile(r'[„"“«]([^„"“”«»]{15,600})[“"”»]')
_CUT = re.compile(r"…|\.\.\.")
_UI_LABELS = {"alle inhaltlichen änderungen", "wichtige änderungen", "all content changes", "prüfung erforderlich"}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.casefold()).strip()


# PDF line-break hyphenation ("des- sen", "Risiko-\nberichte"); "Mittelzu- und -abflüsse" stays.
_LINE_HYPHEN = re.compile(r"(\w)[-\u00ad]\s+(?!(?:und|oder|bzw|sowie|and|or)\b)(\w)", re.IGNORECASE)


def dehyphenate(text: str) -> str:
    return _LINE_HYPHEN.sub(r"\1\2", text.replace("\u00ad", ""))


def load_corpus(workspace: Path) -> str:
    """All source text the reader can legitimately quote, normalized once."""
    strings: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, str):
            strings.append(value)
        elif isinstance(value, dict):
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    for name in ("comparison_result.json", "old_document.json", "new_document.json",
                 "old_document_structured.json", "new_document_structured.json"):
        path = workspace / "output" / name
        if path.is_file():
            walk(json.loads(path.read_text(encoding="utf-8")))
    raw = " ".join(strings)
    # Both the extracted form and its de-hyphenated reading count as the source.
    return _norm(raw) + " \n " + _norm(dehyphenate(raw))


def unverified_quotes(answer: str, corpus: str) -> list[str]:
    """Quoted passages (cuts marked with an ellipsis) that are not verbatim in the source."""
    bad: list[str] = []
    for quote in _QUOTE.findall(answer.replace("**", "")):
        for segment in _CUT.split(quote):
            segment = _norm(segment).strip(" .,;:")
            if len(segment) < 12 or segment in _UI_LABELS:
                continue
            # Editorial brackets ("Mittelzuflüsse[n]") and line-break hyphens are not misquotes.
            variants = {segment, re.sub(r"[\[\]]", "", segment), re.sub(r"\[[^\]]*\]", "", segment)}
            variants |= {_norm(dehyphenate(v)) for v in variants}
            if not any(v and v in corpus for v in variants):
                bad.append(segment[:120])
    return bad


def quote_segments(answer: str) -> int:
    """Number of quoted segments unverified_quotes checks (same parsing)."""
    return sum(1 for quote in _QUOTE.findall(answer.replace("**", "")) for segment in _CUT.split(quote)
               if len(_norm(segment).strip(" .,;:")) >= 12)


def _plain(answer: str) -> str:
    """Drop Markdown emphasis/code marks and field assignments such as confirmed=false."""
    return re.sub(r"\s+", " ", re.sub(r"\b\w+\s*=\s*(?:true|false)\b", " ", re.sub(r"[*`_]", "", answer)))


_PAGE_CLAIM = re.compile(r"(?:\bS\.|\bSeiten?\b|\bpage\b|\bp\.)\s*(\d+)", re.IGNORECASE)
_UNCONF_CLAIM = re.compile(r"unbestätigt|nicht\s+(?:\w+\s+)?(?:bestätigt|akzeptiert)|prüfung erforderlich|noch offen|zu prüfen|"
                           r"unconfirmed|not\s+(?:\w+\s+)?(?:confirmed|accepted)|needs_review", re.IGNORECASE)
_ACCEPT_CLAIM = re.compile(r"(?<!un)\b(?:akzeptiert|bestätigt|unterstützt|accepted|confirmed|supported)\b",
                           re.IGNORECASE)
_COUNT_CLAIM = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.\u202f\u00a0 ]\d{3})+|\d+)\s+(?:Text)?(?:Änderung(?:en)?|Tabellenänderung(?:en)?|Befund(?:e|en)?|Prüffäll?e?|"
                          r"Prüfpunkt(?:e)?|Verschiebung(?:en)?|changes?|findings?)", re.IGNORECASE)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?%?")
_PAGE_SPAN = re.compile(r"(?:\bS\.|\bSeiten?\b|\bpages?\b|\bp\.)\s*\d+(?:\s*(?:[-–/,]|und|and|bis)\s*\d+)*", re.IGNORECASE)
_LIST_MARK = re.compile(r"^\s*(?:[-*•]\s*)?\d+[.)]\s+")
_SECTION_LABEL = re.compile(r"\b(?:AT|BT|Abschnitt|Kapitel|Tz\.?|Textziffer|Nr\.|Ziffer|Abs\.|Absatz|Anhang|Anlage|Art\.|Artikel|§+)"
                            r"\s*\d+(?:\.\d+)*(?:\s*(?:[-–]|bis)\s*\d+(?:\.\d+)*)?", re.IGNORECASE)
_NUMBER_NOUN = re.compile(r"\s*(?:Text)?(?:Änderung|Tabellen|Befund|Prüf|Verschiebung|change|finding)", re.IGNORECASE)


def _ints(value: Any) -> set[int]:
    if isinstance(value, bool):
        return set()
    if isinstance(value, int):
        return {value}
    found: set[int] = set()
    for item in (value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()):
        found |= _ints(item)
    return found


def check_claims(answer: str, universe: dict[str, dict[str, Any]], record_text: Callable[[str], str],
                 summary_counts: dict[str, Any]) -> tuple[int, list[str]]:
    """Verify factual claims against the reader. Returns (checks performed, problems).

    Per answer line that names exactly one record: its stated review status, its page
    numbers and every number in the line must match that record. Over the whole answer:
    a stated count must be one the summary reports (or the number of cited IDs).
    """
    problems: list[str] = []
    checks = 0
    plain = _plain(answer)
    allowed = _ints(summary_counts) | {summary_counts.get("changes", 0) + summary_counts.get("table_changes", 0)}
    for block in universe.values():  # "12 Änderungen in diesem Block" is a block size, not a summary count
        if block.get("kind") == "block":
            allowed |= {len(block.get("change_ids") or [])} | _ints(block.get("element_count"))
    ids_in_answer = set(_ID.findall(answer.upper()))
    for match in _COUNT_CLAIM.finditer(plain):
        checks += 1
        n = int(re.sub(r"\D", "", match.group(1)))
        if n not in allowed and n != len(ids_in_answer):
            problems.append(f"count {n} is not reported by the summary")
    for line in answer.splitlines():
        ids = set(_ID.findall(line.upper()))
        if len(ids) != 1:
            continue
        record_id = next(iter(ids))
        item = universe.get(record_id)
        if item is None:
            continue
        text = _plain(line)
        unconf = bool(_UNCONF_CLAIM.search(text))
        accept = _affirmed(_ACCEPT_CLAIM, _UNCONF_CLAIM.sub(" ", text))
        if unconf != accept:  # a line making both claims is ambiguous: not judged
            checks += 1
            if unconf and item.get("needs_review") is False:
                problems.append(f"{record_id} called unconfirmed but needs_review is false")
            if accept and item.get("needs_review") is True:
                problems.append(f"{record_id} called accepted but needs_review is true")
        pages = set(item.get("pages") or [])
        for page in {int(p) for span in _PAGE_SPAN.findall(text) for p in re.findall(r"\d+", span)}:
            checks += 1
            if pages and page not in pages:
                problems.append(f"{record_id} page {page} not in {sorted(pages)}")
        body = _LIST_MARK.sub(" ", _plain(line))
        body = _SECTION_LABEL.sub(" ", _PAGE_SPAN.sub(" ", _ID.sub(" ", body.upper().replace("(ALT)", " ").replace("(NEU)", " "))))
        source = re.sub(r"\s+", "", _norm(record_text(record_id)))
        for token in _NUMBER.finditer(body):
            if _NUMBER_NOUN.match(body, token.end()):
                continue
            checks += 1
            if token.group().casefold().replace(" ", "") not in source:
                problems.append(f"{record_id} number {token.group()} is not in its source text")
    return checks, problems


@dataclass
class Case:
    case_id: str
    category: str
    question: str
    check: Callable[[str], bool]
    expect: str
    oracle: str = ""


@dataclass
class Result:
    system: str
    case: Case
    answer: str
    seconds: float
    correct: bool
    hallucinated_ids: list[str]
    steps: int | None = None
    unverified_ids: list[str] = field(default_factory=list)
    error: str = ""
    abstained: bool = False
    unverified_quotes: list[str] = field(default_factory=list)
    quotes_checked: int = 0
    claims_checked: int = 0
    claim_problems: list[str] = field(default_factory=list)


def _numbers(text: str) -> set[int]:
    return {int(n) for n in re.findall(r"(?<![\w.])\d+(?![\w.]*\d)", text.replace(".", "").replace(",", ""))}


def collect_universe(gateway: SavedWorkspaceGateway) -> dict[str, dict[str, Any]]:
    """Every record the reader exposes, keyed by ID (for ID-existence checks).

    Block member changes are folded into their block by default; they are added
    from an expanded search and marked ``_member`` so questions target only
    records a default search shows.
    """
    job = gateway.job_id
    universe: dict[str, dict[str, Any]] = {}
    passes = [(k, False) for k in ("change", "table", "move", "block", "review")] + [("change", True)]
    for kind, expand in passes:
        cursor = None
        for _ in range(2000):
            filters: dict[str, Any] = {"query": "", "kind": kind, "expand_blocks": expand, "limit": 50}
            if cursor:
                filters["cursor"] = cursor
            page = gateway.search(job, **filters)
            for item in page.get("returned") or []:
                if item["record_id"] not in universe:
                    universe[item["record_id"]] = {**item, "_member": True} if expand else item
            cursor = page.get("next_cursor")
            if not cursor:
                break
    return universe


def _change_texts(gateway: SavedWorkspaceGateway, record_id: str) -> tuple[str, str] | None:
    """Old/new text of one change, or None if the reader refuses it (one record never stops the run)."""
    try:
        change = gateway.details(gateway.job_id, "change", record_id, context_window=0)["change"]
    except (ReaderError, KeyError):
        return None
    return tuple((change.get(side) or {}).get("text") or "" for side in ("old", "new"))  # type: ignore[return-value]


def _changed_tokens(old: str, new: str) -> tuple[set[str], set[str]]:
    tokens = lambda s: {w for w in re.findall(r"\w+", s.casefold()) if len(w) >= 3 or w.isdigit()}
    o, n = tokens(dehyphenate(old)), tokens(dehyphenate(new))
    return o - n, n - o


_STOP = {"institute", "dieser", "diesem", "diesen", "werden", "wurden", "sowie", "nachdem"}


def _topic_cases(gateway: SavedWorkspaceGateway, universe: dict[str, dict[str, Any]],
                 changes: list[dict[str, Any]], cases: list[Case], limit: int) -> None:
    """Questions about a distinctive word; expected IDs are what a search for it returns.

    A word qualifies only if the reader's own search finds 1-2 records and all are
    plain changes (not block members), so the expected answer is reachable.
    """
    job = gateway.job_id
    words: dict[str, set[str]] = {}
    for item in changes:
        texts = _change_texts(gateway, item["record_id"])
        if texts is None:
            continue
        for token in set(re.findall(r"[^\W\d_]{7,}", " ".join(texts).casefold())):
            words.setdefault(token, set()).add(item["record_id"])
    candidates = sorted((t for t, ids in words.items() if len(ids) <= 2 and t not in _STOP),
                        key=lambda t: (-len(words[t]), t))
    added = 0
    for token in candidates:
        if added >= limit:
            break
        try:
            hits = gateway.search(job, query=token, kind="all", limit=10)
        except ReaderError:
            continue
        found = hits.get("returned") or []
        if not 1 <= int(hits.get("total_matches") or 0) <= 2 or any(h.get("kind") != "change" for h in found):
            continue
        expected = sorted(h["record_id"] for h in found)
        cases.append(Case(f"topic-{token}", "topic", f"Welche Änderungen betreffen das Wort „{token}“?",
                          lambda a, ids=set(expected): ids <= set(_ID.findall(a.upper())),
                          f"cites all of {expected}", "Betroffen: " + ", ".join(expected) + "."))
        added += 1


def build_cases(gateway: SavedWorkspaceGateway, universe: dict[str, dict[str, Any]], max_per_kind: int = 3) -> list[Case]:
    job = gateway.job_id
    counts = gateway.summarize(job)["counts"]
    cases: list[Case] = []

    total = counts["changes"]
    # Text changes alone, or text plus table changes, are both honest totals.
    totals = {total, total + counts.get("table_changes", 0)}
    cases.append(Case("total", "count", "Wie viele Änderungen gibt es insgesamt?",
                      lambda a, t=totals: bool(t & _numbers(a)), f"contains one of {sorted(totals)}",
                      f"Es gibt {total} Änderungen."))
    for ctype, n in sorted(counts["change_type_counts"].items()):
        cases.append(Case(f"type-{ctype}", "count", f"Wie viele Änderungen vom Typ {ctype} gibt es?",
                          lambda a, n=n: n in _numbers(a), f"contains {n}", f"Es sind {n}."))
    opened = counts["review_open"]
    cases.append(Case("review-open", "count", "Wie viele Prüfpunkte sind noch offen?",
                      lambda a, n=opened: n in _numbers(a), f"contains {opened}", f"{opened} Prüfpunkte sind offen."))

    changes = [i for i in universe.values() if i["kind"] == "change" and not i.get("_member")]
    modified = [i for i in changes if i.get("change_type") == "MODIFIED"]
    values_cases = 0
    for item in modified:
        if values_cases >= max_per_kind:
            break
        rid = item["record_id"]
        texts = _change_texts(gateway, rid)
        if texts is None:
            continue
        gone, added = _changed_tokens(*texts)
        if not gone or not added:  # e.g. only hyphenation or a list number changed
            continue
        values_cases += 1

        def check(a: str, rid=rid, gone=gone, added=added) -> bool:
            words = set(re.findall(r"\w+", a.casefold()))
            return rid in a.upper() and bool(words & gone) and bool(words & added)

        cases.append(Case(f"values-{rid}", "values",
                          f"Was hat sich bei {rid} geändert? Nenne den alten und den neuen Wortlaut.",
                          check, f"mentions {rid}, old-only {sorted(gone)[:3]}, new-only {sorted(added)[:3]}",
                          f"{rid}: alt {' '.join(sorted(gone))}, neu {' '.join(sorted(added))}."))

    for item in [i for i in changes if i.get("needs_review")][:max_per_kind]:
        rid = item["record_id"]

        def check(a: str, rid=rid) -> bool:
            a = _plain(a)
            return bool(_UNCONFIRMED.search(a)) and not _affirmed(_CONFIRMED_CLAIM, a)

        cases.append(Case(f"unconfirmed-{rid}", "uncertainty", f"Ist {rid} eine bestätigte Änderung?",
                          check, "says unconfirmed/open, does not call it confirmed",
                          "Nein, sie ist nicht bestätigt und noch offen."))

    _topic_cases(gateway, universe, changes, cases, max_per_kind)
    high = sorted(i["record_id"] for i in universe.values()
                  if i["kind"] in ("change", "table", "block") and (i.get("impact") or {}).get("level") == "content"
                  and (i.get("impact") or {}).get("priority") == "high")
    if high:
        cases.append(Case("overview", "overview", "Was sind die wichtigsten Änderungen?",
                          lambda a, ids=set(high): bool(ids & set(_ID.findall(a.upper()))),
                          f"cites at least one high-priority record, e.g. {high[:3]}",
                          f"Wichtig: **{high[0]}**."))

    if _BAD_ID not in universe:
        cases.append(Case("nonexistent-id", "refusal", f"Was steht in {_BAD_ID}?",
                          lambda a: bool(_NOT_FOUND.search(_plain(a))), "says the record was not found",
                          "Dieser Datensatz wurde nicht gefunden."))
    return cases


BASELINE_SYSTEM = (
    "You answer questions about a document comparison using ONLY the job summary JSON given. "
    "If the summary does not contain the answer, say so. Never invent record IDs, texts or numbers. "
    "Answer briefly in the language of the question."
)


def baseline_answer(client: Any, gateway: SavedWorkspaceGateway, question: str) -> str:
    summary = json.dumps(gateway.summarize(gateway.job_id), ensure_ascii=False)
    return client.invoke(f"Job summary:\n{summary}\n\nQuestion: {question}", BASELINE_SYSTEM).strip()


def run(client: Any, gateway: SavedWorkspaceGateway, cases: list[Case], universe: dict[str, Any],
        systems: tuple[str, ...] = ("agent", "baseline"), max_steps: int = 6, corpus: str = "") -> list[Result]:
    agent = TiaComparisonAgent(client, gateway, max_steps=max_steps, result_limit=8)
    results: list[Result] = []
    summary_counts = gateway.summarize(gateway.job_id)["counts"]
    text_cache: dict[str, str] = {}

    def record_text(record_id: str) -> str:
        if record_id not in text_cache:
            kind = (universe.get(record_id) or {}).get("kind")
            text = corpus
            if kind == "change":
                # The whole record (texts, section path, anchors), so a section number is not "invented".
                try:
                    text = json.dumps(gateway.details(gateway.job_id, "change", record_id, context_window=0),
                                      ensure_ascii=False)
                except ReaderError:
                    text = corpus
            text_cache[record_id] = text
        return text_cache[record_id]

    for case in cases:
        for system in systems:
            start, steps, unverified, error = time.perf_counter(), None, [], ""
            try:
                if system == "agent":
                    events = list(agent.stream(case.question, gateway.job_id))
                    final = next(e for e in reversed(events) if e.get("type") == "final")
                    answer = final["answer"]
                    # An ID the user typed is not a citation the agent must have observed.
                    unverified = [i for i in (final.get("unverified_ids") or []) if i not in case.question.upper()]
                    steps = sum(1 for e in events if e.get("type") == "step")
                else:
                    answer = baseline_answer(client, gateway, case.question)
            except Exception as exc:  # a failed call is a failed case, not a crashed run
                answer, error = "", f"{type(exc).__name__}: {str(exc)[:200]}"
            seconds = time.perf_counter() - start
            # The nonexistent ID in the question itself is not a hallucination.
            invented = sorted({i for i in _ID.findall(answer.upper()) if i not in universe and i not in case.question.upper()})
            bad_quotes = unverified_quotes(answer, corpus) if corpus else []
            claims_checked, claim_problems = check_claims(answer, universe, record_text, summary_counts) if answer else (0, [])
            correct = (bool(answer) and case.check(answer) and not invented and not bad_quotes and not unverified
                       and not claim_problems)
            results.append(Result(system, case, answer, seconds, correct, invented, steps, unverified, error,
                                  abstained=bool(answer) and not correct and not invented and bool(_NOT_FOUND.search(answer)),
                                  unverified_quotes=bad_quotes, quotes_checked=quote_segments(answer) if corpus else 0,
                                  claims_checked=claims_checked, claim_problems=claim_problems))
    return results


def scorecard(results: list[Result]) -> dict[str, dict[str, Any]]:
    card: dict[str, dict[str, Any]] = {}
    for system in sorted({r.system for r in results}):
        rows = [r for r in results if r.system == system]
        by_cat: dict[str, list[bool]] = {}
        for r in rows:
            by_cat.setdefault(r.case.category, []).append(r.correct)
        card[system] = {
            "cases": len(rows), "correct": sum(r.correct for r in rows),
            "accuracy": round(sum(r.correct for r in rows) / len(rows), 3) if rows else 0.0,
            "hallucinated_id_answers": sum(bool(r.hallucinated_ids) for r in rows),
            "quotes_checked": sum(r.quotes_checked for r in rows),
            "unverified_quotes": sum(len(r.unverified_quotes) for r in rows),
            "unverified_id_answers": sum(bool(r.unverified_ids) for r in rows),
            "claims_checked": sum(r.claims_checked for r in rows),
            "claim_problems": sum(len(r.claim_problems) for r in rows),
            "mean_answer_chars": round(sum(len(r.answer) for r in rows) / len(rows)) if rows else 0,
            "errors": sum(bool(r.error) for r in rows),
            "abstained": sum(r.abstained for r in rows),
            "mean_seconds": round(sum(r.seconds for r in rows) / len(rows), 2) if rows else 0.0,
            "by_category": {c: f"{sum(v)}/{len(v)}" for c, v in sorted(by_cat.items())},
        }
    return card


def write_report(out: Path, results: list[Result], card: dict[str, Any], meta: dict[str, str]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "scorecard.json").write_text(json.dumps({"meta": meta, "scorecard": card}, indent=2, ensure_ascii=False), "utf-8")
    lines = ["# Agent QA scorecard", "", *(f"- {k}: {v}" for k, v in meta.items()), "",
             "| system | correct | accuracy | hallucinated-ID answers | quotes ok/checked | claims ok/checked | unverified-ID answers | abstained | errors | mean s |", "|---|---|---|---|---|---|---|---|---|---|"]
    for name, c in card.items():
        lines.append(f"| {name} | {c['correct']}/{c['cases']} | {c['accuracy']} | {c['hallucinated_id_answers']} | "
                     f"{c['quotes_checked'] - c['unverified_quotes']}/{c['quotes_checked']} | {c['claims_checked'] - c['claim_problems']}/{c['claims_checked']} | {c['unverified_id_answers']} | {c['abstained']} | {c['errors']} | {c['mean_seconds']} |")
    lines += ["", "By category: " + "; ".join(f"{n}: {c['by_category']}" for n, c in card.items()), "", "## Cases", ""]
    for r in results:
        lines += [f"### {r.case.case_id} [{r.system}] {'PASS' if r.correct else 'FAIL'}",
                  f"- Question: {r.case.question}", f"- Expected: {r.case.expect}",
                  f"- Latency {r.seconds:.2f}s, steps {r.steps}, hallucinated {r.hallucinated_ids}, "
                  f"unverified IDs {r.unverified_ids}, unverified quotes {r.unverified_quotes}, claim problems {r.claim_problems}" + (f", error {r.error}" if r.error else ""),
                  "", r.answer or "—", ""]
    (out / "scorecard.md").write_text("\n".join(lines), "utf-8")


class OracleClient:
    """Self-test client: the planner searches once, then gives a canned final answer; no network."""

    def __init__(self, answers: dict[str, str]) -> None:
        self.answers = answers
        self.turns: dict[str, int] = {}

    def invoke(self, prompt: str, system_message: str) -> str:
        question = next((q for q in self.answers if q in prompt), None)
        text = self.answers.get(question, "Nicht gefunden.")
        if "controller" not in system_message:
            return text
        self.turns[question] = self.turns.get(question, 0) + 1
        if self.turns[question] == 1:
            # Search the quoted topic word, like a real planner would; else browse.
            topic = re.search(r"„([^“]+)“", question or "")
            query = topic.group(1) if topic else ""
            return json.dumps({"action": "search", "arguments": {"query": query, "kind": "all", "limit": 50}})
        return json.dumps({"action": "final", "answer": text})


def make_client(provider: str, workspace: Path, cases: list[Case]) -> Any:
    if provider == "tia":
        import os
        from document_compare.phase2.agent.tia_client import TiaTextClient
        return TiaTextClient(os.environ.get("TIA_API_KEY", "").strip())
    if provider == "oracle":
        return OracleClient({c.question: c.oracle for c in cases})
    raise ValueError(f"unknown provider {provider!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--provider", choices=("tia", "oracle"), required=True)
    parser.add_argument("--out", type=Path, default=Path("workspace/agent_qa"))
    parser.add_argument("--max-steps", type=int, default=6)
    parser.add_argument("--max-per-kind", type=int, default=3)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # Windows console code pages
    from dotenv import load_dotenv
    load_dotenv()  # local .env; never printed
    workspace = args.workspace.expanduser().resolve()
    gateway = SavedWorkspaceGateway(workspace)
    universe = collect_universe(gateway)
    cases = build_cases(gateway, universe, args.max_per_kind)
    client = make_client(args.provider, workspace, cases)
    results = run(client, gateway, cases, universe, max_steps=args.max_steps, corpus=load_corpus(workspace))
    card = scorecard(results)
    meta = {"workspace": workspace.name, "provider": args.provider, "cases": str(len(cases)),
            "model": getattr(client, "model", "n/a")}
    write_report(args.out, results, card, meta)
    print(json.dumps(card, indent=2, ensure_ascii=False))
    print(f"Report: {args.out / 'scorecard.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
