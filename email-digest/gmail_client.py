"""Тънък wrapper около Gmail API: OAuth вход, извличане и изпращане на писма."""
from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from email.mime.text import MIMEText

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from config import AccountConfig

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]


@dataclass
class EmailMessage:
    id: str
    thread_id: str
    sender: str
    sender_email: str
    subject: str
    date: str
    body_text: str
    is_unread: bool


def get_service(account: AccountConfig):
    """Връща оторизиран Gmail API service за дадения акаунт.

    При първо пускане отваря браузър за OAuth съгласие (нужен е локален
    дисплей/tunnel при първия ръчен run); след това token_file се
    презарежда и обновява автоматично.
    """
    creds = None
    if os.path.exists(account.token_file):
        creds = Credentials.from_authorized_user_file(account.token_file, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(account.credentials_file):
                raise FileNotFoundError(
                    f"Липсва {account.credentials_file}. Изтегли OAuth client credentials "
                    "(тип 'Desktop app') от Google Cloud Console и го запази там."
                )
            flow = InstalledAppFlow.from_client_secrets_file(account.credentials_file, SCOPES)
            creds = flow.run_local_server(port=0)
        os.makedirs(os.path.dirname(account.token_file), exist_ok=True)
        with open(account.token_file, "w", encoding="utf-8") as f:
            f.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)


def fetch_new_messages(service, last_history_id: str | None, max_messages: int) -> tuple[list[EmailMessage], str | None]:
    """Извлича нови писма от Inbox. Ако няма запазен history_id, взима последните
    max_messages непрочетени/скорошни писма вместо пълна история."""
    if last_history_id:
        try:
            resp = service.users().history().list(
                userId="me", startHistoryId=last_history_id, historyTypes=["messageAdded"]
            ).execute()
            message_ids = []
            for h in resp.get("history", []):
                for m in h.get("messagesAdded", []):
                    message_ids.append(m["message"]["id"])
            new_history_id = resp.get("historyId", last_history_id)
        except Exception:
            # history_id е изтекъл (обичайно след >30 дни неактивност) — fallback
            message_ids, new_history_id = _list_recent(service, max_messages)
    else:
        message_ids, new_history_id = _list_recent(service, max_messages)

    messages = []
    for mid in message_ids[:max_messages]:
        msg = _get_message(service, mid)
        if msg:
            messages.append(msg)
    return messages, new_history_id


def _list_recent(service, max_messages: int) -> tuple[list[str], str | None]:
    resp = service.users().messages().list(userId="me", labelIds=["INBOX"], maxResults=max_messages).execute()
    ids = [m["id"] for m in resp.get("messages", [])]
    profile = service.users().getProfile(userId="me").execute()
    return ids, str(profile.get("historyId"))


def _get_message(service, message_id: str) -> EmailMessage | None:
    raw = service.users().messages().get(userId="me", id=message_id, format="full").execute()
    headers = {h["name"].lower(): h["value"] for h in raw.get("payload", {}).get("headers", [])}
    sender_header = headers.get("from", "")
    sender_email = sender_header.split("<")[-1].strip(">") if "<" in sender_header else sender_header

    body = _extract_body(raw.get("payload", {}))
    label_ids = raw.get("labelIds", [])

    return EmailMessage(
        id=raw["id"],
        thread_id=raw.get("threadId", ""),
        sender=sender_header,
        sender_email=sender_email.lower(),
        subject=headers.get("subject", "(без тема)"),
        date=headers.get("date", ""),
        body_text=body,
        is_unread="UNREAD" in label_ids,
    )


def _extract_body(payload: dict) -> str:
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        return _decode(payload["body"]["data"])

    if payload.get("mimeType") == "text/html" and payload.get("body", {}).get("data"):
        from bs4 import BeautifulSoup

        html = _decode(payload["body"]["data"])
        return BeautifulSoup(html, "html.parser").get_text(" ", strip=True)

    for part in payload.get("parts", []) or []:
        text = _extract_body(part)
        if text:
            return text
    return ""


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data.encode("utf-8")).decode("utf-8", errors="replace")


def thread_has_my_reply(service, thread_id: str) -> bool:
    """True ако в нишката вече има изпратено от мен писмо (label SENT)."""
    try:
        thread = service.users().threads().get(userId="me", id=thread_id, format="minimal").execute()
    except Exception:
        return False
    for msg in thread.get("messages", []):
        if "SENT" in msg.get("labelIds", []):
            return True
    return False


def send_report_email(service, to_addr: str, subject: str, html_body: str) -> None:
    message = MIMEText(html_body, "html", "utf-8")
    message["to"] = to_addr
    message["subject"] = subject
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
    service.users().messages().send(userId="me", body={"raw": raw}).execute()
