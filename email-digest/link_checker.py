"""Проверка на линкове от писма: дали са образователни и резюме на български."""
from __future__ import annotations

from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup

from classifier import domain_of, is_educational
from summarizer import Summarizer

REQUEST_TIMEOUT = 8
USER_AGENT = "Mozilla/5.0 (compatible; email-digest-bot/1.0)"


@dataclass
class LinkInfo:
    url: str
    is_educational: bool
    title: str
    summary_bg: str


def fetch_page_text(url: str) -> tuple[str, str]:
    """Връща (заглавие, чист текст) на страницата. При грешка — ('', '')."""
    try:
        resp = requests.get(url, timeout=REQUEST_TIMEOUT, headers={"User-Agent": USER_AGENT})
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        title = soup.title.get_text(strip=True) if soup.title else ""
        for tag in soup(["script", "style", "nav", "footer", "header"]):
            tag.decompose()
        text = soup.get_text(" ", strip=True)
        return title, text
    except requests.RequestException:
        return "", ""


def check_link(url: str, educational_domains: list[str], educational_keywords: list[str], summarizer: Summarizer) -> LinkInfo:
    domain = domain_of(url)
    title, text = fetch_page_text(url)

    educational = is_educational(url, title, educational_domains, educational_keywords) or (
        bool(text) and is_educational("", title + " " + text[:500], educational_domains, educational_keywords)
    )

    if not text:
        return LinkInfo(url=url, is_educational=educational, title=title or domain, summary_bg="(линкът не можа да бъде отворен за резюме)")

    summary = summarizer.summarize_bg(text[:5000], context=f"Страница: {title or domain}")
    return LinkInfo(url=url, is_educational=educational, title=title or domain, summary_bg=summary)


def check_links(urls: list[str], educational_domains: list[str], educational_keywords: list[str], summarizer: Summarizer, max_links: int) -> list[LinkInfo]:
    return [check_link(u, educational_domains, educational_keywords, summarizer) for u in urls[:max_links]]
