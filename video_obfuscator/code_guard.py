"""Heuristics that decide which OCR text belongs to source code.

Public mode masks every non-code text box.  To keep code readable we have to
avoid masking boxes that are part of a code listing.  The classifier works on
OCR boxes only (no pixel assumptions), so it applies to any editor/theme:

* a box is "code-like" if its text contains code syntax or strong keywords;
* boxes are grouped into visual rows; a row with one code-like token is a code row;
* adjacent rows inside the same horizontal span (blank lines, wrapped lines,
  block-comment lines) are merged into a protected cluster;
* anything whose centre lies inside a protected cluster is protected too.

A URL is never considered code, even though it contains punctuation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .ocr import TextBox

_URL_RE = re.compile(r"(?:https?://|www\.|[\w.-]+\.(?:ru|com|org|net|io|team|dev|me)/)\S*", re.I)

_STRONG_KEYWORD_RE = re.compile(
    r"\b(?:public|private|protected|class|interface|void|static|final|return|import|package|"
    r"extends|implements|boolean|throws|catch|throw|enum|struct|namespace|template|typename|"
    r"const|let|function|def|lambda|async|await|yield|override|abstract|synchronized|volatile|"
    r"transient|instanceof|println|printf|console\.log|System\.out|std::|using\s+namespace)\b"
)
_CONTROL_RE = re.compile(r"\b(?:if|else|for|while|switch|try|catch|do)\s*[\(\{]")
_TYPE_DECL_RE = re.compile(
    r"\b(?:int|long|double|float|char|bool|boolean|String|var|val|auto|byte|short|size_t)\s+[A-Za-z_]\w*"
)
_METHOD_CALL_RE = re.compile(r"\b[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+\s*\(")
_FUNC_DECL_RE = re.compile(r"\b[A-Za-z_]\w*\s*\([^)]*\)\s*(?:throws\s+[\w.,\s]+)?[;{=]")
_ASSIGN_RE = re.compile(r"\b[A-Za-z_]\w*(?:\[[^\]]*\])?\s*(?:=|\+=|-=|\*=|/=|:=)\s*[^=\s]")
_OPERATOR_RE = re.compile(r"(\+\+|--|==|!=|<=|>=|&&|\|\||->|=>|::|\+=|-=|\*=|/=|\w\s*<<|>>)")
_LINE_PREFIX_RE = re.compile(r"^\s*\d{1,4}\s+(?=\S)")
_CAMEL_RE = re.compile(r"\b[a-z]+[A-Z][A-Za-z0-9_]*\b|\b[A-Z][a-z0-9]+[A-Z][A-Za-z0-9_]*\b")


def is_url_like(text: str) -> bool:
    return bool(_URL_RE.search(text or ""))


def is_code_like(text: str) -> bool:
    t = (text or "").strip()
    if not t or is_url_like(t):
        return False
    # Leading line number: "24 public class X" -> classify the rest, "12" alone is not code.
    t_body = _LINE_PREFIX_RE.sub("", t).strip()
    if not t_body:
        return False
    if t_body != t and _looks_code(t_body, line_prefixed=True):
        return True
    return _looks_code(t_body, line_prefixed=False)


def _looks_code(t: str, *, line_prefixed: bool) -> bool:
    # Comments
    if t.startswith("//") or t.startswith("/*") or t.startswith("*/") or t.startswith("#include") or t.startswith("#!"):
        return True
    if re.match(r"^#(?:define|pragma|ifndef|ifdef|endif|else|elif)\b", t):
        return True
    if re.match(r"^(?:--|SELECT|INSERT|UPDATE|DELETE|CREATE\s+TABLE)\b", t, re.I):
        return True

    if _STRONG_KEYWORD_RE.search(t):
        # A single prose word such as "Return" without syntax is uncommon in UI; still require
        # some code shape unless the keyword is very specific.
        if any(ch in t for ch in ";{}()=<>[]") or re.search(
            r"\b(?:public|private|protected|class|interface|void|import|package|return|def|function|const|let|var|println|System\.out)\b",
            t,
        ):
            return True
    if _CONTROL_RE.search(t):
        return True
    if _TYPE_DECL_RE.search(t) and any(ch in t for ch in ";=()[]{},;"):
        return True
    if _METHOD_CALL_RE.search(t) and (t.endswith((";", "{", "}")) or any(ch in t for ch in "=({[]")):
        return True
    if _FUNC_DECL_RE.search(t) and (t.endswith((";", "{", "}")) or any(ch in t for ch in "{}")):
        return True
    if _ASSIGN_RE.search(t) and re.search(r"[;{}\[\]()]", t):
        return True
    if _OPERATOR_RE.search(t):
        # Operators alone (or "[++ - \\]" toolbar glyphs, "A -> B" prose,
        # "[она мне кажется интересной]." sentences) are not code.  Require
        # actual code structure around them.
        has_ident = bool(re.search(r"[A-Za-z_]\w*\s*(?:\(|\.|\[|=|;|\+\+|--)", t))
        if has_ident and (any(ch in t for ch in ";{}()=[]") or _CAMEL_RE.search(t)):
            return True

    # Dense punctuation / symbols typical for code expressions.  Parentheses
    # alone are NOT enough: "Опыт (проекты)" is a prose heading, not code.
    code_syms = sum(t.count(c) for c in "{}[]();=<>")
    all_syms = sum(t.count(c) for c in "{}[]();=<>+-*/%&|!?:")
    letters = sum(ch.isalpha() for ch in t)
    semicolon_or_braces = any(ch in t for ch in ";{}")
    bracket_eq_angle = any(ch in t for ch in "[]<>=")
    if code_syms >= 2 and semicolon_or_braces and (code_syms + all_syms) >= max(3, int(0.10 * max(1, len(t)))):
        return True
    if code_syms >= 3 and bracket_eq_angle and letters > 0 and (code_syms + all_syms) >= max(4, int(0.12 * max(1, len(t)))):
        return True
    if t.endswith(";") and len(t) >= 4 and (" " in t or "(" in t or "." in t or "=" in t):
        return True
    if re.search(r"\b[a-z_]\w*\s*\([^)]*\)\s*;", t):
        return True
    if line_prefixed and any(ch in t for ch in ";{}="):
        return True
    return False


@dataclass
class CodeProtection:
    protected: set[int] = field(default_factory=set)
    code_like: set[int] = field(default_factory=set)
    rows: list[dict] = field(default_factory=list)
    clusters: list[tuple[float, float, float, float]] = field(default_factory=list)
    row_height: float = 0.0


def _group_rows(boxes: list[TextBox]) -> list[dict]:
    """Group OCR boxes into visual rows, never merging distant screen panels.

    Boxes on the same baseline but in different columns (code on the left,
    participant names in a sidebar on the right) must stay separate, otherwise
    a remote label gets pulled into a protected code row (or vice versa).
    """
    if not boxes:
        return []
    order = sorted(range(len(boxes)), key=lambda i: boxes[i].cy)
    rows: list[dict] = []
    for i in order:
        b = boxes[i]
        bh = max(1.0, b.h)
        best = None
        best_key = None
        for row in rows[-48:]:
            row_h = max(1.0, row["y1"] - row["y0"])
            ov = min(row["y1"], b.y1) - max(row["y0"], b.y0)
            y_ok = ov >= 0.35 * min(row_h, bh) or abs(b.cy - row["cy"]) <= 0.42 * max(row_h, bh)
            if not y_ok:
                continue
            if b.x0 > row["x1"]:
                gap_x = b.x0 - row["x1"]
            elif row["x0"] > b.x1:
                gap_x = row["x0"] - b.x1
            else:
                gap_x = 0.0
            if gap_x > max(130.0, 7.0 * max(row_h, bh)):
                continue
            # Prefer the horizontal neighbour on the same baseline.
            key = (gap_x, abs(b.cy - row["cy"]))
            if best is None or key < best_key:
                best, best_key = row, key
        if best is None:
            rows.append({"indices": [i], "x0": b.x0, "x1": b.x1, "y0": b.y0, "y1": b.y1, "cy": b.cy})
        else:
            best["indices"].append(i)
            best["x0"] = min(best["x0"], b.x0)
            best["x1"] = max(best["x1"], b.x1)
            best["y0"] = min(best["y0"], b.y0)
            best["y1"] = max(best["y1"], b.y1)
            best["cy"] = (best["y0"] + best["y1"]) * 0.5
    rows.sort(key=lambda r: r["cy"])
    return rows


def _is_comment_row(texts: list[str]) -> bool:
    joined = " ".join(t.strip() for t in texts if t and t.strip())
    if not joined:
        return False
    if joined.startswith(("//", "/*", "*/")):
        return True
    if re.match(r"^\*\s+\S", joined):
        return True
    if joined.startswith("*") and joined.endswith("*/"):
        return True
    return False


def analyze_code(boxes: list[TextBox]) -> CodeProtection:
    """Find OCR boxes that belong to code listings."""
    res = CodeProtection()
    if not boxes:
        return res
    rows = _group_rows(boxes)
    res.rows = rows
    heights = [max(1.0, boxes[i].h) for i in range(len(boxes))]
    sorted_h = sorted(heights)
    med_h = sorted_h[len(sorted_h) // 2] if sorted_h else 20.0
    res.row_height = med_h

    code_like: set[int] = set()
    for i, b in enumerate(boxes):
        if is_code_like(b.text):
            code_like.add(i)
    res.code_like = code_like

    for row in rows:
        idxs = row["indices"]
        texts = [boxes[i].text for i in idxs]
        row["code_like"] = any(i in code_like for i in idxs)
        row["comment"] = _is_comment_row(texts)
        row["initial_code"] = row["code_like"] or row["comment"]
        row["absorbed"] = False

    seeds = [r for r in rows if r["initial_code"]]
    if not seeds:
        return res

    # Line-number gutter.  It is used ONLY to connect and protect rows that sit
    # between genuine code rows, never to promote arbitrary numbered prose.
    # OCR often glues a leading line number to the first code glyph ("42}").
    num_re = re.compile(r"^\d{1,4}\s*[}\)\]]*$")
    gutter_xs: list[float] = []
    for row in seeds:
        for i in row["indices"]:
            if num_re.match(boxes[i].text.strip()):
                gutter_xs.append(boxes[i].cx)
    gutter_x: float | None = None
    tol = max(14.0, 0.9 * med_h)
    if gutter_xs:
        gutter_xs.sort()
        gutter_x = gutter_xs[len(gutter_xs) // 2]

    def _is_gutter_box(i: int) -> bool:
        if gutter_x is None:
            return False
        return bool(num_re.match(boxes[i].text.strip()) and abs(boxes[i].cx - gutter_x) <= tol)

    def _is_comment_box(i: int) -> bool:
        t = boxes[i].text.strip()
        return t.startswith(("//", "/*", "*/"))

    for row in rows:
        row["gutter"] = any(_is_gutter_box(i) for i in row["indices"])
        if row["initial_code"]:
            anchors = [i for i in row["indices"] if i in code_like or _is_comment_box(i) or _is_gutter_box(i)]
            if not anchors:
                anchors = list(row["indices"])
            row["ext_x0"] = min(boxes[i].x0 for i in anchors)
            row["ext_x1"] = max(boxes[i].x1 for i in anchors)

    # Wide enough to keep the tail of a code line split by OCR into several
    # boxes, yet far smaller than the gap to a remote label/avatar overlay.
    x_slack = max(130.0, 7.5 * med_h)
    gap_thresh = max(4.2 * med_h, 48.0)
    bridge_max = max(18.0 * med_h, 320.0)

    _annot_re = re.compile(r"^@[A-Za-z_][\w.]*(?:\(.*\))?$")
    _struct_re = re.compile(r"^[\s{}()\[\];,*/]+$")

    def _bridge_content(i: int, r: dict, x0: float, x1: float) -> bool:
        """Is box i inside r a harmless bridge row (gutter/annotation/brace)?"""
        if _is_gutter_box(i):
            return True
        bx = boxes[i]
        t = bx.text.strip()
        if bx.cx > x1 + x_slack or bx.cx < x0 - 12:
            return False
        if _annot_re.match(t) or _struct_re.match(t):
            return True
        # Inside a numbered row between code seeds, short comment-like text is
        # part of the code listing even when OCR dropped the leading "//"
        # (e.g. "abc -> bc ->").  Remote/overlay text was already rejected by
        # the x-range check above.
        if r["gutter"] and len(t) <= 45:
            return True
        return False

    def _annotation_row(r: dict) -> bool:
        non_gutter = [boxes[i].text.strip() for i in r["indices"] if not _is_gutter_box(i)]
        return bool(non_gutter) and any(_annot_re.match(t) for t in non_gutter) and all(
            _annot_re.match(t) or _struct_re.match(t) for t in non_gutter
        )

    def _leading_row_ok(r: dict, x0: float, x1: float) -> bool:
        """A numbered code/comment row directly above the first code seed."""
        if not r["gutter"]:
            return _annotation_row(r)
        for i in r["indices"]:
            if _is_gutter_box(i):
                continue
            bx = boxes[i]
            if not (x0 - 12 <= bx.cx <= x1 + x_slack):
                return False
            if len(bx.text.strip()) > 45:
                return False
        return True

    def _can_bridge(a: dict, b: dict) -> bool:
        """May two code seeds be joined across intervening numbered/annotation rows?"""
        gap = b["cy"] - a["cy"]
        if gap <= gap_thresh:
            return True
        if gap > bridge_max:
            return False
        x0 = min(a["ext_x0"], b["ext_x0"])
        x1 = max(a["ext_x1"], b["ext_x1"])
        between = [r for r in rows if a["cy"] < r["cy"] < b["cy"]]
        if not between:
            return False
        for r in between:
            if r["gutter"] and _annotation_row(r):
                pass
            elif not r["gutter"] and not _annotation_row(r):
                # A brace-only row between two code seeds (e.g. "}" without a
                # line number in a rendered document) is bridgeable too.
                non_gutter = [i for i in r["indices"]]
                if not non_gutter or not all(_struct_re.match(boxes[i].text.strip()) for i in non_gutter):
                    return False
            # A long prose line that extends past the code column means this is
            # a numbered document rather than a code listing with blank lines.
            for i in r["indices"]:
                if not _bridge_content(i, r, x0, x1):
                    return False
        return True

    clusters: list[list[dict]] = []
    for row in seeds:
        if not clusters:
            clusters.append([row])
            continue
        prev = clusters[-1][-1]
        if _can_bridge(prev, row):
            clusters[-1].append(row)
        else:
            clusters.append([row])

    # Protect the seed rows themselves and rows that lie strictly between the
    # first and last seed of a cluster.  Nothing outside the seed span is
    # promoted, so a false positive can never swallow a whole document.
    row_pos = {id(r): idx for idx, r in enumerate(rows)}
    for cl in clusters:
        cl.sort(key=lambda r: r["cy"])
        x0 = min(r["ext_x0"] for r in cl)
        x1 = max(r["ext_x1"] for r in cl)
        y0 = min(r["y0"] for r in cl)
        seed_set = {id(r) for r in cl}

        # Trailing numbered rows right after the last code seed: closing braces,
        # record parameters like "String name," etc.  Extend only while rows
        # stay in the gutter and nothing looks like long prose or a remote UI
        # overlay.  This keeps "public record Data(" + field rows together.
        trailing: list[dict] = []
        last = cl[-1]
        pos = row_pos.get(id(last), None)
        # Leading annotation rows above the first seed ("@Service",
        # "@RequiredArgsConstructor", decorators) belong to the code too.
        leading: list[dict] = []
        first_pos = row_pos.get(id(cl[0]), None)
        if first_pos is not None:
            k = first_pos - 1
            prev_first_cy = cl[0]["cy"]
            scanned = 0
            while k >= 0 and len(leading) < 8 and scanned < 28:
                scanned += 1
                prv = rows[k]
                k -= 1
                # Rows from other screen columns can have interleaved y positions.
                if prv["x1"] < x0 - 12 or prv["x0"] > x1 + x_slack:
                    continue
                if prev_first_cy - prv["cy"] > max(1.25 * gap_thresh, 1.25 * med_h):
                    break
                if not _leading_row_ok(prv, x0, x1):
                    break
                ok = True
                for i in prv["indices"]:
                    if _is_gutter_box(i):
                        continue
                    bx = boxes[i]
                    if bx.cx > x1 + x_slack or bx.cx < x0 - 12:
                        ok = False
                        break
                if not ok:
                    break
                leading.append(prv)
                prev_first_cy = prv["cy"]
        prev_cy = last["cy"]
        if pos is not None:
            for nxt in rows[pos + 1: pos + 1 + 6]:
                if nxt["cy"] - prev_cy > max(1.6 * gap_thresh, 1.6 * med_h):
                    break
                bad = False
                for i in nxt["indices"]:
                    if _is_gutter_box(i):
                        continue
                    b = boxes[i]
                    inner = x0 - 12 <= b.cx <= x1 + x_slack
                    txt = b.text.strip()
                    short = len(txt) <= 45
                    if nxt["gutter"]:
                        ok = i in code_like or (inner and short)
                    else:
                        # No line-number gutter (e.g. a rendered document):
                        # only protect structural leftovers like "}".
                        ok = inner and bool(_struct_re.match(txt))
                    if not ok:
                        bad = True
                        break
                if bad:
                    break
                trailing.append(nxt)
                prev_cy = nxt["cy"]

        if leading:
            y0 = min(y0, min(r["y0"] for r in leading))
        y1 = max(r["y1"] for r in cl + trailing)
        res.clusters.append((x0, y0, x1, y1))
        extra_set = {id(r) for r in trailing + leading}
        for row in rows:
            in_seed = id(row) in seed_set
            in_extra = id(row) in extra_set
            inside = y0 - 0.25 * med_h <= row["cy"] <= y1 + 0.25 * med_h
            if not (in_seed or in_extra or inside):
                continue
            for i in row["indices"]:
                b = boxes[i]
                if in_seed and (i in code_like or _is_comment_box(i) or _is_gutter_box(i)):
                    res.protected.add(i)
                elif _is_gutter_box(i) and (inside or in_seed or in_extra):
                    res.protected.add(i)
                elif x0 - 10 <= b.cx <= x1 + x_slack:
                    res.protected.add(i)
    return res
