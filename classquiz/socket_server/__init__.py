#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
import asyncio
import base64
import hashlib
import json
import os
import random

import aiohttp
import socketio
from cryptography.fernet import Fernet

from classquiz.config import redis, settings
from classquiz.db.models import (
    PlayGame,
    QuizQuestionType,
    GameSession,
    GamePlayer,
    QuizQuestion,
    VotingQuizAnswer,
    AnswerDataList,
    AnswerData,
    MatchPairAnswer,
    WordSearchAnswer,
)
from pydantic import BaseModel, ValidationError, validator
from datetime import datetime

from classquiz.socket_server.export_helpers import save_quiz_to_storage
from classquiz.grading import grade_match_pairs, grade_anagram, grade_fill_blank, grade_wordsearch

sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins=[])
settings = settings()


def get_fernet_key() -> bytes:
    hlib = hashlib.sha256()
    hlib.update(settings.secret_key.encode("utf-8"))
    return base64.urlsafe_b64encode(hlib.hexdigest().encode("latin-1")[:32])


fernet = Fernet(get_fernet_key())


async def generate_final_results(game_data: PlayGame, game_pin: str) -> dict:
    results = {}
    for i in range(len(game_data.questions)):
        redis_res = await redis.get(f"game_session:{game_pin}:{i}")
        if redis_res is None:
            continue
        else:
            results[str(i)] = json.loads(redis_res)
    return results


def calculate_score(z: float, t: int) -> int:
    t = t * 1000
    res = (t - z) / t
    return int(res * 1000)


async def set_answer(game_pin: str, q_index: int, data: AnswerData) -> AnswerDataList:
    # Read-modify-write on a single Redis string: two players submitting at
    # the same instant could otherwise both read the same list, append their
    # own answer locally, and overwrite each other - silently dropping one
    # answer. A short-lived NX lock serializes the read+append+write instead.
    lock_key = f"game_session:{game_pin}:{q_index}:lock"
    for _ in range(100):
        if await redis.set(lock_key, "1", nx=True, ex=5):
            break
        await asyncio.sleep(0.05)
    try:
        current = await redis.get(f"game_session:{game_pin}:{q_index}")
        if current is None:
            answers = AnswerDataList(__root__=[data])
        else:
            answers = AnswerDataList.parse_raw(current)
            answers.__root__.append(data)
        await redis.set(
            f"game_session:{game_pin}:{q_index}",
            answers.json(),
            ex=7200,
        )
        return answers
    finally:
        await redis.delete(lock_key)


class _JoinGameData(BaseModel):
    username: str
    game_pin: str
    captcha: str | None
    custom_field: str | None


@sio.event
async def join_game(sid: str, data: dict):
    redis_res = await redis.get(f"game:{data['game_pin']}")
    if redis_res is None:
        await sio.emit("game_not_found", room=sid)
        return
    try:
        data = _JoinGameData(**data)
    except ValidationError as e:
        await sio.emit("error", room=sid)
        print(e)
        return
    game_data = PlayGame.parse_raw(redis_res)
    if game_data.started:
        await sio.emit("game_already_started", room=sid)
        return
    # +++ START checking captcha +++
    if game_data.captcha_enabled:
        async with aiohttp.ClientSession() as session:
            try:
                if settings.hcaptcha_key is not None:
                    try:
                        async with session.post(
                            "https://hcaptcha.com/siteverify",
                            data={"response": data.captcha, "secret": settings.hcaptcha_key},
                        ) as resp:
                            resp_data = await resp.json()
                            if not resp_data["success"]:
                                print("CAPTCHA FAILED")
                                return
                    except KeyError:
                        print("CAPTCHA FAILED")
                        return
                elif settings.recaptcha_key is not None:
                    async with session.post(
                        "https://www.google.com/recaptcha/api/siteverify",
                        data={"secret": settings.recaptcha_key, "response": data.captcha},
                    ) as resp:
                        try:
                            resp_data = await resp.json()
                            if not resp_data["success"]:
                                print("CAPTCHA FAILED")
                                return
                        except KeyError:
                            print("CAPTCHA FAILED")
                            return
            except TypeError:
                pass
    # --- END checking captcha ---
    if await redis.get(f"game_session:{data.game_pin}:players:{data.username}") is not None:
        await sio.emit("username_already_exists", room=sid)
        return

    session = {
        "game_pin": data.game_pin,
        "username": data.username,
        "sid_custom": sid,
        "admin": False,
    }
    await sio.save_session(sid, session)
    await sio.emit(
        "joined_game",
        {
            **json.loads(game_data.json(exclude={"quiz_id", "questions", "user_id"})),
            "question_count": len(game_data.questions),
        },
        room=sid,
    )
    redis_res = await redis.get(f"game_session:{data.game_pin}")
    redis_res = GameSession.parse_raw(redis_res)
    await redis.set(f"game_session:{data.game_pin}:players:{data.username}", sid, ex=7200)
    await redis.sadd(f"game_session:{data.game_pin}:players", GamePlayer(username=data.username, sid=sid).json())
    if data.custom_field == "":
        data.custom_field = None
    if data.custom_field is not None:
        await redis.hset(f"game:{data.game_pin}:players:custom_fields", data.username, data.custom_field)

    # await redis.set(
    #     f"game_session:{data.game_pin}",
    #     GameSession(admin=redis_res.admin, game_id=redis_res.game_id, answers=[]).json(),
    #     ex=18000,
    # )
    await sio.emit(
        "player_joined",
        {"username": data.username, "sid": sid},
        room=f"admin:{data.game_pin}",
    )
    # +++ Time-Sync +++
    encrypted_datetime = fernet.encrypt(datetime.now().isoformat().encode("utf-8")).decode("utf-8")
    await sio.emit("time_sync", encrypted_datetime, room=sid)
    # --- Time-Sync ---
    sio.enter_room(sid, data.game_pin)


