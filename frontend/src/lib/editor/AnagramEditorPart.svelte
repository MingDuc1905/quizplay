<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import type { EditorData } from '$lib/quiz_types';
	import { reach } from 'yup';
	import { AnagramQuestionSchema } from '$lib/yupSchemas';

	export let selected_question: number;
	export let data: EditorData;

	if (!Array.isArray(data.questions[selected_question].answers) ||
		data.questions[selected_question].answers.length === 0) {
		data.questions[selected_question].answers = [{ answer: '', case_sensitive: false }];
	}
</script>

<div class="flex flex-col gap-4 w-full px-10 items-center">
	<p class="text-sm text-gray-500">Enter the word players will unscramble</p>
	<input
		bind:value={data.questions[selected_question].answers[0].answer}
		type="text"
		class="border-b-2 border-dotted w-2/3 text-center rounded-lg bg-transparent text-xl"
		class:bg-yellow-500={!reach(AnagramQuestionSchema, '').isValidSync(
			data.questions[selected_question].answers
		)}
		placeholder="e.g. QUIZPLAY"
	/>
</div>
