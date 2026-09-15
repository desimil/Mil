import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from summarizer import Summarizer, heuristic_summary


def test_heuristic_summary_takes_first_sentences():
    text = "Първо изречение. Второ изречение. Трето изречение."
    summary = heuristic_summary(text, max_sentences=2)
    assert summary == "Първо изречение. Второ изречение."


def test_heuristic_summary_empty():
    assert heuristic_summary("") == "(няма съдържание за резюме)"


def test_summarizer_without_api_key_falls_back():
    s = Summarizer(api_key="")
    assert not s.available
    result = s.summarize_bg("Едно изречение тук. Второ изречение тук.")
    assert "Едно изречение тук." in result
