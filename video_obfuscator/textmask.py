"""Participant-label masking policy.

OCR reads the frame and zoomed face regions.  Name captions that look like a
person's first name or surname are masked (including captions remembered from
earlier frames), contact details (phones/e-mail) are masked anywhere, and
URL/domain text plus URL-derived identifiers are masked in the top browser
strip/header.  All other screen text (task statements, code, documents, chat
messages) is left untouched.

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
    "профиль", "аудио", "видео", "поддержка", "комната", "комнате",
    "персональные", "звонок", "отображение", "вид", "сообщение",
    "сообщения", "навигация", "микрофон", "наушники", "громкость",
    # English UI / grammar words and common non-name captions
    "you", "camera", "microphone", "mic", "speaking", "screen", "chat",
    "participants", "participant", "leave", "reactions", "record",
    "mute", "unmute", "video", "search", "settings", "more", "stop",
    "start", "share", "task", "problem", "example", "solution", "answer",
    "input", "output", "note", "description", "meeting", "everyone",
    "audio", "profile", "support", "room", "personal", "display", "view",
    "message", "messages", "phone", "call",
]

_LETTERS = r"A-Za-zА-Яа-яЁё"
_TOKEN_RE = re.compile(rf"^[{_LETTERS}]+(?:[-'’][{_LETTERS}]+)*$")
_TRAILING_PAREN_RE = re.compile(r"\s*\([^)]{1,24}\)\s*$")
_PHONE_RE_DEFAULT = r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)"
_EMAIL_RE_DEFAULT = r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"
_URL_RE_DEFAULT = r"(?:https?://|www\.|[\w.-]+\.(?:ru|com|org|net|io|team|dev|me|by|kz|ua|su|info|app|ai|co)(?:/|\b)|[\w.-]+\.[A-Za-z]{2,}/)\S*"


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


def _norm_text(text: str) -> str:
    s = (text or "").strip().lower()
    s = re.sub(r"[\s\u00a0]+", " ", s)
    return s.strip(" \t.,:;!?…•·|")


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
    """Selects name captions, contacts and URL/address-bar masks."""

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
        self.url_re = re.compile(t.get("url_regex", _URL_RE_DEFAULT), re.I)
        self.phone_re = re.compile(t.get("phone_regex", _PHONE_RE_DEFAULT))
        self.email_re = re.compile(t.get("email_regex", _EMAIL_RE_DEFAULT), re.I)

    def is_name_label(self, text: str) -> bool:
        return looks_like_person_name(text, self.stopwords)

    def is_url(self, text: str) -> bool:
        return bool(self.url_re.search(text or ""))

    def is_contact(self, text: str) -> bool:
        raw = text or ""
        if self.email_re.search(raw):
            return True
        for m in self.phone_re.finditer(raw):
            s = m.group(0)
            digits = sum(ch.isdigit() for ch in s)
            if digits >= 10 and any(ch in s for ch in "+()- "):
                return True
        return False

    def _valid_box(self, b: TextBox) -> bool:
        return b.score >= self.min_conf and b.w >= 2 and b.h >= 6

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
            if not self._valid_box(b):
                continue
            if not self.is_name_label(b.text):
                continue
            out.append(TextMaskCandidate(self.pad_box(b, width, height), b.text, b.score, "name"))
        return out

    def url_candidates(self, boxes: list[TextBox], width: int, height: int) -> list[TextMaskCandidate]:
        out: list[TextMaskCandidate] = []
        for b in boxes:
            if not self._valid_box(b):
                continue
            if not self.is_url(b.text):
                continue
            out.append(TextMaskCandidate(self.pad_box(b, width, height), b.text, b.score, "url"))
        return out

    def contact_candidates(self, boxes: list[TextBox], width: int, height: int) -> list[TextMaskCandidate]:
        out: list[TextMaskCandidate] = []
        for b in boxes:
            if not self._valid_box(b):
                continue
            if not self.is_contact(b.text):
                continue
            out.append(TextMaskCandidate(self.pad_box(b, width, height), b.text, b.score, "contact"))
        return out

    def extract_url_tokens(self, boxes: list[TextBox]) -> set[str]:
        """Significant URL path identifiers (e.g. room slug ``nzakhvatova-111``)."""
        tokens: set[str] = set()
        for b in boxes:
            for match in self.url_re.finditer(b.text or ""):
                raw = match.group(0)
                for seg in re.split(r"[/?#&=:]+", raw):
                    seg = seg.strip(".,;:!?()[]{}<>\"'«»„“”")
                    if len(seg) < 4:
                        continue
                    if not re.search(r"[A-Za-z]", seg):
                        continue
                    if not re.search(r"\d", seg):
                        continue
                    tokens.add(seg)
        return tokens

    def token_candidates(
        self, boxes: list[TextBox], width: int, height: int, tokens: set[str]
    ) -> list[TextMaskCandidate]:
        if not tokens:
            return []
        lowered = [tok.lower() for tok in tokens]
        out: list[TextMaskCandidate] = []
        for b in boxes:
            if not self._valid_box(b):
                continue
            low = (b.text or "").lower()
            if any(tok in low for tok in lowered):
                out.append(TextMaskCandidate(self.pad_box(b, width, height), b.text, b.score, "url"))
        return out

    def _name_shape_ok(self, text: str) -> bool:
        raw = (text or "").strip()
        if not raw or len(raw) > 60:
            return False
        if any(ch.isdigit() for ch in raw):
            return False
        if any(ch in raw for ch in ",;:!?()[]{}<>/\\|@#_=+*&^%$~\"«»„“”…"):
            return False
        return 1 <= len(raw.split()) <= 5

    def matches_known_name(self, text: str, known_names: set[str]) -> bool:
        if not known_names or not self._name_shape_ok(text):
            return False
        norm = _norm_text(text)
        if norm in known_names:
            return True
        tokens = {_strip_edges(t).lower() for t in norm.split() if len(_strip_edges(t)) >= 3}
        if not tokens:
            return False
        for known in known_names:
            ktoks = {_strip_edges(t).lower() for t in known.split() if len(_strip_edges(t)) >= 3}
            if not ktoks:
                continue
            need = 1 if len(ktoks) == 1 else 2
            if len(tokens & ktoks) >= need:
                return True
        return False

    def known_name_candidates(
        self, boxes: list[TextBox], width: int, height: int, known_names: set[str]
    ) -> list[TextMaskCandidate]:
        if not known_names:
            return []
        out: list[TextMaskCandidate] = []
        for b in boxes:
            if not self._valid_box(b):
                continue
            if self.is_contact(b.text) or self.is_url(b.text):
                continue
            if self.matches_known_name(b.text, known_names):
                out.append(TextMaskCandidate(self.pad_box(b, width, height), b.text, b.score, "name"))
        return out


def bridge_mask_intervals(masks: list[dict], max_gap: float) -> list[dict]:
    """Extend repeated masks across short gaps when OCR misses a few samples."""
    if max_gap <= 0 or not masks:
        return masks
    groups: dict[tuple, list[dict]] = {}
    for m in masks:
        box = m.get("box") or [0, 0, 0, 0]
        cx = (float(box[0]) + float(box[2])) * 0.5
        cy = (float(box[1]) + float(box[3])) * 0.5
        key = (
            str(m.get("reason", "")),
            _norm_text(str(m.get("text", ""))),
            round(cx / 8.0),
            round(cy / 8.0),
        )
        groups.setdefault(key, []).append(m)
    out: list[dict] = []
    for items in groups.values():
        items_sorted = sorted(items, key=lambda x: (float(x.get("start", 0.0)), float(x.get("end", 0.0))))
        cur = dict(items_sorted[0])
        cur_box = [float(v) for v in cur.get("box", [0, 0, 0, 0])]
        for nxt in items_sorted[1:]:
            nxt_start = float(nxt.get("start", 0.0))
            if nxt_start - float(cur.get("end", 0.0)) <= max_gap:
                cur["end"] = max(float(cur.get("end", 0.0)), float(nxt.get("end", 0.0)))
                nb = [float(v) for v in nxt.get("box", [0, 0, 0, 0])]
                cur_box = [
                    min(cur_box[0], nb[0]), min(cur_box[1], nb[1]),
                    max(cur_box[2], nb[2]), max(cur_box[3], nb[3]),
                ]
                cur["box"] = cur_box
            else:
                out.append(cur)
                cur = dict(nxt)
                cur_box = [float(v) for v in cur.get("box", [0, 0, 0, 0])]
        out.append(cur)
    out.sort(key=lambda x: (float(x.get("start", 0.0)), float(x.get("end", 0.0))))
    return out
