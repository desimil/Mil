"""Резюмиране на текст на български.

Ако е зададен Anthropic API ключ — ползва Claude за качествено резюме и превод.
Иначе пада към проста локална евристика (без превод от английски).
"""
from __future__ import annotations

import re


def heuristic_summary(text: str, max_sentences: int = 2, max_chars: int = 400) -> str:
    """Взима първите изречения. Не превежда от английски — само подрязва."""
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return "(няма съдържание за резюме)"
    sentences = re.split(r"(?<=[.!?])\s+", text)
    summary = " ".join(sentences[:max_sentences]).strip()
    if len(summary) > max_chars:
        summary = summary[:max_chars].rsplit(" ", 1)[0] + "…"
    return summary


class Summarizer:
    def __init__(self, api_key: str = "", model: str = "claude-sonnet-5"):
        self.model = model
        self._client = None
        if api_key:
            try:
                import anthropic

                self._client = anthropic.Anthropic(api_key=api_key)
            except ImportError:
                self._client = None

    @property
    def available(self) -> bool:
        return self._client is not None

    def summarize_bg(self, text: str, context: str = "") -> str:
        """Резюме на 2-3 изречения на български. Превежда, ако оригиналът е на друг език."""
        text = text.strip()
        if not text:
            return "(няма съдържание за резюме)"
        if not self._client:
            return heuristic_summary(text)

        prompt = (
            "Резюмирай следния текст на 2-3 кратки изречения, на български език "
            "(преведи, ако оригиналът е на друг език). Пиши стегнато, само същината.\n\n"
        )
        if context:
            prompt += f"Контекст: {context}\n\n"
        prompt += f"Текст:\n{text[:6000]}"

        try:
            resp = self._client.messages.create(
                model=self.model,
                max_tokens=300,
                messages=[{"role": "user", "content": prompt}],
            )
            return resp.content[0].text.strip()
        except Exception as e:  # мрежов/API проблем — не чупи целия digest
            return heuristic_summary(text) + f" [резюме чрез Claude неуспешно: {e}]"

    def draft_reply(self, subject: str, body: str, sender: str) -> str:
        """Кратко предложение за отговор (на български)."""
        if not self._client:
            return (
                "Здравей,\n\n[тук напиши отговор на въпроса/молбата в писмото]\n\n"
                "Поздрави"
            )
        prompt = (
            "Ето писмо, на което трябва да се отговори. Предложи кратка чернова на "
            "отговор на български (2-4 изречения, учтив тон, без излишни любезности). "
            "Не измисляй факти, които не са в писмото — остави [тук допълни] на местата "
            "с липсваща информация.\n\n"
            f"От: {sender}\nТема: {subject}\n\n{body[:3000]}"
        )
        try:
            resp = self._client.messages.create(
                model=self.model,
                max_tokens=300,
                messages=[{"role": "user", "content": prompt}],
            )
            return resp.content[0].text.strip()
        except Exception as e:
            return f"(неуспешно генериране на чернова чрез Claude: {e})"
