import re
import time
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest
from conftest import ROOT, ask
from fastapi.testclient import TestClient

from mytutor.adapters import certificate
from mytutor.adapters.book_file import BookFile
from mytutor.adapters.claude import CopiedLine, CopiedPage, SpokenReply, make_client
from mytutor.adapters.pdf_reader import PageText
from mytutor.adapters.sqlite_store import SqliteStore
from mytutor.app import service as service_module
from mytutor.app.config import load_settings
from mytutor.app.ports import BookError, PhotoError, PhotoReading, Record, WrittenLine
from mytutor.app.service import NotFound, TutorService
from mytutor.compose import build

BOOK = (ROOT / "web/e2e/fixtures/book.pdf").read_bytes()
NOTEBOOK = (ROOT / "web/e2e/fixtures/notebook.jpg").read_bytes()
PAGES = [PageText(1, ["136", "Squaring a sum gives three terms and the middle one is twice the product"]),
         PageText(2, ["Page No. 142", "1. Expand (a + b)^2", "Ans. a^2 + 2ab + b^2", "2. Expand 3(x + 2)", "Ans. 3x + 7"])]


class Photos:
    problem = ""

    def read(self, photo, question):
        return PhotoReading([WrittenLine("a^2 + b^2", True)])


@pytest.fixture
def make(tutor, tmp_path):
    def service(**more):
        practice = [{"chapter": "6", "title": "Chapter six", "practice": ["(a + b)^2", "98^2", "2x = 4", "(x + 3)^2"]}]
        settings = {"voice": None, "photos": Photos(), "today": lambda: date(2026, 1, 1), **more}
        store = SqliteStore(tmp_path / "db" / "t.db")
        return TutorService(tutor, store, settings.pop("photos"), BookFile(tmp_path / "books", lambda p: PAGES), practice, **settings)

    return service


def finish(service, question="6-practice-1", first="a^2+2ab+b^2"):
    turn = service.start(question)
    s = turn.session
    service.check(s.id, [first])
    if first != "a^2+2ab+b^2":
        service.check(s.id, ["a^2+2ab+b^2"])
    for _ in range(4):
        service.say(s.id, {"maths": s.expect.answer, "truth": "wrong", "ideas": "it comes twice, the middle"}[s.expect.kind])
    return s


def test_progress_is_kept_and_mastery_comes_another_day(make):
    today = [date(2026, 1, 1)]
    service = make(today=lambda: today[0])
    finish(service)
    assert service.store.record("6-practice-1").status == "understood"
    today[0] = date(2026, 1, 3)
    finish(service)
    service.store.close()
    again = make()
    assert again.store.record("6-practice-1").status == "mastered"
    assert again.store.record("6-practice-1").tries == 2
    assert again.chapters()[0]["questions"][0]["status"] == "mastered"


def test_past_mistakes_are_remembered_for_the_same_skill(make):
    service = make()
    s = service.start("6-practice-1").session
    service.check(s.id, ["a^2+b^2", " "])
    service.check(s.id, ["a^2+b^2"])
    assert service.store.record("6-practice-1").mistakes == {"square_each_part": 1}
    assert "Last time" in service.start("6-practice-4").reply.beats[1].say
    assert len(service.start("6-practice-2").reply.beats) == 1


def test_book_import_search_and_review(make, tmp_path):
    service = make()
    assert service.import_book(b"%PDF-1", "6") == [{"id": "6", "lessons": 1, "questions": 2, "flagged": 1}]
    assert (tmp_path / "books" / "chapter-6.pdf").read_bytes() == b"%PDF-1"
    chapter = service.chapters()[0]
    assert chapter["title"] == "Chapter six" and len(chapter["questions"]) == 5
    assert [q["id"] for q in chapter["review"]] == ["6-p142-q2"]
    s = service.start("6-practice-1").session
    assert "page 136" in service.say(s.id, "what does the book say about the middle").reply.beats[0].say
    service.import_book(b"%PDF-1", "7")
    assert service.chapters()[1]["title"] == "Chapter 7"
    s = service.start("6-practice-2").session
    service.store.save_chapter("6", "x", service_module.Chapter([], []))
    assert "couldn't find" in service.say(s.id, "what does the book say").reply.beats[0].say


@pytest.mark.parametrize("data, pages, words", [(b"hello", PAGES, "isn't a PDF"), (b"%PDF", [], "any text"), (b"%PDF", None, "damaged")])
def test_bad_books_are_refused_and_not_kept(tmp_path, data, pages, words):
    with pytest.raises(BookError, match=words):
        BookFile(tmp_path, (lambda p: pages) if pages is not None else BookFile(tmp_path).pages).add(data, "6")
    assert not list(tmp_path.iterdir())


