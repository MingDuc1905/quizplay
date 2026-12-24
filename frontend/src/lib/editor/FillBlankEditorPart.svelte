<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import { fade } from 'svelte/transition';
	import type { EditorData, TextQuizAnswer } from '$lib/quiz_types';
	import { reach } from 'yup';
	import { FillBlankQuestionSchema } from '$lib/yupSchemas';

	export let selected_question: number;
	export let data: EditorData;

	if (!Array.isArray(data.questions[selected_question].answers)) {
		data.questions[selected_question].answers = [{ answer: '', case_sensitive: false }];
	}

	const get_empty_blank = (): TextQuizAnswer => {
		return { answer: '', case_sensitive: false };
	};
</script>

<div class="flex flex-col gap-4 w-full px-10">
	<p class="text-sm text-gray-500 text-center">
		Write the question text with blanks as "___", then fill the correct answer for each blank
		below, in order
	</p>
	{#if Array.isArray(data.questions[selected_question].answers)}
		{#each data.questions[selected_question].answers as blank, index}
			<div
				out:fade|local={{ duration: 150 }}
				class="p-4 rounded-lg flex items-center gap-4 w-full transition relative bg-gray-300 dark:bg-gray-500"
				class:bg-yellow-500={!reach(FillBlankQuestionSchema, '').isValidSync([blank])}
			>
				<button
					class="rounded-full absolute -top-2 -right-2 opacity-70 hover:opacity-100 transition"
					type="button"
					on:click={() => {
						data.questions[selected_question].answers.splice(index, 1);
						data.questions[selected_question].answers =
							data.questions[selected_question].answers;
					}}
				>
					<svg
						class="w-6 h-6 bg-red-500 rounded-full"
						fill="none"
						stroke="currentColor"
						viewBox="0 0 24 24"
						xmlns="http://www.w3.org/2000/svg"
					>
						<path
							stroke-linecap="round"
							stroke-linejoin="round"
							stroke-width="2"
							d="M10 14l2-2m0 0l2-2m-2 2l-2-2m2 2l2 2m7-2a9 9 0 11-18 0 9 9 0 0118 0z"
						/>
					</svg>
				</button>
				<span class="font-bold">Blank {index + 1}:</span>
				<input
					bind:value={blank.answer}
					type="text"
					class="border-b-2 border-dotted w-1/2 text-center rounded-lg bg-transparent"
					placeholder="Correct answer..."
				/>
			</div>
		{/each}
	{/if}
	{#if data.questions[selected_question].answers.length < 10}
		<button
			class="p-4 rounded-lg bg-transparent border-gray-500 border-2 hover:bg-gray-300 transition dark:hover:bg-gray-600"
			type="button"
			in:fade|local={{ duration: 150 }}
			on:click={() => {
				data.questions[selected_question].answers = [
					...data.questions[selected_question].answers,
					{ ...get_empty_blank() }
				];
			}}
		>
			<span class="italic text-center">+ Add a blank</span>
		</button>
	{/if}
</div>
