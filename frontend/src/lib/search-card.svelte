<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script>
	import { getLocalization } from '$lib/i18n';

	const { t } = getLocalization();
	export let quiz;
	import ImportedOrNot from '$lib/view_quiz/imported_or_not.svelte';
</script>

<a href="/view/{quiz.id}" class="block h-full">
	<div
		class="h-full py-4 px-6 bg-white shadow-lg rounded-xl dark:bg-gray-700 hover:shadow-xl transition-shadow flex flex-col"
	>
		<div class="flex w-full items-start gap-2">
			<h2 class="text-gray-800 dark:text-gray-200 text-xl font-semibold truncate">
				{@html quiz.title}
			</h2>
			<span class="inline-block ml-auto shrink-0">
				<ImportedOrNot imported={quiz.imported_from_kahoot} />
			</span>
		</div>
		{#if quiz.description}
			<p
				class="mt-2 text-sm text-gray-600 dark:text-gray-300 overflow-hidden text-ellipsis max-h-[3rem]"
			>
				{@html quiz.description}
			</p>
		{/if}
		<div class="mt-auto pt-3 text-xs text-gray-500">
			{#if quiz.imported_from_kahoot === true}
				{$t('explore_page.imported_by')}
			{:else}
				{$t('explore_page.made_by')}
			{/if}
			{@html quiz.user}
		</div>
	</div>
</a>
