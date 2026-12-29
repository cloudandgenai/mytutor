import re

import pytest
from conftest import ask, drawn, said, shown

from mytutor.domain.progress import combine, status_now
from mytutor.domain.tutor import Session


def test_greeting_says_maths_in_words_and_remembers(tutor):
    s = Session("s", ask("(a+b)^2"))
    reply = tutor.greet(s, "square_each_part")
    assert "whole squared" in said(reply) and "$(a + b)^{2}$" in shown(reply)
    assert "Last time" in said(reply)


def test_whole_lesson_from_mistake_to_understanding(tutor, lesson):
    s = lesson("(a+b)^2")
    reply = tutor.look_at(s, ["(a+b)(a+b)", "a^2+b^2"])
    assert drawn(reply, "mark")[-1] == {"type": "mark", "line": 1, "tone": "bad"}
    assert status_now(s) == "needs_help"

    reply = tutor.hear(s, "I don't understand")
    assert "come to" in said(reply) or "get for" in said(reply)
    reply = tutor.hear(s, s.expect.answer)
    assert "off by 12" in said(reply)

    reply = tutor.hear(s, "I'm still confused")
    assert drawn(reply, "area")[0]["shaded"] == [[0, 1], [1, 0]]
    assert "$2ab$" in shown(tutor.hear(s, "two a b"))

    reply = tutor.hear(s, "a squared plus two a b plus b squared")
    assert s.stage == "oral" and drawn(reply, "lines")
    assert "a^{2}" not in shown(reply)

    tutor.hear(s, s.expect.answer)
    tutor.hear(s, "it is wrong")
    tutor.hear(s, "because the middle term is missing")
    reply = tutor.hear(s, s.expect.answer)
    assert s.stage == "done" and "you put it right" in said(reply)
    assert status_now(s) == "understood"
    assert "finished" in said(tutor.hear(s, "hello"))


def test_help_is_never_the_same_twice(tutor, lesson):
    s = lesson("(a+b)^2")
    tutor.look_at(s, ["a^2+b^2"])
    replies = [said(tutor.hear(s, "help")) for _ in range(5)]
    assert len(set(replies)) == 5
    assert s.shown and status_now(s) == "needs_help"


@pytest.mark.parametrize("start", ["(a+b)^2", "98^2", "2x + 3 = 11", "3(x+2)", "a^2 × a^3"])
def test_help_before_any_work(tutor, lesson, start):
    s = lesson(start)
    assert all(tutor.hear(s, "I'm stuck").beats for _ in range(5))
    assert "$" in shown(tutor.hear(s, "show me an example"))


def test_maths_is_not_left_as_placeholders(tutor, lesson, script):
    for start in ("(a+b)^2", "(a-b)^2", "3(x+2)", "98*102", "2x+3=11"):
        s = lesson(start)
        for wrong in ("7", "x = 9", "5a"):
            for reply in (tutor.look_at(s, [wrong]), *(tutor.help(s) for _ in range(5))):
                assert not re.search(r"[{}]", said(reply)) and "Node" not in shown(reply)


def test_picture_for_other_shapes(tutor, lesson):
    s = lesson("3(x+2)")
    tutor.look_at(s, ["3x+2"])
    assert drawn(tutor.hear(s, "draw it"), "area")[0]["cells"] == [["3x", "?"]]
    assert "Not quite" in said(tutor.hear(s, "5")) or s.expect.tries == 1
    assert "It is 6" in said(tutor.hear(s, "7"))
    s = lesson("(x+2)(x+5)")
    tutor.look_at(s, ["x^2+7x+11"])
    assert drawn(tutor.hear(s, "picture"), "area")[0]["shaded"] == [[1, 1]]
    s = lesson("2a*3b(x+1)")
    assert drawn(tutor.hear(s, "picture"), "area")
    for start in ("2x=4", "a^2*a"):
        assert not drawn(tutor.hear(lesson(start), "picture"), "area")


def test_oral_check_misses_and_not_quite(tutor, lesson):
    s = lesson("(a+b)^2")
    tutor.look_at(s, ["a^2+2ab+b^2"])
    assert status_now(s) == "alone"
    assert "I didn't catch" in said(tutor.hear(s, "banana")) or "not sure" in said(tutor.hear(s, "banana"))
    tutor.hear(s, "9")
    assert "It is" in said(tutor.hear(s, "8"))
    assert "slipped because" in said(tutor.hear(s, "yes it's right"))
    tutor.hear(s, "banana split")
    assert tutor.hear(s, "don't know").beats
    reply = tutor.hear(s, "tell me the answer")
    assert s.stage == "done" and "practice" in said(reply)
    assert status_now(s) == "alone"


