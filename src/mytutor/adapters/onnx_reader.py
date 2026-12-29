"""Reads one line of handwritten maths with a local image-to-LaTeX model (ONNX, no internet, no LLM)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np


@dataclass(frozen=True)
class ModelConfig:
    folder: Path
    size: int = 384
    start_token: int = 1
    end_token: int = 2
    max_tokens: int = 120
    threads: int = 2
    give_up_below: float = 0.1  # words and drawings score near 0; stopping there saves many seconds
    doubtful_below: float = 0.4
    max_doubtful: int = 2  # none of 80 real handwritten lines had even two doubtful symbols


SPACE = "\u0120"  # how byte-level vocabularies write a leading space

Encode = Callable[[Any], Any]
Step = Callable[[list[int]], Any]  # all tokens so far -> scores for the next one
Scores = Callable[[Any, Any], Any]  # (tokens, encoded picture) -> logits


def load_vocabulary(path: Path) -> dict[int, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    special = {t["id"] for t in data["added_tokens"] if t["special"]}
    return {i: text for text, i in data["model"]["vocab"].items() if i not in special}


def prepare(image: Any, size: int) -> Any:
    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (size, size), interpolation=cv2.INTER_AREA if max(gray.shape) > size else cv2.INTER_CUBIC)
    return np.repeat((small.astype(np.float32) / 127.5 - 1)[None, None], 3, axis=1)


def greedy(step: Step, cfg: ModelConfig) -> tuple[list[int], float]:
    """Token ids, and the certainty of the least certain one (0..1). Nothing at all when it isn't maths."""
    ids, certainty, doubtful = [cfg.start_token], 1.0, 0
    for _ in range(cfg.max_tokens):
        scores = step(ids)
        odds = np.exp(scores - scores.max())
        token = int(scores.argmax())
        chance = float(odds[token] / odds.sum())
        certainty, doubtful = min(certainty, chance), doubtful + (chance < cfg.doubtful_below)
        if certainty < cfg.give_up_below or doubtful > cfg.max_doubtful:
            break
        if token == cfg.end_token:
            return ids[1:], certainty
        ids.append(token)
    return [], 0.0


class OnnxLineReader:
    """Loads the model on first use and keeps it."""

    def __init__(self, cfg: ModelConfig) -> None:
        self.cfg = cfg
        self._parts: tuple[Encode, Scores, dict[int, str]] | None = None

    @property
    def ready(self) -> bool:
        names = ("encoder_model.onnx", "decoder_model.onnx", "tokenizer.json")
        return all((self.cfg.folder / name).is_file() for name in names)

    def _load(self) -> tuple[Encode, Scores, dict[int, str]]:
        if self._parts is None:
            import onnxruntime as ort

            options = ort.SessionOptions()
            options.intra_op_num_threads = self.cfg.threads
            encoder = ort.InferenceSession(str(self.cfg.folder / "encoder_model.onnx"), options)
            decoder = ort.InferenceSession(str(self.cfg.folder / "decoder_model.onnx"), options)
            self._parts = (
                lambda pixels: encoder.run(None, {"pixel_values": pixels})[0],
                lambda ids, hidden: decoder.run(["logits"], {"input_ids": ids, "encoder_hidden_states": hidden})[0],
                load_vocabulary(self.cfg.folder / "tokenizer.json"),
            )
        return self._parts

    def read(self, image: Any) -> tuple[str, float]:
        encode, scores, vocabulary = self._load()
        hidden = encode(prepare(image, self.cfg.size))
        ids, certainty = greedy(lambda known: scores(np.array([known], np.int64), hidden)[0, -1], self.cfg)
        return "".join(vocabulary.get(i, "") for i in ids).replace(SPACE, " ").strip(), certainty
