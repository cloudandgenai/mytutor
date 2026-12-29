"""An uploaded PDF -> its chapters. Each chapter is kept as its own PDF, only when it could be read."""

from __future__ import annotations

import io
import os
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

import pypdfium2 as pdfium

from ..app.ports import BookError
from ..domain.book import Chapter, read_chapter
from ..domain.lessons import Part, find_chapters
from .pdf_reader import PageText, read_pages

PDFIUM = threading.Lock()  # the library works on one thread at a time


def cut(source: Path, first: int, last: int, target: Path) -> None:
    with PDFIUM:
        whole, part = pdfium.PdfDocument(source), pdfium.PdfDocument.new()
        try:
            part.import_pages(whole, list(range(first - 1, last)))
            part.save(target)
        finally:
            part.close()
            whole.close()


def draw(source: Path, position: int, scale: float) -> bytes | None:
    with PDFIUM:
        document = pdfium.PdfDocument(source)
        try:
            if not 1 <= position <= len(document):
                return None
            out = io.BytesIO()
            document[position - 1].render(scale=scale).to_pil().convert("RGB").save(out, "JPEG", quality=85)
            return out.getvalue()
        finally:
            document.close()


class BookFile:
    def __init__(self, folder: Path, pages: Callable[[Path], list[PageText]] = read_pages, scale: float = 2.0) -> None:
        self.folder, self.pages, self.scale = folder, pages, scale

    def kept(self, chapter: str) -> Path:
        return self.folder / f"chapter-{chapter}.pdf"

    def add(self, data: bytes, chapter: str) -> list[Chapter]:
        if not data.startswith(b"%PDF"):
            raise BookError("That isn't a PDF file.")
        self.folder.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(suffix=".pdf", dir=self.folder)
        path = Path(name)
        try:
            os.write(handle, data)
            os.close(handle)
            try:
                pages = self.pages(path)
            except Exception as error:  # the PDF library raises many different types for damaged files
                raise BookError("This PDF is damaged. Download it again.") from error
            parts = self._parts(pages, chapter)
            if not parts:
                raise BookError("I can't tell which chapter this is. Type its number and add it again.")
            found = [(part, self._read(pages, part)) for part in parts]
            if not any(c.questions or c.passages for _, c in found):
                raise BookError("I can't find any text in this PDF. It may be a scan.")
            for part, _ in found:
                if len(parts) > 1:
                    cut(path, part.first, part.last, self.kept(part.number))
            if len(parts) == 1:
                path.replace(self.kept(parts[0].number))
            return [content for _, content in found]
        finally:
            path.unlink(missing_ok=True)

    def again(self, chapter: str) -> Chapter | None:
        if not self.kept(chapter).is_file():
            return None
        pages = self.pages(self.kept(chapter))
        return self._read(pages, self._parts(pages, chapter)[0])

    def picture(self, chapter: str, position: int) -> bytes | None:
        return draw(self.kept(chapter), position, self.scale) if self.kept(chapter).is_file() else None

    def _parts(self, pages: list[PageText], chapter: str) -> list[Part]:
        """A number typed by the user wins: the whole file is that chapter, unless the file has that chapter in it."""
        parts = find_chapters({p.number: p.headings for p in pages}, len(pages))
        if not chapter:
            return [Part(parts[0].number, parts[0].title, 1, len(pages))] if len(parts) == 1 else parts
        title = next((p.title for p in parts if p.number == chapter), "")
        return [Part(chapter, title, 1, len(pages))]

    def _read(self, pages: list[PageText], part: Part) -> Chapter:
        own = pages[part.first - 1 : part.last]
        return read_chapter([(i, p.lines) for i, p in enumerate(own, 1)], part.number,
                            {i: p.headings for i, p in enumerate(own, 1)}, part.title)
