from __future__ import annotations

import logging
import os
from dataclasses import dataclass

import numpy as np

from .runtime import configure_runtime


@dataclass
class TextBox:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    score: float

    @property
    def w(self) -> float:
        return self.x1 - self.x0

    @property
    def h(self) -> float:
        return self.y1 - self.y0

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) * 0.5

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) * 0.5

    def to_dict(self) -> dict:
        return {
            "x0": round(self.x0, 1), "y0": round(self.y0, 1),
            "x1": round(self.x1, 1), "y1": round(self.y1, 1),
            "text": self.text, "score": round(self.score, 3),
        }


class OcrEngine:
    """PP-OCRv5 (detection + Cyrillic/Latin recognition) via RapidOCR.

    The recognition model is the Cyrillic PP-OCRv5 mobile model, which also
    recognises Latin script, so one engine handles Russian and English UI.
    """

    def __init__(self, *, cuda: bool = True) -> None:
        configure_runtime()
        logging.getLogger().setLevel(logging.ERROR)
        for name in ("RapidOCR", "rapidocr"):
            logging.getLogger(name).setLevel(logging.ERROR)
        from rapidocr import ModelType, OCRVersion, RapidOCR

        base_params = {
            "Global.log_level": "error",
            "Det.ocr_version": OCRVersion.PPOCRV5,
            "Det.model_type": ModelType.MOBILE,
            "Det.lang_type": "ch",
            "Rec.ocr_version": OCRVersion.PPOCRV5,
            "Rec.model_type": ModelType.MOBILE,
            "Rec.lang_type": "cyrillic",
        }
        self.engine = None
        self.cuda_used = False
        if cuda:
            try:
                self.engine = RapidOCR(params={**base_params, "EngineConfig.onnxruntime.use_cuda": True})
                self.cuda_used = True
            except Exception:
                self.engine = None
        if self.engine is None:
            self.engine = RapidOCR(params=base_params)
        self._warmed_up = False

    def warmup(self, image: np.ndarray | None = None) -> None:
        if self._warmed_up:
            return
        if image is None:
            image = np.zeros((720, 1280, 3), dtype=np.uint8)
            image[100:140, 100:400] = 255
        try:
            self.engine(image)
        except Exception:
            pass
        self._warmed_up = True

    def read(self, image: np.ndarray) -> list[TextBox]:
        h, w = image.shape[:2]
        try:
            res = self.engine(image)
        except Exception:
            return []
        boxes = getattr(res, "boxes", None)
        txts = getattr(res, "txts", None)
        scores = getattr(res, "scores", None)
        if boxes is None or txts is None:
            return []
        out: list[TextBox] = []
        for box, text, score in zip(boxes, txts, scores):
            if not text:
                continue
            xs = [float(p[0]) for p in box]
            ys = [float(p[1]) for p in box]
            x0 = max(0.0, min(xs))
            y0 = max(0.0, min(ys))
            x1 = min(float(w), max(xs))
            y1 = min(float(h), max(ys))
            if x1 - x0 < 1 or y1 - y0 < 1:
                continue
            out.append(TextBox(x0, y0, x1, y1, str(text), float(score)))
        return out