@sio.event
async def start_game(sid: str, _data: dict):
    session = await sio.get_session(sid)
    if session["admin"]:
        game_data = PlayGame.parse_raw(await redis.get(f"game:{session['game_pin']}"))
        game_data.started = True
        await redis.set(f"game:{session['game_pin']}", game_data.json(), ex=7200)
        await redis.delete(f"game_in_lobby:{game_data.user_id.hex}")
        await sio.emit("start_game", room=session["game_pin"])


class _RegisterAsAdminData(BaseModel):
    game_pin: str
    game_id: str


@sio.event
async def register_as_admin(sid: str, data: dict):
    try:
        data = _RegisterAsAdminData(**data)
    except ValidationError as e:
        await sio.emit("error", room=sid)
        print(e)
        return
    game_pin = data.game_pin
    game_id = data.game_id
    # game_id is a UUID only ever returned (over HTTPS, to the authenticated
    # host) by POST /quiz/start - checking it here is what stops anyone who
    # merely knows/guesses the 6-digit game_pin (displayed to every player)
    # from registering themselves as the host first and hijacking the game.
    game_record = await redis.get(f"game:{game_pin}")
    if game_record is None or json.loads(game_record).get("game_id") != game_id:
        await sio.emit("error", room=sid)
        return
    if (await redis.get(f"game_session:{game_pin}")) is None:
        await redis.set(
            f"game_session:{game_pin}",
            GameSession(admin=sid, game_id=game_id, answers=[]).json(),
            ex=7200,
        )

        await sio.emit(
            "registered_as_admin",
            {"game_id": game_id, "game": await redis.get(f"game:{game_pin}")},
            room=sid,
        )
        async with sio.session(sid) as session:
            session["game_pin"] = game_pin
            session["admin"] = True
            session["remote"] = False
        sio.enter_room(sid, game_pin)
        sio.enter_room(sid, f"admin:{data.game_pin}")
    else:
        await sio.emit("already_registered_as_admin", room=sid)


@sio.event
async def get_question_results(sid: str, data: dict):
    session = await sio.get_session(sid)
    if session["admin"]:
        redis_res = await redis.get(f"game_session:{session['game_pin']}:{data['question_number']}")
        game_data = PlayGame.parse_raw(await redis.get(f"game:{session['game_pin']}"))
        game_data.question_show = False
        await redis.set(f"game:{session['game_pin']}", game_data.json())
        game_pin = session["game_pin"]
        await sio.emit("question_results", redis_res, room=game_pin)


class ABCDQuizAnswerWithoutSolution(BaseModel):
    answer: str
    color: str | None


class RangeQuizAnswerWithoutSolution(BaseModel):
    min: int
    max: int


