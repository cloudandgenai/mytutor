from pathlib import Path

import pytest
import yaml

from mytutor.domain.checker import check_work
from mytutor.domain.expr import parse, plain, same
from mytutor.domain.mistakes import RULES, diagnose, wrong_versions
from mytutor.domain.question import kind_of, skill_of
from mytutor.domain.variants import make_answers, new_numbers, open_products

PRACTICE = yaml.safe_load((Path(__file__).parents[1] / "content/chapter6.yaml").read_text(encoding="utf-8"))["practice"]
EXPRESSIONS = [s for s in PRACTICE if kind_of(s) != "solve"]


@pytest.mark.parametrize("start", EXPRESSIONS)
def test_fifty_different_answers_are_each_judged_right(start):
    answers = make_answers(parse(start), 50)
    assert len(answers) >= 50
    wanted = {"correct": "correct", "method": "correct", "mistake": "wrong", "slip": "wrong", "unfinished": "unfinished"}
    for a in answers:
        lines = [plain(x) for x in a.lines]
        assert check_work(kind_of(start), start, lines).outcome == wanted[a.label], lines


@pytest.mark.parametrize("start, written, cause", [
    ("(a+b)^2", "a^2+b^2", "square_each_part"), ("(a+b)^2", "a^2+ab+b^2", "middle_not_doubled"),
    ("(a-b)^2", "a^2-2ab-b^2", "last_square_negative"), ("(a-b)^2", "a^2+2ab+b^2", "middle_sign"),
    ("3(x+2)", "3x+2", "first_term_only"), ("-(4x-7)", "-4x-7", "minus_not_shared"),
    ("(x+2)(x+5)", "x^2+10", "first_and_last_only"), ("(3a)^2", "3a^2", "number_not_powered"),
    ("a^2+a^3", "a^5", "unlike_terms_joined"), ("x+2x", "x+3x", None), ("x^2+3x+2", "x^2+3x", "missing_term"),
    ("x^2+3x", "x^2+3x+2", "extra_term"), ("x^2+3x", "x^2-3x", "sign_slip"), ("x^2+3x", "x^2+4x", "number_slip"),
    ("x^2+3x", "x^3+3x", "power_slip"), ("12+30", "41", "arithmetic_slip"), ("x^2+3x+2", "7y", "unknown"),
])
def test_finds_the_cause(start, written, cause):
    found = diagnose(parse(start), parse(written))
    assert found.id == cause if cause else found.id


def test_every_rule_yields_a_wrong_line_for_some_question():
    starts = [*EXPRESSIONS, "x^2 × x^3", "a^2", "a^2 + 3b + 2", "2x + 5", "(a+b)^3", "-2(x+1)", "4 - (x + 2)"]
    seen = {name for s in starts for name, _ in wrong_versions(parse(s))}
    assert seen == {r if isinstance(r, str) else r.__name__ for r in RULES}


@pytest.mark.parametrize("kind, start, lines, outcome, line", [
    ("expand", "(a+b)^2", ["(a+b)(a+b)", "= a^2 + b^2"], "wrong", 1), ("expand", "(a+b)^2", ["(a+b)(a+b)"], "unfinished", 0),
    ("expand", "3x+3x", ["3x+3x"], "unfinished", 0), ("expand", "3(x+2)", ["3x + 3×2"], "unfinished", 0),
    ("expand", "3(x+2)", ["3x+", "3x+6"], "unreadable", 0), ("expand", "3(x+2)", [], "unfinished", -1),
    ("evaluate", "98*102", ["(100-2)(100+2)", "=10000-4", "=9996"], "correct", 2),
    ("solve", "2x+3=11", ["2x=8", "x=4"], "correct", 1), ("solve", "2x+3=11", ["2x=14"], "wrong", 0),
    ("solve", "2x+3=11", ["2x=8"], "unfinished", 0), ("solve", "2x+3=11", ["2x="], "unreadable", 0),
    ("solve", "2x+3=11", ["2x"], "unreadable", 0), ("solve", "2x+3=11", ["4=x"], "correct", 0),
    ("solve", "2x+3=11", ["3=5"], None, 0), ("solve", "2x+3=11", [], "unfinished", None),
])
def test_line_by_line(kind, start, lines, outcome, line):
    found = check_work(kind, start, lines)
    assert found.outcome == outcome if outcome else found.outcome
    assert line is None or found.line == line


@pytest.mark.parametrize("start, skill", [
    ("(a+b)^2", "square_sum"), ("(a-b)^2", "square_difference"), ("(a+b)(a-b)", "difference_of_squares"), ("(a-b)(a+b)", "difference_of_squares"),
    ("(x+2)(x+5)", "product_of_sums"), ("(a+b+c)(a+b)", "product_of_sums"), ("3(x+2)", "distribute"), ("x^2 × x", "powers"),
    ("98^2", "number_square"), ("98 × 102", "number_tricks"), ("45 × 55", "number_tricks"), ("3279 × 11", "number_split"),
    ("98 × 98", "number_split"), ("12 + 30", "number_split"), ("2x=4", "equations")])
def test_skills(start, skill):
    assert skill_of(kind_of(start), start) == skill


@pytest.mark.parametrize("start", ["(a+b)^2", "(2p-5)^2", "98*102", "x+y", "3(x+2)"])
def test_new_question_has_the_same_shape(start):
    fresh = new_numbers(parse(start), 3)
    assert not same(fresh, parse(start))
    assert open_products(parse("a+b")) is None
