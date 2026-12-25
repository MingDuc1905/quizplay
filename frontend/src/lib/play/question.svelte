<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import type { Question } from '$lib/quiz_types';
	import { QuizQuestionType } from '$lib/quiz_types';
	import { socket } from '$lib/socket';
	import Spinner from '../Spinner.svelte';
	import { getLocalization } from '$lib/i18n';
	import { kahoot_icons } from './kahoot_mode_assets/kahoot_icons';
	import CircularTimer from '$lib/play/circular_progress.svelte';
	import { flip } from 'svelte/animate';
	import BrownButton from '$lib/components/buttons/brown.svelte';

	const { t } = getLocalization();

	export let question: Question;
	export let game_mode;
	export let question_index: string | number;
	export let solution;

	$: console.log(question_index, question, 'hi!');

	console.log(question);
	if (question.type === undefined) {
		question.type = QuizQuestionType.ABCD;
	} else {
		question.type = QuizQuestionType[question.type];
	}

	/*	if (typeof question_index === 'string') {
			question_index = parseInt(question_index);
		} else {
			throw new Error('question_index must be a string or number');
		}*/

	let timer_res = question.time;
	let selected_answer: string;
	let game_paused = false;

	// Stop the timer if the question is answered
	const timer = (time: string) => {
		let seconds = Number(time);
		let timer_interval = setInterval(() => {
			if (timer_res === '0') {
				clearInterval(timer_interval);
				return;
			} else if (game_paused) {
				return;
			} else {
				seconds--;
			}

			timer_res = seconds.toString();
		}, 1000);
	};
	socket.on('everyone_answered', (_) => {
		timer_res = '0';
	});
	socket.on('game_paused', () => {
		game_paused = true;
	});
	socket.on('game_resumed', () => {
		game_paused = false;
	});

	timer(question.time);

	$: {
		if (solution !== undefined) {
			timer_res = '0';
		}
	}

	const selectAnswer = (answer: string) => {
		selected_answer = answer;
		//timer_res = '0';
		socket.emit('submit_answer', {
			question_index: question_index,
			answer: answer
		});
	};

	const select_complex_answer = (data) => {
		selected_answer = 'a';
		const new_array = [];
		for (let i = 0; i < data.length; i++) {
			new_array.push({ answer: data[i].answer });
		}
		socket.emit('submit_answer', {
			question_index: question_index,
			answer: 'a',
			complex_answer: new_array
		});
	};

	let text_input = '';

	let match_rights = [];
	let match_selected_left: number | null = null;
	let match_pairs: Record<number, string> = {};
	if (question.type === QuizQuestionType.MATCH_PAIRS) {
		match_rights = question.answers.map((a) => a.right);
	}
	const pick_left = (i: number) => {
		if (match_pairs[i] !== undefined || selected_answer !== undefined) return;
		match_selected_left = i;
	};
	const pick_right = (right: string) => {
		if (
			match_selected_left === null ||
			Object.values(match_pairs).includes(right) ||
			selected_answer !== undefined
		)
			return;
		match_pairs[match_selected_left] = right;
		match_selected_left = null;
		match_pairs = match_pairs;
	};
	const submit_match_pairs = () => {
		selected_answer = 'a';
		const complex_answer = question.answers.map((a, i) => ({
			left: a.left,
			answer: match_pairs[i]
		}));
		socket.emit('submit_answer', {
			question_index: question_index,
			answer: 'a',
			complex_answer: complex_answer
		});
	};
	$: all_matched =
		question.type === QuizQuestionType.MATCH_PAIRS &&
		Object.keys(match_pairs).length === question.answers.length;

	let anagram_input = '';
	const submit_anagram = () => {
		selectAnswer(anagram_input);
	};

	// Answers only ever store the plain word (AnagramEditorPart.svelte saves
	// {answer, case_sensitive}, nothing else) - there's no stored "scrambled"
	// field, so it has to be scrambled here, once, not recomputed on every
	// reactive re-render (that would re-shuffle the letters as the player types).
	const shuffle_letters = (word: string): string => {
		// A shuffle that happens to equal the original word gives the answer
		// away for free - retry a few times (skipped for an all-identical-
		// letter word like "AAAA", which can never shuffle to anything else).
		const all_same = [...word].every((c) => c === word[0]);
		for (let attempt = 0; attempt < 10; attempt++) {
			const letters = word.split('');
			for (let i = letters.length - 1; i > 0; i--) {
				const j = Math.floor(Math.random() * (i + 1));
				[letters[i], letters[j]] = [letters[j], letters[i]];
			}
			const shuffled = letters.join('');
			if (all_same || shuffled !== word) return shuffled;
		}
		return word;
	};
	let anagram_scrambled = '';
	if (question.type === QuizQuestionType.ANAGRAM) {
		// The live game's set_question_number event already carries a
		// server-scrambled answers[0].scrambled (socket_server/__init__.py) -
		// only compute one here as a fallback for a path that doesn't go
		// through that event (e.g. a host/editor preview of the question).
		anagram_scrambled = question.answers[0].scrambled ?? shuffle_letters(question.answers[0].answer);
	}

	let fill_blank_inputs: string[] = [];
	if (question.type === QuizQuestionType.FILL_BLANK) {
		fill_blank_inputs = question.answers.map(() => '');
	}
	$: fill_blanks_complete =
		question.type === QuizQuestionType.FILL_BLANK &&
		fill_blank_inputs.every((v) => v.trim() !== '');
	const submit_fill_blank = () => {
		selected_answer = 'a';
		const complex_answer = fill_blank_inputs.map((answer) => ({ answer }));
		socket.emit('submit_answer', {
			question_index: question_index,
			answer: 'a',
			complex_answer: complex_answer
		});
	};

	// --- Wordsearch ---
	const WS_SIZE = 10;
	let ws_grid: string[][] = [];
	let ws_found: string[] = [];
	let ws_selecting = false;
	let ws_selection: Array<{ r: number; c: number }> = [];

	const ws_build_grid = (words: string[]) => {
		const size = WS_SIZE;
		const grid: (string | null)[][] = Array.from({ length: size }, () =>
			Array.from({ length: size }, () => null)
		);
		const directions = [
			[0, 1],
			[1, 0],
			[1, 1],
			[-1, 1]
		];
		for (const rawWord of words) {
			const word = rawWord.toUpperCase().replace(/[^A-Z]/g, '');
			if (!word) continue;
			let placed = false;
			for (let attempt = 0; attempt < 100 && !placed; attempt++) {
				const [dr, dc] = directions[Math.floor(Math.random() * directions.length)];
				const startR = Math.floor(Math.random() * size);
				const startC = Math.floor(Math.random() * size);
				const endR = startR + dr * (word.length - 1);
				const endC = startC + dc * (word.length - 1);
				if (endR < 0 || endR >= size || endC < 0 || endC >= size) continue;
				let fits = true;
				for (let i = 0; i < word.length; i++) {
					const r = startR + dr * i;
					const c = startC + dc * i;
					const existing = grid[r][c];
					if (existing !== null && existing !== word[i]) {
						fits = false;
						break;
					}
				}
				if (!fits) continue;
				for (let i = 0; i < word.length; i++) {
					const r = startR + dr * i;
					const c = startC + dc * i;
					grid[r][c] = word[i];
				}
				placed = true;
			}
		}
		const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
		return grid.map((row) =>
			row.map((cell) => cell ?? alphabet[Math.floor(Math.random() * alphabet.length)])
		);
	};

	if (question.type === QuizQuestionType.WORDSEARCH) {
		ws_grid = ws_build_grid(question.answers.map((a) => a.word));
	}

	const ws_cell_key = (r: number, c: number) => `${r}-${c}`;
	const ws_is_selected = (r: number, c: number) =>
		ws_selection.some((p) => p.r === r && p.c === c);

	const ws_start_selection = (r: number, c: number) => {
		if (selected_answer !== undefined) return;
		ws_selecting = true;
		ws_selection = [{ r, c }];
	};
	const ws_extend_selection = (r: number, c: number) => {
		if (!ws_selecting) return;
		ws_selection = [...ws_selection, { r, c }];
	};
	const ws_end_selection = () => {
		if (!ws_selecting) return;
		ws_selecting = false;
		const word = ws_selection.map((p) => ws_grid[p.r][p.c]).join('');
		const reversed = [...word].reverse().join('');
		const target = question.answers
			.map((a) => a.word.toUpperCase())
			.find((w) => w === word || w === reversed);
		if (target && !ws_found.includes(target)) {
			ws_found = [...ws_found, target];
		}
		ws_selection = [];
	};
	$: ws_all_found =
		question.type === QuizQuestionType.WORDSEARCH &&
		ws_found.length === question.answers.length;
	const submit_wordsearch = () => {
		selected_answer = 'a';
		const complex_answer = ws_found.map((answer) => ({ answer }));
		socket.emit('submit_answer', {
			question_index: question_index,
			answer: 'a',
			complex_answer: complex_answer
		});
	};

	let slider_value = [0];
	if (question.type === QuizQuestionType.RANGE) {
		slider_value[0] = (question.answers.max - question.answers.min) / 2 + question.answers.min;
	}
	const set_answer_if_not_set_range = (time) => {
		if (question.type !== QuizQuestionType.RANGE) {
			return;
		}
		if (selected_answer === undefined && time === '0') {
			selected_answer = `${slider_value[0]}`;
			selectAnswer(selected_answer);
		}
	};

	if (question.type === QuizQuestionType.ORDER) {
		for (let i = 0; i < question.answers.length; i++) {
			question.answers[i] = { ...question.answers[i], id: i };
		}
	}

	const swapArrayElements = (arr, a: number, b: number) => {
		let _arr = [...arr];
		let temp = _arr[a];
		_arr[a] = _arr[b];
		_arr[b] = temp;
		return _arr;
	};
	$: set_answer_if_not_set_range(timer_res);
	let circular_prgoress = 0;
	$: {
		try {
			circular_prgoress = 1 - ((100 / question.time) * parseInt(timer_res)) / 100;
		} catch {
			circular_prgoress = 0;
		}
	}

	const get_div_height = (): string => {
		if (game_mode === 'normal') {
			if (question.image) {
				return '66.666667';
			} else {
				return '83.333333';
			}
		} else {
			return '100';
		}
	};
	$: console.log(slider_value, 'values');