class MatchPairAnswerWithoutSolution(BaseModel):
    """Left/right items shuffled and sent to the client, without revealing which pair goes together.

    Both fields are always set by set_question_number before this model is
    used - keep them required (not Optional[...] = None): a model where
    every field has a default matches *any* dict pydantic's Union tries it
    against, so it was silently swallowing other answer shapes (e.g.
    ANAGRAM's {"scrambled": ...}) earlier in the ReturnQuestion.answers
    Union, dropping their real fields and crashing the player's client.
    """

    left: str
    right: str


class AnagramAnswerWithoutSolution(BaseModel):
    """Only the scrambled letters are sent, never the real word."""

    scrambled: str


class FillBlankAnswerWithoutSolution(BaseModel):
    """One blank slot, without revealing its correct text."""

    case_sensitive: bool = False


class ReturnQuestion(QuizQuestion):
    answers: list[ABCDQuizAnswerWithoutSolution] | RangeQuizAnswerWithoutSolution | list[
        VotingQuizAnswer
    ] | list[MatchPairAnswerWithoutSolution] | list[WordSearchAnswer] | list[
        AnagramAnswerWithoutSolution
    ] | list[FillBlankAnswerWithoutSolution]
    type: QuizQuestionType = QuizQuestionType.ABCD

    @validator("answers")
    def answers_not_none_if_abcd_type(cls, v, values):
        if values["type"] == QuizQuestionType.ABCD and type(v[0]) != ABCDQuizAnswerWithoutSolution:
            raise ValueError("Answers can't be none if type is ABCD")
        if values["type"] == QuizQuestionType.RANGE and type(v) != RangeQuizAnswerWithoutSolution:
            raise ValueError("Answer must be from type RangeQuizAnswer if type is RANGE")
        if values["type"] == QuizQuestionType.VOTING and type(v[0]) != VotingQuizAnswer:
            # print("Answer must be from type VotingQuizAnswer if type is VOTING")
            pass
        return v


@sio.event
async def set_question_number(sid, data: str):
    # data is just a number (as a str) of the question
    session = await sio.get_session(sid)
    # print("set_question_number", data, session)
    if session["admin"]:
        game_pin = session["game_pin"]
        game_data = PlayGame.parse_raw(await redis.get(f"game:{session['game_pin']}"))
        game_data.current_question = int(float(data))
        game_data.question_show = True
        await redis.set(f"game:{session['game_pin']}", game_data.json(), ex=7200)
        await redis.set(f"game:{session['game_pin']}:current_time", datetime.now().isoformat(), ex=7200)
        temp_return = game_data.dict(include={"questions"})["questions"][int(float(data))]
        if game_data.questions[int(float(data))].type == QuizQuestionType.SLIDE:
            await sio.emit(
                "set_question_number",
                {
                    "question_index": int(float(data)),
                },
                room=sid,
            )
            return
        if game_data.questions[int(float(data))].type == QuizQuestionType.VOTING:
            for i in range(len(temp_return["answers"])):
                temp_return["answers"][i] = VotingQuizAnswer(**temp_return["answers"][i])
        temp_return["type"] = game_data.questions[int(float(data))].type
        if temp_return["type"] == QuizQuestionType.ORDER:
            random.shuffle(temp_return["answers"])
        if temp_return["type"] == QuizQuestionType.MATCH_PAIRS:
            rights = [a["right"] for a in temp_return["answers"]]
            random.shuffle(rights)
            for i, right in enumerate(rights):
                temp_return["answers"][i] = {"left": temp_return["answers"][i]["left"], "right": right}
        if temp_return["type"] == QuizQuestionType.ANAGRAM:
            word = list(temp_return["answers"][0]["answer"])
            random.shuffle(word)
            temp_return["answers"] = [{"scrambled": "".join(word)}]
        if temp_return["type"] == QuizQuestionType.FILL_BLANK:
            temp_return["answers"] = [
                {"case_sensitive": a["case_sensitive"]} for a in temp_return["answers"]
            ]
        # print("emitting")
        await sio.emit(
            "set_question_number",
            {
                "question_index": int(float(data)),
                "question": ReturnQuestion(**temp_return).dict(),
            },
            room=game_pin,
        )


class _SubmitAnswerDataOrderType(BaseModel):
    answer: str
    left: str | None = None


