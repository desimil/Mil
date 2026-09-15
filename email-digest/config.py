"""Зареждане на config.yaml с разумни настройки по подразбиране."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import yaml

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


@dataclass
class AccountConfig:
    name: str
    email: str
    credentials_file: str
    token_file: str


@dataclass
class Config:
    accounts: list[AccountConfig]
    report_sender_account: str
    report_recipient: str
    priority_senders: list[str]
    educational_domains: list[str]
    educational_keywords: list[str]
    reply_expected_keywords: list[str]
    reply_reminder_max_age_days: int
    anthropic_api_key: str
    anthropic_model: str
    max_links_per_email: int
    max_messages_per_run: int

    def account(self, name: str) -> AccountConfig:
        for acc in self.accounts:
            if acc.name == name:
                return acc
        raise KeyError(f"Няма акаунт с име '{name}' в config.yaml")


def load_config(path: str | None = None) -> Config:
    path = path or os.path.join(BASE_DIR, "config.yaml")
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"Липсва {path}. Копирай config.example.yaml на config.yaml и го попълни."
        )
    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    accounts = [
        AccountConfig(
            name=a["name"],
            email=a["email"],
            credentials_file=_resolve(a["credentials_file"]),
            token_file=_resolve(a["token_file"]),
        )
        for a in raw.get("accounts", [])
    ]

    return Config(
        accounts=accounts,
        report_sender_account=raw.get("report_sender_account", accounts[0].name if accounts else ""),
        report_recipient=raw.get("report_recipient", ""),
        priority_senders=[s.lower() for s in raw.get("priority_senders", [])],
        educational_domains=[d.lower() for d in raw.get("educational_domains", [])],
        educational_keywords=[k.lower() for k in raw.get("educational_keywords", [])],
        reply_expected_keywords=[k.lower() for k in raw.get("reply_expected_keywords", [])],
        reply_reminder_max_age_days=int(raw.get("reply_reminder_max_age_days", 14)),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", raw.get("anthropic_api_key", "") or ""),
        anthropic_model=raw.get("anthropic_model", "claude-sonnet-5"),
        max_links_per_email=int(raw.get("max_links_per_email", 5)),
        max_messages_per_run=int(raw.get("max_messages_per_run", 50)),
    )


def _resolve(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(BASE_DIR, path)
