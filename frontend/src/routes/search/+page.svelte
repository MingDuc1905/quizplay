<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import { getLocalization } from '$lib/i18n';
	const { t } = getLocalization();
	import SearchCard from '$lib/search-card.svelte';
	import { navbarVisible } from '$lib/stores';
	navbarVisible.set(true);

	let search_term = '';
	let resp_data = null;
	let searched = false;
	let search_failed = false;

	const submit = async () => {
		searched = true;
		search_failed = false;
		const res = await fetch('/api/v1/search/', {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json'
			},
			body: JSON.stringify({
				q: search_term,
				attributesToHighlight: ['*']
			})
		});
		if (res.status === 200) {
			let resp_data_temp: string = await res.text();
			resp_data_temp = resp_data_temp.replaceAll('<em>', '<mark>');
			resp_data_temp = resp_data_temp.replaceAll('</em>', '</mark>');
			resp_data = JSON.parse(resp_data_temp);
		} else {
			search_failed = true;
			resp_data = null;
		}
	};
</script>

<svelte:head>
	<title>QuizPlay - Search</title>
</svelte:head>

<div class="w-full min-h-screen pt-8 pb-16 px-4">
	<div class="text-center mb-8">
		<h1 class="marck-script text-5xl text-[#1f4d2e] dark:text-[#8dc63f] mb-2">
			{$t('search_page.headline')}
		</h1>
		<p class="text-gray-600 dark:text-gray-300 mb-6">{$t('search_page.subtitle')}</p>

		<form class="flex justify-center gap-2 max-w-md mx-auto" on:submit|preventDefault={submit}>
			<input
				type="search"
				class="flex-1 px-4 py-2 rounded-lg border border-gray-400 bg-white dark:bg-gray-700 outline-none"
				placeholder={$t('search_page.at_least_3_characters')}
				aria-label="Search"
				bind:value={search_term}
			/>
			<button
				class="px-5 py-2 bg-[#B07156] text-black rounded-lg hover:opacity-80 transition disabled:opacity-50 disabled:cursor-not-allowed"
				disabled={search_term.length <= 2}
				type="submit"
				aria-label={$t('words.search')}
			>
				<svg
					aria-hidden="true"
					class="w-5 h-5"
					fill="none"
					stroke="currentColor"
					viewBox="0 0 24 24"
				>
					<path
						stroke-linecap="round"
						stroke-linejoin="round"
						stroke-width="2"
						d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
					/>
				</svg>
			</button>
		</form>
	</div>

	{#if search_failed}
		<div class="bg-white dark:bg-gray-700 rounded-xl shadow-lg p-10 text-center max-w-lg mx-auto">
			<p class="text-gray-500">{$t('explore_page.search_unavailable')}</p>
		</div>
	{:else if resp_data}
		{#if resp_data.hits.length !== 0}
			<div class="grid sm:grid-cols-2 lg:grid-cols-3 gap-5 max-w-5xl mx-auto">
				{#each resp_data.hits as quiz}
					<SearchCard quiz={quiz._formatted} />
				{/each}
			</div>
		{:else}
			<div class="bg-white dark:bg-gray-700 rounded-xl shadow-lg p-10 text-center max-w-lg mx-auto">
				<p class="text-xl mb-2">{$t('search_page.nothing_here')}</p>
				<p class="text-sm text-gray-500">
					{$t('search_page.try_kahoot_prefix')}
					<a
						class="underline"
						href="https://create.kahoot.it/search?query={search_term}&tags=test&filter=filter%3D1"
						target="_blank">Kahoot!</a
					>
					{$t('search_page.try_kahoot_suffix')}
					<a href="/import" class="underline">{$t('words.import')}</a>.
				</p>
			</div>
		{/if}
	{:else if !searched}
		<div class="text-center text-gray-500 text-sm">{$t('search_page.hint')}</div>
	{/if}
</div>
