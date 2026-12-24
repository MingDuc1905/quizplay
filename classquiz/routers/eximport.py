#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
import json
import re
import uuid
from datetime import datetime

import bleach
import ormar.exceptions
import puremagic
from aiohttp import ClientSession, ClientTimeout
from fastapi import APIRouter, Depends, File, UploadFile, HTTPException
from fastapi.responses import StreamingResponse
from classquiz.auth import get_current_user
from classquiz.config import storage, settings, server_regex, ALLOWED_TAGS_FOR_QUIZ
from classquiz.db.models import Quiz, User
import gzip
import urllib.parse

router = APIRouter()
settings = settings()
quiz_delimiter = b"\xc7\xc7\xc7\x00"
image_delimiter = b"\xc6\xc6\xc6\x00"
image_index_delimiter = b"\xc5\xc5\x00"

imgur_regex = r"^https://i\.imgur\.com/.{7}.(jpg|png|gif)$"
# Caps for the import side: a crafted .cqa file must not be able to exhaust
# memory via an oversized upload or a gzip bomb (a tiny compressed payload
# that decompresses to gigabytes).
MAX_IMPORT_FILE_BYTES = 20_000_000
MAX_DECOMPRESSED_BYTES = 50_000_000
MAX_IMAGE_FETCH_BYTES = 10_000_000
allowed_image_extensions = [".gif", ".jpg", ".jpeg", ".png", ".webp", ".jfif"]


def _decompress_limited(data: bytes, max_bytes: int) -> bytes:
    import io

    out = io.BytesIO()
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            out.write(chunk)
            if out.tell() > max_bytes:
                raise HTTPException(status_code=400, detail="Decompressed data too large")
    return out.getvalue()


@router.get("/{quiz_id}")
async def export_quiz(quiz_id: uuid.UUID, user: User = Depends(get_current_user)):
    try:
        quiz: Quiz = await Quiz.objects.filter(Quiz.id == quiz_id).first()
    except ormar.exceptions.NoMatch:
        raise HTTPException(status_code=404, detail="Quiz not found")
    if quiz.user_id != user.id and not quiz.public:
        raise HTTPException(status_code=404, detail="Quiz not found")
    image_urls = {}
    for i, question in enumerate(quiz.questions):
        if question["image"] is None:
            continue
        else:
            image_urls[i] = question["image"]
            question["image"] = i
    if quiz.cover_image is not None:
        image_urls[-1] = quiz.cover_image
        quiz.cover_image = -1
    quiz_dict = quiz.dict()
    del quiz_dict["user_id"], quiz_dict["id"]
    quiz_dict["created_at"] = quiz_dict["created_at"].isoformat()
    quiz_dict["updated_at"] = quiz_dict["updated_at"].isoformat()
    quiz_json = json.dumps(quiz_dict)
    bin_data = gzip.compress(quiz_json.encode("utf-8"), compresslevel=9)
    # bin_data = quiz_json.encode("utf-8")
    bin_data = bin_data + quiz_delimiter
    timeout = ClientTimeout(total=15)
    for image_key in image_urls.keys():
        image_url = image_urls[image_key]
        # Images only ever come from our own storage or imgur - never fetch
        # an arbitrary URL server-side (SSRF into internal services).
        if not re.match(server_regex, image_url) and not re.match(imgur_regex, image_url):
            continue
        bin_data = bin_data + image_delimiter + str(image_key).encode("utf-8") + image_index_delimiter
        async with ClientSession(timeout=timeout) as session, session.get(image_url) as resp:
            image_data = await resp.content.read(MAX_IMAGE_FETCH_BYTES + 1)
            if len(image_data) > MAX_IMAGE_FETCH_BYTES:
                raise HTTPException(status_code=400, detail="Image too large to export")
        bin_data = bin_data + image_data

    def stream_response():
        yield bin_data

    return StreamingResponse(
        stream_response(),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment;filename={urllib.parse.quote(quiz.title)}.cqa"
            # noqa: E501
        },
    )


@router.post("/")
async def import_quiz(file: UploadFile = File(), user: User = Depends(get_current_user)):
    data = await file.read(MAX_IMPORT_FILE_BYTES + 1)
    if len(data) > MAX_IMPORT_FILE_BYTES:
        raise HTTPException(status_code=400, detail="File too large")
    [split_data, images] = data.split(quiz_delimiter)
    decompressed_quiz = _decompress_limited(split_data, MAX_DECOMPRESSED_BYTES)
    quiz_dict = json.loads(decompressed_quiz.decode("utf-8"))
    image_splits = images.split(image_delimiter)
    quiz_id = uuid.uuid4()
    image_urls = {}
    for image_split in image_splits:
        res = image_split.split(image_index_delimiter)
        if len(res) != 2:
            continue
        [index, image_data] = res
        index = int(index.decode("utf-8"))
        # An image that came back empty (e.g. its source URL no longer
        # serves it) or unidentifiable isn't a reason to fail the whole
        # import - just drop that one image, same as the export side
        # already silently drops a source URL it won't fetch.
        if not image_data or len(image_data) > MAX_IMAGE_FETCH_BYTES:
            continue
        try:
            pm_data = puremagic.magic_string(image_data)[0]
        except puremagic.PureError:
            continue
        if pm_data.extension not in allowed_image_extensions:
            continue
        image_name = f"{quiz_id}--{uuid.uuid4()}"
        await storage.upload(file_name=image_name, file_data=image_data)
        image = f"{settings.root_address}/api/v1/storage/download/{image_name}"
        image_urls[index] = image
    quiz_dict["created_at"] = datetime.fromisoformat(quiz_dict["created_at"])
    quiz_dict["updated_at"] = datetime.fromisoformat(quiz_dict["updated_at"])
    quiz_dict["id"] = quiz_id
    # A .cqa file is just gzipped JSON a user can hand-craft - every text
    # field it supplies needs the same sanitizing every other quiz-creation
    # path already applies, or a crafted import file is a stored-XSS vector
    # (this content is rendered with {@html} on the frontend).
    quiz_dict["title"] = bleach.clean(quiz_dict.get("title") or "", tags=ALLOWED_TAGS_FOR_QUIZ, strip=True)
    quiz_dict["description"] = bleach.clean(
        quiz_dict.get("description") or "", tags=ALLOWED_TAGS_FOR_QUIZ, strip=True
    )
    _TEXT_KEYS = ("question", "answer", "left", "right", "word")
    for question in quiz_dict["questions"]:
        for key in _TEXT_KEYS:
            if isinstance(question.get(key), str):
                question[key] = bleach.clean(question[key], tags=ALLOWED_TAGS_FOR_QUIZ, strip=True)
        answers = question.get("answers")
        if isinstance(answers, list):
            for answer in answers:
                if isinstance(answer, dict):
                    for key in _TEXT_KEYS:
                        if isinstance(answer.get(key), str):
                            answer[key] = bleach.clean(answer[key], tags=ALLOWED_TAGS_FOR_QUIZ, strip=True)
        if question["image"] is not None:
            question["image"] = image_urls.get(question["image"])
    if quiz_dict["cover_image"] is not None:
        quiz_dict["cover_image"] = image_urls.get(-1)
    quiz = Quiz.parse_obj(quiz_dict)
    quiz.user_id = user.id
    quiz.imported_from_kahoot = None
    await quiz.save()
    return quiz
