<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import type { OrderQuizAnswer, Question } from '$lib/quiz_types';
	import { QuizQuestionType } from '$lib/quiz_types';
	import { fly } from 'svelte/transition';
	import { getLocalization } from '$lib/i18n';
	import Spinner from '$lib/Spinner.svelte';
	import { flip } from 'svelte/animate';

	export let question: Question;

	const { t } = getLocalization();

	let selected_answer = undefined;
	let timer_res = question.time;
	let show_results = false;

	// Stop the timer if the question is answered
	const timer = (time: string) => {
		let seconds = Number(time);
		let timer_interval = setInterval(() => {
			if (timer_res === '0') {
				clearInterval(timer_interval);

				return;
			} else {
				seconds--;
			}

			timer_res = seconds.toString();
		}, 1000);
	};
	let slider_value = [0];
	if (question.type === QuizQuestionType.RANGE) {
		slider_value[0] = (question.answers.max - question.answers.min) / 2 + question.answers.min;
	}
	let slider_values = [question.answers.min_correct ?? 0, question.answers.max_correct ?? 0];

	let text_input;
	timer(question.time);

	function shuffleArray(a) {
		for (let i = a.length - 1; i > 0; i--) {
			const j = Math.floor(Math.random() * (i + 1));
			[a[i], a[j]] = [a[j], a[i]];
		}
		return a;
	}

	const swapArrayElements = (arr, a: number, b: number) => {
		let _arr = [...arr];
		let temp = _arr[a];
		_arr[a] = _arr[b];
		_arr[b] = temp;
		return _arr;
	};

	let original_order: OrderQuizAnswer[] = [];

	if (question.type === QuizQuestionType.ORDER) {
		for (let i = 0; i < question.answers.length; i++) {
			question.answers[i] = { answer: question.answers[i].answer, id: i };
		}
		original_order = [...question.answers];
		console.log(original_order);
		shuffleArray(question.answers);
	}

	let order_corrected = false;
	const select_complex_answer = () => {
		/*		const correct_order_ids = []
				for (const e of original_order) {
					correct_order_ids.push(e.id)
				}
				const user_set_ids = []
				for (const e of answer) {
					correct_order_ids.push(e.id)
				}*/
		question.answers = original_order;
		order_corrected = true;
		timer_res = '0';
	};

	function shuffleArrayCopy<T>(a: T[]): T[] {
		return shuffleArray([...a]);
	}

	// --- Match pairs ---
	let match_rights: string[] = [];
	let match_selected_left: number | null = null;
	let match_pairs: Record<number, string> = {};
	let match_is_correct = false;
	if (question.type === QuizQuestionType.MATCH_PAIRS) {
		match_rights = shuffleArrayCopy(question.answers.map((a) => a.right));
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
		match_is_correct = question.answers.every((a, i) => match_pairs[i] === a.right);
		timer_res = '0';
	};
	$: all_matched =
		question.type === QuizQuestionType.MATCH_PAIRS &&
		Object.keys(match_pairs).length === question.answers.length;

	// --- Anagram ---
	let anagram_input = '';
	let anagram_scrambled = '';
	const shuffle_letters = (word: string): string => {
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
	if (question.type === QuizQuestionType.ANAGRAM) {
		anagram_scrambled = shuffle_letters(question.answers[0].answer);
	}
	const submit_anagram = () => {
		selected_answer = anagram_input;
		timer_res = '0';
	};
	$: anagram_is_correct =
		question.type === QuizQuestionType.ANAGRAM &&
		selected_answer !== undefined &&
		(question.answers[0].case_sensitive
			? selected_answer === question.answers[0].answer
			: selected_answer.toLowerCase() === question.answers[0].answer.toLowerCase());

	// --- Fill in the blank ---
	let fill_blank_inputs: string[] = [];
	if (question.type === QuizQuestionType.FILL_BLANK) {
		fill_blank_inputs = question.answers.map(() => '');
	}
	$: fill_blanks_complete =
		question.type === QuizQuestionType.FILL_BLANK &&
		fill_blank_inputs.every((v) => v.trim() !== '');
	let fill_blank_is_correct = false;
	const submit_fill_blank = () => {
		selected_answer = 'a';
		fill_blank_is_correct = question.answers.every((a, i) =>
			a.case_sensitive
				? fill_blank_inputs[i] === a.answer
				: fill_blank_inputs[i].toLowerCase() === a.answer.toLowerCase()
		);
		timer_res = '0';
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

	const ws_is_selected = (r: number, c: number) => ws_selection.some((p) => p.r === r && p.c === c);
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
		question.type === QuizQuestionType.WORDSEARCH && ws_found.length === question.answers.length;
	const submit_wordsearch = () => {
		selected_answer = 'a';
		timer_res = '0';
	};
</script>

<div class="w-full px-6 lg:px-20 h-[80vh] absolute" in:fly={{ x: 100 }} out:fly={{ x: -100 }}>
	<h1 class="text-3xl text-center">{@html question.question}</h1>
	{#if question.image !== null}
		<div>
			<img
				src={question.image}
				class="max-h-[40vh] object-cover mx-auto mb-8 w-auto"
				alt="Content for Question"
			/>
		</div>
	{/if}
	<p class="text-center">{timer_res}</p>
	{#if question.type === QuizQuestionType.ABCD}
		{#if show_results}
			<div>
				{#each question.answers as answer, i}
					<button
						disabled
						class:bg-green-500={question.answers[i].right}
						class:bg-red-500={!question.answers[i].right}
						class:text-xl={i === selected_answer}
						class:underline={i === selected_answer}
						class="p-2 rounded-lg flex justify-center w-full transition my-5 text-black"
						>{answer.answer}</button
					>
				{/each}
			</div>
		{:else}
			<div>
				{#each question.answers as answer, i}
					<button
						disabled={selected_answer !== undefined || timer_res === '0'}
						class="p-2 rounded-lg flex justify-center w-full transition bg-amber-300 my-5 disabled:grayscale text-black"
						on:click={() => {
							selected_answer = i;
							timer_res = '0';
						}}>{answer.answer}</button
					>
				{/each}
				{#if timer_res === '0'}
					<button
						class="bg-orange-500 p-2 rounded-lg flex justify-center w-full transition my-5 text-black"
						on:click={() => {
							show_results = true;
						}}>{$t('admin_page.get_results')}</button
					>
				{/if}
			</div>
		{/if}
	{:else if question.type === QuizQuestionType.RANGE}
		{#if timer_res === '0'}
			{#await import('svelte-range-slider-pips')}
				<Spinner />
			{:then c}
				<div class="grayscale pointer-events-none w-full">
					<svelte:component
						this={c.default}
						bind:values={slider_values}
						bind:min={question.answers.min}
						bind:max={question.answers.max}
						pips
						float
						all="label"
					/>
				</div>
			{/await}
		{:else}
			{#await import('svelte-range-slider-pips')}
				<Spinner />
			{:then c}
				<div class:pointer-events-none={selected_answer !== undefined}>
					<svelte:component
						this={c.default}
						bind:values={slider_value}
						bind:min={question.answers.min}
						bind:max={question.answers.max}
						pips
						float
						all="label"
					/>
				</div>
				<div class="flex justify-center">
					<button
						class="w-1/3 text-3xl bg-[#B07156] my-2 disabled:opacity-60 rounded-lg p-1 transition"
						disabled={selected_answer !== undefined}
						on:click={() => {
							selected_answer = slider_value[0];
							timer_res = '0';
						}}
						>{$t('words.submit')}
					</button>
				</div>
			{/await}
		{/if}
	{:else if question.type === QuizQuestionType.VOTING}
		{#each question.answers as answer, i}
			<button
				disabled={selected_answer !== undefined || timer_res === '0'}
				class="p-2 rounded-lg flex justify-center w-full transition bg-amber-300 my-5 disabled:grayscale text-black"
				on:click={() => {
					selected_answer = i;
					timer_res = '0';
				}}>{answer.answer}</button
			>
		{/each}
		{#if timer_res === '0'}
			<p>No correct answers, since this is a poll-question</p>
		{/if}
	{:else if question.type === QuizQuestionType.SLIDE}
		{#await import('$lib/play/admin/slide.svelte')}
			<Spinner my_20={false} />
		{:then c}
			<div class="max-h-[90%] max-w-[90%]">
				<svelte:component this={c.default} bind:question />
			</div>
		{/await}
	{:else if question.type === QuizQuestionType.TEXT}
		{#if timer_res === '0'}
			{#each question.answers as answer, i}
				<div
					class="p-2 rounded-lg flex justify-center w-full transition bg-gray-200 my-5 text-black"
				>
					{answer.answer}
				</div>
			{/each}
		{:else}
			<div class="flex justify-center mt-2">
				<input
					type="text"
					bind:value={text_input}
					class="bg-gray-50 focus:ring text-gray-900 rounded-lg focus:ring-blue-500 block w-full p-2 dark:bg-gray-700 dark:text-white dark:focus:ring-blue-500 outline-none transition text-center"
				/>
			</div>
			<div class="flex justify-center">
				<button
					disabled={!text_input}
					class="w-1/3 text-3xl bg-[#B07156] my-2 disabled:opacity-60 rounded-lg p-1 transition"
					on:click={() => {
						selected_answer = text_input;
						timer_res = '0';
					}}>{$t('words.submit')}</button
				>
			</div>
		{/if}
	{:else if question.type === QuizQuestionType.ORDER}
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
						disabled={i === 0 || order_corrected}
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
						disabled={i === question.answers.length - 1 || order_corrected}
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
			<button
				class="bg-[#B07156] hover:bg-amber-700 text-white font-bold py-2 px-4 rounded-lg mt-2 transition w-full"
				type="button"
				disabled={timer_res === '0'}
				on:click={() => {
					select_complex_answer();
				}}
			>
				{$t('words.submit')}
			</button>
		</div>
	{:else if question.type === QuizQuestionType.MATCH_PAIRS}
		<div class="flex flex-col w-full h-full gap-4 px-4 py-6">
			<p class="text-center text-black dark:text-white">{$t('question_type.match_pairs_hint')}</p>
			<div class="grid grid-cols-2 gap-4 w-full">
				<div class="flex flex-col gap-2">
					{#each question.answers as pair, i}
						<button
							type="button"
							class="rounded-lg p-3 text-center transition disabled:opacity-50 text-black"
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
							class="rounded-lg p-3 text-center transition disabled:opacity-50 text-black"
							style="background-color: #6c5ce7; color: white"
							class:opacity-40={Object.values(match_pairs).includes(right)}
							disabled={Object.values(match_pairs).includes(right) || selected_answer !== undefined}
							on:click={() => pick_right(right)}
						>
							{right}
						</button>
					{/each}
				</div>
			</div>
			{#if selected_answer !== undefined}
				<p class="text-center font-bold" class:text-green-600={match_is_correct} class:text-red-500={!match_is_correct}>
					{match_is_correct ? $t('words.correct') : $t('words.incorrect')}
				</p>
				<div class="grid grid-cols-1 gap-1">
					{#each question.answers as a}
						<p class="text-center text-sm">{a.left} → {a.right}</p>
					{/each}
				</div>
			{:else}
				<button
					class="bg-[#B07156] hover:bg-amber-700 text-white font-bold py-2 px-4 rounded-lg mt-2 transition w-full disabled:opacity-50"
					type="button"
					disabled={!all_matched}
					on:click={submit_match_pairs}
				>
					{$t('words.submit')}
				</button>
			{/if}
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
			/>
			{#if selected_answer !== undefined}
				<p class="text-center font-bold" class:text-green-600={anagram_is_correct} class:text-red-500={!anagram_is_correct}>
					{anagram_is_correct ? $t('words.correct') : $t('words.incorrect')}
				</p>
				{#if !anagram_is_correct}
					<p class="text-center text-sm">{question.answers[0].answer}</p>
				{/if}
			{:else}
				<div class="w-1/3">
					<button
						class="bg-[#B07156] hover:bg-amber-700 text-white font-bold py-2 px-4 rounded-lg transition w-full disabled:opacity-50"
						type="button"
						disabled={anagram_input.trim() === ''}
						on:click={submit_anagram}
					>
						{$t('words.submit')}
					</button>
				</div>
			{/if}
		</div>
	{:else if question.type === QuizQuestionType.FILL_BLANK}
		<div class="flex flex-col w-full h-full gap-4 px-4 py-6 items-center">
			{#each question.answers as _, i}
				<input
					type="text"
					bind:value={fill_blank_inputs[i]}
					disabled={selected_answer !== undefined}
					class="bg-gray-50 focus:ring text-gray-900 rounded-lg focus:ring-blue-500 block w-2/3 p-2 dark:bg-gray-700 dark:text-white outline-none transition text-center disabled:opacity-50"
					placeholder="{i + 1}"
				/>
			{/each}
			{#if selected_answer !== undefined}
				<p class="text-center font-bold" class:text-green-600={fill_blank_is_correct} class:text-red-500={!fill_blank_is_correct}>
					{fill_blank_is_correct ? $t('words.correct') : $t('words.incorrect')}
				</p>
				{#if !fill_blank_is_correct}
					{#each question.answers as a}
						<p class="text-center text-sm">{a.answer}</p>
					{/each}
				{/if}
			{:else}
				<div class="w-1/3">
					<button
						class="bg-[#B07156] hover:bg-amber-700 text-white font-bold py-2 px-4 rounded-lg transition w-full disabled:opacity-50"
						type="button"
						disabled={!fill_blanks_complete}
						on:click={submit_fill_blank}
					>
						{$t('words.submit')}
					</button>
				</div>
			{/if}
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
							class="w-9 h-9 flex items-center justify-center text-sm font-bold rounded disabled:opacity-100 text-black"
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
			{#if selected_answer !== undefined}
				<p class="text-center font-bold" class:text-green-600={ws_all_found} class:text-red-500={!ws_all_found}>
					{ws_all_found ? $t('words.correct') : $t('words.incorrect')}
				</p>
			{:else}
				<div class="w-1/3">
					<button
						class="bg-[#B07156] hover:bg-amber-700 text-white font-bold py-2 px-4 rounded-lg transition w-full"
						type="button"
						on:click={submit_wordsearch}
					>
						{$t('words.submit')}
					</button>
				</div>
			{/if}
		</div>
	{/if}
</div>
