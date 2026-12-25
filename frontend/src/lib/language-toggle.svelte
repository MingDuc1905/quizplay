<script lang="ts">
	import { onMount } from 'svelte';
	import { browser } from '$app/environment';

	export let languages: Array<{
		flag: string;
		name: string;
		code: string;
	}> = [
		{
			code: 'en',
			name: 'English',
			flag: '🇺🇲'
		},
		{
			code: 'vi',
			name: 'Tiếng Việt',
			flag: '🇻🇳'
		}
	];
	const get_selected_language = (): string => {
		return localStorage.getItem('language');
	};
	let selected_language;
	onMount(() => {
		selected_language = get_selected_language();
	});

	const set_language = (code: string): void => {
		if (browser) {
			localStorage.setItem('language', code);
			window.location.reload();
		}
	};
</script>

<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->

<div>
	<select
		bind:value={selected_language}
		on:change={() => {
			set_language(selected_language);
		}}
		class="p-2 rounded-lg bg-gray-800 focus:ring-2 ring-blue-600 text-white"
		aria-label="Language-Selector"
	>
		{#each languages as lang}
			<option value={lang.code}>{lang.flag} {lang.name} </option>
		{/each}
	</select>
</div>
