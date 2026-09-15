"""Чисти функции за приоритизация и разпознаване на образователно съдържание.

Държани отделно от Gmail/мрежовия код, за да са лесни за unit тестове.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

_LINK_RE = re.compile(r"https?://[^\s<>\"')]+")


def domain_of(url_or_email: str) -> str:
    if "@" in url_or_email and "://" not in url_or_email:
        domain = url_or_email.split("@")[-1]
    else:
        domain = urlparse(url_or_email).netloc or url_or_email
    domain = domain.lower()
    if domain.startswith("www."):
        domain = domain[4:]
    return domain.strip("/")


def _domain_matches(domain: str, known_domains: list[str]) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in known_domains)


def is_priority_sender(sender_email: str, priority_senders: list[str]) -> bool:
    domain = domain_of(sender_email)
    return _domain_matches(domain, priority_senders) or sender_email.lower() in priority_senders


def is_educational(text_or_url: str, subject: str, educational_domains: list[str], educational_keywords: list[str]) -> bool:
    domain = domain_of(text_or_url)
    if domain and _domain_matches(domain, educational_domains):
        return True
    haystack = f"{subject} {text_or_url}".lower()
    return any(kw in haystack for kw in educational_keywords)


def extract_links(body_text: str) -> list[str]:
    return _LINK_RE.findall(body_text)


def looks_like_english(text: str) -> bool:
    """Много груба евристика: липса на кирилица + наличие на чести английски думи."""
    if re.search("[а-яА-Я]", text):
        return False
    common_en = (" the ", " and ", " you ", " is ", " for ", " to ", " of ")
    padded = f" {text.lower()} "
    return any(w in padded for w in common_en)
