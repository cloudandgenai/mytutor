"""Settings from config/mytutor.yaml, with environment overrides. Unknown or missing keys stop the app."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict

PREFIX = "MYTUTOR__"
Engine = Literal["offline", "llm"]


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, protected_namespaces=())


class Engines(Section):
    tutor: Engine
    photo: Engine


class Teaching(Section):
    corrections: Literal["show", "hint"]


class Llm(Section):
    api_key_env: str
    tutor_model: str
    photo_model: str
    effort: Literal["low", "medium", "high"]
    max_tokens: int
    timeout_s: float


class Server(Section):
    host: str
    port: int
    https: bool
    open_browser: bool
    max_upload_mb: int


class Paths(Section):
    database: Path
    books: Path
    content: Path
    web: Path
    certificates: Path
    speech_models: Path


class Handwriting(Section):
    model_folder: Path
    threads: int
    max_tokens: int
    sure_from: float
    give_up_below: float
    max_lines: int
    min_sharpness: float
    min_brightness: float


class Speech(Section):
    listen_model: str
    listen_dtype: str
    voice: Literal["browser", "kokoro"]
    kokoro_voice: str
    rate: float
    max_seconds: int


class Settings(Section):
    engines: Engines
    teaching: Teaching
    llm: Llm
    server: Server
    paths: Paths
    handwriting: Handwriting
    speech: Speech


def load_settings(root: Path, env: Mapping[str, str] = os.environ) -> Settings:
    data: dict[str, Any] = yaml.safe_load((root / "config" / "mytutor.yaml").read_text(encoding="utf-8"))
    for name, value in env.items():
        if name.startswith(PREFIX):
            section, _, key = name.removeprefix(PREFIX).lower().partition("__")
            data.setdefault(section, {})[key] = yaml.safe_load(value)
    settings = Settings.model_validate(data)
    paths = Paths(**{k: root / v for k, v in settings.paths})
    handwriting = settings.handwriting.model_copy(update={"model_folder": root / settings.handwriting.model_folder})
    return settings.model_copy(update={"paths": paths, "handwriting": handwriting})