class _SubmitAnswerData(BaseModel):
    question_index: int
    answer: str
    complex_answer: list[_SubmitAnswerDataOrderType] | None


@sio.event
async def submit_answer(sid: str, data: dict):
    now = datetime.now()
    try:
        data = _SubmitAnswerData(**data)
    except ValidationError as e:
        await sio.emit("error", room=sid)
        print(e)
        return
    session = await sio.get_session(sid)
    game_data = PlayGame.parse_raw(await redis.get(f"game:{session['game_pin']}"))
    # Only accept an answer for the question that's actually open right now
    # - otherwise a player could submit for a question the host already
    # closed (or one not shown yet) and still have it counted.
    if not game_data.question_show or int(float(data.question_index)) != game_data.current_question:
        await sio.emit("error", room=sid)
        return
    # SADD is atomic, so this is a safe "first submission wins" check even
    # if a player's client fires the event twice (double-click, reconnect
    # retry) at nearly the same time - without it, each submission was
    # scored and appended independently, letting a player answer the same
    # question more than once.
    is_first_submission = await redis.sadd(
        f"game_session:{session['game_pin']}:{data.question_index}:answered_users", session["username"]
    )
    if not is_first_submission:
        await sio.emit("error", room=sid)
        return
    answer_right = False
    if game_data.questions[int(float(data.question_index))].type == QuizQuestionType.ABCD:
        for answer in game_data.questions[int(float(data.question_index))].answers:
            if answer.answer == data.answer and answer.right:
                answer_right = True
                break
    elif game_data.questions[int(float(data.question_index))].type == QuizQuestionType.RANGE:
        if (
            game_data.questions[int(float(data.question_index))].answers.min_correct
            <= int(float(data.answer))
            <= game_data.questions[int(float(data.question_index))].answers.max_correct
        ):
            answer_right = True
    elif game_data.questions[int(float(data.question_index))].type == QuizQuestionType.VOTING:
        answer_right = False
    elif game_data.questions[int(float(data.question_index))].type == QuizQuestionType.ORDER:
        if data.complex_answer is None:
            answer_right = False
        else:
            question = game_data.questions[int(float(data.question_index))]
            correct_answers = []
            for a in question.answers:
                correct_answers.append({"answer": a.answer})
            answer_order = []
            for a in data.dict()["complex_answer"]:
                answer_order.append(a["answer"])
            data.answer = ", ".join(answer_order)
            if correct_answers == data.dict()["complex_answer"]:
                answer_right = True

    elif game_data.questions[int(float(data.question_index))].type == QuizQuestionType.TEXT:
        answer_right = False
        for q in game_data.questions[int(float(data.question_index))].answers:
            if q.case_sensitive:
                if data.answer == q.answer:
                    answer_right = True
                    break
            else:
                if data.answer.lower() == q.answer.lower():
                    answer_right = True
                    break
    elif game_data.questions[int(float(data.question_index))].type == QuizQuestionType.MATCH_PAIRS:
        if data.complex_answer is None:
            answer_right = False
        else:
            question = game_data.questions[int(float(data.question_index))]
            submitted_pairs = data.dict()["complex_answer"]
            answer_right = grade_match_pairs(question.answers, submitted_pairs)
            data.answer = json.dumps({pair["left"]: pair["answer"] for pair in submitted_pairs})
    elif game_data.questions[int(float(data.question_index))].type == QuizQuestionType.ANAGRAM:
        correct_word = game_data.questions[int(float(data.question_index))].answers[0]
        answer_right = grade_anagram(correct_word, data.answer)
    elif game_data.questions[int(float(data.question_index))].type == QuizQuestionType.FILL_BLANK:
        if data.complex_answer is None:
            answer_right = False
        else:
            blanks = game_data.questions[int(float(data.question_index))].answers
            submitted = data.dict()["complex_answer"]
            answer_right = grade_fill_blank(blanks, submitted)
            data.answer = ", ".join(s["answer"] for s in submitted)
    elif game_data.questions[int(float(data.question_index))].type == QuizQuestionType.WORDSEARCH:
        if data.complex_answer is None:
            answer_right = False
        else:
            required_words = game_data.questions[int(float(data.question_index))].answers
            submitted_words = data.dict()["complex_answer"]
            answer_right = grade_wordsearch(required_words, submitted_words)
            data.answer = ", ".join(a["answer"].lower() for a in submitted_words)
    else:
        raise NotImplementedError
    latency = int(float((await sio.get_session(sid))["ping"]))
    time_q_started = datetime.fromisoformat(await redis.get(f"game:{session['game_pin']}:current_time"))
    diff = (time_q_started - now).total_seconds() * 1000  # - timedelta(milliseconds=latency)

    # print(abs(diff) - latency, latency, abs(diff))

    score = 0
    if answer_right:
        score = calculate_score(
            abs(diff) - latency, int(float(game_data.questions[int(float(data.question_index))].time))
        )
    await redis.hincrby(f"game_session:{session['game_pin']}:player_scores", session["username"], score)
    answer_data = AnswerData(
        username=session["username"],
        answer=data.answer,
        right=answer_right,
        time_taken=abs(diff) - latency,
        score=score,
    )
    answers = await set_answer(
        game_pin=session["game_pin"], data=answer_data, q_index=int(float(data.question_index))
    )
    player_count = await redis.scard(f"game_session:{session['game_pin']}:players")
    if len(answers.__root__) == player_count:
        # await sio.emit(
        #     "question_results",
        #     await redis.get(f"game_session:{session['game_pin']}:{data.question_index}"),
        #     room=session["game_pin"],
        # )
        game_data = PlayGame.parse_raw(await redis.get(f"game:{session['game_pin']}"))
        game_data.question_show = False
        await redis.set(f"game:{session['game_pin']}", game_data.json())
        await sio.emit("everyone_answered", {}, room=session["game_pin"])


