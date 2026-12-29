import pytest

from mytutor.adapters.pdf_reader import page_lines
from mytutor.domain.book import maths_in, read_chapter, split_parts

PAGES = [
    (1, ["136", "Squaring a sum of two numbers always gives three separate terms here"] + ["many simple words make a paragraph here"] * 14),
    (2, ["137", "12 + 4", "The product of a sum and a difference is a difference of squares"]),
    (3, ["Page No. 142", "Figure it Out", "1. Expand (i) (a + b)^2 (ii) 3(x + 2) (iii) (p + 1)^2 (iv) $ 4", "Ans. (i) a^2 + 2ab + b^2 (ii) 3x + 7",
         "2. Find 98 × 102 and 21 × 19", "Ans. 98 × 102 = 9996", "3. Which is greater? Explain", "Ans. Both are the same",
         "4. Expand x + 1 today", "Ans. nothing to do", "Find the value of 46^2", "Ans.", "Find the value of 46^2", "Ans. look it up"]),
    (4, ["Page No. 143", "Expand (a - b)^2", "in your notebook", "Ans. (a - b)^2 = a^2 - 2ab + b^2"]),
]


def test_questions_are_checked_against_the_book():
    chapter = read_chapter(PAGES, "6")
    found = {q.id: q for q in chapter.questions}
    trust = {i: q.trust for i, q in found.items()}
    assert trust["6-p142-q1-i"] == "verified" and trust["6-p142-q1-ii"] == "flagged"
    assert trust["6-p142-q1-iii"] == "computed" and found["6-p142-q1-iii"].answer == "p^2 + 2p + 1"
    assert trust["6-p142-q1-iv"] == "flagged"
    assert trust["6-p142-q2-i"] == "verified" and trust["6-p142-q2-ii"] == "computed"
    assert trust["6-p142-q3"] == "discuss" and found["6-p142-q3"].answer == "Both are the same"
    assert trust["6-p142-q4"] == "discuss"
    assert found["6-p143"].start == "(a - b)^2"
    assert {p.page for p in chapter.passages} == {"136", "137"} and len(chapter.passages) == 3


def test_small_parts():
    assert split_parts("Expand it") == ("Expand it", {})
    assert not maths_in("just words, and 5")
    assert read_chapter([], "1").questions == []


def test_many_expressions_without_labels():
    text = "Find " + ", ".join(f"{n} × 3" for n in range(20, 32))
    questions = read_chapter([(1, ["Page No. 5", f"1. {text}"])], "6").questions
    assert questions[0].id == "6-p5-q1-i" and questions[11].id == "6-p5-q1-12"


def char(text, x, bottom=100.0, size=10.0, width=5.0):
    return {"text": text, "x0": x, "x1": x + width, "bottom": bottom, "top": bottom - size, "size": size}


def rule(x0, x1, y):
    return {"x0": x0, "x1": x1, "top": y}


@pytest.mark.parametrize("chars, rules, wanted", [
    ([char("a", 0), char("2", 5, 95, 6), char("+", 14), char("b", 23)], [], "a^2 + b"),
    ([char("a", 0), char("1", 5, 95, 6), char("0", 10, 95, 6)], [], "a^(10)"),
    ([char("a", 0), char("b", 40)], [], "a   b"),
    ([char("1", 10, 92), char("2", 10, 108), char("x", 20)], [rule(9, 16, 95)], "((1)/(2)) x"),
    ([char("x", 0, 91), char("2", 5, 88, 6), char("3", 2, 108)], [rule(0, 12, 95)], "((x^2)/(3))"),
    ([char("1", 10, 92), char("2", 10, 108)], [rule(9, 16, 95), rule(16, 30, 95)], None),
    ([char("a", 0)], [rule(0, 8, 101)], "a"),
    ([char("a", 0), char(" ", 5), char("n", 5, 60, 6)], [], "a"),
])
def test_positions_become_powers_and_fractions(chars, rules, wanted):
    lines = page_lines(chars, rules)
    assert wanted in lines if wanted else len(lines) == 2


def test_far_away_small_text_is_not_a_power():
    small = char("n", 5, 112, 6)
    assert page_lines([char("a", 0), small], []) == ["a"]


def test_reads_a_real_pdf(tmp_path):
    from mytutor.adapters.pdf_reader import read_pages

    def part(number, body):
        return f"{number} 0 obj\n{body}\nendobj\n".encode()

    text = "BT /F1 12 Tf 72 700 Td (Expand a + b) Tj ET"
    data = b"%PDF-1.4\n" + b"".join([
        part(1, "<</Type/Catalog/Pages 2 0 R>>"), part(2, "<</Type/Pages/Kids[3 0 R]/Count 1>>"),
        part(3, "<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 800]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>"),
        part(4, f"<</Length {len(text)}>>\nstream\n{text}\nendstream"),
        part(5, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")]) + b"trailer<</Root 1 0 R>>\n%%EOF"
    path = tmp_path / "a.pdf"
    path.write_bytes(data)
    pages = read_pages(path)
    assert pages[0].number == 1 and pages[0].lines == ["Expand a + b"]