def test_old_lessons_end(make, monkeypatch):
    monkeypatch.setattr(service_module, "MAX_SESSIONS", 1)
    service = make()
    first = service.start("6-practice-1").session.id
    service.start("6-practice-1")
    for bad in (lambda: service.session(first), lambda: service.start("nope")):
        with pytest.raises(NotFound):
            bad()


# --- settings, HTTP and the LLM switch ---------------------------------------------------------


@pytest.fixture
def settings(tmp_path):
    base = load_settings(ROOT, {"MYTUTOR__SERVER__MAX_UPLOAD_MB": "1", "MYTUTOR__ENGINES__TUTOR": "offline", "OTHER": "1"})
    (tmp_path / "models").mkdir()
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "index.html").write_text("hello")
    return base.model_copy(update={
        "paths": base.paths.model_copy(update={"database": tmp_path / "t.db", "books": tmp_path / "books", "web": tmp_path / "web",
                                               "speech_models": tmp_path / "models"}),
        "handwriting": base.handwriting.model_copy(update={"model_folder": tmp_path})})


def engines(settings, **which):
    return settings.model_copy(update={"engines": settings.engines.model_copy(update=which)})


def blank():
    return BOOK.replace(b"Tf", b"%f")  # the same pages without any text


def test_a_book_with_two_chapters_becomes_lessons_to_learn(settings):
    web = TestClient(build(settings, {}))
    assert web.post("/api/books", files={"file": BOOK}).json() == [
        {"id": "7", "lessons": 2, "questions": 3, "flagged": 0}, {"id": "8", "lessons": 1, "questions": 0, "flagged": 0}]
    seven, eight = web.get("/api/chapters").json()[1:]
    assert (seven["title"], eight["title"]) == ("Sharing and Scaling", "Tiles")
    assert [(x["id"], x["title"], x["first"], x["last"], x["topics"]) for x in seven["lessons"]] == [
        ("7.1", "Equal Shares", 101, 102, ["Sharing by Multiplying"]), ("7.2", "Bigger Shares", 102, 103, [])]
    assert {q["id"]: q["lesson"] for q in seven["questions"]} == {"7-p101-q1": "7.1", "7-p101-q2": "7.1", "7-p103-q1": "7.2"}
    steps = web.get("/api/chapters/7/lessons/7.1").json()
    assert [(s["page"], len(s["beats"])) for s in steps[:2]] == [("101", 3), ("102", 1)]
    assert steps[1]["beats"][0]["say"].startswith("Every box") and steps[2]["page"] == ""
    assert steps[2]["beats"][0]["board"] and "choose a question" in steps[2]["beats"][-1]["say"]
    assert web.get("/api/chapters/7/lessons/7.9").status_code == 404
    answer = web.post("/api/chapters/7/lessons/7.1/ask", json={"text": "are the boxes the same", "position": 1}).json()
    assert "Think of five boxes" in answer["beats"][1]["show"] and answer["choices"] and answer["notice"] == ""
    assert web.post("/api/chapters/7/lessons/7.9/ask", json={"text": "why"}).status_code == 404
    assert web.post("/api/chapters/7/lessons/7.1/ask", json={"text": ""}).status_code == 422
    tiles = web.get("/api/chapters/8/lessons/8").json()
    assert [s["position"] for s in tiles] == [1]
    picture = web.get("/api/chapters/8/pages/1")
    assert picture.headers["content-type"] == "image/jpeg" and picture.content.startswith(b"\xff\xd8")
    assert web.get("/api/chapters/8/pages/2").status_code == web.get("/api/chapters/9/pages/1").status_code == 404
    assert web.get("/api/chapters/..6/pages/1").status_code == 422


def test_chapters_added_before_lessons_existed_are_read_again(settings):
    settings.paths.books.mkdir()
    kept = settings.paths.books / "chapter-7.pdf"
    kept.write_bytes(BOOK)
    store = SqliteStore(settings.paths.database)
    store.save_chapter("7", "Old", service_module.Chapter([replace(ask("5(x + 1)"), id="7-p101-q1", chapter="7")], []))
    store.save_record(Record("7-p101-q1", "alone"))
    store.close()
    web = TestClient(build(settings, {}, background=True))
    for _ in range(200):
        chapters = {c["id"]: c for c in web.get("/api/chapters").json()}
        if chapters["7"]["lessons"]:
            break
        time.sleep(0.05)
    assert [x["id"] for x in chapters["7"]["lessons"]] == ["7.1", "7.2"] and not chapters["6"]["lessons"]
    assert chapters["7"]["questions"][0]["status"] == "alone" and kept.read_bytes() == BOOK


