<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import type { Question } from '$lib/quiz_types';
	import { getLocalization } from '$lib/i18n';
	import Footer from '$lib/footer.svelte';
	import { navbarVisible, signedIn } from '$lib/stores';
	import Spinner from '$lib/Spinner.svelte';
	import Fuse from 'fuse.js';
	import BrownButton from '$lib/components/buttons/brown.svelte';

	interface QuizData {
		id: string;
		public: boolean;
		title: string;
		description: string;
		created_at: string;
		updated_at: string;
		user_id: string;
		questions: Question[];
	}

	let search_term = '';
	signedIn.set(true);
	navbarVisible.set(true);
	const { t } = getLocalization();

	let quizzes_to_show = [];
	let quizzes: Array<any>;
	let fuse;
	/*	const minisearch = new MiniSearch({
				fields: ['title', 'description'],
				idField: 'id',
				storeFields: ['id']
			})*/

	let id_to_position_map = {};

	const getData = async (): Promise<Array<QuizData>> => {
		const res = await fetch('/api/v1/quiz/list');
		quizzes_to_show = await res.json();
		fuse = new Fuse(quizzes_to_show, {
			keys: ['title', 'description', 'questions.question'],
			findAllMatches: true
		});
		quizzes = quizzes_to_show;
		for (let i = 0; i < quizzes.length; i++) {
			id_to_position_map[quizzes[i].id] = i;
		}
		return quizzes_to_show;
	};

	let suggestions = [];

	const search = () => {
		if (search_term === '') {
			quizzes_to_show = [];
			quizzes_to_show = quizzes;
			quizzes_to_show = quizzes_to_show;
		} else {
			const res = fuse.search(search_term);
			console.log(res, 'search_res');
			quizzes_to_show = [];
			for (const quiz_data of res) {
				quizzes_to_show.push(quiz_data.item);
			}

			quizzes_to_show = quizzes_to_show;
		}
	};
	$: {
		search_term;
		// console.log(search_term);
		search();
	}
</script>

<svelte:head>
	<title>QuizPlay - Dashboard</title>
</svelte:head>

<div class="min-h-screen flex flex-col pt-8 px-4">
	{#await getData()}
		<Spinner />
	{:then quizzes}
		<div class="flex flex-col w-full max-w-5xl mx-auto gap-6">
			<div class="grid grid-cols-2 sm:grid-cols-5 gap-3">
				<BrownButton href="/create">{$t('words.create')}</BrownButton>
				<BrownButton href="/generate">{$t('words.generate_with_ai')}</BrownButton>
				<BrownButton href="/import">{$t('words.import')}</BrownButton>
				<BrownButton href="/results">{$t('words.results')}</BrownButton>
				<BrownButton href="/account/settings">
					{$t('words.settings')}
				</BrownButton>
			</div>
			{#if quizzes.length !== 0}
				{#await import('$lib/dashboard/main_slider.svelte')}
					<Spinner />
				{:then c}
					<div class="flex justify-center w-full">
						<div class="relative w-full max-w-md">
							<input
								bind:value={search_term}
								class="w-full p-2 pr-10 rounded-lg outline-none text-center border border-gray-300 dark:border-gray-600 dark:bg-gray-700"
								placeholder={$t('dashboard.search_for_own_quizzes')}
							/>
							{#if search_term !== ''}
								<button
									class="absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
									aria-label={$t('words.close')}
									on:click={() => {
										search_term = '';
										quizzes_to_show = quizzes;
										suggestions = [];
									}}
								>
									<svg
										class="h-6 inline-block"
										fill="none"
										stroke="currentColor"
										viewBox="0 0 24 24"
										xmlns="http://www.w3.org/2000/svg"
									>
										<path
											stroke-linecap="round"
											stroke-linejoin="round"
											stroke-width="2"
											d="M6 18L18 6M6 6l12 12"
										/>
									</svg>
								</button>
							{/if}
						</div>
					</div>
					<svelte:component this={c.default} bind:quizzes={quizzes_to_show} />
				{/await}
			{:else}
				<div class="bg-white dark:bg-gray-700 rounded-xl shadow-lg p-10 text-center max-w-lg mx-auto">
					<p class="marck-script text-3xl text-[#1f4d2e] dark:text-[#8dc63f] mb-2">
						{$t('overview_page.no_quizzes')}
					</p>
					<p class="text-gray-500 text-sm">{$t('dashboard.empty_hint')}</p>
				</div>
			{/if}
		</div>
	{:catch err}
		<p>{err}</p>
	{/await}
</div>
<Footer />
