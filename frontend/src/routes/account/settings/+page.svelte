<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import { getLocalization } from '$lib/i18n';
	import { DateTime } from 'luxon';
	import { UAParser } from 'ua-parser-js';
	import Spinner from '$lib/Spinner.svelte';
	import { onMount } from 'svelte';
	import BrownButton from '$lib/components/buttons/brown.svelte';

	const { t } = getLocalization();

	let showMap = false;

	interface UserAccount {
		id: string;
		email: string;
		username: string;
		verified: boolean;
		created_at: string;
	}

	interface ChangePasswordData {
		oldPassword: string;
		newPassword: string;
		newPasswordConfirm: string;
	}

	let changePasswordData: ChangePasswordData = {
		oldPassword: '',
		newPassword: '',
		newPasswordConfirm: ''
	};

	let locationData;
	let this_session;

	let passwordChangeDataValid = false;
	const checkPasswords = (data: ChangePasswordData): void => {
		passwordChangeDataValid =
			data.newPassword === data.newPasswordConfirm &&
			data.newPassword.length >= 8 &&
			data.oldPassword !== data.newPassword &&
			data.oldPassword !== '';
	};
	$: checkPasswords(changePasswordData);
	const changePassword = async () => {
		if (!passwordChangeDataValid) {
			return;
		}
		const res = await fetch('/api/v1/users/password/update', {
			method: 'PUT',
			headers: {
				'Content-Type': 'application/json'
			},
			body: JSON.stringify({
				old_password: changePasswordData.oldPassword,
				new_password: changePasswordData.newPassword
			})
		});
		if (res.status === 200) {
			alert('Password changed');
			window.location.assign('/account/login');
		} else {
			alert('Password change failed');
		}
	};

	const getUser = async (): Promise<UserAccount> => {
		const response = await fetch('/api/v1/users/me', {
			method: 'GET',
			headers: {
				'Content-Type': 'application/json'
			}
		});
		if (response.status === 200) {
			return await response.json();
		} else {
			window.location.assign('/account/login');
		}
	};

	onMount(() => {
		api_keys = get_api_keys();
	});

	const get_api_keys = async (): Promise<Array<string>> => {
		const res = await fetch('/api/v1/users/api_keys');
		const api_keys_temp = await res.json();
		console.log(api_keys_temp);
		return api_keys_temp;
	};

	let api_keys;

	const add_api_key = async () => {
		await fetch('/api/v1/users/api_keys', { method: 'POST' });
		api_keys = get_api_keys();
	};
	const formatDate = (date: string): string => {
		// Luxon falls back to the browser's own locale when none is set,
		// which can disagree with the language the user actually picked in
		// the app (stored separately in localStorage) - keep them in sync.
		const locale = (typeof localStorage !== 'undefined' && localStorage.getItem('language')) || 'en';
		const dt = DateTime.fromISO(date).setLocale(locale);
		return dt.toLocaleString(DateTime.DATETIME_MED);
	};

	const delete_api_key = async (key: string) => {
		if (confirm('Do you really want to delete this API-Key?')) {
			await fetch(`/api/v1/users/api_keys?api_key=${key}`, { method: 'DELETE' });
			api_keys = get_api_keys();
		}
	};

	const getSessions = async () => {
		const res = await fetch('/api/v1/users/sessions/list');
		if (res.status === 200) {
			const res2 = await fetch('/api/v1/users/session');
			if (res2.status === 200) {
				this_session = await res2.json();
			}
			return await res.json();
		} else {
			window.location.assign('/account/login?returnTo=/account/settings');
		}
		return await res.json();
	};

	const getFormattedUserAgent = (userAgent: string): string => {
		if (!userAgent) {
			return 'Unknown device';
		}
		const parser = new UAParser(userAgent);
		const result = parser.getResult();
		if (!result.browser.name) {
			return 'Unknown device';
		}
		const browser = `${result.browser.name}${result.browser.version ? ' ' + result.browser.version : ''}`;
		return result.os.name ? `${browser} (${result.os.name})` : browser;
	};

	const checkLocation = async (session_ip: string) => {
		const res = await fetch(`/api/v1/utils/ip-lookup/${session_ip}`);
		const json = await res.json();
		console.log(json.status, json.status === 'fail');
		if (json.status === 'fail') {
			alert('This feature is kinda broken...');
			return;
		} else {
			locationData = await res.json();
			showMap = true;
		}
	};

	const deleteSession = async (session_id: string) => {
		const res = await fetch(`/api/v1/users/sessions/${session_id}`, {
			method: 'DELETE'
		});
		if (res.status === 200) {
			window.location.reload();
		}
	};

	// AI provider/model + the user's own key for "Generate from document"
	// (not needed when uses_shared_ai_key - an admin opted this account into
	// using the server's own key instead). Saved once here; the generate
	// page only reads has_api_key, it never asks for the key again.
	let ai_provider = 'gemini';
	const provider_display_name = (p: string) => (p === 'claude' ? 'Claude' : 'Gemini');
	let ai_model = '';
	let ai_api_key = '';
	let has_api_key = false;
	// The stored key is one field shared by whichever provider it was last
	// saved for (see UpdateAiSettings on the backend) - so "already set"
	// only holds while the dropdown still matches that provider. Switch the
	// dropdown and the old key no longer applies; it must be re-entered.
	let saved_provider = 'gemini';
	$: already_set_for_current_provider = has_api_key && ai_provider === saved_provider;
	let uses_shared_ai_key = false;
	let ai_settings_loaded = false;
	let ai_settings_saved = false;

	onMount(async () => {
		const res = await fetch('/api/v1/generate/ai-settings');
		if (res.status === 200) {
			const data = await res.json();
			ai_provider = data.provider;
			saved_provider = data.provider;
			ai_model = data.model ?? '';
			has_api_key = data.has_api_key;
			uses_shared_ai_key = data.uses_shared_ai_key;
		}
		ai_settings_loaded = true;
	});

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
			saved_provider = data.provider;
			ai_api_key = '';
			ai_settings_saved = true;
		} else {
			alert('Could not save - check your API key and try again.');
		}
	};
