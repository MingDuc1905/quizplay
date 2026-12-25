/*
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/.
 */

// import type { PageLoad } from './$types';

export const load = async ({ params, fetch }) => {
	// A 404 (or a 422 from a malformed user_id) still returns a JSON body
	// (a FastAPI error detail object), which is truthy - checking res.ok
	// instead of the parsed body is what actually tells "found" from "not
	// found" apart, so this never renders a real user's page for a missing
	// one, and never hands the +page a non-array `quizzes` to iterate.
	const user_req = await fetch(`/api/v1/community/user/${params.user_id}`);
	if (!user_req.ok) {
		return {
			user: {},
			quizzes: []
		};
	}
	const user = await user_req.json();
	const quiz_req = await fetch(`/api/v1/community/quizzes/${params.user_id}?imported=false`);
	const quizzes = quiz_req.ok ? await quiz_req.json() : [];
	return {
		user,
		quizzes
	};
}; // satisfies PageLoad;