def test_books_with_lessons_are_not_read_again(make):
    service = make()
    service.import_book(b"%PDF-1", "7")
    service.books.pages = None  # reading would fail
    service.find_missing_lessons()
    assert service.reading == ""


def test_http(settings):
    web = TestClient(build(settings, {}))
    status = web.get("/api/status").json()
    assert status["engines"] == {"tutor": "offline", "photo": "offline"}
    assert status["photo_ready"] is status["listen_ready"] is False
    page = web.get("/")
    assert page.text == "hello" and page.headers["cross-origin-embedder-policy"] == "credentialless"
    question = web.get("/api/chapters").json()[0]["questions"][5]["id"]
    turn = web.post("/api/sessions", json={"question_id": question}).json()
    url = f"/api/sessions/{turn['session']['id']}"
    assert web.post(f"{url}/work", json={"lines": ["a^2+b^2"]}).json()["session"]["status"] == "needs_help"
    assert web.post(f"{url}/say", json={"text": "help"}).json()["beats"]
    long = web.post(f"{url}/work", json={"lines": ["1+" * 400]}).json()
    assert "too long to read" in long["beats"][0]["say"]
    assert "Shorten it" in web.post(f"{url}/work", json={"lines": ["1" * 5000]}).json()["detail"]
    assert web.post(f"{url}/photo", files={"file": NOTEBOOK}).status_code == 422
    assert web.post(f"{url}/photo", files={"file": b"0" * 1_100_000}).status_code == 413
    assert web.post("/api/sessions/none/say", json={"text": "help"}).json()["detail"].startswith("This lesson")
    assert web.post("/api/books", data={"chapter": "6"}, files={"file": b"x"}).json()["detail"] == "That isn't a PDF file."
    assert web.post("/api/books", data={"chapter": "../6"}, files={"file": b"x"}).status_code == 422
    assert "Type its number" in web.post("/api/books", files={"file": blank()}).json()["detail"]


def test_the_llm_can_answer_about_a_page(settings):
    fake = FakeClaude(SpokenReply(say="Pens in boxes", show="Pens in boxes", equalities=[]))
    web = TestClient(build(engines(settings, tutor="llm"), {}, lambda cfg, key: fake))
    web.post("/api/books", files={"file": BOOK})
    ask_page = {"text": "is it about cricket", "position": 1}
    assert web.post("/api/chapters/7/lessons/7.1/ask", json=ask_page).json()["beats"][0]["say"] == "Pens in boxes"
    assert "[page 101] This chapter is about sharing" in fake.calls[0]["messages"][0]["content"]
    fake.answer = RuntimeError("offline")
    answer = web.post("/api/chapters/7/lessons/7.1/ask", json=ask_page).json()
    assert "couldn't find" in answer["beats"][0]["say"] and "isn't answering" in answer["notice"]


def test_runs_without_the_built_web_app(settings, tmp_path):
    paths = settings.paths.model_copy(update={"web": tmp_path / "none", "speech_models": tmp_path / "none"})
    assert TestClient(build(settings.model_copy(update={"paths": paths}), {})).get("/").status_code == 404


class FakeClaude:
    """Stands in for the Anthropic client; `answer` is what the model returns, or an error to raise."""

    def __init__(self, answer, stop="end_turn"):
        self.answer, self.stop, self.calls = answer, stop, []
        self.messages = SimpleNamespace(parse=self.parse)

    def parse(self, **request):
        self.calls.append(request)
        if isinstance(self.answer, Exception):
            raise self.answer
        return SimpleNamespace(stop_reason=self.stop, parsed_output=self.answer)


def talk(settings, fake, question=5, work="a^2+b^2", env=None):
    keys = []
    web = TestClient(build(engines(settings, tutor="llm"), env or {}, lambda cfg, key: keys.append(key) or fake))
    ident = web.get("/api/chapters").json()[0]["questions"][question]["id"]
    turn = web.post("/api/sessions", json={"question_id": ident}).json()
    return web.post(f"/api/sessions/{turn['session']['id']}/work", json={"lines": [work]}).json(), keys


def test_llm_words_the_reply_but_drawings_and_marks_stay(settings):
    fake = FakeClaude(SpokenReply(say="Nice squares.", show="Nice, $a^2$ is there.", equalities=["(a+b)(a+b) = (a+b)^2"]))
    turn, keys = talk(settings, fake, env={"ANTHROPIC_API_KEY": "k"})
    assert turn["beats"][0]["say"] == "Nice squares." and turn["beats"][0]["board"][0]["tone"] == "bad"
    assert turn["choices"] and turn["notice"] == "" and keys == ["k"]
    assert fake.calls[0]["model"] == settings.llm.tutor_model
    assert "<plan>" in fake.calls[0]["messages"][0]["content"]


