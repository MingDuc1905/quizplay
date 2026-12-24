<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import { onMount } from 'svelte';
	import { navbarVisible, alertModal } from '$lib/stores';
	import BrownButton from '$lib/components/buttons/brown.svelte';
	import Spinner from '$lib/Spinner.svelte';

	navbarVisible.set(true);

	let title = '';
	let difficulty = 'university';
	let question_count = 10;
	let question_type = 'MIX';
	let file_input: FileList;
	let drive_links: string[] = [''];
	let is_loading = false;

	// AI provider/model + the user's own key, if they need one (not needed
	// when uses_shared_ai_key - an admin opted this account into using the
	// server's own key instead).
	let ai_provider = 'gemini';
	let ai_model = '';
	let ai_api_key = '';
	let has_api_key = false;
	let uses_shared_ai_key = false;
	let settings_saved = false;

	onMount(async () => {
		const res = await fetch('/api/v1/generate/ai-settings');
		if (res.status === 200) {
			const data = await res.json();
			ai_provider = data.provider;
			ai_model = data.model ?? '';
			has_api_key = data.has_api_key;
			uses_shared_ai_key = data.uses_shared_ai_key;
		}
	});

	const needs_own_key = () => !uses_shared_ai_key && !has_api_key;

	const save_ai_settings = async () => {
		const res = await fetch('/api/v1/generate/ai-settings', {
			method: 'PUT',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({
				provider: ai_provider,
				model: ai_model || null,
				api_key: ai_api_key || null
			})
		});
		if (res.status === 200) {
			const data = await res.json();
			has_api_key = data.has_api_key;
			ai_api_key = '';
			settings_saved = true;
		} else {
			alertModal.set({ open: true, title: 'Could not save', body: 'Check your API key and try again.' });
		}
	};

	const question_type_options = [
		{ value: 'MIX', label: 'Mix of all types' },
		{ value: 'ABCD', label: 'Multiple-choice' },
		{ value: 'TEXT', label: 'Short text answer' },
		{ value: 'MATCH_PAIRS', label: 'Match pairs' },
		{ value: 'ANAGRAM', label: 'Anagram' },
		{ value: 'WORDSEARCH', label: 'Wordsearch' },
		{ value: 'FILL_BLANK', label: 'Fill blank' }
	];

	const add_drive_link = () => {
		drive_links = [...drive_links, ''];
	};

	const remove_drive_link = (index: number) => {
		drive_links = drive_links.filter((_, i) => i !== index);
	};

	const submit = async () => {
		const links = drive_links.map((l) => l.trim()).filter((l) => l !== '');
		const file_count = file_input ? file_input.length : 0;
		if (file_count + links.length === 0 || title.trim() === '') {
			alertModal.set({
				open: true,
				title: 'Missing info',
				body: 'Please enter a title and attach at least one file or Google Drive link.'
			});
			return;
		}
		if (needs_own_key()) {
			alertModal.set({
				open: true,
				title: 'AI key needed',
				body: 'Set up your AI provider and API key below first.'
			});
			return;
		}
		is_loading = true;
		const formdata = new FormData();
		if (file_input) {
			for (const f of file_input) {
				formdata.append('files', f);
			}
		}
		for (const link of links) {
			formdata.append('drive_links', link);
		}
		formdata.append('title', title);
		formdata.append('difficulty', difficulty);
		formdata.append('question_count', String(question_count));
		formdata.append('question_type', question_type);
		formdata.append('provider', ai_provider);
		if (ai_model) formdata.append('model', ai_model);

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
			Upload one or more PDF, Word, PowerPoint or Excel files and QuizPlay's AI will create a quiz from
			all of them combined. Pick one game type, or let it mix all of them.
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
				<div class="rounded-lg border border-gray-400 p-4">
					<p class="font-medium mb-3">AI provider</p>
					<div class="flex flex-col gap-3">
						<div>
							<label class="block mb-1 text-sm" for="ai_provider">Provider</label>
							<select
								id="ai_provider"
								bind:value={ai_provider}
								class="w-full p-2 rounded-lg border border-gray-400 bg-gray-800 text-white"
							>
								<option value="gemini">Gemini</option>
								<option value="claude">Claude</option>
							</select>
						</div>
						<div>
							<label class="block mb-1 text-sm" for="ai_model"
								>Model <span class="text-gray-500">(leave blank for the default)</span></label
							>
							<input
								id="ai_model"
								type="text"
								bind:value={ai_model}
								placeholder={ai_provider === 'claude'
									? 'claude-haiku-5-5 or claude-sonnet-5-6'
									: 'e.g. gemini-3.5-flash'}
								class="w-full p-2 rounded-lg border border-gray-400 bg-transparent"
							/>
						</div>
						{#if uses_shared_ai_key}
							<p class="text-sm text-gray-500">
								Your account uses the shared server key for this provider - no key needed.
							</p>
						{:else}
							<div>
								<label class="block mb-1 text-sm" for="ai_api_key">
									Your {ai_provider} API key
									{#if has_api_key}<span class="text-green-600">(already set)</span>{/if}
								</label>
								<input
									id="ai_api_key"
									type="password"
									bind:value={ai_api_key}
									placeholder={has_api_key ? 'Leave blank to keep the saved key' : 'Paste your API key'}
									class="w-full p-2 rounded-lg border border-gray-400 bg-transparent"
								/>
							</div>
							<BrownButton type="button" on:click={save_ai_settings}>Save AI settings</BrownButton>
							{#if settings_saved}<p class="text-sm text-green-600">Saved.</p>{/if}
						{/if}
					</div>
				</div>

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
					<label class="block mb-1 font-medium" for="file"
						>Document(s) (.pdf, .docx, .pptx, .xlsx) <span class="text-gray-500">(up to 5 total)</span></label
					>
					<input
						id="file"
						type="file"
						multiple
						accept=".pdf,.docx,.pptx,.xlsx"
						bind:files={file_input}
						class="w-full p-2 rounded-lg border border-gray-400 bg-transparent"
					/>
				</div>

				<div>
					<label class="block mb-1 font-medium" for="drive_link_0">
						Or Google Drive link(s)
						<span class="text-gray-500 font-normal"
							>(file must be shared as "Anyone with the link")</span
						>
					</label>
					<div class="flex flex-col gap-2">
						{#each drive_links as link, i}
							<div class="flex gap-2">
								<input
									id={`drive_link_${i}`}
									type="text"
									bind:value={drive_links[i]}
									placeholder="https://drive.google.com/file/d/.../view"
									class="w-full p-2 rounded-lg border border-gray-400 bg-transparent"
								/>
								{#if drive_links.length > 1}
									<button
										type="button"
										class="px-3 text-gray-500 hover:text-red-500"
										on:click={() => remove_drive_link(i)}>✕</button
									>
								{/if}
							</div>
						{/each}
					</div>
					<button type="button" class="text-sm text-blue-600 hover:underline mt-1" on:click={add_drive_link}>
						+ Add another link
					</button>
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
