#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
import asyncio
import uuid

import bleach
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form

from classquiz.ai_generate import (
    extract_text_from_file,
    extract_images_from_file,
    generate_questions,
    find_wikimedia_image,
    ALL_QUESTION_TYPES,
)
from classquiz.auth import get_current_user
from classquiz.config import settings, storage, ALLOWED_TAGS_FOR_QUIZ
from classquiz.db.models import Quiz, QuizQuestion, User
from classquiz.limiter import limiter


def _clean(text: str) -> str:
    return bleach.clean(text, tags=ALLOWED_TAGS_FOR_QUIZ, strip=True)

settings = settings()
router = APIRouter()

ALLOWED_EXTENSIONS = (".pdf", ".docx", ".pptx")
MAX_UPLOAD_BYTES = 15_000_000


async def _save_image(quiz_id: uuid.UUID, data: bytes) -> str:
    file_name = f"{quiz_id}--{uuid.uuid4()}"
    await storage.upload(file_name=file_name, file_data=data)
    return f"{settings.root_address}/api/v1/storage/download/{file_name}"


@router.post("/from-document")
@limiter.limit("5/hour")
async def generate_quiz_from_document(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(...),
    difficulty: str = Form("university"),
    question_count: int = Form(10),
    question_type: str = Form("MIX"),
    user: User = Depends(get_current_user),
):
    if not file.filename.lower().endswith(ALLOWED_EXTENSIONS):
        raise HTTPException(status_code=400, detail="Only .pdf, .docx and .pptx files are supported")
    if question_count < 1 or question_count > 30:
        raise HTTPException(status_code=400, detail="question_count must be between 1 and 30")
    if question_type != "MIX" and question_type not in ALL_QUESTION_TYPES:
        raise HTTPException(status_code=400, detail="Invalid question_type")

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File too large")
    try:
        # Parsing a large pdf/docx/pptx is CPU-bound and can take a while;
        # off the event loop so it doesn't stall every other request.
        text = await asyncio.to_thread(extract_text_from_file, file.filename, content)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if len(text.strip()) < 50:
        raise HTTPException(status_code=400, detail="Could not extract enough text from the file")

    document_images = await asyncio.to_thread(extract_images_from_file, file.filename, content)

    try:
        raw_questions = await generate_questions(
            text, difficulty, question_count, question_type, has_document_images=bool(document_images)
        )
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        print(f"AI generation failed: {e}")
        raise HTTPException(status_code=502, detail="AI generation failed")

    _TEXT_KEYS = ("question", "answer", "left", "right", "word")

    quiz_id = uuid.uuid4()
    doc_image_cursor = 0
    questions: list[QuizQuestion] = []
    for q in raw_questions:
        image_query = q.pop("image_query", None)
        for key in _TEXT_KEYS:
            if isinstance(q.get(key), str):
                q[key] = _clean(q[key])
        for answer in q.get("answers", []):
            if isinstance(answer, dict):
                for key in _TEXT_KEYS:
                    if isinstance(answer.get(key), str):
                        answer[key] = _clean(answer[key])
        image_bytes: bytes | None = None
        if doc_image_cursor < len(document_images):
            image_bytes = document_images[doc_image_cursor]
            doc_image_cursor += 1
        elif image_query:
            try:
                image_bytes = await find_wikimedia_image(image_query)
            except Exception:
                image_bytes = None
        if image_bytes:
            try:
                q["image"] = await _save_image(quiz_id, image_bytes)
            except Exception:
                pass
        try:
            questions.append(QuizQuestion(**q))
        except Exception:
            continue

    if not questions:
        raise HTTPException(status_code=502, detail="AI did not return any valid questions")

    quiz = Quiz(
        id=quiz_id,
        public=False,
        title=_clean(title),
        description=_clean(f"Auto-generated from {file.filename} ({difficulty} difficulty)"),
        questions=[q.dict() for q in questions],
        user_id=user.id,
    )
    await quiz.save()
    return {"quiz_id": str(quiz.id), "question_count": len(questions)}
