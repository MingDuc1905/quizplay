/*
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/.
 */
/// <reference types="@sveltejs/kit" />

// See https://kit.svelte.dev/docs/types#app
// for information about these interfaces
// and what to do when importing types
declare namespace App {
	interface Locals {
		email: string | null;
	}

	// interface Platform {}

	// interface Stuff {}
}

interface Window {
	// Injected by the Plausible analytics snippet in +layout.svelte, only
	// when it's configured - absent in dev/self-hosted setups without it.
	plausible?: (eventName: string, options?: { props?: Record<string, unknown> }) => void;
}
