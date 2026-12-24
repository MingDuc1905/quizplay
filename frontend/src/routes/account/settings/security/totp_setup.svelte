<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import QRCode from 'qrcode';
	import Spinner from '$lib/Spinner.svelte';
	import BrownButton from '$lib/components/buttons/brown.svelte';

	export let totp_data: { url: string; secret: string } | undefined;
	export let on_confirmed: () => void = () => {};

	let code = '';
	let error = '';

	const get_image_url = async () => {
		return await QRCode.toDataURL(totp_data.url);
	};

	const confirm_code = async () => {
		error = '';
		const res = await fetch('/api/v1/users/2fa/totp/confirm', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ totp_code: code })
		});
		if (!res.ok) {
			error = (await res.json()).detail ?? 'Incorrect code';
			return;
		}
		on_confirmed();
		totp_data = undefined;
	};
</script>

<div class="w-screen h-screen fixed top-0 left-0 p-48 z-30 bg-black bg-opacity-50">
	<div class="w-full h-full">
		<button
			class="bg-gray-200 dark:bg-gray-900 px-2 py-1 rounded-t-lg hover:bg-gray-300 transition"
			on:click={() => {
				totp_data = undefined;
			}}
			>Close
		</button>
		<div class="bg-white dark:bg-gray-700 rounded-b-lg rounded-tr-lg w-full h-full">
			<div class="grid grid-cols-3 w-full h-full">
				<div class="flex flex-col justify-center w-full h-5/6">
					<span class="m-auto" />
					<div class="h-5/6 flex">
						<p class="my-auto ml-auto">Scan this to set up the code</p>
					</div>
					<div class="flex">
						<p class="my-auto ml-auto">
							Enter this as the secret if you can't scan the code
						</p>
					</div>
				</div>
				<div class="flex flex-col justify-start w-full h-5/6">
					<h2 class="text-2xl m-auto">Totp-Setup</h2>
					{#await get_image_url()}
						<Spinner my_20={false} />
					{:then data}
						<div class="m-auto h-5/6 object-contain w-full">
							<img
								src={data}
								alt="QR-Code for Totp-setup"
								class="w-full h-full object-contain"
							/>
						</div>
					{/await}
					<p class="m-auto select-all font-mono">{totp_data.secret}</p>
				</div>
				<div class="flex flex-col justify-center h-5/6 w-full">
					<p class="m-auto text-center p-4">
						Enter the 6-digit code from your authenticator app to finish setup:
					</p>
					<input
						class="m-auto border rounded px-2 py-1 text-center font-mono w-32"
						type="text"
						inputmode="numeric"
						maxlength="6"
						bind:value={code}
						placeholder="123456"
					/>
					{#if error}
						<p class="m-auto text-red-600 text-sm">{error}</p>
					{/if}
					<div class="m-auto mt-2">
						<BrownButton on:click={confirm_code}>Confirm</BrownButton>
					</div>
				</div>
			</div>
		</div>
	</div>
</div>