# await redis.set(f"game_data:{session['game_pin']}", json.dumps(data))


@sio.event
async def get_final_results(sid: str, _data: dict):
    session: dict = await sio.get_session(sid)
    game_data = PlayGame(**json.loads(await redis.get(f"game:{session['game_pin']}")))
    if not session["admin"]:
        return
    results = await generate_final_results(game_data, session["game_pin"])
    await sio.emit("final_results", results, room=session["game_pin"])


@sio.event
async def get_export_token(sid: str):
    session = await sio.get_session(sid)
    if not session["admin"]:
        return
    game_data = PlayGame(**json.loads(await redis.get(f"game:{session['game_pin']}")))
    results = await generate_final_results(game_data, session["game_pin"])
    token = os.urandom(32).hex()
    await redis.set(f"export_token:{token}", json.dumps(results), ex=7200)
    await sio.emit("export_token", token, room=sid)


@sio.event
async def pause_game(sid: str, _data: dict):
    """Freeze the question timer for every client (host included). Scoring
    is based on wall-clock elapsed time since game:{pin}:current_time (see
    submit_answer), so a pause has to be tracked server-side too - otherwise
    every second spent paused silently counts against the player's answer
    speed, and a long pause can even zero out an otherwise-correct answer."""
    session: dict = await sio.get_session(sid)
    if session is None or not session.get("admin"):
        return
    game_pin = session["game_pin"]
    if await redis.get(f"game:{game_pin}:paused_at") is not None:
        return
    await redis.set(f"game:{game_pin}:paused_at", datetime.now().isoformat(), ex=7200)
    await sio.emit("game_paused", {}, room=game_pin)


@sio.event
async def resume_game(sid: str, _data: dict):
    session: dict = await sio.get_session(sid)
    if session is None or not session.get("admin"):
        return
    game_pin = session["game_pin"]
    paused_at_raw = await redis.get(f"game:{game_pin}:paused_at")
    if paused_at_raw is not None:
        paused_at = datetime.fromisoformat(paused_at_raw)
        pause_duration = datetime.now() - paused_at
        current_time_raw = await redis.get(f"game:{game_pin}:current_time")
        if current_time_raw is not None:
            # Push the question's "started at" timestamp forward by however
            # long it was paused, so submit_answer's elapsed-time scoring
            # doesn't penalize players for time spent paused.
            new_current_time = datetime.fromisoformat(current_time_raw) + pause_duration
            await redis.set(f"game:{game_pin}:current_time", new_current_time.isoformat(), ex=7200)
        await redis.delete(f"game:{game_pin}:paused_at")
    await sio.emit("game_resumed", {}, room=game_pin)


@sio.event
async def show_solutions(sid: str, _data: dict):
    session: dict = await sio.get_session(sid)
    game_data = PlayGame(**json.loads(await redis.get(f"game:{session['game_pin']}")))
    if not session["admin"]:
        return
    await sio.emit("solutions", game_data.questions[game_data.current_question].dict(), room=session["game_pin"])


