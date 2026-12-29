import pytest

from mytutor.domain.book import Passage
from mytutor.domain.expr import parse, plain, same
from mytutor.domain.reading import understand
from mytutor.domain.search import search
from mytutor.domain.spoken import intent, to_expression


@pytest.mark.parametrize("heard, wanted", [
    ("A squared plus 2AB plus B squared.", "a^2+2ab+b^2"), ("a plus b whole squared", "(a+b)^2"),
    ("x plus 2 into x plus 3", "(x+2)(x+3)"), ("3 into 4", "12"), ("twenty five", "25"), ("two hundred and four", "204"),
    ("nine thousand nine hundred and ninety six", "9996"), ("I think it is minus six y", "-6y"), ("10,000 minus 4", "9996"),
    ("one hundred plus 2", "102"), ("x to the power 3", "x^3"), ("open bracket a plus b", "a+b"), ("a² + b²", "a^2+b^2"),
    ("be squared", "b^2"), ("the answer is 2 a b", "2ab"), ("three thousand", "3000"), ("nineteen plus zero", "19")])
def test_spoken_maths(heard, wanted):
    node = to_expression(heard, {"a", "b", "x", "y"})
    assert node is not None and same(node, parse(wanted)), node and plain(node)


@pytest.mark.parametrize("heard", ["we should go home", "", "plus plus", "hundred", "five six"])
def test_no_maths_heard(heard):
    assert to_expression(heard, {"a"}) is None


@pytest.mark.parametrize("text, wanted", [("Can you draw it?", "picture"), ("what does my book say", "book"), ("No, it’s wrong", "no"),
                                          ("yes", "yes"), ("I don’t get it", "stuck"), ("cricket", "")])
def test_intents(text, wanted):
    assert intent(text) == wanted


@pytest.mark.parametrize("raw, letters, text, sure", [
    (r"\left( a + b \right) ^ { 2 }", "ab", "(a + b)^2", True), (r"= a ^ { 2 } + 2 a b", "ab", "= a^2 + 2ab", True),
    (r"\rho ^ { 2 }", "p", "p^2", True), (r"= \boldsymbol { a } ^ { 2 }", "a", "= a^2", True), (r"\frac 1 2 x", "x", "((1)/(2))x", None), ("A + b", "ab", "a + b", True), ("v + 1", "r", "r + 1", True),
    ("G + s", "x", "6 + 5", True), ("a + w", "a", "a + w", True), ("a + + )", "a", "a + + )", False), (r"\begin{matrix} 1", "x", "", False), (r"3 \times 4", "", "3 × 4", True)])
def test_handwriting_text_is_tidied_not_corrected(raw, letters, text, sure):
    got = understand(raw, 0.95, set(letters), 0.9)
    if sure is not None:
        assert (got.text, got.sure) == (text, sure)
    assert understand(raw, 0.5, set(letters), 0.9).sure is False


def test_search():
    pages = [Passage("1", "Squaring a sum gives three terms"), Passage("2", "Rice and wheat fields")]
    assert search(pages, "why does squaring a sum give a middle term")[0].page == "1"
    assert search(pages, "volcano") == search([], "sum") == []
