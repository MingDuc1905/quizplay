#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Pure answer-grading functions for the question types added on top of
upstream ClassQuiz. Kept separate from classquiz.socket_server so they can be
unit tested without a live socket/Redis/DB connection."""
from classquiz.db.models import MatchPairAnswer, TextQuizAnswer, WordSearchAnswer


def grade_match_pairs(question_answers: list[MatchPairAnswer], submitted_pairs: list[dict]) -> bool:
    """submitted_pairs: list of {"left": str, "answer": str}."""
    correct_pairs = {pair.left: pair.right for pair in question_answers}
    submitted = {pair["left"]: pair["answer"] for pair in submitted_pairs}
    return correct_pairs == submitted


def grade_anagram(correct_word: TextQuizAnswer, submitted_answer: str) -> bool:
    if correct_word.case_sensitive:
        return submitted_answer == correct_word.answer
    return submitted_answer.lower() == correct_word.answer.lower()


def grade_fill_blank(blanks: list[TextQuizAnswer], submitted_blanks: list[dict]) -> bool:
    """submitted_blanks: list of {"answer": str}, in blank order."""
    if len(submitted_blanks) != len(blanks):
        return False
    return all(
        (submitted_blanks[i]["answer"] == blanks[i].answer)
        if blanks[i].case_sensitive
        else (submitted_blanks[i]["answer"].lower() == blanks[i].answer.lower())
        for i in range(len(blanks))
    )


def grade_wordsearch(required_words: list[WordSearchAnswer], submitted_words: list[dict]) -> bool:
    """submitted_words: list of {"answer": str} found words."""
    required = {w.word.lower() for w in required_words}
    found = {a["answer"].lower() for a in submitted_words}
    return required.issubset(found)
