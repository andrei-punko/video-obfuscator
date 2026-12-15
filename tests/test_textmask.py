"""Tests for participant-label (name) masking policy."""
from __future__ import annotations

import pytest

from video_obfuscator.ocr import TextBox
from video_obfuscator.textmask import TextPolicy, looks_like_person_name


@pytest.mark.parametrize(
    "text",
    [
        "Иван Петров",
        "Анна",
        "Ivan Petrov",
        "Иван П.",
        "Ivan P.",
        "Пётр",
        "Анна-Мария",
        "O'Brien",
        "Иван (Вы)",
    ],
)
def test_name_labels_are_detected(text: str) -> None:
    assert looks_like_person_name(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "И. П.",
        "И.П.",
        "IP",
        "А.Б.",
        "Вы",
        "камера",
        "Камера",
        "Говорит",
        "Напишите функцию",
        "Задача 1",
        "Ivan Petrov: hello",
        "https://example.com/profile",
        "public static void main(String[] args) {",
        "",
    ],
)
def test_initials_ui_and_other_text_are_not_masked(text: str) -> None:
    assert looks_like_person_name(text) is False


def test_candidates_only_mask_name_labels_with_padding() -> None:
    policy = TextPolicy({"text": {}})
    boxes = [
        TextBox(100, 100, 200, 124, "Иван Петров", 0.95),
        TextBox(100, 200, 160, 224, "И. П.", 0.95),
        TextBox(100, 300, 200, 324, "Напишите функцию", 0.95),
        TextBox(100, 400, 180, 424, "Анна", 0.30),
    ]

    cands = policy.candidates(boxes, 1920, 1080)

    assert [c.text for c in cands] == ["Иван Петров"]
    assert cands[0].reason == "name"
    x0, y0, x1, y1 = cands[0].box
    assert x0 < 100 and y0 < 100 and x1 > 200 and y1 > 124


def test_url_candidates_mask_address_bar_domains_only() -> None:
    policy = TextPolicy({"text": {}})
    boxes = [
        TextBox(200, 60, 480, 86, "alfabank-by.ktalk.ru/cfo6gekar1u8", 0.99),
        TextBox(200, 70, 480, 96, "dion.vc/event/nzakhvatova-111", 0.99),
        TextBox(20, 110, 170, 146, "Контур Толк", 0.95),
        TextBox(200, 130, 400, 156, "Task3.java", 0.95),
    ]

    cands = policy.url_candidates(boxes, 1920, 1080)

    assert [c.text for c in cands] == [
        "alfabank-by.ktalk.ru/cfo6gekar1u8",
        "dion.vc/event/nzakhvatova-111",
    ]
    assert all(c.reason == "url" for c in cands)