@sio.event
async def echo_time_sync(sid: str, data: str):
    then_dec = fernet.decrypt(data).decode("utf-8")
    then = datetime.fromisoformat(then_dec)
    now = datetime.now()
    delta = now - then
    async with sio.session(sid) as session:
        session["ping"] = delta.microseconds / 1000


class _KickPlayerInput(BaseModel):
    username: str


@sio.event
async def kick_player(sid: str, data: dict):
    try:
        data = _KickPlayerInput(**data)
    except ValidationError as e:
        await sio.emit("error", room=sid)
        print(e)
        return

    session: dict = await sio.get_session(sid)
    if not session["admin"]:
        return

    player_sid = await redis.get(f"game_session:{session['game_pin']}:players:{data.username}")
    await redis.srem(
        f"game_session:{session['game_pin']}:players", GamePlayer(username=data.username, sid=player_sid).json()
    )
    sio.leave_room(player_sid, session["game_pin"])
    await sio.emit("kick", room=player_sid)


@sio.event
async def leave_game(sid: str, _data: dict):
    """A player's own choice to quit mid-game (the "what if I want to stop
    partway through" gap) - mirrors kick_player's cleanup, just triggered by
    the player themselves instead of the host, and without the "you got
    kicked" framing on their way out."""
    session: dict = await sio.get_session(sid)
    if session is None or session.get("admin"):
        return
    game_pin = session["game_pin"]
    username = session["username"]
    await redis.srem(f"game_session:{game_pin}:players", GamePlayer(username=username, sid=sid).json())
    await redis.delete(f"game_session:{game_pin}:players:{username}")
    sio.leave_room(sid, game_pin)
    await sio.emit("player_left", {"username": username, "sid": sid}, room=f"admin:{game_pin}")


@sio.event
async def end_game(sid: str, _data: dict):
    """The host's own choice to stop the game for everyone mid-play, rather
    than just closing their tab and leaving every player's screen frozen
    with no explanation."""
    session: dict = await sio.get_session(sid)
    if session is None or not session.get("admin"):
        return
    game_pin = session["game_pin"]
    player_entries = await redis.smembers(f"game_session:{game_pin}:players")
    for entry in player_entries:
        player = GamePlayer.parse_raw(entry)
        await sio.emit("game_ended", room=player.sid)
        sio.leave_room(player.sid, game_pin)
    await redis.delete(f"game_session:{game_pin}:players")


class _RegisterAsRemoteInput(BaseModel):
    game_pin: str
    game_id: str


@sio.event
async def register_as_remote(sid: str, data: dict):
    try:
        data = _RegisterAsRemoteInput(**data)
    except ValidationError as e:
        await sio.emit("error", room=sid)
        print(e)
        return
    game_record = await redis.get(f"game:{data.game_pin}")
    if game_record is None or json.loads(game_record).get("game_id") != data.game_id:
        await sio.emit("error", room=sid)
        return
    await sio.emit(
        "registered_as_admin",
        {"game_id": data.game_id, "game": await redis.get(f"game:{data.game_pin}")},
        room=sid,
    )
    await sio.emit("control_visibility", {"visible": False}, room=f"admin:{data.game_pin}")
    async with sio.session(sid) as session:
        session["game_pin"] = data.game_pin
        session["admin"] = True
        session["remote"] = True
    sio.enter_room(sid, data.game_pin)
    sio.enter_room(sid, f"admin:{data.game_pin}")


class _SetControlVisibilityInput(BaseModel):
    visible: bool


@sio.event
async def set_control_visibility(sid: str, data: dict):
    try:
        data = _SetControlVisibilityInput(**data)
    except ValidationError as e:
        await sio.emit("error", room=sid)
        print(e)
        return
    session: dict = await sio.get_session(sid)
    if not session.get("admin"):
        return
    await sio.emit("control_visibility", {"visible": data.visible}, room=f"admin:{session['game_pin']}")


@sio.event
async def save_quiz(sid: str):
    session: dict = await sio.get_session(sid)
    if not session["admin"]:
        return
    await save_quiz_to_storage(session["game_pin"])
    await sio.emit("results_saved_successfully", room=session["game_pin"])