def test_number_question_asks_for_a_round_number(tutor, lesson):
    s = lesson("98*102")
    tutor.look_at(s, ["9996"])
    assert "round number" in said(Session and s.last and type("R", (), {"beats": s.last}))
    assert tutor.hear(s, "102").beats[0].say.startswith(("Not", "Close"))
    tutor.hear(s, "100 + 2")
    assert s.oral_right == 1


def test_equation_lesson(tutor, lesson):
    s = lesson("2x + 3 = 11")
    assert "$2x + 3 = 11$" in shown(type("R", (), {"beats": s.last}))
    tutor.look_at(s, ["2x = 14"])
    replies = [tutor.help(s) for _ in range(4)]
    assert "x equals 4" in said(replies[-1])
    assert tutor.hear(s, "x plus").understood is False
    tutor.hear(s, "2x = 8")
    tutor.hear(s, "x = 4")
    assert s.stage == "done" and status_now(s) == "with_help"


def test_work_that_needs_more(tutor, lesson):
    s = lesson("(a+b)^2")
    assert "bracket" in said(tutor.look_at(s, ["(a+b)(a+b)"]))
    assert "line 1" in said(tutor.look_at(s, ["a+"]))
    assert tutor.help(s).beats
    tutor.look_at(s, ["a^2+b^2"])
    assert said(tutor.hear(s, "why"))
    fixed = tutor.hear(s, "(a+b)(a+b)")
    assert "repairs" in said(fixed) or "right now" in said(fixed)


def test_repeat_and_lost(tutor, lesson):
    s = lesson("(a+b)^2")
    first = s.last
    assert tutor.hear(s, "say that again").beats == first
    assert tutor.hear(s, "my cat").understood is False
    assert tutor.hear(s, "= =").understood is False
    s.last = []
    tutor.look_at(s, ["a^2+b^2"])
    tutor.hear(s, "hint")
    assert tutor.hear(s, "I'm lost").beats


def test_number_test_skips_values_that_prove_nothing(tutor, lesson):
    s = lesson("x^2 + x + x + 6")
    tutor.look_at(s, ["x^2 + 2x + 6 + 5x - x^2 - 2x"])
    s.before, s.written = "x^2 + 6", "5x"  # equal at x = 2 and x = 3
    assert "x equals 4" in said(tutor.hear(s, "help"))
    s.before, s.written, s.helped = "(x-2)(x-3)(x-4)(x-5)", "0x", []
    assert "come to" not in said(tutor.hear(s, "help"))


def test_same_mistake_again_moves_on_to_other_help(tutor, lesson):
    s = lesson("(a+b)^2")
    tutor.look_at(s, ["a^2+b^2"])
    tutor.hear(s, "help")
    tutor.look_at(s, ["a^2+b^2"])
    assert s.helped == ["test_numbers"]
    assert drawn(tutor.hear(s, "help"), "area")


def test_no_idea_why_gets_the_reason(tutor, lesson):
    s = lesson("(a+b)^2")
    tutor.look_at(s, ["a^2+2ab+b^2"])
    tutor.hear(s, "a^2")
    assert tutor.hear(s, "maybe").understood is False
    tutor.hear(s, "that's not correct")
    assert "slipped because" in said(tutor.hear(s, "I don't know"))


def test_discussion(tutor, lesson):
    s = lesson("", answer="Because it balances")
    assert drawn(tutor.hear(s, "I think so"), "note")[0]["text"] == "Because it balances"
    assert status_now(s) == "new"
    assert "doesn't give an answer" in said(tutor.hear(lesson(""), "I think so"))


@pytest.mark.parametrize("old, now, on, wanted", [
    ("new", "alone", "", "alone"), ("understood", "needs_help", "2026-01-01", "understood"),
    ("understood", "understood", "2026-01-01", "mastered"), ("understood", "understood", "2026-01-02", "understood")])
def test_progress_never_drops_and_mastery_needs_another_day(old, now, on, wanted):
    assert combine(old, now, on, "2026-01-02") == wanted
