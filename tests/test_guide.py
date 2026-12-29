import pytest
from conftest import ask, said, shown

from mytutor.domain.guide import Guide, Place
from mytutor.domain.lessons import Lesson, LessonPage

FIRST = LessonPage("10", 1, ["The parts of a square meet at a corner.", "A gnomon is an odd shape.", "Such a shape is called a gnomon."])
SECOND = LessonPage("11", 2, ["Ratios compare two amounts.", "Look at the corner of the picture."])
LESSONS = [Lesson("6.1", "Squares", 10, 10, ["Corners", "Shapes"], pages=[FIRST]), Lesson("6.2", "Ratios", 11, 11, pages=[SECOND])]
QUESTIONS = [ask("(a + b)^2"), ask("2x + 3 = 11"), ask("")]


@pytest.fixture
def answer(tutor):
    def reply(text, lesson=0, position=1, sentence=-1, typical=QUESTIONS[0]):
        return Guide(tutor).answer(text, Place(LESSONS[lesson], position, sentence), LESSONS, QUESTIONS, typical)

    return reply


@pytest.mark.parametrize("text, words", [
    ("is (a+b)^2 = a^2 + b^2?", "Take a = 2 and b = 3. Then $(a + b)^{2}$ gives $25$, but $a^{2} + b^{2}$ gives $13$"),
    ("is x^2 = 2x", "Take x = 3"),  # 2 happens to fit
    ("is 3(x + 2) = 3x + 6", "always equal"),
    ("why is 65^2 = 60^2 + 5^2 + 2 × 60 × 5", "Both sides come to $4225$"),
    ("is 7 × 8 = 54", "No. $7 \\times 8$ gives $56$, but $54$ gives $54$"),
    ("how do I solve 2x + 3 = 11", "right value of x"),
    ("what is 23 × 27", "comes to $621$"),
    ("what is 4(m + 2)", "comes to $4m + 8$"),
])
def test_maths_is_checked_by_algebra(answer, text, words):
    assert words in shown(answer(text))


def test_a_question_from_the_book_is_not_given_away(answer):
    reply = answer("expand (a + b)^2")
    assert "main idea" in shown(reply) and "won't give it away" in shown(reply) and "2ab" not in shown(reply)


@pytest.mark.parametrize("text, words", [
    ("what does gnomon mean", "this page says about it. Such a shape is called a gnomon."),
    ("tell me about the corner", "this page says about it. The parts of a square"),
    ("what are ratios", "page 11. Ratios compare"),
    ("a - b in the corner", "The parts of a square"),  # maths that can't be worked out further
    ("1/(2-2) corners", "The parts of a square"),
    ("1/(2-2) = 3 corners", "The parts of a square"),
    ("times and corners", "The parts of a square"),
    ("why is the middle product twice", "main idea"),
    ("what is this page about", "belongs to Squares. It covers: Corners; Shapes. The parts"),
    ("give me an example", "(x + 5)^{2}"),
])
def test_words_are_answered_from_the_lesson(answer, text, words):
    assert words in shown(answer(text))


def test_i_do_not_understand_this(answer):
    again = answer("I don't understand this", sentence=1)
    assert "A gnomon is an odd shape." in shown(again) and "main idea" in said(again)
    assert "gnomon" not in said(answer("I don't understand this"))
    assert "main idea" not in said(answer("help", sentence=1, typical=None))


def test_says_so_when_it_does_not_know(answer):
    for reply in (answer("who won the cricket match"), answer("cricket", typical=None), answer("help", 1, 9, 0, None)):
        assert "couldn't find" in said(reply) and not reply.understood and len(reply.choices) == 3
    assert said(answer("what is this page about", 1, 9)) == "This page belongs to Ratios."
