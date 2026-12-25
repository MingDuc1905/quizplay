<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import { navbarVisible } from '$lib/stores';
	navbarVisible.set(true);
	import SearchCard from '$lib/search-card.svelte';
	import GameTypesStrip from '$lib/game_types_strip.svelte';
	import Spinner from '$lib/Spinner.svelte';
	import { getLocalization } from '$lib/i18n';

	const { t } = getLocalization();

	const getData = async () => {
		const response = await fetch('/api/v1/search/', {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json'
			},
			body: JSON.stringify({
				q: '*',
				sort: ['created_at:desc']
			})
		});
		if (!response.ok) {
			throw new Error('search_unavailable');
		}
		return await response.json();
	};
</script>

<svelte:head>
	<title>QuizPlay - Explore</title>
</svelte:head>

<div class="w-full min-h-screen pt-8 pb-16 px-4">
	<div class="text-center mb-8">
		<h1 class="marck-script text-5xl text-[#1f4d2e] dark:text-[#8dc63f] mb-2">
			{$t('explore_page.headline')}
		</h1>
		<p class="text-gray-600 dark:text-gray-300 max-w-xl mx-auto mb-5">
			{$t('explore_page.subtitle')}
		</p>
		<GameTypesStrip />
	</div>

	{#await getData()}
		<Spinner />
	{:then quizzes}
		{#if quizzes.hits.length !== 0}
			<div class="grid sm:grid-cols-2 lg:grid-cols-3 gap-5 max-w-5xl mx-auto">
				{#each quizzes.hits as quiz}
					<SearchCard {quiz} />
				{/each}
			</div>
		{:else}
			<div class="bg-white dark:bg-gray-700 rounded-xl shadow-lg p-10 text-center max-w-lg mx-auto">
				<p class="text-gray-500">{$t('explore_page.no_public_quizzes')}</p>
			</div>
		{/if}
	{:catch}
		<div class="bg-white dark:bg-gray-700 rounded-xl shadow-lg p-10 text-center max-w-lg mx-auto">
			<p class="text-gray-500">{$t('explore_page.search_unavailable')}</p>
		</div>
	{/await}
</div>
