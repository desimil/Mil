#!/usr/bin/env python3
"""Главен скрипт: чете двата Gmail акаунта, генерира и изпраща отчет.

Употреба:
    python digest.py                    # обичайно пускане (3x/ден през cron)
    python digest.py --reply-reminder   # добавя и напомняне за чакащи отговор писма
    python digest.py --dry-run          # печата отчета в конзолата, не изпраща имейл
"""
from __future__ import annotations

import argparse
import html
import json
import os
from datetime import datetime, timezone

from classifier import extract_links, is_educational, is_priority_sender
from config import Config, load_config
from gmail_client import EmailMessage, fetch_new_messages, get_service, send_report_email, thread_has_my_reply
from link_checker import check_links
from reply_tracker import PendingReply, load_pending, needs_reply, prune_old, remove_if_replied, save_pending
from summarizer import Summarizer

STATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state")


def _history_state_path(account_name: str) -> str:
    return os.path.join(STATE_DIR, f"processed_{account_name}.json")


def _load_history_id(account_name: str) -> str | None:
    path = _history_state_path(account_name)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f).get("history_id")


def _save_history_id(account_name: str, history_id: str | None) -> None:
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(_history_state_path(account_name), "w", encoding="utf-8") as f:
        json.dump({"history_id": history_id}, f)


def process_account(cfg: Config, account_name: str, summarizer: Summarizer, do_reply_reminder: bool):
    account = cfg.account(account_name)
    service = get_service(account)

    last_history_id = _load_history_id(account_name)
    messages, new_history_id = fetch_new_messages(service, last_history_id, cfg.max_messages_per_run)
    _save_history_id(account_name, new_history_id)

    priority_items, normal_items = [], []
    for msg in messages:
        entry = build_email_entry(msg, cfg, summarizer)
        (priority_items if entry["priority"] else normal_items).append(entry)

    reminder_section = None
    if do_reply_reminder:
        reminder_section = build_reply_reminders(service, account_name, messages, cfg, summarizer)

    return {
        "account": account.email,
        "priority_items": priority_items,
        "normal_items": normal_items,
        "reminder_section": reminder_section,
    }


def build_email_entry(msg: EmailMessage, cfg: Config, summarizer: Summarizer) -> dict:
    priority = is_priority_sender(msg.sender_email, cfg.priority_senders) or is_educational(
        msg.sender_email, msg.subject, cfg.educational_domains, cfg.educational_keywords
    )
    summary = summarizer.summarize_bg(msg.body_text, context=f"Имейл със subject: {msg.subject}")

    links = extract_links(msg.body_text)
    link_infos = check_links(links, cfg.educational_domains, cfg.educational_keywords, summarizer, cfg.max_links_per_email)

    return {
        "priority": priority,
        "sender": msg.sender,
        "subject": msg.subject,
        "date": msg.date,
        "summary": summary,
        "links": link_infos,
    }


def build_reply_reminders(service, account_name: str, messages: list[EmailMessage], cfg: Config, summarizer: Summarizer) -> dict:
    pending = load_pending(STATE_DIR)
    pending = [p for p in pending if p.account == account_name]
    pending = prune_old(pending, cfg.reply_reminder_max_age_days)

    existing_ids = {p.message_id for p in pending}
    now_iso = datetime.now(timezone.utc).isoformat()

    for msg in messages:
        if msg.id in existing_ids:
            continue
        if needs_reply(msg.subject, msg.body_text, cfg.reply_expected_keywords):
            draft = summarizer.draft_reply(msg.subject, msg.body_text, msg.sender)
            pending.append(
                PendingReply(
                    message_id=msg.id,
                    thread_id=msg.thread_id,
                    account=account_name,
                    sender=msg.sender,
                    subject=msg.subject,
                    received_at=now_iso,
                    last_reminded_at=None,
                    draft_suggestion=draft,
                )
            )

    replied_thread_ids = {p.thread_id for p in pending if thread_has_my_reply(service, p.thread_id)}
    pending = remove_if_replied(pending, replied_thread_ids)

    all_pending_other_accounts = [p for p in load_pending(STATE_DIR) if p.account != account_name]
    save_pending(STATE_DIR, all_pending_other_accounts + pending)

    for p in pending:
        p.last_reminded_at = now_iso

    return {"pending": pending}


def render_html(results: list[dict], reply_reminder: bool) -> str:
    parts = [f"<h1>Отчет за пощата — {datetime.now().strftime('%d.%m.%Y %H:%M')}</h1>"]

    for r in results:
        parts.append(f"<h2>{html.escape(r['account'])}</h2>")
        if not r["priority_items"] and not r["normal_items"]:
            parts.append("<p>Няма нови писма.</p>")

        if r["priority_items"]:
            parts.append("<h3>⭐ Приоритетни (Азбуки / образователни)</h3>")
            parts.append(render_items(r["priority_items"]))

        if r["normal_items"]:
            parts.append("<h3>Останали писма</h3>")
            parts.append(render_items(r["normal_items"]))

        if r["reminder_section"] and r["reminder_section"]["pending"]:
            parts.append("<h3>⏰ Чакат твой отговор</h3>")
            parts.append(render_pending(r["reminder_section"]["pending"]))

    return "\n".join(parts)


def render_items(items: list[dict]) -> str:
    out = ["<ul>"]
    for item in items:
        out.append("<li>")
        out.append(f"<b>{html.escape(item['subject'])}</b> — {html.escape(item['sender'])} ({html.escape(item['date'])})<br>")
        out.append(html.escape(item["summary"]))
        if item["links"]:
            out.append("<ul>")
            for link in item["links"]:
                tag = "📚 образователен" if link.is_educational else "линк"
                out.append(
                    f"<li>{tag}: <a href=\"{html.escape(link.url)}\">{html.escape(link.title)}</a> — {html.escape(link.summary_bg)}</li>"
                )
            out.append("</ul>")
        out.append("</li>")
    out.append("</ul>")
    return "\n".join(out)


def render_pending(pending: list[PendingReply]) -> str:
    out = ["<ul>"]
    for p in pending:
        out.append(
            f"<li><b>{html.escape(p.subject)}</b> — {html.escape(p.sender)}"
            f"<br>Предложение за отговор: <i>{html.escape(p.draft_suggestion)}</i></li>"
        )
    out.append("</ul>")
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reply-reminder", action="store_true", help="Включва напомняне за писма, чакащи отговор")
    parser.add_argument("--dry-run", action="store_true", help="Само печат в конзолата, без изпращане на имейл")
    parser.add_argument("--config", default=None, help="Път до config.yaml")
    args = parser.parse_args()

    cfg = load_config(args.config)
    summarizer = Summarizer(api_key=cfg.anthropic_api_key, model=cfg.anthropic_model)

    results = [
        process_account(cfg, account.name, summarizer, args.reply_reminder)
        for account in cfg.accounts
    ]

    report_html = render_html(results, args.reply_reminder)

    os.makedirs(STATE_DIR, exist_ok=True)
    out_path = os.path.join(STATE_DIR, f"report_{datetime.now().strftime('%Y%m%d_%H%M')}.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(report_html)
    print(f"Отчетът е записан в {out_path}")

    if args.dry_run:
        print(report_html)
        return

    sender_account = cfg.account(cfg.report_sender_account)
    service = get_service(sender_account)
    subject = f"Отчет за пощата — {datetime.now().strftime('%d.%m.%Y %H:%M')}"
    send_report_email(service, cfg.report_recipient, subject, report_html)
    print(f"Отчетът е изпратен на {cfg.report_recipient}")


if __name__ == "__main__":
    main()
