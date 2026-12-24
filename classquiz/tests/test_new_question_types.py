#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Unit tests for the question types added on top of upstream ClassQuiz:
MATCH_PAIRS, ANAGRAM, WORDSEARCH and FILL_BLANK. These only exercise the
pydantic models, so they need no database, Redis or network access."""
import pytest
from pydantic import ValidationError

from classquiz.db.models import QuizQuestion, QuizQuestionType


class TestMatchPairs:
    def test_valid_match_pairs_question(self):
        q = QuizQuestion(
            question="Match the capitals",
            time="30",
            type=QuizQuestionType.MATCH_PAIRS,
            answers=[
                {"left": "France", "right": "Paris"},
                {"left": "Japan", "right": "Tokyo"},
            ],
        )
        assert q.type == QuizQuestionType.MATCH_PAIRS
        assert len(q.answers) == 2

    def test_rejects_single_pair(self):
        with pytest.raises(ValidationError):
            QuizQuestion(
                question="Match this",
                time="30",
                type=QuizQuestionType.MATCH_PAIRS,
                answers=[{"left": "France", "right": "Paris"}],
            )

    def test_rejects_wrong_shape(self):
        with pytest.raises(ValidationError):
            QuizQuestion(
                question="Match this",
                time="30",
                type=QuizQuestionType.MATCH_PAIRS,
                answers=[{"answer": "Paris", "right": True}, {"answer": "Tokyo", "right": False}],
            )


class TestAnagram:
    def test_valid_anagram_question(self):
        q = QuizQuestion(
            question="Unscramble",
            time="30",
            type=QuizQuestionType.ANAGRAM,
            answers=[{"answer": "QUIZPLAY", "case_sensitive": False}],
        )
        assert q.answers[0].answer == "QUIZPLAY"

    def test_rejects_non_text_answer(self):
        with pytest.raises(ValidationError):
            QuizQuestion(
                question="Unscramble",
                time="30",
                type=QuizQuestionType.ANAGRAM,
                answers=[{"word": "QUIZPLAY"}],
            )


class TestWordsearch:
    def test_valid_wordsearch_question(self):
        q = QuizQuestion(
            question="Find these words",
            time="60",
            type=QuizQuestionType.WORDSEARCH,
            answers=[{"word": "CAT"}, {"word": "DOG"}],
        )
        assert len(q.answers) == 2

    def test_rejects_empty_word_list(self):
        with pytest.raises(ValidationError):
            QuizQuestion(
                question="Find these words",
                time="60",
                type=QuizQuestionType.WORDSEARCH,
                answers=[],
            )

    def test_rejects_wrong_shape(self):
        with pytest.raises(ValidationError):
            QuizQuestion(
                question="Find these words",
                time="60",
                type=QuizQuestionType.WORDSEARCH,
                answers=[{"answer": "CAT", "case_sensitive": False}],
            )


class TestFillBlank:
    def test_valid_fill_blank_question(self):
        q = QuizQuestion(
            question="The sky is ___",
            time="30",
            type=QuizQuestionType.FILL_BLANK,
            answers=[{"answer": "blue", "case_sensitive": False}],
        )
        assert q.answers[0].answer == "blue"

    def test_multiple_blanks(self):
        q = QuizQuestion(
            question="___ plus ___ is four",
            time="30",
            type=QuizQuestionType.FILL_BLANK,
            answers=[
                {"answer": "two", "case_sensitive": False},
                {"answer": "two", "case_sensitive": False},
            ],
        )
        assert len(q.answers) == 2
