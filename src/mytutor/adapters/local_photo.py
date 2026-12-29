"""Offline photo reading: clean the page, cut it into lines, read each one with the local model."""

from __future__ import annotations

import base64
from typing import Any, Protocol

from ..app.ports import PhotoError, PhotoReading, WrittenLine
from ..domain.question import Question
from ..domain.reading import understand
from .page_image import PageConfig, PhotoProblem, png, split_lines


class LineReader(Protocol):
    @property
    def ready(self) -> bool: ...
    def read(self, image: Any) -> tuple[str, float]: ...


class LocalPhotoReader:
    problem = ""

    def __init__(self, reader: LineReader, page: PageConfig, sure_from: float, max_lines: int) -> None:
        self.reader, self.page, self.sure_from, self.max_lines = reader, page, sure_from, max_lines

    def read(self, photo: bytes, question: Question) -> PhotoReading:
        if not self.reader.ready:
            raise PhotoError("The handwriting model isn't installed yet. Run setup.bat, or type your steps.")
        try:
            pictures = split_lines(photo, self.page)
        except PhotoProblem as problem:
            raise PhotoError(str(problem)) from problem
        if len(pictures) > self.max_lines:
            raise PhotoError(f"I can see more than {self.max_lines} lines. Photograph only this question.")
        letters = {c for c in question.start if c.isalpha()}
        lines = []
        for picture in pictures:
            text, certainty = self.reader.read(picture)
            if not text:
                continue
            reading = understand(text, certainty, letters, self.sure_from)
            url = "data:image/png;base64," + base64.b64encode(png(picture)).decode()
            lines.append(WrittenLine(reading.text, reading.sure, url))
        if not lines:
            raise PhotoError("I can only see words or drawings there. Photograph just your maths steps.")
        return PhotoReading(lines, len(pictures) - len(lines))
