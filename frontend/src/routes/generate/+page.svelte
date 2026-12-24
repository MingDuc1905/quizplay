<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import { navbarVisible, alertModal } from '$lib/stores';
	import BrownButton from '$lib/components/buttons/brown.svelte';
	import Spinner from '$lib/Spinner.svelte';

	navbarVisible.set(true);

	let title = '';
	let difficulty = 'university';
	let question_count = 10;
	let question_type = 'MIX';
	let file_input: FileList;
	let is_loading = false;

	const question_type_options = [
		{ value: 'MIX', label: 'Mix of all types' },
		{ value: 'ABCD', label: 'Multiple-choice' },
		{ value: 'TEXT', label: 'Short text answer' },
		{ value: 'MATCH_PAIRS', label: 'Match pairs' },
		{ value: 'ANAGRAM', label: 'Anagram' },
		{ value: 'WORDSEARCH', label: 'Wordsearch' },
		{ value: 'FILL_BLANK', label: 'Fill blank' }
	];

	const submit = async () => {
		if (!file_input || file_input.length === 0 || title.trim() === '') {
			alertModal.set({
				open: true,
				title: 'Missing info',
				body: 'Please enter a title and choose a file.'
			});
			return;
		}
		is_loading = true;
		const formdata = new FormData();
		formdata.append('file', file_input[0]);
		formdata.append('title', title);
		formdata.append('difficulty', difficulty);
		formdata.append('question_count', String(question_count));
		formdata.append('question_type', question_type);

		const res = await fetch('/api/v1/generate/from-document', {
			method: 'POST',
			body: formdata
		});

		if (res.status === 200) {
			const data = await res.json();
			window.location.href = `/edit?quiz_id=${data.quiz_id}`;
		} else {
			let detail = 'Something went wrong while generating the quiz.';
			try {
				const data = await res.json();
				detail = data.detail ?? detail;
			} catch {
				// ignore
			}
			alertModal.set({ open: true, title: 'Generation failed', body: detail });
		}
		is_loading = false;
	};
</script>

<svelte:head>
	<title>QuizPlay - Generate from document</title>
</svelte:head>

<div class="w-screen min-h-screen flex justify-center pt-28 pb-10 px-4">
	<div class="w-full max-w-xl bg-white dark:bg-gray-700 rounded-lg shadow-lg p-8">
		<h1 class="text-3xl font-bold text-center mb-2">Generate a quiz from a document</h1>
		<p class="text-center text-gray-500 mb-8">
			Upload a PDF, Word or PowerPoint file and QuizPlay's AI will create a quiz for you.
			Pick one game type, or let it mix all of them.
		</p>

		{#if is_loading}
			<div class="flex flex-col items-center gap-4 py-10">
				<Spinner />
				<p class="text-gray-500">
					Reading your document and generating questions, this can take a minute...
				</p>
			</div>
		{:else}
			<div class="flex flex-col gap-5">
				<div>
					<label class="block mb-1 font-medium" for="title">Quiz title</label>
					<input
						id="title"
						type="text"
						bind:value={title}
						class="w-full p-2 rounded-lg border border-gray-400 bg-transparent"
						placeholder="e.g. Chapter 4 - Cell Biology"
					/>
				</div>

				<div>
					<label class="block mb-1 font-medium" for="file">Document (.pdf, .docx, .pptx)</label>
					<input
						id="file"
						type="file"
						accept=".pdf,.docx,.pptx"
						bind:files={file_input}
						class="w-full p-2 rounded-lg border border-gray-400 bg-transparent"
					/>
				</div>

				<div>
					<label class="block mb-1 font-medium" for="question_type">Game type</label>
					<select
						id="question_type"
						bind:value={question_type}
						class="w-full p-2 rounded-lg border border-gray-400 bg-gray-800 text-white"
					>
						{#each question_type_options as opt}
							<option value={opt.value}>{opt.label}</option>
						{/each}
					</select>
				</div>

				<div>
					<label class="block mb-1 font-medium" for="difficulty">Difficulty</label>
					<select
						id="difficulty"
						bind:value={difficulty}
						class="w-full p-2 rounded-lg border border-gray-400 bg-gray-800 text-white"
					>
						<option value="easy">Easy</option>
						<option value="medium">Medium</option>
						<option value="university">University level</option>
						<option value="expert">Expert / exam level</option>
					</select>
				</div>

				<div>
					<label class="block mb-1 font-medium" for="question_count">Number of questions</label>
					<input
						id="question_count"
						type="number"
						min="1"
						max="30"
						bind:value={question_count}
						class="w-full p-2 rounded-lg border border-gray-400 bg-transparent"
					/>
				</div>

				<BrownButton type="button" on:click={submit}>Generate quiz</BrownButton>
			</div>
		{/if}
	</div>
</div>
