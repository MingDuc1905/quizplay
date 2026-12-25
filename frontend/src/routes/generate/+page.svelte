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
	let show_ai_settings = false;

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
			show_ai_settings = !uses_shared_ai_key && !has_api_key;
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

	$: file_count = file_input ? file_input.length : 0;
	$: drive_link_count = drive_links.map((l) => l.trim()).filter((l) => l !== '').length;
	$: source_count = file_count + drive_link_count;

	const submit = async () => {
		const links = drive_links.map((l) => l.trim()).filter((l) => l !== '');
		if (source_count === 0 || title.trim() === '') {
			alertModal.set({
				open: true,
				title: 'Missing info',
				body: 'Please enter a title and attach at least one file or Google Drive link.'
			});
			return;
		}
		if (needs_own_key()) {
			show_ai_settings = true;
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

<div class="w-screen min-h-screen flex justify-center items-start pt-28 pb-16 px-4">
	<div class="w-full max-w-3xl">
		<div class="text-center mb-10">
			<h1 class="marck-script text-5xl sm:text-6xl text-[#1f4d2e] dark:text-[#8dc63f] mb-3">
				Turn a document into a quiz
			</h1>
			<p class="text-gray-700 dark:text-gray-300 max-w-xl mx-auto">
				Hand over a PDF, Word, PowerPoint or Excel file - or a Google Drive link - and QuizPlay's
				AI writes the questions for you.
			</p>
		</div>

		{#if is_loading}
			<div
				class="bg-white dark:bg-gray-700 rounded-xl shadow-lg flex flex-col items-center gap-4 py-16"
			>
				<Spinner />
				<p class="text-gray-500">Reading your document and generating questions, this can take a minute...</p>
			</div>
		{:else}
			<div class="flex flex-col gap-6">
				<!-- Step 1: source -->
				<div class="bg-white dark:bg-gray-700 rounded-xl shadow-lg p-6 sm:p-8">
					<div class="flex items-baseline gap-3 mb-5">
						<span
							class="shrink-0 w-7 h-7 rounded-full bg-[#B07156] text-white text-sm font-semibold flex items-center justify-center"
							>1</span
						>
						<h2 class="text-xl font-semibold">What are we quizzing on?</h2>
					</div>

					<div class="flex flex-col gap-4 pl-10">
						<div>
							<label class="block mb-1 font-medium text-sm" for="title">Quiz title</label>
							<input
								id="title"
								type="text"
								bind:value={title}
								class="w-full p-2 rounded-lg border border-gray-400 bg-transparent"
								placeholder="e.g. Chapter 4 - Cell Biology"
							/>
						</div>

						<div class="grid sm:grid-cols-2 gap-4">
							<div>
								<label class="block mb-1 font-medium text-sm" for="file">
									Upload file(s)
									<span class="text-gray-500 font-normal block text-xs">
										PDF, Word, PowerPoint or Excel - up to 5
									</span>
								</label>
								<input
									id="file"
									type="file"
									multiple
									accept=".pdf,.docx,.pptx,.xlsx"
									bind:files={file_input}
									class="w-full p-2 rounded-lg border border-gray-400 bg-transparent text-sm"
								/>
							</div>

							<div>
								<label class="block mb-1 font-medium text-sm" for="drive_link_0">
									Or paste Google Drive link(s)
									<span class="text-gray-500 font-normal block text-xs">
										Shared as "Anyone with the link"
									</span>
								</label>
								<div class="flex flex-col gap-2">
									{#each drive_links as link, i}
										<div class="flex gap-2">
											<input
												id={`drive_link_${i}`}
												type="text"
												bind:value={drive_links[i]}
												placeholder="https://drive.google.com/file/d/.../view"
												class="w-full p-2 rounded-lg border border-gray-400 bg-transparent text-sm"
											/>
											{#if drive_links.length > 1}
												<button
													type="button"
													class="px-2 text-gray-500 hover:text-red-500"
													aria-label="Remove this link"
													on:click={() => remove_drive_link(i)}>✕</button
												>
											{/if}
										</div>
									{/each}
								</div>
								<button
									type="button"
									class="text-sm text-[#4e6e58] hover:underline mt-1"
									on:click={add_drive_link}
								>
									+ Add another link
								</button>
							</div>
						</div>
					</div>
				</div>

				<!-- Step 2: shape -->
				<div class="bg-white dark:bg-gray-700 rounded-xl shadow-lg p-6 sm:p-8">
					<div class="flex items-baseline gap-3 mb-5">
						<span
							class="shrink-0 w-7 h-7 rounded-full bg-[#B07156] text-white text-sm font-semibold flex items-center justify-center"
							>2</span
						>
						<h2 class="text-xl font-semibold">Shape the quiz</h2>
					</div>

					<div class="grid sm:grid-cols-3 gap-4 pl-10">
						<div>
							<label class="block mb-1 font-medium text-sm" for="question_type">Game type</label>
							<select
								id="question_type"
								bind:value={question_type}
								class="w-full p-2 rounded-lg border border-gray-400 bg-transparent dark:bg-gray-800"
							>
								{#each question_type_options as opt}
									<option value={opt.value}>{opt.label}</option>
								{/each}
							</select>
						</div>

						<div>
							<label class="block mb-1 font-medium text-sm" for="difficulty">Difficulty</label>
							<select
								id="difficulty"
								bind:value={difficulty}
								class="w-full p-2 rounded-lg border border-gray-400 bg-transparent dark:bg-gray-800"
							>
								<option value="easy">Easy</option>
								<option value="medium">Medium</option>
								<option value="university">University level</option>
								<option value="expert">Expert / exam level</option>
							</select>
						</div>

						<div>
							<label class="block mb-1 font-medium text-sm" for="question_count"
								>Number of questions</label
							>
							<input
								id="question_count"
								type="number"
								min="1"
								max="30"
								bind:value={question_count}
								class="w-full p-2 rounded-lg border border-gray-400 bg-transparent"
							/>
						</div>
					</div>
				</div>

				<!-- AI provider settings - tucked away, most accounts never need to open this -->
				<div class="bg-white dark:bg-gray-700 rounded-xl shadow-lg overflow-hidden">
					<button
						type="button"
						class="w-full flex items-center justify-between p-4 sm:px-8 text-left"
						on:click={() => (show_ai_settings = !show_ai_settings)}
					>
						<span class="font-medium text-sm">
							AI provider
							<span class="text-gray-500 font-normal">
								- {uses_shared_ai_key
									? 'using the shared key'
									: has_api_key
										? `your ${ai_provider} key`
										: 'no key set yet'}
							</span>
						</span>
						<span class="text-gray-500 text-sm">{show_ai_settings ? 'Hide' : 'Change'}</span>
					</button>
					{#if show_ai_settings}
						<div class="px-4 sm:px-8 pb-6 flex flex-col gap-3 border-t border-gray-200 dark:border-gray-600 pt-4">
							<div>
								<label class="block mb-1 text-sm" for="ai_provider">Provider</label>
								<select
									id="ai_provider"
									bind:value={ai_provider}
									class="w-full p-2 rounded-lg border border-gray-400 bg-transparent dark:bg-gray-800"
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
								<div class="sm:w-60">
									<BrownButton type="button" on:click={save_ai_settings}>Save AI settings</BrownButton>
								</div>
								{#if settings_saved}<p class="text-sm text-green-600">Saved.</p>{/if}
							{/if}
						</div>
					{/if}
				</div>

				<div class="sm:w-72 sm:mx-auto w-full">
					<BrownButton type="button" on:click={submit} disabled={source_count === 0 || title.trim() === ''}
						>Generate quiz</BrownButton
					>
				</div>
			</div>
		{/if}
	</div>
</div>
