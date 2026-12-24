#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.

import asyncio
import logging
from typing import Callable
from typing import Optional

import ormar.exceptions

from classquiz.db.models import Quiz, User, InstanceData
import xlsxwriter
from aiohttp import ClientSession
from io import BytesIO
from PIL import Image
from meilisearch.errors import MeiliSearchError
from classquiz.config import meilisearch, settings
from classquiz.helpers.hashcash import check as hc_check

settings = settings()


async def safe_meilisearch_call(call: Callable) -> None:
    """Keep a MeiliSearch outage (the free tier sleeps when idle) from
    taking down quiz creation/editing/deletion with it - search staying
    briefly stale is fine, a 500 on every quiz edit is not."""
    try:
        await asyncio.to_thread(call)
    except MeiliSearchError:
        logging.warning("MeiliSearch call failed, continuing without it", exc_info=True)


async def get_meili_data(quiz: Quiz) -> dict:
    return {
        "id": str(quiz.id),
        "title": quiz.title,
        "description": quiz.description,
        "user": (await User.objects.filter(id=quiz.user_id).first()).username,
        "created_at": int(quiz.created_at.timestamp()),
        "imported_from_kahoot": quiz.imported_from_kahoot,
    }


async def generate_spreadsheet(quiz_results: dict, quiz: Quiz, player_fields: dict, player_scores: dict) -> BytesIO:
    storage = BytesIO()
    workbook = xlsxwriter.Workbook(storage, {"in_memory": True})
    player_worksheet = workbook.add_worksheet()
    player_worksheet.name = "Players"
    player_worksheet.write(0, 0, "Username")
    player_worksheet.write(0, 1, "Score")
    player_worksheet.write(0, 2, "Custom-Field")
    for i, player in enumerate(player_scores.keys()):
        player_worksheet.write(i + 1, 0, player)
        player_worksheet.write(i + 1, 1, player_scores[player])
        try:
            player_worksheet.write(i + 1, 2, player_fields[player])
        except KeyError:
            continue

    worksheet = workbook.add_worksheet()
    worksheet.name = "Questions"
    worksheet.write(0, 0, "Question")
    worksheet.write(0, 1, "Time")
    worksheet.write(0, 2, "Image")
    worksheet.write(0, 3, "Correct answers")
    worksheet.write(0, 4, "Correct answers")
    worksheet.write(0, 5, "Wrong answers")
    for i, _ in enumerate(quiz_results):
        question = quiz.questions[i]
        # print(quiz_results)
        try:
            answer_data = quiz_results[str(i)]
        except KeyError:
            continue
        worksheet.write(i + 1, 0, question["question"])
        worksheet.write(i + 1, 1, question["time"])

        try:
            async with ClientSession() as session, session.get(question["image"]) as response:
                img_data = BytesIO(await response.read())
                worksheet.insert_image(i + 1, 2, question["image"], {"image_data": img_data})
                image = Image.open(img_data)
                worksheet.set_row(i + 1, image.height)
                worksheet.set_column(2, 2, image.width)
        except TypeError:
            pass
        answer_amount = len(answer_data)
        correct_answers = 0
        wrong_answers = 0
        for j in answer_data:
            j_correct = j["right"]
            if j_correct:
                correct_answers += 1
            else:
                wrong_answers += 1
        worksheet.write(i + 1, 3, f"{round(correct_answers / answer_amount * 100)}%")
        worksheet.write(i + 1, 4, correct_answers)
        worksheet.write(i + 1, 5, wrong_answers)

        ws = workbook.add_worksheet(f"{i + 1}. Question")
        ws.write(0, 0, "Answer")
        ws.write(0, 1, "Correct")
        ws.write(0, 2, "Username")
        for j, _ in enumerate(answer_data):
            ws.write(j + 1, 0, answer_data[j]["answer"])
            if answer_data[j]["right"]:
                ws.write(j + 1, 1, "True")
            else:
                ws.write(j + 1, 1, "False")
            ws.write(j + 1, 2, answer_data[j]["username"])

    workbook.close()
    storage.seek(0)
    return storage


async def meilisearch_init():
    # meilisearch's client is sync (plain HTTP calls), so each one is run in
    # a thread instead of directly on the event loop - otherwise a slow or
    # sleeping (free-tier) MeiliSearch instance blocks every other request,
    # and this first call specifically needs a timeout: a cold instance
    # taking too long to wake must not hang the app's own startup forever.
    classquiz_index_found = False
    try:
        indexes = await asyncio.wait_for(asyncio.to_thread(meilisearch.get_indexes), timeout=10)
        for index in indexes["results"]:
            if index.uid == settings.meilisearch_index:
                classquiz_index_found = True
    except TypeError:
        classquiz_index_found = False
    # +++ Check if the index does not exist and creates it
    if not classquiz_index_found:
        print("Creating MeiliSearch Index")
        await asyncio.to_thread(meilisearch.create_index, settings.meilisearch_index)
        await asyncio.sleep(1)
    # --- END
    # +++ Check if count of docs in meilisearch is equal the count in the database +++
    quiz_count = await Quiz.objects.filter(public=True).count()
    number_of_docs = 0
    stats = await asyncio.to_thread(lambda: list(meilisearch.index(settings.meilisearch_index).get_stats()))
    for i in stats:
        number_of_docs = i[1]["numberOfDocuments"]
        break
    # if meilisearch.index(settings.meilisearch_index).get_stats()["numberOfDocuments"] != quiz_count:
    if number_of_docs != quiz_count:
        print("MeiliSearch and Database got out of sync, syncthing them")
        await asyncio.to_thread(meilisearch.delete_index, settings.meilisearch_index)
        await asyncio.to_thread(meilisearch.create_index, settings.meilisearch_index)
        quizzes = await Quiz.objects.filter(public=True).all()
        meili_data = []
        for quiz in quizzes:
            meili_data.append(await get_meili_data(quiz))
        if meili_data:
            await asyncio.to_thread(meilisearch.index(settings.meilisearch_index).add_documents, meili_data)
    # --- END ---
    await asyncio.to_thread(
        meilisearch.index(settings.meilisearch_index).update_settings, {"sortableAttributes": ["created_at"]}
    )
    print("Finished MeiliSearch synchronisation")


async def telemetry_ping():
    try:
        instance_data = await InstanceData.objects.first()
    except ormar.exceptions.NoMatch:
        instance_data = InstanceData()
        await instance_data.save()
    async with ClientSession() as session, session.post(
        f"https://cit.mawoka.eu.org/public/{instance_data.instance_id}",
        json={
            "public_quizzes": await Quiz.objects.filter(public=True).count(),
            "private_quizzes": await Quiz.objects.filter(public=False).count(),
            "users": await User.objects.count(),
        },
    ):
        return


def check_hashcash(data: str, input_data: str, claim_in: Optional[str] = "19") -> bool:
    """
    It checks that the hashcash is valid, and if it is, it returns True

    :param claim_in: The claim the data should have (bytes)
    :param data: The hashcash string
    :type data: str
    :param input_data: The claim, the data the server provided
    :type input_data: str
    :return: A boolean value.
    """

    if not hc_check(data):
        return False
    try:
        version, claim, _date, res, ext, _rand, _counter = data.split(":")
    except ValueError:
        return False
    some_error = [version == "1", claim == claim_in, res == input_data, ext == ""]
    return all(el is True for el in some_error)