@pytest.mark.parametrize("answer, question, work", [
    (SpokenReply(say="It is that", show="$a^2+2ab+b^2$", equalities=[]), 5, "a^2+b^2"),
    (SpokenReply(say="x", show="y", equalities=["(a+b)^2 = a^2+2ab+b^2"]), 5, "a^2+b^2"),
    (SpokenReply(say="x", show="$a+a = 3a$", equalities=[]), 5, "a^2+b^2"),
    (SpokenReply(say="x", show="y", equalities=["a = = b"]), 5, "a^2+b^2"),
    (SpokenReply(say="x", show="$x = 4$", equalities=[]), 17, "2x = 14"),
])
def test_llm_replies_that_are_false_or_give_the_answer_are_dropped(settings, answer, question, work):
    turn, _ = talk(settings, FakeClaude(answer), question, work)
    assert re.search("line", turn["beats"][0]["say"]) and turn["notice"] == ""


def test_llm_may_talk_about_an_equation(settings):
    turn, _ = talk(settings, FakeClaude(SpokenReply(say="Look again", show="$2x = 14$?", equalities=[])), 17, "2x = 14")
    assert turn["beats"][0]["say"] == "Look again"


@pytest.mark.parametrize("fake", [FakeClaude(RuntimeError("offline")), FakeClaude(None), FakeClaude(None, "refusal")])
def test_llm_failure_falls_back_to_offline_with_a_notice(settings, fake):
    turn, _ = talk(settings, fake)
    assert "line" in turn["beats"][0]["say"] and "isn't answering" in turn["notice"]


def photo_app(settings, fake):
    web = TestClient(build(engines(settings, photo="llm"), {}, lambda cfg, key: fake))
    ident = web.get("/api/chapters").json()[0]["questions"][5]["id"]
    return web, f"/api/sessions/{web.post('/api/sessions', json={'question_id': ident}).json()['session']['id']}/photo"


def test_llm_photo_reading(settings):
    page = CopiedPage(lines=[CopiedLine(text="= a^2+b^2", sure=True), CopiedLine(text="a+", sure=True), CopiedLine(text="2a", sure=False)])
    fake = FakeClaude(page)
    web, url = photo_app(settings, fake)
    assert web.get("/api/status").json()["photo_ready"] is True
    lines = web.post(url, files={"file": NOTEBOOK}).json()["lines"]
    assert [(x["text"], x["sure"]) for x in lines] == [("= a^2 + b^2", True), ("a+", False), ("2a", False)]
    web.post(url, files={"file": b"\x89PNG"})
    assert [c["messages"][0]["content"][0]["source"]["media_type"] for c in fake.calls] == ["image/jpeg", "image/png"]
    fake.answer = CopiedPage(lines=[])
    assert "can't see any maths" in web.post(url, files={"file": NOTEBOOK}).json()["detail"]
    fake.answer = RuntimeError("offline")
    assert "isn't installed" in web.post(url, files={"file": NOTEBOOK}).json()["detail"]


def test_discussion_question_with_llm(make):
    from mytutor.adapters.claude import ClaudeVoice

    settings = load_settings(ROOT, {})
    service = make(voice=ClaudeVoice(FakeClaude(SpokenReply(say="Good idea", show="Good $1+1=2$ idea", equalities=[])), settings.llm))
    service.store.save_chapter("9", "t", service_module.Chapter([replace(ask(""), id="d", chapter="9")], []))
    s = service.start("d").session
    assert service.say(s.id, "I think so").reply.beats[0].say == "Good idea"


def test_real_client_is_built_without_a_call():
    client = make_client(load_settings(ROOT, {}).llm, "test-key")
    assert client.api_key == "test-key" and client.max_retries == 1


def test_photo_error_is_a_plain_message():
    assert str(PhotoError("Try again")) == "Try again"


def test_certificate_is_reused_until_it_is_old(tmp_path):
    now = datetime.now(UTC)
    cert, key = certificate.ensure_certificate(tmp_path / "c", "192.168.1.5")
    before = cert.read_bytes()
    assert b"PRIVATE KEY" in key.read_bytes()
    certificate.ensure_certificate(tmp_path / "c", "192.168.1.5")
    assert cert.read_bytes() == before
    certificate.ensure_certificate(tmp_path / "c", "192.168.1.5", now + timedelta(days=364))
    assert cert.read_bytes() != before


def test_local_address(monkeypatch):
    assert re.fullmatch(r"[\d.]+", certificate.local_address())

    class NoNetwork:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def connect(self, _):
            raise OSError

    monkeypatch.setattr(certificate.socket, "socket", lambda *_: NoNetwork())
    assert certificate.local_address() == "127.0.0.1"
