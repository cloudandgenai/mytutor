import pytest
from conftest import ask

from mytutor.domain.lessons import Heading, Part, find_chapters, find_lessons, lesson_of, place_questions
from mytutor.domain.read_aloud import aloud, printed, sentences, without_noise


def test_a_chapter_opens_with_a_new_number_and_a_title():
    opening = [Heading("WE SHARE THE", 35, 0.1), Heading("6", 38, 0.15), Heading("CAKE", 35, 0.2)]
    pages = {1: opening, 3: [Heading("6", 38, 0.1), Heading("Answers", 27, 0.2)], 5: [Heading("7", 38, 0.1), Heading("RATIO", 30, 0.1)],
             6: [Heading("8", 38, 0.1)], 7: [Heading("Small", 16, 0.1)]}
    assert find_chapters(pages, 9) == [Part("6", "We Share the Cake", 1, 4), Part("7", "Ratio", 5, 9)]


def test_lessons_topics_and_shared_pages():
    pages = {1: [Heading("Lost", 14, 0.1), Heading("6.1 A Very Long", 16, 0.50), Heading("Title", 16, 0.53), Heading("One Topic", 14, 0.6)],
             3: [Heading("6.2 Next", 16, 0.1), Heading("12", 14, 0.2), Heading("5.9 Elsewhere", 16, 0.3), Heading("6.3 Last", 16, 0.7)]}
    lessons = find_lessons(pages, 1, 5, 100, "T", "6")
    assert [(x.id, x.title, x.first, x.last, x.topics, x.late) for x in lessons] == [
        ("6.1", "A Very Long Title", 101, 102, ["One Topic"], False), ("6.2", "Next", 103, 103, [], False), ("6.3", "Last", 103, 105, [], True)]
    assert [lesson_of(p, lessons) for p in ("101", "103", "104", "90", "")] == ["6.1", "6.2", "6.3", "", ""]
    whole = find_lessons({}, 1, 5, 100, "T", "6")
    assert [(x.id, x.title, x.first, x.last) for x in whole] == [("6", "T", 101, 105)]


def test_practice_joins_the_lesson_with_the_same_skill():
    def q(ident, start, page=""):
        return ask(start, page=page).__class__(**{**ask(start, page=page).__dict__, "id": ident})

    lessons = find_lessons({1: [Heading("6.1 A", 16, 0.1)], 2: [Heading("6.2 B", 16, 0.1)]}, 1, 2, 0, "T", "6")
    questions = [q("a", "(x + 1)^2", "2"), q("b", "", "1"), q("c", "(a + b)^2"), q("d", "98^2")]
    assert place_questions(questions, lessons) == {"a": "6.2", "b": "6.1", "c": "6.2", "d": ""}


def test_only_whole_sentences_are_read():
    lines = ["which ends the last page.", "6.1 Sums", "Sharing Cakes", "Now think of the cake that we", "cut.", "a + b = c",
             "1.  How many cakes are there?   60   5", "They all taste good to me Math", "and to you.", "This one never comes to an end"]
    assert sentences(lines, ["6.1 Sums", "Sharing Cakes"]) == [
        "Now think of the cake that we cut.", "How many cakes are there?", "They all taste good to me and to you."]


def test_sentences_that_wrap_keep_their_numbers_and_ends():
    assert sentences(["The product then increases by", "23. This is seen from the figure."], []) == [
        "The product then increases by 23.", "This is seen from the figure."]
    assert sentences(["This is called the property of multiplication over", "addition. Using a (b + c) = ab + ac a = 2, b = 3"], []) == [
        "This is called the property of multiplication over addition."]
    assert sentences(["We call two the cube root and write =\u00b3 ."], []) == []


def test_page_furniture_is_dropped():
    lines = ["We Share", "Reprint 2026-27", "Ganita Prakash | Grade 8", "12", "Math", "CChhaapp..iinndddd 11", "Text"]
    assert without_noise(lines, "WE SHARE") == ["Text"] and without_noise(["We Share"], "") == ["We Share"]


@pytest.mark.parametrize("text, spoken", [
    ("Find (a + b)^2 = 65^2.", "Find a plus b, all squared equals 65 squared."),
    ("(x - 1)^3 and y^3, m^n, 2^(10)", "x minus 1, all cubed and y cubed, m to the power n, 2 to the power 10"),
    ("a figure - a square of 5 sq. units", "a figure, a square of 5 square units"),
    ("23 × 27 ÷ 3 and ((1)/(2)) of it", "23 times 27 divided by 3 and 1 over 2 of it"),
    ("The ratio 60: 40 is 3 : 2.", "The ratio 60 to 40 is 3 to 2."),
])
def test_formulas_are_spoken_in_words(text, spoken):
    assert aloud(text) == spoken


def test_powers_look_as_in_the_book():
    assert printed("(a + b)^2 = 60^(10) + x^n + x^k") == "(a + b)² = 60¹⁰ + xⁿ + x^k"
