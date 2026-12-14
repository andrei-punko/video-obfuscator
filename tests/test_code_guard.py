"""Tests for code detection heuristics and public-mode text masking."""
from __future__ import annotations

import pytest

from video_obfuscator.code_guard import analyze_code, is_code_like
from video_obfuscator.ocr import TextBox
from video_obfuscator.textmask import TextPolicy

ROW_H = 24.0
ROW_STEP = 34.0
GUTTER_X0 = 50.0
GUTTER_X1 = 75.0
CODE_X0 = 100.0
SCORE = 0.95


def box(x0: float, y0: float, x1: float, y1: float, text: str, score: float = SCORE) -> TextBox:
    return TextBox(x0, y0, x1, y1, text, score)


def numbered_rows(start_y: float, rows: list[tuple[str, str]], start_num: int = 1) -> list[TextBox]:
    """Build a grid of (line number gutter box, text box) rows."""
    out: list[TextBox] = []
    for i, (num, text) in enumerate(rows):
        y0 = start_y + i * ROW_STEP
        y1 = y0 + ROW_H
        out.append(box(GUTTER_X0, y0, GUTTER_X1, y1, num or str(start_num + i)))
        out.append(box(CODE_X0, y0, CODE_X0 + max(120.0, 11.0 * len(text)), y1, text))
    return out


def index_of(boxes: list[TextBox], text: str) -> int:
    matches = [i for i, b in enumerate(boxes) if b.text == text]
    assert len(matches) == 1, f"expected exactly one box with text {text!r}"
    return matches[0]


@pytest.mark.parametrize(
    "text",
    [
        "public static void main(String[] args) {",
        "sb.append(last);",
        "int x = 1;",
        "return result;",
        "public class UserServiceImpl implements UserService {",
        "String uid,",
    ],
)
def test_is_code_like_true_for_code_lines(text: str) -> None:
    assert is_code_like(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "Опыт (проекты)",
        "спасибо за то, что рассмотрели мою кандидатуру на данную позицию,",
        "[она мне кажется интересной]. Хотел бы рассказать о себе.",
        "Ivan Petrov",
        "[++ - \\]",
        "https://github.com/example/repository",
        "www.example.com/profile",
        "",
    ],
)
def test_is_code_like_false_for_prose_and_ui(text: str) -> None:
    assert is_code_like(text) is False


def test_numbered_prose_document_has_no_protected_boxes() -> None:
    rows = numbered_rows(
        100.0,
        [
            ("1", "Подготовка к интервью"),
            ("2", "Опыт (проекты)"),
            ("3", "Расскажите о своём опыте"),
            ("4", "Какие задачи были самыми сложными"),
            ("5", "Почему вы ушли с прошлого места работы"),
        ],
    )
    res = analyze_code(rows)
    assert res.protected == set()
    assert res.code_like == set()


def test_remote_label_on_same_baseline_as_code_is_not_protected() -> None:
    rows = numbered_rows(
        100.0,
        [("10", "public class UserServiceImpl implements UserService {")],
    )
    code_idx = index_of(rows, "public class UserServiceImpl implements UserService {")
    rows.append(box(1400.0, 100.0, 1650.0, 100.0 + ROW_H, "Имя Фамилия"))
    label_idx = index_of(rows, "Имя Фамилия")

    res = analyze_code(rows)

    assert code_idx in res.protected
    assert label_idx not in res.protected


def test_code_block_with_gutter_protects_rows_and_between_rows_comment() -> None:
    rows = numbered_rows(
        100.0,
        [
            ("41", "public class UserServiceImpl implements UserService {"),
            ("42", "// проверка прав доступа"),
            ("43", "private final UserService userService;"),
            ("44", "return result;"),
        ],
    )
    res = analyze_code(rows)

    for i, b in enumerate(rows):
        assert i in res.protected, f"row {b.text!r} should be protected"
    # The block forms a single protected cluster covering the whole row range.
    assert len(res.clusters) == 1
    x0, y0, x1, y1 = res.clusters[0]
    assert y0 <= 100.0
    assert y1 >= 100.0 + 3 * ROW_STEP + ROW_H
    assert x0 <= CODE_X0 and x1 >= CODE_X0 + 120.0


def test_leading_annotations_above_class_are_protected() -> None:
    rows = numbered_rows(
        100.0,
        [
            ("10", "@Service"),
            ("11", "@RequiredArgsConstructor"),
            ("12", "public class UserServiceImpl implements UserService {"),
        ],
    )
    res = analyze_code(rows)

    for i, b in enumerate(rows):
        assert i in res.protected, f"row {b.text!r} should be protected"


def test_trailing_closing_brace_after_gutter_record_seed_is_protected() -> None:
    rows = numbered_rows(
        100.0,
        [
            ("10", "public record UserData("),
            ("11", "String name,"),
            ("12", "}"),
        ],
    )
    closing_idx = index_of(rows, "}")
    res = analyze_code(rows)

    for i, b in enumerate(rows):
        assert i in res.protected, f"row {b.text!r} should be protected"
    assert closing_idx in res.protected


def test_trailing_closing_brace_without_gutter_is_protected() -> None:
    boxes = [
        box(100.0, 100.0, 640.0, 100.0 + ROW_H, "public class UserServiceImpl implements UserService {"),
        box(100.0, 100.0 + ROW_STEP, 115.0, 100.0 + ROW_STEP + ROW_H, "}"),
    ]
    res = analyze_code(boxes)

    assert 0 in res.protected
    assert 1 in res.protected


def test_prose_line_far_to_the_right_is_masked_not_protected() -> None:
    boxes = numbered_rows(
        100.0,
        [
            ("10", "public class UserServiceImpl implements UserService {"),
            ("11", "private final UserService userService;"),
            ("12", "return result;"),
        ],
    )
    prose = "описание обычного текста на экране"
    boxes.append(box(1400.0, 100.0 + ROW_STEP, 1900.0, 100.0 + ROW_STEP + ROW_H, prose))
    prose_idx = index_of(boxes, prose)

    res = analyze_code(boxes)

    assert prose_idx not in res.protected
    assert all(i in res.protected for i in range(len(boxes) - 1))

    policy = TextPolicy({"text": {}})
    candidates = policy.candidates(boxes, res, 1920, 1080)
    texts = [c.text for c in candidates]
    assert prose in texts
    assert len(candidates) == 1
    assert candidates[0].reason == "text"
