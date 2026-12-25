<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import { getLocalization } from '$lib/i18n';
	import CollapsSection from '$lib/collapsible.svelte';
	import { createTippy } from 'svelte-tippy';
	import ImportedOrNot from '$lib/view_quiz/imported_or_not.svelte';
	import { QuizQuestionType } from '$lib/quiz_types.js';
	import StartGamePopup from '$lib/dashboard/start_game.svelte';
	import { onMount } from 'svelte';
	import Spinner from '$lib/Spinner.svelte';
	import GrayButton from '$lib/components/buttons/gray.svelte';
	import BrownButton from '$lib/components/buttons/brown.svelte';

	let link_copied = false;
	const copy_share_link = async () => {
		await navigator.clipboard.writeText(window.location.href);
		link_copied = true;
	};

	const tippy = createTippy({
		arrow: true,
		animation: 'perspective-subtle',
		placement: 'right'
	});

	let start_game = null;

	const close_start_game_if_esc_is_pressed = (key: KeyboardEvent) => {
		if (key.code === 'Escape') {
			start_game = null;
		}
	};
	onMount(() => {
		document.body.addEventListener('keydown', close_start_game_if_esc_is_pressed);
	});

	const { t } = getLocalization();
	export let data;
	let { quiz, logged_in }: { quiz: QuizData; logged_in: boolean } = data;

	interface Question {
		time: string;
		question: string;
		image?: string;
		answers: Answer[];
	}

	interface Answer {
		right: boolean;
		answer: string;
	}

	interface QuizData {
		id: string;
		public: boolean;
		title: string;
		description: string;
		created_at: string;
		updated_at: string;
		user_id: string;
		imported_from_kahoot?: boolean;
		questions: Question[];
		kahoot_id?: string;
	}
</script>

<svelte:head>
	<title>QuizPlay - View {quiz.title}</title>
</svelte:head>

