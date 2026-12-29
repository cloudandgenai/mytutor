"""Notebook photo -> clean, straight line images. Classic image processing, all on this computer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

Image = Any


@dataclass(frozen=True)
class PageConfig:
    max_side: int = 1600
    min_side: int = 300
    min_sharpness: float = 8.0
    min_brightness: float = 60.0
    min_line_height: int = 12
    ink_row_fraction: float = 0.004


class PhotoProblem(ValueError):
    """The photo can't be used; the message tells the student what to change."""


def decode(data: bytes) -> Image:
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if image is None:
        raise PhotoProblem("I can't open that picture. Please use a JPG or PNG photo.")
    return image


def check_quality(gray: Image, cfg: PageConfig) -> None:
    if min(gray.shape) < cfg.min_line_height or max(gray.shape) < cfg.min_side:
        raise PhotoProblem("The picture is too small. Move the camera closer.")
    if float(np.percentile(gray, 90)) < cfg.min_brightness:
        raise PhotoProblem("The picture is too dark. Try again with more light.")
    edges = np.abs(cv2.Laplacian(cv2.GaussianBlur(gray, (3, 3), 0), cv2.CV_64F)).ravel()
    strongest = min(500, edges.size)  # judged on the writing, so a page with one short line is fine
    if float(np.partition(edges, -strongest)[-strongest]) < cfg.min_sharpness:
        raise PhotoProblem("The picture looks blurred, or the page is empty. Hold still and try again.")


def ink_mask(gray: Image) -> Image:
    """White ink on black, with shadows and paper colour removed. Printed rules are still there."""
    paper = cv2.medianBlur(cv2.dilate(gray, np.ones((7, 7), np.uint8)), 31)
    flat = 255 - cv2.absdiff(gray, paper)
    level, _ = cv2.threshold(flat, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return cv2.threshold(flat, min(level, 225), 255, cv2.THRESH_BINARY_INV)[1]


def erase_rules(mask: Image) -> Image:
    """Removes ruled lines: rows where long straight strokes cover much of the width. Writing across them stays."""
    width = mask.shape[1]
    joined = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((1, 9), np.uint8))
    runs = cv2.morphologyEx(joined, cv2.MORPH_OPEN, np.ones((1, max(width // 30, 25)), np.uint8))
    nearby = cv2.dilate(runs, np.ones((9, 1), np.uint8))  # a photographed rule is never perfectly level
    ruled = ((nearby > 0).sum(axis=1) > width * 0.35)[:, None]
    rules = np.where(ruled, cv2.dilate(runs, np.ones((5, 1), np.uint8)), 0).astype(np.uint8)
    strokes = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((9, 1), np.uint8))  # tall ink crossing a rule
    return cv2.subtract(mask, cv2.subtract(rules, strokes))


def drop_marks(mask: Image) -> Image:
    """Removes specks, page edges and anything far too big to be writing."""
    height, width = mask.shape
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros(count, np.uint8)
    for i in range(1, count):
        x, y, w, h, area = stats[i]
        side = x + w < width * 0.03 or x > width * 0.97  # the page border, not writing
        edge = side or ((x <= 2 or y <= 2 or x + w >= width - 2 or y + h >= height - 2) and max(w, h) > 60)
        keep[i] = 255 * (area >= max(6, height * width // 80_000) and h < height * 0.6 and not edge)
    return keep[labels]


def clean(gray: Image) -> Image:
    mask, _ = straighten(ink_mask(gray))
    mask = erase_rules(mask)
    return drop_marks(erase_rules(mask.T.copy()).T.copy())


def straighten(mask: Image) -> tuple[Image, float]:
    """The small rotation (within 8 degrees) that makes the rows of writing sharpest."""
    small = cv2.resize(mask, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    best, angle = -1.0, 0.0
    for step in range(-16, 17):
        rows = _rotate(small, step / 2).sum(axis=1, dtype=np.float64)
        score = float(((rows[1:] - rows[:-1]) ** 2).sum()) * (1.0 if step else 1.02)
        if score > best:
            best, angle = score, step / 2
    return (_rotate(mask, angle) if angle else mask), angle


def _rotate(image: Image, angle: float) -> Image:
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    return cv2.warpAffine(image, matrix, (width, height))


def line_boxes(mask: Image, cfg: PageConfig) -> list[tuple[int, int, int, int]]:
    """(x0, y0, x1, y1) of each written line, top to bottom. Small pieces (powers) join the nearest line."""
    rows = (mask > 0).sum(axis=1) > max(1, mask.shape[1] * cfg.ink_row_fraction)
    bands: list[list[int]] = []
    for y, inked in enumerate(rows):
        if inked and bands and y - bands[-1][1] <= 3:
            bands[-1][1] = y
        elif inked:
            bands.append([y, y])
    if not bands:
        return []
    tall = float(np.median([b - a + 1 for a, b in bands if b - a + 1 >= cfg.min_line_height] or [1]))
    merged: list[list[int]] = []
    for a, b in bands:
        small_piece = b - a + 1 < tall * 0.45 or (merged and merged[-1][1] - merged[-1][0] + 1 < tall * 0.45)
        if merged and small_piece and a - merged[-1][1] < tall * 0.5:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    boxes = []
    for a, b in merged:
        if b - a + 1 < cfg.min_line_height:
            continue
        columns = np.flatnonzero((mask[a : b + 1] > 0).any(axis=0))
        boxes.append((int(columns[0]), a, int(columns[-1]) + 1, b + 1))
    return boxes


def split_lines(data: bytes, cfg: PageConfig) -> list[Image]:
    """Dark-on-white pictures of each written line."""
    image = decode(data)
    scale = cfg.max_side / max(image.shape[:2])
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    check_quality(gray, cfg)
    mask = clean(gray)
    lines = []
    for x0, y0, x1, y1 in line_boxes(mask, cfg):
        pad = max(6, (y1 - y0) // 6)
        lines.append(cv2.copyMakeBorder(255 - mask[y0:y1, x0:x1], pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255))
    if not lines:
        raise PhotoProblem("I can't see any writing. Fill the picture with your work and try again.")
    return lines


def png(image: Image) -> bytes:
    return bytes(cv2.imencode(".png", image)[1])
