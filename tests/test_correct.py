import pytest
from conftest import ask, drawn, said, shown
from test_marking import EXPRESSIONS

from mytutor.adapters.sqlite_store import SqliteStore
from mytutor.domain.book import Chapter
from mytutor.domain.checker import check_work
from mytutor.domain.correct import correct, correct_equation
from mytutor.domain.expr import parse, parse_line, plain, same
from mytutor.domain.question import Question, kind_of
from mytutor.domain.tutor import Session, Tutor
from mytutor.domain.variants import make_answers


@pytest.mark.parametrize("before, written, wrong, fixed", [
    ("(a+b)^2", "a^2 + b^2", [], "a^2 + 2ab + b^2"), ("(a+b)^2", "a^2 + ab + b^2", [], "a^2 + ab + ab + b^2"),
    ("3(x+2)", "3x + 2", ["+2"], "3x + 6"), ("x(x+5) + 2(x+5)", "x^2 + 5x + 2x + 7", ["+7"], "x^2 + 5x + 2x + 10"),
    ("3279*10 + 3279*1", "32790 + 3289", ["+3289"], "32790 + 3279"), ("3x + 6", "3x + 6 + y", ["+y"], "3x + 6"),
    ("x^2 + 3x + 2", "x^2 - 3x + 2", ["-3x"], "x^2 + 3x + 2"), ("5a", "6a", ["6a"], "5a"), ("10000 - 400 + 4", "9600 + 14 + 4", ["9600", "+14", "+4"], "9604"),
    ("(a+b)^2", "(a+b)(a-b)", ["(a + b)(a - b)"], "(a + b)(a + b)"), ("2 + (3 + x)", "7 + x", ["7"], None)])
def test_marks_the_wrong_terms_and_gives_the_right_line(before, written, wrong, fixed):
    found = correct(parse(before), parse(written))
    assert [t for t, ok in found.terms if not ok] == wrong
    assert same(found.fixed[0], parse(before))
    assert fixed is None or plain(found.fixed[0]) == fixed


@pytest.mark.parametrize("start", EXPRESSIONS)
def test_every_correction_is_true(start):
    for lines in {tuple(plain(x) for x in a.lines) for a in make_answers(parse(start), 50) if a.label in ("mistake", "slip")}:
        result = check_work(kind_of(start), start, list(lines))
        if result.outcome == "wrong":
            assert same(correct(result.before, result.written).fixed[0], parse(start)), lines


@pytest.mark.parametrize("before, written, part, fixed", [
    ("2x+3=11", "2x=14", 1, "2x = 8"), ("2x+3=11", "14=2x", 0, "8 = 2x"), ("2x+3=11", "2x=x+1", -1, "x = 4"),
    ("2x=0", "1/x=5", -1, "x = 0")])
def test_equations_keep_the_side_that_was_written(before, written, part, fixed):
    found = correct_equation(parse_line(before), parse_line(written))
    assert found.part == part and " = ".join(plain(x) for x in found.fixed) == fixed


def test_diya_says_shows_and_marks_the_correction(tutor, lesson):
    s = lesson("(a+b)^2")
    reply = tutor.look_at(s, ["(a+b)(a+b) = a^2 + b^2"])
    [mark] = drawn(reply, "correct")
    assert mark["line"] == 0 and mark["part"] == 1 and mark["fixed"] == "a^{2} + 2ab + b^{2}"
    assert "$2ab$ is missing" in shown(reply) and "2 a b is missing" in said(reply).lower()
    assert "four products" in said(reply)
    assert "It should be 6" in said(tutor.look_at(lesson("3(x+2)"), ["3x+2"]))
    assert "doesn't belong" in said(tutor.look_at(lesson("3(x+2)"), ["3x+6+x^2"]))
    assert "should be" in said(tutor.look_at(lesson("5(a+a)"), ["7a"]))
    reply = tutor.look_at(lesson("2x + 3 = 11"), ["2x = 14"])
    assert "2 x equals 8" in said(reply).lower() and "$2x = 8$" in shown(reply)


def test_hints_first_when_the_config_says_so(script):
    tutor = Tutor(script, corrections=False)
    s = Session("s", ask("(a+b)^2"))
    reply = tutor.look_at(s, ["a^2+b^2"])
    assert not drawn(reply, "correct") and "2ab" not in shown(reply)


@pytest.mark.parametrize("start, words", [("3279 × 11", "2146"), ("103^2", "52"), ("98 × 102", "51")])
def test_number_examples_use_the_method_that_fits(tutor, lesson, start, words):
    assert words in shown(tutor.hear(lesson(start), "show me an example"))


def test_asks_about_the_number_that_is_nearly_round(tutor, lesson):
    s = lesson("3279 × 11")
    assert "$11$" in shown(tutor.look_at(s, ["36069"]))


def test_older_saved_questions_get_the_current_skill(tmp_path):
    store = SqliteStore(tmp_path / "t.db")
    store.save_chapter("6", "t", Chapter([Question("q", "6", "Work out", "3279 × 11", "evaluate", skill="number_tricks")], []))
    assert store.question("q").skill == store.questions("6")[0].skill == "number_split"
