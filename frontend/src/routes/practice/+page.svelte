<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import { page } from '$app/stores';
	import type { QuizData } from '$lib/quiz_types';
	import Spinner from '$lib/Spinner.svelte';
	import TitleScreen from '$lib/practice/title_screen.svelte';
	import Question from '$lib/practice/question.svelte';

	let quiz: QuizData;
	let unique = {};

	let selected_question = -1;

	const get_quiz = async () => {
		// /get/{id} (not /get/public/{id}) also lets the quiz's own owner
		// practice it while it is still private - which is the normal case,
		// since a self-generated quiz defaults to private and most people
		// practicing it are testing themselves, not a public audience.
		const res = await fetch(`/api/v1/quiz/get/${$page.url.searchParams.get('quiz_id')}`);
		if (!res.ok) {
			throw res.status;
		}
		quiz = await res.json();
		return quiz;
	};
	const reload_q = () => {
		unique = {};
	};
</script>

<svelte:head>
	<title>QuizPlay - Practice</title>
</svelte:head>

{#await get_quiz()}
	<Spinner />
{:then q}
	<div class="h-full overflow-hidden">
		{#if selected_question === -1}
			<TitleScreen bind:data={quiz} />
		{:else}
			{#key unique}
				<Question bind:question={quiz.questions[selected_question]} />
			{/key}
		{/if}

		<div class="grid grid-cols-2 h-fit px-20 mt-6 absolute bottom-0 w-full pointer-events-none">
			<button
				class="flex justify-start transition-all disabled:opacity-60 w-fit h-fit pointer-events-auto"
				disabled={selected_question <= -1}
				on:click={() => {
					selected_question -= 1;
				}}
			>
				<svg
					class="w-16 h-16"
					fill="none"
					stroke="currentColor"
					viewBox="0 0 24 24"
					xmlns="http://www.w3.org/2000/svg"
				>
					<path
						stroke-linecap="round"
						stroke-linejoin="round"
						stroke-width="2"
						d="M15 19l-7-7 7-7"
					/>
				</svg>
			</button>
			<button
				class="flex justify-end transition-all disabled:opacity-60 w-fit h-fit justify-self-end pointer-events-auto"
				disabled={selected_question >= quiz.questions.length - 1}
				on:click={() => {
					reload_q();
					selected_question += 1;
				}}
			>
				<svg
					class="w-16 h-16"
					fill="none"
					stroke="currentColor"
					viewBox="0 0 24 24"
					xmlns="http://www.w3.org/2000/svg"
				>
					<path
						stroke-linecap="round"
						stroke-linejoin="round"
						stroke-width="2"
						d="M9 5l7 7-7 7"
					/>
				</svg>
			</button>
		</div>
	</div>
{:catch e}
	{#if e === 404 || e === 400}
		<h1 class="text-center text-5xl">Quiz not found!</h1>
	{:else}
		<h1 class="text-center text-5xl">unknown error!</h1>
	{/if}
{/await}
