import pytest

from mytutor.domain import expr as e
from mytutor.domain.expr import MathError, parse, parse_line, plain, same, speech


@pytest.mark.parametrize("text, wanted", [
    ("a²+2ab+b²", "a^2 + 2ab + b^2"), ("(a+b)(a-b)", "(a + b)(a - b)"), ("2*3", "2 × 3"),
    (r"\frac{1}{2}a", "((1)/(2))a"), ("-x+3", "-x + 3"), ("x^{10}", "x^10"), ("10,000", "10000"), ("a÷b", "(a)/(b)"), ("a*-2", "-2a"), ("x^-2", "1/(x^2)"),
])
def test_reads_what_students_type(text, wanted):
    assert same(parse(text), parse(wanted))
    assert same(parse(plain(parse(text))), parse(text))


@pytest.mark.parametrize("text", ["", "a+", "(a+b", "a+b)", "x2", "2^", "import os", "a" * 400, "a+" * 200 + "a", "x^99999", "1/0", "()", "{a", "3..4", "a=b", "0^(-1)", "a/(b-b)", r"\frac{1}{0}", "(" * 60, "x^(2^3)", "(a^b)^c", "9" * 40, "xy hello"])
def test_unreadable_maths_gives_a_message_for_students(text):
    with pytest.raises(MathError) as error:
        e.to_sympy(parse(text))
    assert str(error.value) and "Traceback" not in str(error.value)


def test_chains():
    assert [plain(p) for p in parse_line("= a + b = c")] == ["a + b", "c"]
    with pytest.raises(MathError):
        parse_line("a = = b")


@pytest.mark.parametrize("text, words, latex", [
    ("(a+b)^2", "a plus b, the whole squared,", "(a + b)^{2}"), ("x^3", "x cubed", "x^{3}"),
    ("x^4", "x to the power 4", "x^{4}"), ("-x", "minus x", "-x"), ("a/b", "a over b", r"\frac{a}{b}"),
    ("3(x+2)", "3 times the bracket x plus 2", "3(x + 2)"), ("2*3", "2 times 3", r"2 \times 3"),
    ("-(4x-7)", None, "-(4x - 7)"), ("(-x)^2", None, None), ("a-(b+c)", None, None), ("(a/b)^2", None, None), ("2(3)(x)", None, None),
])
def test_says_and_shows(text, words, latex):
    node = parse(text)
    assert speech(node).lower() == words if words else speech(node)
    assert e.latex(node) == latex if latex else e.latex(node)
    assert same(parse(plain(node)), node)


def test_tree_tools():
    node = parse("a/2 + (b+1)^2 - 3c")
    assert e.symbols(node) == ["a", "b", "c"]
    assert same(e.substitute(node, {"a": "2", "b": "0", "c": "1"}), parse("-1"))
    assert e.rebuild(node, e.children(node)) == node
    assert all(e.rebuild(n, e.children(n)) == n for n in e.walk(node))
    assert plain(e.expanded(parse("(a+b)^2"))) == "a^2 + 2ab + b^2"


@pytest.mark.parametrize("text, words", [("x+^2", "needs something in front"), ("x+*3", "missing next to “×”"), ("(x+)", "I didn't expect")])
def test_messages_say_what_to_fix(text, words):
    with pytest.raises(MathError, match=words):
        parse(text)
