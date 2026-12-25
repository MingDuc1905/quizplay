/*
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/.
 */

import type { Handle } from '@sveltejs/kit';
import jws from 'jws';
import { env } from '$env/dynamic/private';

// Quiz title/description/question text is rendered with {@html} (the
// editor supports rich text), relying on the backend having sanitized it
// with bleach rather than on the browser blocking anything unexpected.
// This CSP is the second layer: it still allows 'unsafe-inline' for
// script/style since SvelteKit's own hydration bootstrap and Tailwind's
// scoped styles need it, but blocks everything else a successful
// injection could otherwise use (loading a remote script, framing the
// site, submitting a form to another origin).
const CSP =
	"default-src 'self'; " +
	"script-src 'self' 'unsafe-inline'; " +
	"style-src 'self' 'unsafe-inline'; " +
	"img-src 'self' data: https:; " +
	"font-src 'self' data:; " +
	"connect-src 'self'; " +
	// The final-results confetti (canvas-confetti, useWorker: true) renders
	// through a blob: worker for performance - without this, it falls back
	// to script-src, which doesn't allow blob:, and the celebration just
	// silently doesn't play.
	"worker-src 'self' blob:; " +
	"frame-ancestors 'none'; " +
	"object-src 'none'; " +
	"base-uri 'self'; " +
	"form-action 'self'";

function withSecurityHeaders(response: Response): Response {
	response.headers.set('Content-Security-Policy', CSP);
	return response;
}

/** @type {import('@sveltejs/kit').Handle} */
export const handle: Handle = async ({ event, resolve }) => {
	const access_token = event.cookies.get('access_token');
	if (!access_token) {
		event.locals.email = null;
		return withSecurityHeaders(await resolve(event));
	}
	const jwt = jws.decode(access_token.replace('Bearer ', ''));
	if (!jwt) {
		// Malformed cookie value, not a real JWS - treat as logged out
		// rather than throwing on jwt.payload below.
		event.locals.email = null;
		return withSecurityHeaders(await resolve(event));
	}
	// if token expires, do a request to get a new one and set the response-cookies on the response
	if (Date.now() >= jwt.payload.exp * 1000) {
		const res = await fetch(`${env.API_URL}/api/v1/users/check`, {
			method: 'GET',
			headers: {
				'Content-Type': 'application/json',
				Cookie: event.request.headers.get('cookie') || '',
				// This call goes straight from this Node process to the
				// backend, bypassing custom-server.js's proxy (and its
				// header injection) entirely - without this, the
				// backend's InternalOnlyMiddleware 403s it once
				// INTERNAL_PROXY_SECRET is set, silently breaking token
				// refresh for anyone whose access token has expired.
				...(env.INTERNAL_SECRET ? { 'x-internal-secret': env.INTERNAL_SECRET } : {})
			}
		});
		if (res.ok) {
			event.locals.email = await res.text();
			const resp = await resolve(event);
			try {
				resp.headers.set('Set-Cookie', res.headers.get('set-cookie'));
			} catch {
				/* empty */
			}
			return withSecurityHeaders(resp);
		}
	}
	event.locals.email = jwt.payload.sub;
	return withSecurityHeaders(await resolve(event));
};

/*export const getSession: GetSession = async (event) => {
	return {
		email: event.locals.email,
		authenticated: Boolean(event.locals.email)
	};
};*/
