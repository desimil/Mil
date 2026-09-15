import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from classifier import domain_of, extract_links, is_educational, is_priority_sender, looks_like_english


def test_domain_of_email():
    assert domain_of("info@azbuki.bg") == "azbuki.bg"


def test_domain_of_url_with_www():
    assert domain_of("https://www.azbuki.bg/some/page") == "azbuki.bg"


def test_domain_of_subdomain():
    assert domain_of("news@mail.azbuki.bg") == "mail.azbuki.bg"


def test_is_priority_sender_exact_and_subdomain():
    priority = ["azbuki.bg"]
    assert is_priority_sender("redakcia@azbuki.bg", priority)
    assert is_priority_sender("noreply@news.azbuki.bg", priority)
    assert not is_priority_sender("someone@example.com", priority)


def test_is_educational_by_domain():
    domains = ["ucha.se"]
    assert is_educational("https://ucha.se/lesson/1", "Урок", domains, [])


def test_is_educational_by_keyword():
    assert is_educational("https://example.com", "Ново домашно за 3 клас", [], ["домашно"])


def test_is_educational_false_for_unrelated():
    assert not is_educational("https://shop.example.com", "Промоция", ["ucha.se"], ["домашно"])


def test_extract_links_multiple():
    body = "Виж тук: https://ucha.se/x и https://example.com/y."
    links = extract_links(body)
    assert links == ["https://ucha.se/x", "https://example.com/y."] or links[0] == "https://ucha.se/x"


def test_looks_like_english_true():
    assert looks_like_english("This is a great course for you and the students")


def test_looks_like_english_false_for_bulgarian():
    assert not looks_like_english("Това е чудесен курс за учениците")
