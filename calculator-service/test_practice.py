"""
Focused tests for the Practice Mode generator + grader.

Run with:
    cd calculator-service
    pytest test_practice.py
"""
from src import practice


def test_generated_problems_grade_correct_across_grades():
    """A generated problem, answered with its own answer, always grades
    correct -- and the answer stays in the friendly range. Spot-checks one
    problem per grade at a couple of intensities."""
    for grade in range(practice.MIN_GRADE, practice.MAX_GRADE + 1):
        for level in (0, practice.MAX_INTENSITY):
            prob = practice.generate(grade, level)
            assert prob["grade"] == grade and prob["level"] == level
            assert practice._ANSWER_MIN <= prob["answer"] <= practice._ANSWER_MAX
            outcome = practice.grade(prob["expression"], prob["answer"])
            assert outcome["correct"] is True
            assert outcome["correct_answer"] == prob["answer"]


def test_grade_is_clamped():
    assert practice.generate(0)["grade"] == practice.MIN_GRADE
    assert practice.generate(99)["grade"] == practice.MAX_GRADE


def test_word_problems_appear_for_elementary_grades():
    assert any(practice.generate(3, 0)["prompt"] for _ in range(400))


def test_decimal_answers_supported():
    outcome = practice.grade("3.5 + 2.1", 5.6)
    assert outcome["correct"] is True and outcome["correct_answer"] == 5.6


def test_wrong_answer_is_marked_wrong():
    outcome = practice.grade("3 + 4 * 2", 14)   # ignored precedence
    assert outcome["correct"] is False and outcome["correct_answer"] == 11
