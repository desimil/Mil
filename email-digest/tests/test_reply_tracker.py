import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from reply_tracker import PendingReply, needs_reply, prune_old, remove_if_replied


def test_needs_reply_keyword():
    assert needs_reply("Въпрос", "Моля отговорете до петък.", ["моля отговорете"])


def test_needs_reply_question_mark_short_body():
    assert needs_reply("Кратък въпрос", "Ще можеш ли да дойдеш утре?", [])


def test_needs_reply_false_for_newsletter():
    long_body = "Новини от седмицата. " * 300  # >3000 символа
    assert not needs_reply("Бюлетин", long_body + "?", [])


def test_needs_reply_false_no_question_no_keyword():
    assert not needs_reply("Информация", "Уведомяваме ви, че часовете започват в 9ч.", [])


def _pending(msg_id="1", days_old=0, thread_id="t1"):
    received = datetime.now(timezone.utc) - timedelta(days=days_old)
    return PendingReply(
        message_id=msg_id,
        thread_id=thread_id,
        account="acc1",
        sender="x@example.com",
        subject="Тема",
        received_at=received.isoformat(),
        last_reminded_at=None,
        draft_suggestion="чернова",
    )


def test_prune_old_removes_expired():
    items = [_pending(days_old=1), _pending(msg_id="2", days_old=30)]
    kept = prune_old(items, max_age_days=14)
    assert [i.message_id for i in kept] == ["1"]


def test_remove_if_replied():
    items = [_pending(msg_id="1", thread_id="t1"), _pending(msg_id="2", thread_id="t2")]
    kept = remove_if_replied(items, replied_thread_ids={"t1"})
    assert [i.message_id for i in kept] == ["2"]
