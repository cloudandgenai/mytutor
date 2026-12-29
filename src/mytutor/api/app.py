"""HTTP routes. All rules live in the service and the domain."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import asdict
from typing import Annotated, Any

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi import Path as PathParam
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..app.config import Settings
from ..app.ports import BookError, PhotoError
from ..app.service import NotFound, Turn, TutorService

ISOLATION = {  # lets the browser use several threads for speech recognition
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Embedder-Policy": "credentialless",
}


class TooBig(ValueError):
    pass


class StartIn(BaseModel):
    question_id: str = Field(max_length=80)


class WorkIn(BaseModel):
    lines: list[Annotated[str, Field(max_length=2000)]] = Field(max_length=40)


class AskIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    position: int = 0  # of the page in the PDF
    sentence: int = -1  # the one last read aloud


class SayIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


def create_app(service: TutorService, settings: Settings, photo_ready: Callable[[], bool]) -> FastAPI:
    app = FastAPI(title="MyTutor", docs_url=None, redoc_url=None)
    limit = settings.server.max_upload_mb * 1024 * 1024

    @app.middleware("http")
    async def headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        response.headers.update(ISOLATION)
        return response

    def problem(code: int) -> Callable[[Request, Exception], JSONResponse]:
        return lambda _, error: JSONResponse({"detail": str(error)}, code)

    for kind, code in ((NotFound, 404), (PhotoError, 422), (BookError, 422), (TooBig, 413)):
        app.add_exception_handler(kind, problem(code))

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, __: Exception) -> JSONResponse:
        return JSONResponse({"detail": "That was too long, or something was missing. Shorten it and try again."}, 422)

    def read(upload: UploadFile) -> bytes:
        data = upload.file.read(limit + 1)
        if len(data) > limit:
            raise TooBig(f"That file is over {settings.server.max_upload_mb} MB.")
        return data

    def view(turn: Turn) -> dict[str, Any]:
        s, q = turn.session, turn.session.question
        return {
            "session": {"id": s.id, "stage": s.stage, "lines": s.lines,
                        "status": service.store.record(q.id).status,
                        "question": {"id": q.id, "text": q.text, "start": q.start, "kind": q.kind, "page": q.page}},
            "beats": [asdict(b) for b in turn.reply.beats],
            "choices": turn.reply.choices,
            "notice": service.notice(),
        }

    @app.get("/api/status")
    def status() -> dict[str, Any]:
        return {"engines": settings.engines.model_dump(), "photo_ready": photo_ready(),
                "listen_ready": (settings.paths.speech_models / settings.speech.listen_model / "config.json").is_file(),
                "speech": settings.speech.model_dump()}

    @app.get("/api/chapters")
    def chapters() -> list[dict[str, Any]]:
        return service.chapters()

    @app.post("/api/books")
    def books(file: Annotated[UploadFile, File()], chapter: Annotated[str, Form(pattern=r"^([1-9][0-9]?)?$")] = ""
              ) -> list[dict[str, Any]]:
        return service.import_book(read(file), chapter)

    @app.get("/api/chapters/{chapter}/lessons/{lesson}")
    def learn(chapter: str, lesson: str) -> list[dict[str, Any]]:
        return [{**step, "beats": [asdict(b) for b in step["beats"]]} for step in service.learn(chapter, lesson)]

    @app.post("/api/chapters/{chapter}/lessons/{lesson}/ask")
    def ask(chapter: str, lesson: str, body: AskIn) -> dict[str, Any]:
        reply = service.ask(chapter, lesson, body.text, body.position, body.sentence)
        return {"beats": [asdict(b) for b in reply.beats], "choices": reply.choices, "notice": service.notice()}

    @app.get("/api/chapters/{chapter}/pages/{position}")
    def page(chapter: Annotated[str, PathParam(pattern=r"^[1-9][0-9]?$")], position: int) -> Response:
        return Response(service.picture(chapter, position), media_type="image/jpeg",
                        headers={"Cache-Control": "no-cache"})

    @app.post("/api/sessions")
    def start(body: StartIn) -> dict[str, Any]:
        return view(service.start(body.question_id))

    @app.post("/api/sessions/{session_id}/photo")
    def photo(session_id: str, file: Annotated[UploadFile, File()]) -> dict[str, Any]:
        return asdict(service.read_photo(session_id, read(file)))

    @app.post("/api/sessions/{session_id}/work")
    def work(session_id: str, body: WorkIn) -> dict[str, Any]:
        return view(service.check(session_id, body.lines))

    @app.post("/api/sessions/{session_id}/say")
    def say(session_id: str, body: SayIn) -> dict[str, Any]:
        return view(service.say(session_id, body.text))

    if settings.paths.speech_models.is_dir():
        app.mount("/models", StaticFiles(directory=settings.paths.speech_models))
    if settings.paths.web.is_dir():
        app.mount("/", StaticFiles(directory=settings.paths.web, html=True))
    return app
