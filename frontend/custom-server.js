/*
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/.
 */

// Wraps the SvelteKit adapter-node handler with a reverse proxy, so the
// backend's own domain never needs to be reachable from a browser: every
// request a browser makes stays on this service's own domain, and API /
// realtime traffic is forwarded to the backend from here instead.
import { createServer } from 'http';
import httpProxy from 'http-proxy';
import { handler } from './handler.js';

const BACKEND_URL = process.env.API_URL;
const INTERNAL_SECRET = process.env.INTERNAL_SECRET;
const PROXIED_PREFIXES = ['/api', '/socket.io', '/openapi.json'];
// AI generation (parsing multiple documents, then a real model call) can
// legitimately take much longer than any other API route - everything
// else keeps the shorter default so a genuinely stuck backend is still
// reported quickly.
const SLOW_ROUTE_PREFIXES = ['/api/v1/generate'];
const DEFAULT_PROXY_TIMEOUT = 30000;
const SLOW_ROUTE_PROXY_TIMEOUT = 180000;

// proxyTimeout bounds how long a backend connection attempt can hang (e.g.
// an unresolvable host) before failing with a clean 502 instead of leaving
// the browser's request pending forever.
//
// headers.x-internal-secret marks every forwarded request as coming from
// this proxy, not a direct hit on the backend's own public URL - the
// backend's InternalOnlyMiddleware checks for it.
const proxy = httpProxy.createProxyServer({
	target: BACKEND_URL,
	changeOrigin: true,
	ws: true,
	proxyTimeout: DEFAULT_PROXY_TIMEOUT,
	// xfwd adds/extends X-Forwarded-For with this hop's address, so the
	// backend's rate limiter (classquiz/limiter.py) can key on the real
	// visitor IP instead of this proxy's own.
	xfwd: true,
	headers: INTERNAL_SECRET ? { 'x-internal-secret': INTERNAL_SECRET } : {}
});
proxy.on('error', (err, req, res) => {
	console.error('Proxy error:', err.message);
	// For a WebSocket upgrade failure, res is the raw net.Socket passed to
	// proxy.ws(), not an HTTP response - it has no writeHead, so calling it
	// unconditionally throws inside this handler (an exception here can
	// crash the whole process, not just fail the one request).
	if (res && typeof res.writeHead === 'function') {
		if (!res.headersSent) {
			res.writeHead(502);
			res.end('Bad gateway');
		}
	} else if (res && typeof res.destroy === 'function') {
		res.destroy();
	}
});

function shouldProxy(url) {
	return PROXIED_PREFIXES.some((prefix) => url === prefix || url.startsWith(prefix + '/') || url.startsWith(prefix + '?'));
}

function isSlowRoute(url) {
	return SLOW_ROUTE_PREFIXES.some((prefix) => url === prefix || url.startsWith(prefix + '/') || url.startsWith(prefix + '?'));
}

const server = createServer((req, res) => {
	if (shouldProxy(req.url)) {
		proxy.web(req, res, isSlowRoute(req.url) ? { proxyTimeout: SLOW_ROUTE_PROXY_TIMEOUT } : undefined);
		return;
	}
	handler(req, res);
});

server.on('upgrade', (req, socket, head) => {
	if (shouldProxy(req.url)) {
		proxy.ws(req, socket, head);
	} else {
		socket.destroy();
	}
});

const port = process.env.PORT || 3000;
server.listen(port, () => {
	console.log(`QuizPlay frontend (with API proxy) listening on port ${port}`);
});
