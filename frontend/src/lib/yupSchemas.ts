/*
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/.
 */

import * as yup from 'yup';

export const ABCDQuestionSchema = yup
	.array()
	.of(
		yup.object({
			right: yup.boolean().required(),
			answer: yup.string().required('You need an answer')
		})
	)
	.min(2, 'You need at least 2 answers')
	.max(16, "You can't have more than 16 answers");

export const VotingQuestionSchema = yup
	.array()
	.of(
		yup.object({
			answer: yup.string().required('You need an answer'),
			image: yup.string().optional().nullable()
		})
	)
	.min(2, 'You need at least 2 answers')
	.max(16, "You can't have more than 16 answers");

export const MatchPairQuestionSchema = yup
	.array()
	.of(
		yup.object({
			left: yup.string().required('You need a left item'),
			right: yup.string().required('You need a right item')
		})
	)
	.min(2, 'You need at least 2 pairs')
	.max(8, "You can't have more than 8 pairs");

export const RangeQuestionSchema = yup.object({
	min: yup.number(),
	max: yup.number(),
	min_correct: yup.number(),
	max_correct: yup.number()
});

export const TextQuestionSchema = yup
	.array()
	.of(
		yup.object({
			case_sensitive: yup.boolean().required(),
			answer: yup.string().required('You need an answer')
		})
	)
	.min(1, 'You need at least 1 answer')
	.max(16, "You can't have more than 16 answers");

export const AnagramQuestionSchema = yup
	.array()
	.of(
		yup.object({
			case_sensitive: yup.boolean().required(),
			answer: yup.string().min(2, 'The word needs at least 2 letters').required('You need a word')
		})
	)
	.min(1, 'You need exactly one word')
	.max(1, 'You can only have one word per anagram question');

export const FillBlankQuestionSchema = yup
	.array()
	.of(
		yup.object({
			case_sensitive: yup.boolean().required(),
			answer: yup.string().required('You need an answer for each blank')
		})
	)
	.min(1, 'You need at least 1 blank')
	.max(10, "You can't have more than 10 blanks");

export const WordSearchQuestionSchema = yup
	.array()
	.of(
		yup.object({
			word: yup
				.string()
				.min(2, 'The word needs at least 2 letters')
				.required('You need a word')
		})
	)
	.min(1, 'You need at least 1 word')
	.max(10, "You can't have more than 10 words");

export const dataSchema = yup.object({
	public: yup.boolean().required(),
	type: yup.string(),
	title: yup
		.string()
		.required('A title is required')
		.min(3, 'The title has to be longer than 3 characters')
		.max(300, 'The title has to be shorter than 300 characters'),
	description: yup
		.string()
		.required('The description is required!')
		.min(3, 'The description has to be longer than 3 characters')
		.max(500, 'The description has to be shorter than 500 characters'),
	questions: yup
		.array()
		.of(
			yup.object({
				question: yup.string().required('A question-title is required').max(299),
				time: yup.number().required().positive('The time has to be positive'),
				image: yup
					.string()
					.nullable()
					.matches(
						/^(http(|s):\/\/.*(|:)\d*\/api\/v1\/storage\/download\/.{36}--.{36}|https:\/\/i\.imgur\.com\/.{7}.(jpg|png|gif))$|^$/,
						"The image-url isn't valid"
					)
					.lowercase(),
				answers: yup.lazy(function (v) {
						// eslint-disable-next-line @typescript-eslint/no-explicit-any
						const questionType = (this as any)?.parent?.type;
						if (questionType === 'ANAGRAM') {
							return AnagramQuestionSchema;
						} else if (questionType === 'FILL_BLANK') {
							return FillBlankQuestionSchema;
						} else if (questionType === 'TEXT') {
							return TextQuestionSchema;
						} else if (questionType === 'WORDSEARCH') {
							return WordSearchQuestionSchema;
						} else if (questionType === 'MATCH_PAIRS') {
							return MatchPairQuestionSchema;
						} else if (Array.isArray(v)) {
						if (typeof v[0].right === 'boolean') {
							console.log('ABCDQuestionSchema');
							return ABCDQuestionSchema;
						} else if (typeof v[0].case_sensitive === 'boolean') {
							console.log('TextQuestionSchema');
							return TextQuestionSchema;
						} else if (v[0].id !== undefined) {
							console.log('OrderQuestionSchema');
							return VotingQuestionSchema;
						} else if (v[0].left !== undefined && v[0].right !== undefined) {
							console.log('MatchPairQuestionSchema');
							return MatchPairQuestionSchema;
						} else if (v[0].word !== undefined) {
							console.log('WordSearchQuestionSchema');
							return WordSearchQuestionSchema;
						} else if (v[0].answer !== undefined) {
							console.log('VotingQuestionSchema');
							return VotingQuestionSchema;
						}
					} else if (typeof v === 'string' || v instanceof String) {
						console.log('StringQuestionSchema');
						return yup.string().required("The slide mustn't be empty").nullable();
					} else {
						console.log('RangeQuestionSchema');
						return RangeQuestionSchema;
					}
				})
			})
		)
		.min(1, 'You need at least one question')
		.max(50, "You can't have more than 32 questions")
});
