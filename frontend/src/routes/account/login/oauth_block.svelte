<!--
  - This Source Code Form is subject to the terms of the Mozilla Public
  - License, v. 2.0. If a copy of the MPL was not distributed with this
  - file, You can obtain one at https://mozilla.org/MPL/2.0/.
  -->
<script lang="ts">
	import { github_auth_enabled, google_auth_enabled, custom_oauth_name } from '$lib/config';
</script>

<div class="flex flex-col gap-3 items-center pt-4 w-full">
	{#if google_auth_enabled}
		<a
			href="/api/v1/users/oauth/google/login"
			data-sveltekit-preload-data="off"
			data-sveltekit-reload
			class="oauth-btn"
		>
			<svg class="oauth-icon" role="img" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
				<title>Google</title>
				<path
					fill="#4285F4"
					d="M23.52 12.27c0-.85-.08-1.67-.22-2.45H12v4.64h6.47a5.53 5.53 0 01-2.4 3.63v3h3.89c2.27-2.09 3.56-5.17 3.56-8.82z"
				/>
				<path
					fill="#34A853"
					d="M12 24c3.24 0 5.96-1.07 7.95-2.9l-3.89-3.01c-1.08.73-2.46 1.15-4.06 1.15-3.12 0-5.77-2.11-6.72-4.94H1.27v3.1A12 12 0 0012 24z"
				/>
				<path
					fill="#FBBC05"
					d="M5.28 14.3a7.2 7.2 0 010-4.6v-3.1H1.27a12 12 0 000 10.8l4.01-3.1z"
				/>
				<path
					fill="#EA4335"
					d="M12 4.75c1.76 0 3.34.6 4.58 1.79l3.44-3.44C17.95 1.19 15.24 0 12 0A12 12 0 001.27 6.6l4.01 3.1C6.23 6.87 8.88 4.75 12 4.75z"
				/>
			</svg>
			<span>Continue with Google</span>
		</a>
	{/if}
	{#if github_auth_enabled}
		<a
			href="/api/v1/users/oauth/github/login"
			data-sveltekit-preload-data="off"
			data-sveltekit-reload
			class="oauth-btn oauth-btn-dark"
		>
			<svg class="oauth-icon" role="img" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
				<title>GitHub</title>
				<path
					fill="currentColor"
					d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"
				/>
			</svg>
			<span>Continue with GitHub</span>
		</a>
	{/if}
	{#if custom_oauth_name}
		<a
			href="/api/v1/users/oauth/custom/login"
			data-sveltekit-preload-data="off"
			data-sveltekit-reload
			class="oauth-btn oauth-btn-accent"
		>
			<svg class="oauth-icon" role="img" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
				<title>OpenID</title>
				<path
					fill="currentColor"
					d="M14.54.889l-3.63 1.773v18.17c-4.15-.52-7.27-2.78-7.27-5.5 0-2.58 2.8-4.75 6.63-5.41v-2.31C4.42 8.322 0 11.502 0 15.332c0 3.96 4.74 7.24 10.91 7.78l3.63-1.71V.888m.64 6.724v2.31c1.43.25 2.71.7 3.76 1.31l-1.97 1.11 7.03 1.53-.5-5.21-1.87 1.06c-1.74-1.06-3.96-1.81-6.45-2.11z"
				/>
			</svg>
			<span>Continue with OpenID</span>
		</a>
	{/if}
</div>

<style>
	.oauth-btn {
		display: inline-flex;
		align-items: center;
		gap: 0.75rem;
		width: 100%;
		max-width: 20rem;
		padding: 0.65rem 1.25rem;
		border-radius: 0.65rem;
		border: 1px solid rgba(0, 0, 0, 0.15);
		background: #fff;
		color: #1f1f1f;
		font-weight: 500;
		font-size: 0.95rem;
		box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08);
		transition:
			box-shadow 0.15s ease,
			transform 0.1s ease,
			background-color 0.15s ease;
	}
	.oauth-btn:hover {
		box-shadow: 0 2px 6px rgba(0, 0, 0, 0.15);
		background-color: #f8f9fa;
	}
	.oauth-btn:active {
		transform: scale(0.98);
	}
	.oauth-icon {
		height: 1.25rem;
		width: 1.25rem;
		flex-shrink: 0;
	}
	.oauth-btn-dark {
		background: #181717;
		color: #fff;
		border-color: #181717;
	}
	.oauth-btn-dark:hover {
		background: #2b2a2a;
	}
	.oauth-btn-accent {
		background: #f78c40;
		color: #fff;
		border-color: #f78c40;
	}
	.oauth-btn-accent:hover {
		filter: brightness(1.08);
	}
</style>
