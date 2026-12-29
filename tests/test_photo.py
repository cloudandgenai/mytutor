import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from conftest import ROOT, ask

from mytutor.adapters import onnx_reader as onnx
from mytutor.adapters import page_image as page
from mytutor.adapters.local_photo import LocalPhotoReader
from mytutor.app.ports import PhotoError
from mytutor.domain.expr import parse_line, same

NOTEBOOK = (ROOT / "web/e2e/fixtures/notebook.jpg").read_bytes()
CFG = page.PageConfig()


def jpg(image) -> bytes:
    return bytes(cv2.imencode(".png", image)[1])


def paper(*texts, height=600, width=800):
    image = np.full((height, width, 3), 235, np.uint8)
    for i, text in enumerate(texts):
        cv2.putText(image, text, (60, 100 + i * 120), cv2.FONT_HERSHEY_SIMPLEX, 2, (60, 30, 30), 5)
    return image


def test_ruled_tilted_shadowed_page_gives_only_the_written_lines():
    lines = page.split_lines(NOTEBOOK, CFG)
    assert len(lines) == 2 and all(x.max() == 255 and x.min() == 0 for x in lines)


def test_powers_stay_with_their_line_and_big_photos_shrink():
    image = paper("a+b", "x=1", height=1300, width=2400)
    cv2.putText(image, "2", (300, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (60, 30, 30), 3)
    assert len(page.split_lines(jpg(image), CFG)) == 2


@pytest.mark.parametrize("data, words", [
    (b"", "can't open"), (b"text", "can't open"), (jpg(np.zeros((50, 60, 3), np.uint8)), "too small"),
    (jpg(np.zeros((400, 400, 3), np.uint8)), "too dark"), (jpg(np.full((400, 400, 3), 230, np.uint8)), "blurred")])
def test_unusable_photos_say_what_to_do(data, words):
    with pytest.raises(page.PhotoProblem, match=words):
        page.split_lines(data, CFG)


def test_page_with_only_rules_or_specks_has_no_writing():
    image = paper()
    for y in range(50, 600, 40):
        cv2.line(image, (0, y), (800, y), (120, 90, 60), 3)
    with pytest.raises(page.PhotoProblem, match="any writing"):
        page.split_lines(jpg(image), CFG)
    mask = np.zeros((200, 200), np.uint8)
    mask[50:55, 50:80] = 255
    assert page.line_boxes(mask, CFG) == []


class Reader:
    ready = True

    def __init__(self, text="a^{2}+b^{2}", certainty=0.99):
        self.text, self.certainty = text, certainty

    def read(self, image):
        return self.text, self.certainty


def test_photo_to_lines():
    lines = LocalPhotoReader(Reader(), CFG, 0.9, 5).read(NOTEBOOK, ask("(a+b)^2")).lines
    assert [(x.text, x.sure) for x in lines] == [("a^2 + b^2", True)] * 2
    assert lines[0].picture.startswith("data:image/png;base64,")


@pytest.mark.parametrize("ready, limit, data, words", [
    (False, 5, NOTEBOOK, "isn't installed"), (True, 1, NOTEBOOK, "more than 1"), (True, 5, b"", "can't open")])
def test_photo_errors(ready, limit, data, words):
    reader = Reader()
    reader.ready = ready
    with pytest.raises(PhotoError, match=words):
        LocalPhotoReader(reader, CFG, 0.9, limit).read(data, ask("(a+b)^2"))


def test_words_and_drawings_are_skipped_and_counted():
    reader = Reader()
    answers = iter([("", 0.0), ("3x+6", 0.95)])
    reader.read = lambda image: next(answers)
    found = LocalPhotoReader(reader, CFG, 0.9, 5).read(NOTEBOOK, ask("3(x+2)"))
    assert [x.text for x in found.lines] == ["3x + 6"] and found.skipped == 1
    with pytest.raises(PhotoError, match="only see words"):
        LocalPhotoReader(Reader("", 0.0), CFG, 0.9, 5).read(NOTEBOOK, ask("3(x+2)"))


def test_greedy_reading_and_certainty():
    cfg = onnx.ModelConfig(Path("."), max_tokens=3)
    script = {1: [0, 0, 0, 9.0], 2: [0, 0, 1.0, 0]}
    ids, certainty = onnx.greedy(lambda known: np.array(script[len(known)]), cfg)
    assert ids == [3] and 0.3 < certainty < 0.6
    assert onnx.greedy(lambda known: np.array([0, 0, 0, 9.0]), cfg) == ([], 0.0)
    calls = []
    ids, _ = onnx.greedy(lambda known: calls.append(1) or np.zeros(30), cfg)
    assert ids == [] and len(calls) == 1  # words: gives up at once
    calls.clear()
    onnx.greedy(lambda known: calls.append(1) or np.array([0.5, 0, 0, 0]), onnx.ModelConfig(Path(".")))
    assert len(calls) == 3  # three doubtful symbols


def test_model_reader_with_a_stand_in_model(tmp_path, monkeypatch):
    (tmp_path / "tokenizer.json").write_text(json.dumps({
        "added_tokens": [{"id": 1, "special": True}, {"id": 2, "special": True}],
        "model": {"vocab": {"<s>": 1, "</s>": 2, "a": 3, "\u0120b": 4}}}), encoding="utf-8")

    class Session:
        def __init__(self, path, options):
            self.encoder = "encoder" in path

        def run(self, names, inputs):
            if self.encoder:
                assert inputs["pixel_values"].shape == (1, 3, 384, 384)
                return ["hidden"]
            step = inputs["input_ids"].shape[1]
            return [np.eye(5)[[{1: 3, 2: 4}.get(step, 2)]][None] * 20]

    monkeypatch.setattr("onnxruntime.InferenceSession", Session)
    reader = onnx.OnnxLineReader(onnx.ModelConfig(tmp_path))
    assert reader.ready is False
    assert reader.read(np.zeros((50, 90), np.uint8))[0] == "a b"
    assert reader.read(np.zeros((500, 900, 3), np.uint8))[0] == "a b"


@pytest.mark.model
def test_real_model_reads_the_notebook_page():
    reader = onnx.OnnxLineReader(onnx.ModelConfig(ROOT / "data/models/pix2text-mfr-1.5"))
    lines = LocalPhotoReader(reader, CFG, 0.9, 5).read(NOTEBOOK, ask("(a+b)^2")).lines
    assert same(parse_line(lines[0].text)[0], parse_line("(a+b)(a+b)")[0])
    assert same(parse_line(lines[1].text)[0], parse_line("a^2+b^2")[0])  # the mistake is kept


def test_blur_is_noticed_but_a_nearly_empty_page_is_fine():
    image = paper("a+b", height=1500, width=1500)
    assert len(page.split_lines(jpg(image), CFG)) == 1
    with pytest.raises(page.PhotoProblem, match="blurred"):
        page.split_lines(jpg(cv2.GaussianBlur(image, (0, 0), 7)), CFG)
