"""Evidence cards for the chat UI, read from the saved result, never from model text.

The model's answer is prose. For every record it cited, the UI also shows what
the comparison itself stores: type, pages, review state and the verbatim old/new
text. A reader failure for one record only drops that card.
"""
from __future__ import annotations

from typing import Any

from document_compare.phase2.agent.gateway import ReaderGateway
from document_compare.phase2.agent.observations import _change_brief
from document_compare.phase2.reader.result_reader import ReaderError

MAX_CARDS = 6
TEXT_LIMIT = 600
EDIT_LIMIT = 3


def _side_text(change: dict[str, Any], side: str) -> str:
    value = change.get(side) or {}
    text = value.get("text")
    if not isinstance(text, str):
        return ""
    text = " ".join(text.split())
    cut = bool(value.get("text_truncated")) or len(text) > TEXT_LIMIT
    return text[:TEXT_LIMIT].rstrip() + " …" if cut else text


def _card(gateway: ReaderGateway, job_id: str, citation: dict[str, str]) -> dict[str, Any] | None:
    record_id, kind = citation["record_id"], citation["kind"]
    card: dict[str, Any] = {"record_id": record_id, "kind": kind}
    if kind != "change":
        return card
    try:
        detail = gateway.details(job_id, kind, record_id, text_limit=TEXT_LIMIT, context_window=0)
    except ReaderError:
        return None
    change = detail.get("change")
    if not isinstance(change, dict):
        return card
    brief = _change_brief(change)
    card.update(
        change_type=brief["type"], pages=brief["pages"], impact=brief["impact"],
        needs_review=brief["needs_review"], old_text=_side_text(change, "old"), new_text=_side_text(change, "new"),
        edits=[{"old": e.get("old"), "new": e.get("new")} for e in brief["edits"][:EDIT_LIMIT]
               if e.get("old") or e.get("new")],
    )
    return card


def build_evidence(gateway: ReaderGateway, job_id: str, cited: list[dict[str, str]]) -> list[dict[str, Any]]:
    cards = []
    for citation in cited[:MAX_CARDS]:
        if not isinstance(citation, dict) or not citation.get("record_id") or not citation.get("kind"):
            continue
        card = _card(gateway, job_id, citation)
        if card is not None:
            cards.append(card)
    return cards
