<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import { onMount } from 'svelte';
	import { navbarVisible, alertModal } from '$lib/stores';
	import { getLocalization } from '$lib/i18n';
	import BrownButton from '$lib/components/buttons/brown.svelte';
	import Spinner from '$lib/Spinner.svelte';

	navbarVisible.set(true);
	const { t } = getLocalization();

	let title = '';
	let difficulty = 'university';
	let question_count = 10;
	let question_type = 'MIX';
	// Files/links share these caps with the backend (classquiz/routers/
	// generate.py's MAX_FILES/MAX_UPLOAD_BYTES/MAX_TOTAL_UPLOAD_BYTES) - kept
	// as constants here so the UI, not just a late 400 from the server,
	// tells you when you've hit one.
	const MAX_SOURCES = 5;
	const MAX_QUESTIONS = 100;
	const MAX_FILE_BYTES = 30_000_000;
	const MAX_TOTAL_BYTES = 90_000_000;
	let selected_files: File[] = [];
	let drive_links: string[] = [''];
	let is_loading = false;
	let is_dragging_over = false;

	const add_files = (incoming: FileList | File[]) => {
		const room = MAX_SOURCES - source_count;
		if (room <= 0) return;
		const too_big = Array.from(incoming).filter((f) => f.size > MAX_FILE_BYTES);
		if (too_big.length > 0) {
			alertModal.set({
				open: true,
				title: $t('generate_page.missing_info_title'),
				body: $t('generate_page.file_too_large_body', {
					names: too_big.map((f) => f.name).join(', '),
					max: 30
				})
			});
		}
		const fitting = Array.from(incoming).filter((f) => f.size <= MAX_FILE_BYTES);
		let running_total = selected_files.reduce((sum, f) => sum + f.size, 0);
		const accepted: File[] = [];
		for (const f of fitting) {
			if (accepted.length >= room) break;
			if (running_total + f.size > MAX_TOTAL_BYTES) {
				alertModal.set({
					open: true,
					title: $t('generate_page.missing_info_title'),
					body: $t('generate_page.total_too_large_body', { max: 90 })
				});
				break;
			}
			accepted.push(f);
			running_total += f.size;
		}
		selected_files = [...selected_files, ...accepted];
	};

	const remove_file = (index: number) => {
		selected_files = selected_files.filter((_, i) => i !== index);
	};

	const format_file_size = (bytes: number) => {
		if (bytes < 1024) return `${bytes} B`;
		if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
		return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
	};

	const handle_drop = (e: DragEvent) => {
		e.preventDefault();
		is_dragging_over = false;
		if (e.dataTransfer?.files?.length) add_files(e.dataTransfer.files);
	};

	// AI provider/model the account is set up with (managed on the Account
	// Settings page now, not here - this page only needs to know whether a
	// key is ready so it can send the right provider/model with the request).
	let ai_provider = 'gemini';
	let ai_model = '';
	let has_api_key = false;
	let uses_shared_ai_key = false;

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

	$: question_type_options = [
		{ value: 'MIX', label: $t('question_type.mix') },
		{ value: 'ABCD', label: $t('question_type.abcd') },
		{ value: 'TEXT', label: $t('question_type.text') },
		{ value: 'MATCH_PAIRS', label: $t('question_type.match_pairs') },
		{ value: 'ANAGRAM', label: $t('question_type.anagram') },
		{ value: 'WORDSEARCH', label: $t('question_type.wordsearch') },
		{ value: 'FILL_BLANK', label: $t('question_type.fill_blank') }
	];

	const add_drive_link = () => {
		drive_links = [...drive_links, ''];
	};

	const remove_drive_link = (index: number) => {
		drive_links = drive_links.filter((_, i) => i !== index);
	};

	$: drive_link_count = drive_links.map((l) => l.trim()).filter((l) => l !== '').length;
	$: source_count = selected_files.length + drive_link_count;

	const submit = async () => {
		const links = drive_links.map((l) => l.trim()).filter((l) => l !== '');
		if (source_count === 0 || title.trim() === '') {
			alertModal.set({
				open: true,
				title: $t('generate_page.missing_info_title'),
				body: $t('generate_page.missing_info_body')
			});
			return;
		}
		if (source_count > MAX_SOURCES) {
			alertModal.set({
				open: true,
				title: $t('generate_page.missing_info_title'),
				body: $t('generate_page.too_many_sources_body', { max: MAX_SOURCES })
			});
			return;
		}
		if (!Number.isInteger(question_count) || question_count < 1 || question_count > MAX_QUESTIONS) {
			alertModal.set({
				open: true,
				title: $t('generate_page.missing_info_title'),
				body: $t('generate_page.invalid_question_count_body', { max: MAX_QUESTIONS })
			});
			return;
		}
		if (needs_own_key()) {
			alertModal.set({
				open: true,
				title: $t('generate_page.needs_key_title'),
				body: $t('generate_page.needs_key_body')
			});
			return;
		}
		is_loading = true;
		const formdata = new FormData();
		for (const f of selected_files) {
			formdata.append('files', f);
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

		try {
			const res = await fetch('/api/v1/generate/from-document', {
				method: 'POST',
				body: formdata
			});

			if (res.status === 200) {
				const data = await res.json();
				window.location.href = `/edit?quiz_id=${data.quiz_id}`;
			} else if (res.status === 401) {
				// The session expired mid-visit - the generic failure modal would
				// just look like a broken site; send them to log back in instead.
				window.location.href = '/account/login?returnTo=/generate';
			} else if (res.status === 429) {
				alertModal.set({
					open: true,
					title: $t('generate_page.rate_limited_title'),
					body: $t('generate_page.rate_limited_body'),
					isError: false
				});
			} else {
				// `data.error` covers the rate limiter's own shape ({"error": "..."})
				// as a fallback in case this ever reaches here through a path that
				// skips the 429 branch above; `data.detail` is every other route's
				// shape (FastAPI's HTTPException).
				let raw_detail = '';
				try {
					const data = await res.json();
					raw_detail = data.detail ?? data.error ?? '';
				} catch {
					// The proxy or the AI provider dropped the connection before
					// sending a JSON body - most often the request just ran too
					// long (a big document, or many questions).
				}
				alertModal.set({
					open: true,
					title: $t('generate_page.generation_failed_title'),
					body: raw_detail
						? $t('generate_page.generation_failed_body')
						: $t('generate_page.generation_timed_out_body'),
					detail: raw_detail,
					isError: true
				});
			}
		} catch {
			// fetch() itself threw - the connection dropped before any response
			// came back at all (same likely cause as the branch above).
			alertModal.set({
				open: true,
				title: $t('generate_page.generation_failed_title'),
				body: $t('generate_page.generation_timed_out_body'),
				isError: true
			});
		}
		is_loading = false;
	};
</script>

<svelte:head>
	<title>QuizPlay - Generate from document</title>
</svelte:head>

<div class="w-full min-h-screen flex justify-center items-start pt-28 pb-16 px-4">
	<div class="w-full max-w-3xl">
		<div class="text-center mb-10">
			<h1 class="marck-script text-5xl sm:text-6xl text-[#1f4d2e] dark:text-[#8dc63f] mb-3">
				{$t('generate_page.headline')}
			</h1>
			<p class="text-gray-700 dark:text-gray-300 max-w-xl mx-auto">
				{$t('generate_page.subtitle')}
			</p>
		</div>

		{#if is_loading}
			<div
				class="bg-white dark:bg-gray-700 rounded-xl shadow-lg flex flex-col items-center gap-4 py-16"
			>
				<Spinner />
				<p class="text-gray-500">{$t('generate_page.loading')}</p>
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
						<h2 class="text-xl font-semibold">{$t('generate_page.step1_title')}</h2>
					</div>

					<div class="flex flex-col gap-4 pl-10">
						<div>
							<label class="block mb-1 font-medium text-sm" for="title"
								>{$t('generate_page.quiz_title_label')}</label
							>
							<input
								id="title"
								type="text"
								bind:value={title}
								class="w-full p-2 rounded-lg border border-gray-400 bg-transparent"
								placeholder={$t('generate_page.quiz_title_placeholder')}
							/>
						</div>

						<div class="grid sm:grid-cols-2 gap-4">
							<div>
								<label class="block mb-1 font-medium text-sm" for="file">
									{$t('generate_page.upload_label')}
									<span class="text-gray-500 font-normal block text-xs">
										{$t('generate_page.upload_hint')}
									</span>
								</label>
								<label
									for="file"
									class="flex flex-col items-center justify-center gap-1 w-full rounded-lg border-2 border-dashed p-4 text-center cursor-pointer transition-colors {is_dragging_over
										? 'border-[#4e6e58] bg-[#4e6e58]/5'
										: 'border-gray-400'}"
									on:dragover={(e) => {
										e.preventDefault();
										is_dragging_over = true;
									}}
									on:dragleave={() => (is_dragging_over = false)}
									on:drop={handle_drop}
								>
									<span class="text-sm text-gray-600 dark:text-gray-300">
										{$t('generate_page.dropzone_hint')}
									</span>
									<input
										id="file"
										type="file"
										multiple
										accept=".pdf,.docx,.pptx,.xlsx"
										class="hidden"
										on:change={(e) => {
											const target = e.currentTarget;
											if (target.files?.length) add_files(target.files);
											target.value = '';
										}}
									/>
								</label>
								{#if selected_files.length > 0}
									<ul class="flex flex-col gap-1 mt-2">
										{#each selected_files as f, i}
											<li
												class="flex items-center justify-between gap-2 text-sm bg-gray-100 dark:bg-gray-800 rounded-lg px-3 py-1.5"
											>
												<span class="truncate">{f.name}</span>
												<span class="text-gray-500 text-xs shrink-0">{format_file_size(f.size)}</span>
												<button
													type="button"
													class="text-gray-500 hover:text-red-500 shrink-0"
													aria-label={$t('generate_page.remove_file')}
													on:click={() => remove_file(i)}>✕</button
												>
											</li>
										{/each}
									</ul>
								{/if}
							</div>

							<div>
								<label class="block mb-1 font-medium text-sm" for="drive_link_0">
									{$t('generate_page.drive_label')}
									<span class="text-gray-500 font-normal block text-xs">
										{$t('generate_page.drive_hint')}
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
													aria-label={$t('generate_page.remove_link')}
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
									{$t('generate_page.add_link')}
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
						<h2 class="text-xl font-semibold">{$t('generate_page.step2_title')}</h2>
					</div>

					<div class="grid sm:grid-cols-3 gap-4 pl-10">
						<div>
							<label class="block mb-1 font-medium text-sm" for="question_type"
								>{$t('generate_page.game_type_label')}</label
							>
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
							<label class="block mb-1 font-medium text-sm" for="difficulty"
								>{$t('generate_page.difficulty_label')}</label
							>
							<select
								id="difficulty"
								bind:value={difficulty}
								class="w-full p-2 rounded-lg border border-gray-400 bg-transparent dark:bg-gray-800"
							>
								<option value="easy">{$t('difficulty.easy')}</option>
								<option value="medium">{$t('difficulty.medium')}</option>
								<option value="university">{$t('difficulty.university')}</option>
								<option value="expert">{$t('difficulty.expert')}</option>
							</select>
						</div>

						<div>
							<label class="block mb-1 font-medium text-sm" for="question_count"
								>{$t('generate_page.question_count_label')}</label
							>
							<input
								id="question_count"
								type="number"
								min="1"
								max="100"
								bind:value={question_count}
								class="w-full p-2 rounded-lg border border-gray-400 bg-transparent"
							/>
						</div>
					</div>
				</div>

				<!-- AI provider/key is managed on Account Settings now - only a quiet
				     status line + link here, so this page never re-asks for the key. -->
				<p class="text-sm text-gray-500 text-center">
					{$t('generate_page.ai_provider_label')}:
					{uses_shared_ai_key
						? $t('generate_page.ai_using_shared_key')
						: has_api_key
							? $t('generate_page.ai_using_own_key', { provider: ai_provider === 'claude' ? 'Claude' : 'Gemini' })
							: $t('generate_page.ai_no_key_set')}
					·
					<a href="/account/settings" class="text-[#4e6e58] hover:underline">
						{$t('generate_page.manage_in_settings')}
					</a>
				</p>

				<div class="sm:w-72 sm:mx-auto w-full">
					<BrownButton
						type="button"
						on:click={submit}
						disabled={source_count === 0 || title.trim() === ''}
						>{$t('generate_page.submit')}</BrownButton
					>
				</div>
			</div>
		{/if}
	</div>
</div>
