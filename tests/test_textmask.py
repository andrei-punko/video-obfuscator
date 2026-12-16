"""Tests for participant-label (name) masking policy."""
from __future__ import annotations

import pytest

from video_obfuscator.ocr import TextBox
from video_obfuscator.textmask import (
    TextPolicy,
    bridge_mask_intervals,
    looks_like_person_name,
)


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
        "Профиль",
        "Аудио",
        "Видео",
        "Поддержка",
        "Настройки",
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


def test_contact_candidates_mask_phone_and_email() -> None:
    policy = TextPolicy({"text": {}})
    boxes = [
        TextBox(860, 500, 1165, 530, "+7(495)280-03-34, доб. 4654460", 0.98),
        TextBox(100, 100, 400, 130, "user@example.com", 0.95),
        TextBox(100, 200, 400, 230, "2024-06-07", 0.99),
        TextBox(100, 300, 400, 330, "1234567890", 0.99),
        TextBox(100, 400, 400, 430, "int x = 1234567890;", 0.99),
    ]

    cands = policy.contact_candidates(boxes, 1920, 1080)

    assert [c.text for c in cands] == [
        "+7(495)280-03-34, доб. 4654460",
        "user@example.com",
    ]
    assert all(c.reason == "contact" for c in cands)


def test_url_token_masks_header_identifier() -> None:
    policy = TextPolicy({"text": {}})
    boxes = [
        TextBox(210, 57, 453, 87, "dion.vc/event/nzakhvatova-111", 0.99),
        TextBox(136, 124, 273, 148, "nzakhvatova-111", 0.99),
        TextBox(20, 120, 100, 150, "DION", 0.95),
    ]
    tokens = policy.extract_url_tokens(boxes)
    assert tokens == {"nzakhvatova-111"}
    cands = policy.token_candidates(boxes, 1920, 1080, tokens)
    assert "nzakhvatova-111" in [c.text for c in cands]
    assert all(c.reason == "url" for c in cands)


def test_known_name_matches_partial_ocr_fragment() -> None:
    policy = TextPolicy({"text": {}})
    known = {"кондратьев александр сергеевич", "andrei punko"}
    boxes = [
        TextBox(1348, 526, 1590, 552, "гьев Александр Сергеевич", 0.95),
        TextBox(39, 525, 193, 552, "Andrei Punko", 0.99),
        TextBox(600, 260, 721, 290, "Настройки", 0.99),
    ]
    cands = policy.known_name_candidates(boxes, 1920, 1080, known)
    assert [c.text for c in cands] == ["гьев Александр Сергеевич", "Andrei Punko"]


def test_bridge_mask_intervals_covers_missing_samples() -> None:
    masks = [
        {"start": 10.0, "end": 12.0, "box": [10, 20, 100, 40], "text": "Иван", "reason": "name"},
        {"start": 14.0, "end": 16.0, "box": [11, 20, 101, 40], "text": "Иван", "reason": "name"},
        {"start": 30.0, "end": 32.0, "box": [10, 20, 100, 40], "text": "Иван", "reason": "name"},
    ]
    bridged = bridge_mask_intervals(masks, 3.0)
    assert len(bridged) == 2
    assert bridged[0]["start"] == 10.0 and bridged[0]["end"] == 16.0
    assert bridged[1]["start"] == 30.0 and bridged[1]["end"] == 32.0