<div class="w-full min-h-screen pt-8 pb-16 px-4">
	<div class="max-w-2xl mx-auto bg-white dark:bg-gray-700 rounded-xl shadow-lg p-6 sm:p-10 mb-8">
		<h1 class="marck-script text-4xl sm:text-5xl text-[#1f4d2e] dark:text-[#8dc63f] text-center mb-2">
			{@html quiz.title}
		</h1>
		{#if quiz.description}
			<div class="text-center text-gray-600 dark:text-gray-300">
				<p>{@html quiz.description}</p>
			</div>
		{/if}
		<p class="text-center text-sm text-gray-500 mt-2">
			{$t('view_page.made_by')}
			<a href="/user/{quiz.user_id.id}" class="underline">@{quiz.user_id.username}</a>
		</p>
		{#if quiz.cover_image}
			<div class="flex justify-center align-middle items-center">
				<div class="h-[15vh] m-auto w-auto my-3">
					<img
						class="max-h-full max-w-full block rounded-lg"
						src={quiz.cover_image}
						alt="Not provided"
					/>
				</div>
			</div>
		{/if}
		<div class="text-center text-sm pt-1 mb-4">
			<ImportedOrNot imported={quiz.imported_from_kahoot} />
		</div>

		<div class="flex flex-col gap-2 max-w-xs mx-auto">
			{#if logged_in}
				<BrownButton
					on:click={() => {
						start_game = quiz.id;
					}}
				>
					{$t('words.start')}
				</BrownButton>
			{:else}
				<div use:tippy={{ content: $t('view_page.login_to_start') }}>
					<BrownButton disabled={true}>
						{$t('words.start')}
					</BrownButton>
				</div>
			{/if}
			<GrayButton on:click={copy_share_link}>
				{link_copied ? $t('view_page.link_copied') : $t('view_page.copy_link')}
			</GrayButton>
			<GrayButton href="/practice?quiz_id={quiz.id}">
				{$t('words.practice')}
			</GrayButton>
			{#if quiz.imported_from_kahoot && quiz.kahoot_id}
				<GrayButton href="https://create.kahoot.it/details/{quiz.kahoot_id}" target="_blank">
					{$t('view_page.view_on_kahoot')}
				</GrayButton>
			{/if}
			{#if logged_in}
				<GrayButton flex={true} href="/api/v1/eximport/{quiz.id}">
					<svg
						class="w-5 h-5 inline-block"
						fill="none"
						stroke="currentColor"
						viewBox="0 0 24 24"
						xmlns="http://www.w3.org/2000/svg"
					>
						<path
							stroke-linecap="round"
							stroke-linejoin="round"
							stroke-width="2"
							d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"
						/>
					</svg>
					{$t('words.download')}
				</GrayButton>
			{:else}
				<div use:tippy={{ content: $t('view_page.login_to_download') }}>
					<GrayButton disabled={true} flex={true}>
						<svg
							class="w-5 h-5 inline-block"
							fill="none"
							stroke="currentColor"
							viewBox="0 0 24 24"
							xmlns="http://www.w3.org/2000/svg"
						>
							<path
								stroke-linecap="round"
								stroke-linejoin="round"
								stroke-width="2"
								d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"
							/>
						</svg>
						{$t('words.download')}
					</GrayButton>
				</div>
			{/if}
		</div>
		<div class="flex justify-center mt-4">
			<a
				href="mailto:report@mawoka.eu?subject=Report quiz {quiz.id}"
				class="text-sm underline text-gray-500"
			>
				{$t('words.report')}
			</a>
		</div>
	</div>

	{#each quiz.questions as question, index_question}
		<div class="px-4 py-1">
			<CollapsSection headerText={question.question}>
				<div class="grid grid-cols-1 gap-2 rounded-b-lg bg-white dark:bg-gray-700 -mt-1">
					<h3 class="text-3xl m-1 text-center">
						{index_question + 1}: {@html question.question}
					</h3>

					<!--					<label class='m-1 flex flex-row gap-2 w-3/5'>-->

					<!--					</label>-->
					{#if question.image}
						<span>
							<img class="pl-8" src={question.image} alt="Not provided" />
						</span>
					{/if}
					<p
						class="m-1 flex flex-row gap-2 flex-nowrap whitespace-nowrap w-full justify-center"
					>
						<svg
							class="w-8 h-8 inline-block"
							fill="none"
							stroke="currentColor"
							viewBox="0 0 24 24"
							xmlns="http://www.w3.org/2000/svg"
						>
							<path
								stroke-linecap="round"
								stroke-linejoin="round"
								stroke-width="2"
								d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"
							/>
						</svg>
						<span class="text-lg">{question.time}s</span>
					</p>
					{#if question.type === QuizQuestionType.ABCD || question.type === undefined}
						<div class="grid grid-cols-2 gap-4 m-4 p-6">
							{#each question.answers as answer, index_answer}
								<div
									class="p-1 rounded-lg py-4"
									class:bg-green-500={answer.right}
									class:bg-red-500={!answer.right}
								>
									<h4 class="text-center">
										{quiz.questions[index_question].answers[index_answer]
											.answer}
									</h4>
								</div>
							{/each}
						</div>
					{:else if question.type === QuizQuestionType.RANGE}
						<p class="m-1 text-center">
							All numbers between {question.answers.min_correct}
							and {question.answers.max_correct} are correct, where numbers between {question
								.answers.min} and {question.answers.max} can be selected.
						</p>
					{:else if question.type === QuizQuestionType.ORDER}
						<ul class="flex flex-col gap-4 m-4 p-6">
							{#each question.answers as answer}
								<li class="p-1 rounded-lg py-3 dark:bg-gray-500 bg-gray-300">
									<h4 class="text-center">
										{answer.answer}
									</h4>
								</li>
							{/each}
						</ul>
					{:else if question.type === QuizQuestionType.VOTING || question.type === QuizQuestionType.TEXT}
						<div class="grid grid-cols-2 gap-4 m-4 p-6">
							{#each question.answers as answer, index_answer}
								<div class="p-1 rounded-lg py-4 dark:bg-gray-500 bg-gray-300">
									<h4 class="text-center">
										{quiz.questions[index_question].answers[index_answer]
											.answer}
									</h4>
								</div>
							{/each}
						</div>
					{:else if question.type === QuizQuestionType.SLIDE}
						{#await import('$lib/play/admin/slide.svelte')}
							<Spinner my_20={false} />
						{:then c}
							<div class="max-h-[90%] max-w-[90%]">
								<svelte:component this={c.default} bind:question />
							</div>
						{/await}
					{:else if question.type === QuizQuestionType.MATCH_PAIRS}
						<ul class="flex flex-col gap-2 m-4 p-6">
							{#each question.answers as answer}
								<li
									class="p-1 rounded-lg py-3 dark:bg-gray-500 bg-gray-300 flex justify-center gap-4"
								>
									<span>{answer.left}</span>
									<span>&harr;</span>
									<span>{answer.right}</span>
								</li>
							{/each}
						</ul>
					{:else if question.type === QuizQuestionType.ANAGRAM || question.type === QuizQuestionType.FILL_BLANK}
						<div class="grid grid-cols-2 gap-4 m-4 p-6">
							{#each question.answers as answer}
								<div class="p-1 rounded-lg py-4 dark:bg-gray-500 bg-gray-300">
									<h4 class="text-center">{answer.answer}</h4>
								</div>
							{/each}
						</div>
					{:else if question.type === QuizQuestionType.WORDSEARCH}
						<ul class="flex flex-row flex-wrap gap-2 m-4 p-6 justify-center">
							{#each question.answers as answer}
								<li class="p-1 px-3 rounded-lg py-2 dark:bg-gray-500 bg-gray-300">
									{answer.word}
								</li>
							{/each}
						</ul>
					{/if}
				</div>
			</CollapsSection>
		</div>
	{/each}
</div>

{#if start_game !== null}
	<StartGamePopup bind:quiz_id={start_game} />
{/if}