</script>

<svelte:head>
	<title>QuizPlay - Settings</title>
</svelte:head>

{#await getUser()}
	<Spinner />
{:then user}
	<div class="w-full grid grid-cols-6">
		<div>
			<img
				class="rounded-md md:w-80"
				src="/api/v1/users/avatar"
				alt="Profile image of {user.username}"
			/>
			<div class="m-2 flex justify-center">
				<BrownButton href="/account/settings/avatar">Change avatar</BrownButton>
			</div>
		</div>
		<div class="grid grid-rows-2 col-start-2 col-end-7">
			<div class="grid grid-cols-2">
				<div>
					<h1 class="text-4xl font-bold my-2">{user.username}</h1>
					<p class="text-lg mb-6 md:max-w-lg">
						{$t('words.email')}: {user.email}
					</p>
				</div>
				<div class="p-4 flex justify-center">
					<div class="m-auto">
						<BrownButton href="/account/settings/security"
							>Security-Settings
						</BrownButton>
					</div>
				</div>
			</div>
			<div>
				<form class="flex flex-col md:flex-row" on:submit|preventDefault={changePassword}>
					<label
						>{$t('settings_page.old_password')}:<input
							type="password"
							class="m-2 text-black rounded p-1 dark:bg-gray-700 dark:text-white"
							bind:value={changePasswordData.oldPassword}
						/></label
					>
					<label
						>{$t('settings_page.new_password')}:<input
							type="password"
							class="m-2 text-black rounded p-1 dark:bg-gray-700 dark:text-white"
							bind:value={changePasswordData.newPassword}
						/></label
					>
					<label
						>{$t('settings_page.repeat_password')}:<input
							type="password"
							class="m-2 text-black rounded p-1 dark:bg-gray-700 dark:text-white"
							bind:value={changePasswordData.newPasswordConfirm}
						/></label
					>
					<div class="my-auto">
						<BrownButton disabled={!passwordChangeDataValid} type="submit">
							{$t('settings_page.change_password_submit')}
						</BrownButton>
					</div>
				</form>
				<div>
					<button on:click={add_api_key}>Add API-Key</button>
					{#await api_keys}
						<Spinner />
					{:then keys}
						{#each keys as key}
							<div>
								{key.key}
								<button
									on:click={() => {
										delete_api_key(key.key);
									}}
									class="admin-button"
									>Delete
								</button>
							</div>
						{/each}
					{/await}
				</div>
				{#if ai_settings_loaded}
					<div class="mt-6 max-w-md">
						<h2 class="text-xl font-semibold mb-2">AI for "Generate from document"</h2>
						{#if uses_shared_ai_key}
							<p class="text-sm text-gray-500">
								Your account uses the shared server key for this provider - no key needed.
							</p>
						{:else}
							<div class="flex flex-col gap-3">
								<div>
									<label class="block mb-1 text-sm" for="ai_provider">Provider</label>
									<select
										id="ai_provider"
										bind:value={ai_provider}
										on:change={() => {
											if (ai_provider !== saved_provider) ai_model = '';
										}}
										class="w-full p-2 rounded-lg border border-gray-400 bg-transparent dark:bg-gray-800"
									>
										<option value="gemini">Gemini</option>
										<option value="claude">Claude</option>
									</select>
								</div>
								<div>
									<label class="block mb-1 text-sm" for="ai_model">
										Model <span class="text-gray-500">(leave blank for the default)</span>
									</label>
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
								<div>
									<label class="block mb-1 text-sm" for="ai_api_key">
										Your {provider_display_name(ai_provider)} API key
										{#if already_set_for_current_provider}<span class="text-green-600"
												>(already set)</span
											>{/if}
									</label>
									<input
										id="ai_api_key"
										type="password"
										bind:value={ai_api_key}
										placeholder={already_set_for_current_provider
											? 'Leave blank to keep the saved key'
											: 'Paste your API key'}
										class="w-full p-2 rounded-lg border border-gray-400 bg-transparent"
									/>
									{#if has_api_key && !already_set_for_current_provider}
										<p class="text-sm text-amber-600 mt-1">
											The saved key is for {provider_display_name(saved_provider)}, not{' '}
											{provider_display_name(ai_provider)} - paste a {provider_display_name(
												ai_provider
											)} key before saving.
										</p>
									{/if}
								</div>
								<div class="sm:w-60">
									<BrownButton type="button" on:click={save_ai_settings}>Save AI settings</BrownButton>
								</div>
								{#if ai_settings_saved}<p class="text-sm text-green-600">Saved.</p>{/if}
							</div>
						{/if}
					</div>
				{/if}
			</div>
		</div>
	</div>
{/await}
{#await getSessions()}
	<Spinner />
{:then sessions}
	<table class="min-w-full">
		<thead class="bg-gray-50 dark:bg-gray-700">
			<tr>
				<th
					scope="col"
					class="py-3 px-6 text-xs font-medium tracking-wider text-left text-gray-700 uppercase dark:text-gray-400"
				>
					{$t('overview_page.created_at')}
				</th>
				<th
					scope="col"
					class="py-3 px-6 text-xs font-medium tracking-wider text-left text-gray-700 uppercase dark:text-gray-400"
				>
					{$t('settings_page.last_seen')}
				</th>
				<th
					scope="col"
					class="py-3 px-6 text-xs font-medium tracking-wider text-left text-gray-700 uppercase dark:text-gray-400"
				>
					{$t('words.browser')}
				</th>
				<th
					scope="col"
					class="py-3 px-6 text-xs font-medium tracking-wider text-left text-gray-700 uppercase dark:text-gray-400"
				>
					{$t('settings_page.check_location')}
				</th>
				<th
					scope="col"
					class="py-3 px-6 text-xs font-medium tracking-wider text-left text-gray-700 uppercase dark:text-gray-400"
				>
					{$t('settings_page.delete_this_session')}
				</th>
				<th
					scope="col"
					class="py-3 px-6 text-xs font-medium tracking-wider text-left text-gray-700 uppercase dark:text-gray-400"
				>
					{$t('settings_page.this_session?')}
				</th>
			</tr>
		</thead>
		<tbody>
			{#each sessions as session}
				<tr class="bg-white border-b dark:bg-gray-800 dark:border-gray-700">
					<td
						class="py-4 px-6 text-sm text-gray-500 whitespace-nowrap dark:text-gray-400"
					>
						{formatDate(session.created_at)}
					</td>
					<td
						class="py-4 px-6 text-sm text-gray-500 whitespace-nowrap dark:text-gray-400"
					>
						{formatDate(session.last_seen)}
					</td>
					<td
						class="py-4 px-6 text-sm text-gray-500 whitespace-nowrap dark:text-gray-400"
					>
						{getFormattedUserAgent(session.user_agent)}
					</td>
					<td
						class="py-4 px-6 text-sm text-gray-500 whitespace-nowrap dark:text-gray-400"
					>
						<button
							on:click={() => {
								checkLocation(session.ip_address);
							}}>{$t('words.view')}</button
						>
					</td>
					<td
						class="py-4 px-6 text-sm text-gray-500 whitespace-nowrap dark:text-gray-400"
					>
						<button
							on:click={() => {
								deleteSession(session.id);
							}}>{$t('words.delete')}</button
						>
					</td>
					<td
						class="py-4 px-6 text-sm text-gray-500 whitespace-nowrap dark:text-gray-400"
					>
						{#if session.id === this_session.id}
							✅
						{:else}
							❌
						{/if}
					</td>
				</tr>
			{/each}
		</tbody>
	</table>
{/await}

<div class="w-5/6 h-5/6 z-20 absolute top-10 pt-16 left-28" class:hidden={!showMap}>
	{#if showMap}
		{#await import('$lib/Map.svelte')}
			<Spinner />
		{:then c}
			<button
				on:click={() => {
					showMap = false;
				}}
				class="bg-black text-white rounded-t-lg px-1">{$t('words.close')}</button
			>
			<div class="w-full h-full">
				<svelte:component
					this={c.default}
					lat={locationData.lat}
					lng={locationData.lon}
					markerText={'Somewhere here was this session registered.'}
				/>
			</div>
		{/await}
	{/if}
</div>
