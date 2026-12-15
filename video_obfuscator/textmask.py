"""Participant-label masking policy.

OCR reads the frame and zoomed face regions, but only captions that look
like a person's first name or surname are masked.  All other screen text
(task statements, code, documents, chat messages) is left untouched.

Initials-only labels ("И. П.", "IP") are intentionally left visible.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .ocr import TextBox

DEFAULT_STOPWORDS = [
    # Russian UI / grammar words and common non-name captions
    "вы", "ты", "я", "мы", "он", "она", "они", "это",
    "камера", "микрофон", "говорит", "говорящий", "экран", "чат",
    "участники", "участник", "выйти", "реакции", "запись", "ещё", "еще",
    "вкл", "выкл", "задача", "условие", "пример", "решение", "ответ",
    "вход", "выход", "примечание", "описание", "настройки", "свернуть",
    "развернуть", "закрыть", "поиск", "интервью", "вопрос", "ответы",
    # English UI / grammar words and common non-name captions
    "you", "camera", "microphone", "mic", "speaking", "screen", "chat",
    "participants", "participant", "leave", "reactions", "record",
    "mute", "unmute", "video", "search", "settings", "more", "stop",
    "start", "share", "task", "problem", "example", "solution", "answer",
    "input", "output", "note", "description", "meeting", "everyone",
]

_LETTERS = r"A-Za-zА-Яа-яЁё"
_TOKEN_RE = re.compile(rf"^[{_LETTERS}]+(?:[-'’][{_LETTERS}]+)*$")
_VOWELS = set("aeiouyAEIOUYаеёиоуыэюяАЕЁИОУЫЭЮЯ")
_TRAILING_PAREN_RE = re.compile(r"\s*\([^)]{1,24}\)\s*$")


def _strip_edges(tok: str) -> str:
    return tok.strip(" \t.,:;!?\"'«»„“”()[]{}")


def _is_initial_token(tok: str) -> bool:
    """A single letter (with optional dot) or a short dotted/all-caps initials run."""
    core = _strip_edges(tok).replace(".", "")
    if not core:
        return False
    if len(core) == 1 and re.fullmatch(rf"[{_LETTERS}]", core):
        return True
    # "ИП", "IP", "АБВ": short all-caps token with no lowercase letters.
    if 2 <= len(core) <= 3 and core.isupper() and re.fullmatch(rf"[{_LETTERS}]+", core):
        # Single-syllable real names like "Ян" or "Лев" are rare; leaving them
        # visible is preferable to masking acronyms/initials.
        if not (core.lower() in {"ян", "лев", "лея", "ия", "лия"}):
            return True
    return False


def looks_like_person_name(text: str, stopwords: set[str] | None = None) -> bool:
    """Heuristic: does this OCR caption contain a first name or surname?

    Visible labels like "Иван Петров", "Анна", "Ivan P." return True;
    initials-only labels ("И. П.", "IP") and UI captions ("Камера", "Вы")
    return False.
    """
    raw = (text or "").strip()
    if not raw or len(raw) > 60:
        return False
    # Drop role suffixes such as "(Host)" or "(Вы)".
    raw = _TRAILING_PAREN_RE.sub("", raw).strip()
    if not raw:
        return False
    if any(ch.isdigit() for ch in raw):
        return False
    # Sentence-like punctuation almost always means prose from a shared screen.
    if any(ch in raw for ch in ",;:!?()[]{}<>/\\|@#_=+*&^%$~\"«»„“”…"):
        return False

    stop = stopwords if stopwords is not None else {w.lower() for w in DEFAULT_STOPWORDS}
    tokens = raw.split()
    if not tokens or len(tokens) > 4:
        return False

    words: list[str] = []
    for tok in tokens:
        cleaned = tok.strip(".,")
        if not cleaned:
            continue
        if _is_initial_token(tok):
            continue
        # A token with internal dots (e.g. "И.П.") is initials, not a name word.
        if "." in tok.strip("."):
            dotted = tok.replace(".", "")
            if dotted and all(len(part) <= 1 for part in tok.split(".") if part):
                continue
            if _is_initial_token(dotted):
                continue
            return False
        if not _TOKEN_RE.fullmatch(cleaned):
            return False
        parts = re.split(r"[-'’]", cleaned)
        if not all(p and p[0].isupper() for p in parts):
            return False
        if cleaned.lower() in stop:
            return False
        words.append(cleaned)

    return bool(words)


@dataclass
class TextMaskCandidate:
    box: tuple[float, float, float, float]
    text: str
    score: float
    reason: str

    def to_dict(self) -> dict:
        return {
            "box": [round(v, 1) for v in self.box],
            "text": self.text,
            "score": round(self.score, 3),
            "reason": self.reason,
        }


class TextPolicy:
    """Selects name-bearing participant captions from face-probe OCR boxes."""

    def __init__(self, cfg: dict) -> None:
        t = cfg.get("text", {})
        self.min_conf = float(t.get("min_conf", 0.45))
        self.pad_frac = float(t.get("pad_frac", 0.18))
        self.min_pad_px = int(t.get("min_pad_px", 3))
        self.max_pad_px = int(t.get("max_pad_px", 10))
        raw_stop = t.get("stopwords")
        self.stopwords = {str(w).strip().lower() for w in raw_stop if str(w).strip()} if raw_stop else {
            w.lower() for w in DEFAULT_STOPWORDS
        }
        self.url_re = re.compile(
            t.get(
                "url_regex",
                r"(?:https?://|www\.|[\w.-]+\.(?:ru|com|org|net|io|team|dev|me|by|kz|ua|su|info|app|ai|co)(?:/|\b)|[\w.-]+\.[A-Za-z]{2,}/)\S*",
            ),
            re.I,
        )

    def is_name_label(self, text: str) -> bool:
        return looks_like_person_name(text, self.stopwords)

    def is_url(self, text: str) -> bool:
        return bool(self.url_re.search(text or ""))

    def url_candidates(self, boxes: list[TextBox], width: int, height: int) -> list[TextMaskCandidate]:
        out: list[TextMaskCandidate] = []
        for b in boxes:
            if b.score < self.min_conf:
                continue
            if b.w < 2 or b.h < 6 or not self.is_url(b.text):
                continue
            out.append(TextMaskCandidate(self.pad_box(b, width, height), b.text, b.score, "url"))
        return out

    def pad_box(self, b: TextBox, w: int, h: int) -> tuple[float, float, float, float]:
        pad = max(self.min_pad_px, min(self.max_pad_px, int(round(b.h * self.pad_frac))))
        px = pad + 2
        return (
            max(0.0, b.x0 - px),
            max(0.0, b.y0 - pad),
            min(float(w), b.x1 + px),
            min(float(h), b.y1 + pad),
        )

    def candidates(self, boxes: list[TextBox], width: int, height: int) -> list[TextMaskCandidate]:
        out: list[TextMaskCandidate] = []
        for b in boxes:
            if b.score < self.min_conf:
                continue
            if b.w < 2 or b.h < 6:
                continue
            if not self.is_name_label(b.text):
                continue
            out.append(TextMaskCandidate(self.pad_box(b, width, height), b.text, b.score, "name"))
        return out
