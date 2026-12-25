<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import { mint } from '$lib/hashcash';
	import { dataSchema } from '$lib/yupSchemas';
	import type { EditorData, Question } from './quiz_types';
	import Sidebar from '$lib/editor/sidebar.svelte';
	import SettingsCard from '$lib/editor/settings-card.svelte';
	import QuizCard from '$lib/editor/card.svelte';
	import Spinner from './Spinner.svelte';
	import StartGamePopup from '$lib/dashboard/start_game.svelte';
	import BrownButton from '$lib/components/buttons/brown.svelte';
	import GrayButton from '$lib/components/buttons/gray.svelte';
	import { getLocalization } from '$lib/i18n';

	const { t } = getLocalization();

	let schemaInvalid = false;
	let yupErrorMessage = '';

	export let data: EditorData;
	export let quiz_id: string | null;
	export let submit_button_text: string | undefined = undefined;
	let selected_question = -1;
	let imgur_links_valid = false;
	let pow_salt;

	const computePOW = async (salt: string) => {
		if (pow_salt === undefined) {
			return;
		}
		console.log('Computing POW');
		pow_data = await mint(salt, 16, '', 8, false);
		pow_salt = undefined;
		return;
	};

	$: {
		pow_salt;
		computePOW(pow_salt);
	}

	const validateInput = async (data: EditorData) => {
		// console.log("input", data)
		try {
			await dataSchema.validate(data, { abortEarly: false });
			schemaInvalid = false;
			yupErrorMessage = '';
		} catch (err) {
			console.log('erro!', err.errors);
			schemaInvalid = true;
			yupErrorMessage = err.errors ? err.errors[0] : '';
		}
	};
	$: validateInput(data);

	const checkIfAllQuestionImagesComplyWithRegex = (questions: Array<Question>) => {
		let NoteverythingValid = false;
		// const regex = /^https:\/\/i\.imgur\.com\/.{7}.(jpg|png|gif)$/;
		// const local_regex = /^http(|s):\/\/\w*(|:)\d*\/api\/v1\/storage\/download\/.{36}--.{36}$/g;
		const main_regex =
			/^(http(|s):\/\/.*(|:)\d*\/api\/v1\/storage\/download\/.{36}--.{36}|https:\/\/i\.imgur\.com\/.{7}.(jpg|png|gif))$/;
		for (let i = 0; i < questions.length; i++) {
			const question = questions[i];

			if (question.image && !main_regex.test(question.image)) {
				NoteverythingValid = true;
			}
		}
		return NoteverythingValid;
	};

	$: imgur_links_valid = checkIfAllQuestionImagesComplyWithRegex(data.questions);
	let edit_id;
	let confirm_to_leave = true;
	let pow_data;
	let saved_quiz_id: string | null = null;
	let start_game_popup = false;
	let link_copied = false;

	const copy_share_link = async () => {
		await navigator.clipboard.writeText(`${window.location.origin}/view/${saved_quiz_id}`);
		link_copied = true;
	};

	const getEditID = async () => {
		let res;
		if (quiz_id === null) {
			res = await fetch(`/api/v1/editor/start?edit=false`, {
				method: 'POST'
			});
		} else {
			res = await fetch(`/api/v1/editor/start?edit=true&quiz_id=${quiz_id}`, {
				method: 'POST'
			});
		}
		if (res.status === 200) {
			const json = await res.json();
			edit_id = json.token;
			setPOWdata();
		} else {
			alert('Error!');
		}
	};

	const confirmUnload = (event) => {
		console.log(confirm_to_leave);
		if (!confirm_to_leave) {
			return;
		}
		event.preventDefault();
		event.returnValue = 'Are you sure you want to leave?';
		localStorage.setItem('edit_game', JSON.stringify(data));
		return 'unload';
	};
	const saveQuiz = async () => {
		if (schemaInvalid) {
			return;
		}
		const res = await fetch(`/api/v1/editor/finish?edit_id=${edit_id}`, {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json'
			},
			body: JSON.stringify(data)
		});
		if (res.ok) {
			confirm_to_leave = false;
			const saved = await res.json();
			saved_quiz_id = saved.id;
		} else {
			alert('Error');
		}
	};
	const setPOWdata = async () => {
		const res = await fetch(`/api/v1/editor/pow?edit_id=${edit_id}`);
		const data = (await res.json()).data;
		console.log(data);
		pow_data = await mint(data, 16);
		console.log(pow_data);
	};
