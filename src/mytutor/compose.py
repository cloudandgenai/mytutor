"""Builds the app from the settings: the only place that picks which engine is used."""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI

from .adapters.book_file import BookFile
from .adapters.claude import ClaudePhotoReader, ClaudeVoice, make_client
from .adapters.local_photo import LocalPhotoReader
from .adapters.onnx_reader import ModelConfig, OnnxLineReader
from .adapters.page_image import PageConfig
from .adapters.sqlite_store import SqliteStore
from .api.app import create_app
from .app.config import Llm, Settings
from .app.ports import PhotoReader, Voice
from .app.service import TutorService
from .domain.tutor import Tutor


def _yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def build(settings: Settings, env: Mapping[str, str],
          client: Callable[[Llm, str | None], Any] = make_client, background: bool = False) -> FastAPI:
    hand, llm = settings.handwriting, settings.llm
    reader = OnnxLineReader(ModelConfig(hand.model_folder, max_tokens=hand.max_tokens, threads=hand.threads,
                                        give_up_below=hand.give_up_below))
    page = PageConfig(min_sharpness=hand.min_sharpness, min_brightness=hand.min_brightness)
    photos: PhotoReader = LocalPhotoReader(reader, page, hand.sure_from, hand.max_lines)
    voice: Voice | None = None
    if "llm" in (settings.engines.tutor, settings.engines.photo):
        connection = client(llm, env.get(llm.api_key_env) or None)
        if settings.engines.photo == "llm":
            photos = ClaudePhotoReader(connection, llm, photos)
        if settings.engines.tutor == "llm":
            voice = ClaudeVoice(connection, llm)
    content = settings.paths.content
    tutor = Tutor(_yaml(content / "tutor.yaml"), settings.teaching.corrections == "show")
    service = TutorService(tutor, SqliteStore(settings.paths.database), photos,
                           BookFile(settings.paths.books), [_yaml(p) for p in sorted(content.glob("chapter*.yaml"))],
                           voice)
    if background:
        threading.Thread(target=service.find_missing_lessons, daemon=True).start()
    return create_app(service, settings, lambda: settings.engines.photo == "llm" or reader.ready)
