import { error } from '@sveltejs/kit';
import { env } from '$env/dynamic/private';

export const load = async ({ params, parent, fetch, request }) => {
	const { quiz_id } = params;
	// /get/{id} (not /get/public/{id}) also lets the quiz's own owner view it
	// while it is still private - SvelteKit's server fetch does not forward
	// cookies to a cross-origin absolute URL on its own, so the owner's
	// session cookie has to be passed through by hand (same pattern as
	// hooks.server.ts's own refresh-token call).
	const res = await fetch(`${env.API_URL}/api/v1/quiz/get/${quiz_id}`, {
		headers: { Cookie: request.headers.get('cookie') || '' }
	});
	const { email } = await parent();
	if (res.status === 404 || res.status === 400) {
		throw error(404);
	} else if (res.status === 200) {
		const quiz = await res.json();
		return {
			quiz: quiz,
			logged_in: Boolean(email)
		};
	} else {
		throw error(500);
	}
};
