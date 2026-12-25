<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import { getLocalization } from '$lib/i18n';
	const { t } = getLocalization();

	const game_types = [
		{ key: 'abcd', icon: '?' },
		{ key: 'match_pairs', icon: '\u2194' },
		{ key: 'anagram', icon: '\u21BB' },
		{ key: 'wordsearch', icon: '\u2315' },
		{ key: 'fill_blank', icon: '_' },
		{ key: 'text', icon: '\u2713' }
	];
</script>

<div class="flex flex-wrap justify-center gap-3">
	{#each game_types as gt}
		<div
			class="flex items-center gap-2 bg-white dark:bg-gray-700 rounded-full px-4 py-2 shadow text-sm"
		>
			<span class="w-6 h-6 flex items-center justify-center rounded-full bg-[#B07156] text-white text-xs font-semibold"
				>{gt.icon}</span
			>
			<span>{$t(`question_type.${gt.key}`)}</span>
		</div>
	{/each}
</div>
