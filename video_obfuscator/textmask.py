"""Text policy for public mode.

Default rule: mask every OCR text box that is not part of a protected code
listing and is not a known harmless UI caption.  This catches participant
labels, large name cards, initials avatars, chat text, URLs, browser tabs,
bookmarks, window titles and personal documents without needing a separate
detector for each of them.

All decisions are recorded in the plan, so a redacted region can later be
reviewed/allowed explicitly.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from .code_guard import CodeProtection
from .ocr import TextBox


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
    def __init__(self, cfg: dict) -> None:
        t = cfg["text"]
        self.min_conf = float(t.get("min_conf", 0.45))
        self.pad_frac = float(t.get("pad_frac", 0.18))
        self.min_pad_px = int(t.get("min_pad_px", 3))
        self.max_pad_px = int(t.get("max_pad_px", 10))
        self.allowlist = {self._norm(x) for x in t.get("allowlist", []) if str(x).strip()}
        self.skip_res = [re.compile(p, re.I) for p in t.get("skip_regexes", [])]
        self.url_re = re.compile(t.get("url_regex", r"$^"), re.I)

    @staticmethod
    def _norm(s: str) -> str:
        s = s.strip().lower()
        s = re.sub(r"[\s\u00a0]+", " ", s)
        s = s.strip(" \t.,:;!?…•·|")
        return s

    def is_url(self, text: str) -> bool:
        return bool(self.url_re.search(text or ""))

    def _allow_match(self, norm: str) -> bool:
        if not norm:
            return False
        if norm in self.allowlist:
            return True
        # OCR of small UI captions is imperfect ("Purticipants", "Chut").
        # Only fuzzy-match reasonably long single phrases against benign words.
        if " " not in norm and len(norm) >= 4:
            for word in self.allowlist:
                if " " in word or len(word) < 4:
                    continue
                if abs(len(word) - len(norm)) > 2:
                    continue
                if difflib.SequenceMatcher(None, norm, word).ratio() >= 0.86:
                    return True
        return False

    def is_benign(self, text: str) -> bool:
        raw = (text or "").strip()
        if not raw:
            return True
        if self.is_url(raw):
            return False
        norm = self._norm(raw)
        if not norm:
            return True
        if self._allow_match(norm):
            return True
        for rx in self.skip_res:
            if rx.match(raw) or rx.match(norm):
                return True
        # Single glyphs/letters are OCR noise around icons and never carry a usable name.
        if len(raw) <= 1:
            return True
        # Pure UI toolbar captions that are not in the allowlist yet.
        return False

    def pad_box(self, b: TextBox, w: int, h: int) -> tuple[float, float, float, float]:
        pad = max(self.min_pad_px, min(self.max_pad_px, int(round(b.h * self.pad_frac))))
        # Slightly wider horizontal padding for tiny UI labels.
        px = pad + 2
        return (
            max(0.0, b.x0 - px),
            max(0.0, b.y0 - pad),
            min(float(w), b.x1 + px),
            min(float(h), b.y1 + pad),
        )

    def candidates(
        self,
        boxes: list[TextBox],
        protection: CodeProtection,
        width: int,
        height: int,
    ) -> list[TextMaskCandidate]:
        out: list[TextMaskCandidate] = []
        for i, b in enumerate(boxes):
            if i in protection.protected:
                continue
            if b.score < self.min_conf:
                continue
            if b.w < 2 or b.h < 6:
                continue
            if self.is_url(b.text):
                reason = "url"
            elif self.is_benign(b.text):
                continue
            else:
                reason = "text"
            out.append(TextMaskCandidate(self.pad_box(b, width, height), b.text, b.score, reason))
        return out
