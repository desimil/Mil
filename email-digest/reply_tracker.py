"""Разпознаване на писма, очакващи отговор, и постоянно състояние между пусканията."""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone

_QUESTION_RE = re.compile(r"\?\s*$", re.MULTILINE)


def needs_reply(subject: str, body: str, reply_expected_keywords: list[str]) -> bool:
    haystack = f"{subject}\n{body}".lower()
    if any(kw in haystack for kw in reply_expected_keywords):
        return True
    # Директен въпрос към получателя, кратък абзац (не бюлетин/новинарско писмо)
    if _QUESTION_RE.search(body) and len(body) < 3000:
        return True
    return False


@dataclass
class PendingReply:
    message_id: str
    thread_id: str
    account: str
    sender: str
    subject: str
    received_at: str  # ISO timestamp, когато писмото е засечено
    last_reminded_at: str | None
    draft_suggestion: str


def _state_path(state_dir: str) -> str:
    return os.path.join(state_dir, "pending_replies.json")


def load_pending(state_dir: str) -> list[PendingReply]:
    path = _state_path(state_dir)
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    return [PendingReply(**item) for item in raw]


def save_pending(state_dir: str, items: list[PendingReply]) -> None:
    os.makedirs(state_dir, exist_ok=True)
    with open(_state_path(state_dir), "w", encoding="utf-8") as f:
        json.dump([asdict(i) for i in items], f, ensure_ascii=False, indent=2)


def prune_old(items: list[PendingReply], max_age_days: int) -> list[PendingReply]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    kept = []
    for item in items:
        try:
            received = datetime.fromisoformat(item.received_at)
        except ValueError:
            continue
        if received >= cutoff:
            kept.append(item)
    return kept


def remove_if_replied(items: list[PendingReply], replied_thread_ids: set[str]) -> list[PendingReply]:
    """replied_thread_ids: thread_id-та, за които вече има изпратен от мен отговор."""
    return [i for i in items if i.thread_id not in replied_thread_ids]
