#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Unit tests for classquiz.ai_generate's pure helper functions. These do not
call the Gemini API or touch the network."""
import pytest

from classquiz.ai_generate import (
    ALL_QUESTION_TYPES,
    build_prompt,
    _extract_json_array,
)


class TestBuildPrompt:
    def test_mix_prompt_mentions_all_types(self):
        prompt = build_prompt("some text", "university", 10, "MIX", has_document_images=False)
        for qtype in ALL_QUESTION_TYPES:
            assert qtype in prompt

    def test_single_type_prompt_only_requires_that_type(self):
        prompt = build_prompt("some text", "university", 5, "ANAGRAM", has_document_images=False)
        assert "ANAGRAM" in prompt
        assert "Every single question must be of type" in prompt

    def test_includes_study_material(self):
        prompt = build_prompt("Photosynthesis is cool", "easy", 3, "MIX", has_document_images=False)
        assert "Photosynthesis is cool" in prompt

    def test_rejects_unknown_type(self):
        with pytest.raises(KeyError):
            build_prompt("text", "easy", 3, "NOT_A_TYPE", has_document_images=False)


class TestExtractJsonArray:
    def test_plain_json_array(self):
        raw = '[{"question": "a"}, {"question": "b"}]'
        result = _extract_json_array(raw)
        assert len(result) == 2
        assert result[0]["question"] == "a"

    def test_json_wrapped_in_markdown_fences(self):
        raw = '```json\n[{"question": "a"}]\n```'
        result = _extract_json_array(raw)
        assert result == [{"question": "a"}]

    def test_json_with_surrounding_commentary(self):
        raw = 'Here is the quiz:\n[{"question": "a"}]\nHope that helps!'
        result = _extract_json_array(raw)
        assert result == [{"question": "a"}]

    def test_raises_when_no_array_found(self):
        with pytest.raises(ValueError):
            _extract_json_array("Sorry, I can't do that.")