</script>

<svelte:window on:beforeunload={confirmUnload} />
{#await getEditID()}
	<Spinner />
{:then _}
	<form on:submit|preventDefault={saveQuiz}>
		<div class="grid grid-cols-6 h-screen w-screen">
			<div>
				<Sidebar bind:data bind:selected_question />
			</div>
			<div class="col-span-5 flex flex-col">
				<div
					class="h-10 w-full bg-white mb-10 flex align-middle justify-center rounded-br-lg"
				>
					{#if schemaInvalid}
						<p class="text-center w-full text-red-600 h-full mt-0.5 font-semibold">
							{yupErrorMessage}
						</p>
					{:else}
						<p class="text-center w-full text-black h-full align-bottom mt-0.5">
							{@html data.title}
						</p>
					{/if}
					<button
						class="pr-2 align-middle bg-purple-400 pl-2 ml-auto whitespace-nowrap disabled:opacity-60 rounded-br-lg"
						disabled={schemaInvalid}
					>
						<span>{submit_button_text ?? $t('words.save')}</span>
						<svg
							class="w-6 h-6 inline-block"
							fill="none"
							stroke="currentColor"
							viewBox="0 0 24 24"
							xmlns="http://www.w3.org/2000/svg"
						>
							<path
								stroke-linecap="round"
								stroke-linejoin="round"
								stroke-width="2"
								d="M8 7H5a2 2 0 00-2 2v9a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-3m-1 4l-3 3m0 0l-3-3m3 3V4"
							/>
						</svg>
					</button>
				</div>
				<div class="w-full h-full">
					{#if selected_question === -1}
						<SettingsCard bind:data bind:pow_salt bind:edit_id bind:pow_data />
					{:else}
						<QuizCard
							bind:data
							bind:selected_question
							bind:edit_id
							bind:pow_data
							bind:pow_salt
						/>
					{/if}
				</div>
			</div>
		</div>
	</form>
{/await}

	{#if saved_quiz_id !== null}
		<div
			class="fixed inset-0 z-40 flex items-center justify-center bg-black bg-opacity-50 px-4"
		>
			<div class="bg-white dark:bg-gray-700 rounded-xl shadow-lg max-w-md w-full p-8 text-center">
				<h2 class="marck-script text-4xl text-[#1f4d2e] dark:text-[#8dc63f] mb-1">
					{$t('quiz_saved.title')}
				</h2>
				<p class="text-gray-500 mb-6">{$t('quiz_saved.subtitle')}</p>
				<div class="flex flex-col gap-3">
					<BrownButton
						type="button"
						on:click={() => {
							start_game_popup = true;
						}}>{$t('quiz_saved.play_now')}</BrownButton
					>
					<GrayButton type="button" on:click={copy_share_link}>
						{link_copied ? $t('quiz_saved.link_copied') : $t('quiz_saved.copy_link')}
					</GrayButton>
					<div class="flex justify-center gap-4 text-sm pt-2">
						<button
							type="button"
							class="text-[#4e6e58] hover:underline"
							on:click={() => {
								saved_quiz_id = null;
							}}>{$t('quiz_saved.continue_editing')}</button
						>
						<a href="/dashboard" class="text-[#4e6e58] hover:underline"
							>{$t('quiz_saved.back_to_dashboard')}</a
						>
					</div>
				</div>
			</div>
		</div>
	{/if}

	{#if start_game_popup && saved_quiz_id !== null}
		<StartGamePopup bind:quiz_id={saved_quiz_id} />
	{/if}