</script>

<div class="h-screen w-screen">
	{#if game_paused}
		<div class="fixed inset-0 z-40 flex items-center justify-center bg-black bg-opacity-60">
			<p class="text-white text-3xl font-bold px-6 py-3 rounded-lg bg-black bg-opacity-40">
				{$t('play_page.paused')}
			</p>
		</div>
	{/if}
	{#if game_mode === 'normal'}
		<div
			class="flex flex-col justify-start w-screen"
			style="height: {question.image ? '33.333333' : '16.666667'}%"
		>
			<h1 class="text-3xl text-center text-black dark:text-white mt-2">
				{@html question.question}
			</h1>
			{#if question.image !== null && game_mode !== 'kahoot'}
				<div class="max-h-full">
					<img
						src={question.image}
						class="object-cover mx-auto mb-8 max-h-[90%]"
						alt="Content for Question"
					/>
				</div>
			{/if}
		</div>
	{/if}
	{#if timer_res !== '0'}
		{#if question.type === QuizQuestionType.ABCD || question.type === QuizQuestionType.VOTING}
			<div class="w-full relative" style="height: {get_div_height()}%">
				<div
					class="absolute top-0 bottom-0 left-0 right-0 m-auto rounded-full h-fit w-fit border-2 border-black shadow-2xl z-50"
				>
					<CircularTimer
						bind:text={timer_res}
						bind:progress={circular_prgoress}
						color="#ef4444"
					/>
				</div>

				<div class="grid grid-rows-2 grid-flow-col auto-cols-auto gap-2 w-full p-4 h-full">
					{#each question.answers as answer, i}
						<button
							class="rounded-lg h-full flex align-middle justify-center disabled:opacity-60 p-3"
							style="background-color: {answer.color ?? '#B07156'}"
							disabled={selected_answer !== undefined}
							on:click={() => selectAnswer(answer.answer)}
						>
							{#if game_mode === 'kahoot'}
								<img
									class="w-10 inline-block m-auto"
									alt="Icon"
									src={kahoot_icons[i]}
								/>
							{:else}
								<p class="m-auto">{answer.answer}</p>
							{/if}
						</button>
					{/each}
				</div>
			</div>
		{:else if question.type === QuizQuestionType.RANGE}
			{#await import('svelte-range-slider-pips')}
				<Spinner />
			{:then c}
				<div class:pointer-events-none={selected_answer !== undefined} class="mt-14">
					<svelte:component
						this={c.default}
						bind:values={slider_value}
						bind:min={question.answers.min}
						bind:max={question.answers.max}
						id="pips-slider"
						pips
						float
						all="label"
					/>
				</div>
				<div class="flex justify-center">
					<div class="w-1/2">
						<BrownButton
							disabled={selected_answer !== undefined}
							on:click={() => selectAnswer(slider_value[0])}
							>{$t('words.submit')}
						</BrownButton>
					</div>
				</div>
			{/await}
		{:else if question.type === QuizQuestionType.TEXT}
			<div class="flex justify-center">
				<p class="text-black dark:text-white">Enter your answer</p>
			</div>
			<div class="flex justify-center m-2">
				<input
					type="text"
					bind:value={text_input}
					disabled={selected_answer}
					class="bg-gray-50 focus:ring text-gray-900 rounded-lg focus:ring-blue-500 block w-full p-2 dark:bg-gray-700 dark:text-white dark:focus:ring-blue-500 outline-none transition text-center disabled:opacity-50 disabled:cursor-not-allowed"
				/>
			</div>

			<div class="flex justify-center mt-2">
				<div class="w-1/3">
					<BrownButton
						type="button"
						disabled={selected_answer}
						on:click={() => {
							selectAnswer(text_input);
						}}
					>
						{$t('words.submit')}
					</BrownButton>
				</div>
			</div>
		{:else if question.type === QuizQuestionType.ORDER}
			<!--			{#if solution === undefined}
							<Spinner />
						{:else}-->
			<div class="flex flex-col w-full h-full gap-4 px-4 py-6">
				{#each question.answers as answer, i (answer.id)}
					<div
						class="w-full h-fit flex-row rounded-lg p-2 align-middle"
						animate:flip={{ duration: 100 }}
						style="background-color: {answer.color ?? '#b07156'}"
					>
						<button
							on:click={() => {
								question.answers = swapArrayElements(question.answers, i, i - 1);
							}}
							class="disabled:opacity-50 transition shadow-lg bg-black bg-opacity-30 w-full flex justify-center rounded-lg p-2 hover:bg-opacity-20 transition"
							type="button"
							disabled={i === 0 || selected_answer}
						>
							<svg
								class="w-8 h-8"
								stroke-width="2"
								viewBox="0 0 24 24"
								fill="none"
								xmlns="http://www.w3.org/2000/svg"
								color="currentColor"
							>
								<path
									d="M12 22a2 2 0 110-4 2 2 0 010 4zM12 15V2m0 0l3 3m-3-3L9 5"
									stroke="currentColor"
									stroke-width="2"
									stroke-linecap="round"
									stroke-linejoin="round"
								/>
							</svg>
						</button>
						<p class="w-full text-center p-2 text-2xl">{answer.answer}</p>

						<button
							on:click={() => {
								question.answers = swapArrayElements(question.answers, i, i + 1);
							}}
							class="disabled:opacity-50 transition shadow-lg bg-black bg-opacity-30 w-full flex justify-center rounded-lg p-2 hover:bg-opacity-20 transition"
							type="button"
							disabled={i === question.answers.length - 1 || selected_answer}
						>
							<svg
								class="w-8 h-8"
								stroke-width="2"
								viewBox="0 0 24 24"
								fill="none"
								xmlns="http://www.w3.org/2000/svg"
								color="currentColor"
							>
								<path
									d="M12 6a2 2 0 110-4 2 2 0 010 4zM12 9v13m0 0l3-3m-3 3l-3-3"
									stroke="currentColor"
									stroke-width="2"
									stroke-linecap="round"
									stroke-linejoin="round"
								/>
							</svg>
						</button>
					</div>
				{/each}
				<div class="w-full mt-2">
					<BrownButton
						type="button"
						disabled={selected_answer}
						on:click={() => {
							select_complex_answer(question.answers);
						}}>{$t('words.submit')}</BrownButton
					>
				</div>
			</div>
			<!--{/if}-->
		{:else if question.type === QuizQuestionType.MATCH_PAIRS}
			<div class="flex flex-col w-full h-full gap-4 px-4 py-6">
				<p class="text-center text-black dark:text-white">
					Tap a left item, then its matching right item
				</p>
				<div class="grid grid-cols-2 gap-4 w-full">
					<div class="flex flex-col gap-2">
						{#each question.answers as pair, i}
							<button
								type="button"
								class="rounded-lg p-3 text-center transition disabled:opacity-50"
								style="background-color: #b07156"
								class:ring-4={match_selected_left === i}
								class:ring-yellow-400={match_selected_left === i}
								class:opacity-40={match_pairs[i] !== undefined}
								disabled={match_pairs[i] !== undefined || selected_answer !== undefined}
								on:click={() => pick_left(i)}
							>
								{pair.left}
							</button>
						{/each}
					</div>
					<div class="flex flex-col gap-2">
						{#each match_rights as right}
							<button
								type="button"
								class="rounded-lg p-3 text-center transition disabled:opacity-50"
								style="background-color: #6c5ce7"
								class:opacity-40={Object.values(match_pairs).includes(right)}
								disabled={Object.values(match_pairs).includes(right) ||
									selected_answer !== undefined}
								on:click={() => pick_right(right)}
							>
								{right}
							</button>
						{/each}
					</div>
				</div>
				<div class="w-full mt-2">
					<BrownButton
						type="button"
						disabled={!all_matched || selected_answer !== undefined}
						on:click={submit_match_pairs}>{$t('words.submit')}</BrownButton
					>
				</div>
			</div>
		{:else if question.type === QuizQuestionType.ANAGRAM}
			<div class="flex flex-col w-full h-full gap-6 px-4 py-6 items-center">
				<div class="flex gap-2 flex-wrap justify-center">
					{#each anagram_scrambled.split('') as letter}
						<span
							class="w-10 h-10 flex items-center justify-center rounded-lg text-xl font-bold uppercase"
							style="background-color: #6c5ce7; color: white"
						>
							{letter}
						</span>
					{/each}
				</div>
				<input
					type="text"
					bind:value={anagram_input}
					disabled={selected_answer !== undefined}
					class="bg-gray-50 focus:ring text-gray-900 rounded-lg focus:ring-blue-500 block w-2/3 p-2 dark:bg-gray-700 dark:text-white outline-none transition text-center disabled:opacity-50"
					placeholder="Type the unscrambled word"
				/>
				<div class="w-1/3">
					<BrownButton
						type="button"
						disabled={selected_answer !== undefined || anagram_input.trim() === ''}
						on:click={submit_anagram}>{$t('words.submit')}</BrownButton
					>
				</div>
			</div>
		{:else if question.type === QuizQuestionType.FILL_BLANK}
			<div class="flex flex-col w-full h-full gap-4 px-4 py-6 items-center">
				{#each question.answers as _, i}
					<input
						type="text"
						bind:value={fill_blank_inputs[i]}
						disabled={selected_answer !== undefined}
						class="bg-gray-50 focus:ring text-gray-900 rounded-lg focus:ring-blue-500 block w-2/3 p-2 dark:bg-gray-700 dark:text-white outline-none transition text-center disabled:opacity-50"
						placeholder="Blank {i + 1}"
					/>
				{/each}
				<div class="w-1/3">
					<BrownButton
						type="button"
						disabled={selected_answer !== undefined || !fill_blanks_complete}
						on:click={submit_fill_blank}>{$t('words.submit')}</BrownButton
					>
				</div>
			</div>
		{:else if question.type === QuizQuestionType.WORDSEARCH}
			<div class="flex flex-col w-full h-full gap-4 px-4 py-6 items-center">
				<div class="flex flex-wrap gap-2 justify-center">
					{#each question.answers as a}
						<span
							class="px-2 py-1 rounded-lg text-sm text-black"
							class:bg-green-500={ws_found.includes(a.word.toUpperCase())}
							class:bg-gray-300={!ws_found.includes(a.word.toUpperCase())}
						>
							{a.word}
						</span>
					{/each}
				</div>
				<div
					class="grid gap-0.5 select-none"
					style="grid-template-columns: repeat({ws_grid.length}, minmax(0, 1fr)); max-width: 420px"
					on:mouseup={ws_end_selection}
					on:touchend={ws_end_selection}
				>
					{#each ws_grid as row, r}
						{#each row as letter, c}
							<button
								type="button"
								class="w-9 h-9 flex items-center justify-center text-sm font-bold rounded disabled:opacity-100"
								class:bg-yellow-400={ws_is_selected(r, c)}
								class:bg-gray-200={!ws_is_selected(r, c)}
								disabled={selected_answer !== undefined}
								on:mousedown={() => ws_start_selection(r, c)}
								on:mouseenter={() => ws_extend_selection(r, c)}
							>
								{letter}
							</button>
						{/each}
					{/each}
				</div>
				<div class="w-1/3">
					<BrownButton
						type="button"
						disabled={selected_answer !== undefined || !ws_all_found}
						on:click={submit_wordsearch}>{$t('words.submit')}</BrownButton
					>
				</div>
			</div>
		{/if}
	{:else}
		<!-- Time's up (or the host revealed solutions early) - every question
		type lands here, even ones with no dedicated reveal view below, so the
		player's screen is never just blank while they wait for the host to
		move on. -->
		<div class="flex flex-col items-center justify-center h-full gap-3 px-6 text-center">
			{#if question.type === QuizQuestionType.ABCD}
				{#if solution === undefined}
					<Spinner />
				{:else}
					<div class="grid grid-cols-2 gap-2 w-full p-4">
						{#each solution.answers as answer}
							<button
								class="text-3xl rounded-lg h-fit flex align-middle justify-center p-3"
								class:bg-green-600={answer.right}
								class:bg-red-500={!answer.right}
								disabled
								class:opacity-30={answer.answer !== selected_answer}
								>{answer.answer}</button
							>
						{/each}
					</div>
				{/if}
			{:else if question.type === QuizQuestionType.RANGE}
				{#if solution === undefined}
					<Spinner />
				{:else}
					<p class="text-center">
						Every number between {solution.answers.min_correct} and {solution.answers
							.max_correct} was correct. You got {selected_answer}, so you have been
						{#if solution.answers.min_correct <= parseInt(selected_answer) && parseInt(selected_answer) <= solution.answers.max_correct}
							correct
						{:else}
							wrong.
						{/if}
					</p>
				{/if}
			{:else}
				<p class="text-2xl">{$t('play_page.time_up')}</p>
				<p class="text-gray-500">{$t('play_page.waiting_for_results')}</p>
				{#if selected_answer !== undefined}
					<p class="text-sm text-gray-400">
						{$t('play_page.you_answered')}
						{#if question.type === QuizQuestionType.TEXT}
							{text_input}
						{:else if question.type === QuizQuestionType.ANAGRAM}
							{anagram_input}
						{/if}
					</p>
				{:else}
					<p class="text-sm text-gray-400">{$t('play_page.no_answer_submitted')}</p>
				{/if}
			{/if}
		</div>
	{/if}
</div>
