#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Unit tests for classquiz.grading: the pure answer-grading functions used
by the socket server for the question types added on top of upstream
ClassQuiz. No DB, Redis or socket connection is needed."""
from classquiz.db.models import MatchPairAnswer, TextQuizAnswer, WordSearchAnswer
from classquiz.grading import (
    grade_match_pairs,
    grade_anagram,
    grade_fill_blank,
    grade_wordsearch,
)


class TestGradeMatchPairs:
    def setup_method(self):
        self.answers = [
            MatchPairAnswer(left="France", right="Paris"),
            MatchPairAnswer(left="Japan", right="Tokyo"),
        ]

    def test_all_correct(self):
        submitted = [{"left": "France", "answer": "Paris"}, {"left": "Japan", "answer": "Tokyo"}]
        assert grade_match_pairs(self.answers, submitted) is True

    def test_one_wrong(self):
        submitted = [{"left": "France", "answer": "Tokyo"}, {"left": "Japan", "answer": "Paris"}]
        assert grade_match_pairs(self.answers, submitted) is False

    def test_incomplete_submission(self):
        submitted = [{"left": "France", "answer": "Paris"}]
        assert grade_match_pairs(self.answers, submitted) is False

    def test_order_does_not_matter(self):
        submitted = [{"left": "Japan", "answer": "Tokyo"}, {"left": "France", "answer": "Paris"}]
        assert grade_match_pairs(self.answers, submitted) is True


class TestGradeAnagram:
    def test_case_insensitive_match(self):
        word = TextQuizAnswer(answer="QUIZPLAY", case_sensitive=False)
        assert grade_anagram(word, "quizplay") is True
        assert grade_anagram(word, "QuizPlay") is True

    def test_case_sensitive_mismatch(self):
        word = TextQuizAnswer(answer="QUIZPLAY", case_sensitive=True)
        assert grade_anagram(word, "quizplay") is False
        assert grade_anagram(word, "QUIZPLAY") is True

    def test_wrong_word(self):
        word = TextQuizAnswer(answer="QUIZPLAY", case_sensitive=False)
        assert grade_anagram(word, "wordwall") is False


class TestGradeFillBlank:
    def setup_method(self):
        self.blanks = [
            TextQuizAnswer(answer="blue", case_sensitive=False),
            TextQuizAnswer(answer="green", case_sensitive=True),
        ]

    def test_all_blanks_correct(self):
        submitted = [{"answer": "Blue"}, {"answer": "green"}]
        assert grade_fill_blank(self.blanks, submitted) is True

    def test_case_sensitive_blank_fails(self):
        submitted = [{"answer": "blue"}, {"answer": "Green"}]
        assert grade_fill_blank(self.blanks, submitted) is False

    def test_wrong_blank_count(self):
        submitted = [{"answer": "blue"}]
        assert grade_fill_blank(self.blanks, submitted) is False


class TestGradeWordsearch:
    def setup_method(self):
        self.words = [WordSearchAnswer(word="CAT"), WordSearchAnswer(word="DOG")]

    def test_all_words_found(self):
        submitted = [{"answer": "cat"}, {"answer": "dog"}]
        assert grade_wordsearch(self.words, submitted) is True

    def test_missing_word(self):
        submitted = [{"answer": "cat"}]
        assert grade_wordsearch(self.words, submitted) is False

    def test_extra_words_still_pass(self):
        submitted = [{"answer": "cat"}, {"answer": "dog"}, {"answer": "bird"}]
        assert grade_wordsearch(self.words, submitted) is True
