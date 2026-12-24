#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
import asyncio
import uuid

import bleach
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form
from pydantic import BaseModel

from classquiz.ai_generate import (
    extract_text_from_file,
    extract_images_from_file,
    fetch_drive_file,
    generate_questions,
    find_wikimedia_image,
    ALL_QUESTION_TYPES,
    AI_PROVIDERS,
    DEFAULT_CLAUDE_MODEL,
    DEFAULT_GEMINI_MODEL,
    DriveLinkError,
)
from classquiz.auth import get_current_user
from classquiz.cache import clear_cache_for_account
from classquiz.config import settings, storage, ALLOWED_TAGS_FOR_QUIZ
from classquiz.crypto import encrypt_secret, decrypt_secret
from classquiz.db.models import Quiz, QuizQuestion, User
from classquiz.limiter import limiter


def _clean(text: str) -> str:
    return bleach.clean(text, tags=ALLOWED_TAGS_FOR_QUIZ, strip=True)

settings = settings()
router = APIRouter()

ALLOWED_EXTENSIONS = (".pdf", ".docx", ".pptx")
# Bounded by the backend's Render free-tier RAM (one worker, ~512MB, shared
# with everything else the process is doing). parsing a pdf/docx/pptx needs
# several times its own size in memory, and this endpoint holds every
# uploaded file's raw bytes at once before parsing any of them - 150MB here
# turned out to be a real OOM risk (could crash the whole app, not just
# this request), so this is dialed back from that.
MAX_UPLOAD_BYTES = 20_000_000
MAX_FILES = 5
MAX_TOTAL_UPLOAD_BYTES = 60_000_000


async def _save_image(quiz_id: uuid.UUID, data: bytes) -> str:
    file_name = f"{quiz_id}--{uuid.uuid4()}"
    await storage.upload(file_name=file_name, file_data=data)
    return f"{settings.root_address}/api/v1/storage/download/{file_name}"


class AiSettings(BaseModel):
    provider: str
    model: str | None = None
    has_api_key: bool
    uses_shared_ai_key: bool


class UpdateAiSettings(BaseModel):
    provider: str
    model: str | None = None
    # None: leave the stored key as-is. "": clear it. Anything else: set it.
    api_key: str | None = None


@router.get("/ai-settings", response_model=AiSettings)
async def get_ai_settings(user: User = Depends(get_current_user)):
    return AiSettings(
        provider=user.ai_provider or "gemini",
        model=user.ai_model,
        has_api_key=bool(user.ai_api_key),
        uses_shared_ai_key=user.uses_shared_ai_key,
    )


@router.put("/ai-settings", response_model=AiSettings)
async def update_ai_settings(data: UpdateAiSettings, user: User = Depends(get_current_user)):
    if data.provider not in AI_PROVIDERS:
        raise HTTPException(status_code=400, detail=f"provider must be one of {AI_PROVIDERS}")
    user.ai_provider = data.provider
    user.ai_model = data.model or None
    if data.api_key == "":
        user.ai_api_key = None
    elif data.api_key is not None:
        user.ai_api_key = encrypt_secret(data.api_key)
    await user.update()
    await clear_cache_for_account(user)
    return AiSettings(
        provider=user.ai_provider,
        model=user.ai_model,
        has_api_key=bool(user.ai_api_key),
        uses_shared_ai_key=user.uses_shared_ai_key,
    )


def _resolve_ai_credentials(user: User, provider_override: str | None, model_override: str | None):
    """Picks which key/model a request actually uses: the server's own
    shared key only for the specific accounts admins opted in (and then
    only with the cheap/fast model allowlist for Claude) - everyone else
    brings their own key, for whichever provider they've set up."""
    provider = provider_override or user.ai_provider or "gemini"
    if provider not in AI_PROVIDERS:
        raise HTTPException(status_code=400, detail=f"provider must be one of {AI_PROVIDERS}")
    model = model_override or user.ai_model

    if user.uses_shared_ai_key:
        server_key = settings.gemini_api_key if provider == "gemini" else settings.anthropic_api_key
        if not server_key:
            raise HTTPException(
                status_code=503, detail=f"The shared {provider} key isn't configured on the server yet"
            )
        default_model = DEFAULT_GEMINI_MODEL if provider == "gemini" else DEFAULT_CLAUDE_MODEL
        return provider, server_key, model or default_model, True

    if not user.ai_api_key:
        raise HTTPException(
            status_code=400,
            detail="Set up your own AI API key first (PUT /api/v1/generate/ai-settings)",
        )
    return provider, decrypt_secret(user.ai_api_key), model, False


@router.post("/from-document")
@limiter.limit("5/hour")
async def generate_quiz_from_document(
    request: Request,
    files: list[UploadFile] = File(default=[]),
    drive_links: list[str] = Form(default=[]),
    title: str = Form(...),
    difficulty: str = Form("university"),
    question_count: int = Form(10),
    question_type: str = Form("MIX"),
    provider: str | None = Form(None),
    model: str | None = Form(None),
    user: User = Depends(get_current_user),
):
    drive_links = [link for link in drive_links if link.strip()]
    if len(files) + len(drive_links) == 0:
        raise HTTPException(status_code=400, detail="Attach at least one file or Google Drive link")
    if len(files) + len(drive_links) > MAX_FILES:
        raise HTTPException(status_code=400, detail=f"At most {MAX_FILES} files/links at once")
    for f in files:
        if not f.filename.lower().endswith(ALLOWED_EXTENSIONS):
            raise HTTPException(status_code=400, detail="Only .pdf, .docx and .pptx files are supported")
    if question_count < 1 or question_count > 30:
        raise HTTPException(status_code=400, detail="question_count must be between 1 and 30")
    if question_type != "MIX" and question_type not in ALL_QUESTION_TYPES:
        raise HTTPException(status_code=400, detail="Invalid question_type")
    # Cheap request-shape checks (file count/type/size, question params) are
    # resolved first; credentials are only worth checking once we know the
    # request itself is valid. Every file's size is checked (individual and
    # running total) before any of them get parsed, so a request that's
    # going to be rejected for being too large never pays for parsing any
    # of it first.
    filenames: list[str] = []
    contents: list[bytes] = []
    total_bytes = 0

    def _add_content(filename: str, content: bytes):
        nonlocal total_bytes
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=400, detail=f"{filename} is too large")
        total_bytes += len(content)
        if total_bytes > MAX_TOTAL_UPLOAD_BYTES:
            raise HTTPException(status_code=400, detail="Combined file size is too large")
        filenames.append(filename)
        contents.append(content)

    for f in files:
        _add_content(f.filename, await f.read(MAX_UPLOAD_BYTES + 1))
    for link in drive_links:
        try:
            # A public Drive/Docs/Slides share link, fetched the same way
            # anyone with the link could in a browser - this never signs
            # in as the user, so the file must already be shared as
            # "Anyone with the link".
            content, filename = await fetch_drive_file(link, MAX_UPLOAD_BYTES)
        except DriveLinkError as e:
            raise HTTPException(status_code=400, detail=str(e))
        _add_content(filename, content)

    # Credentials are checked here - after the cheap I/O-only size checks,
    # but before the CPU-expensive parsing below - so a request with no
    # usable key can't make the server spend CPU parsing large files for
    # free before being turned away.
    resolved_provider, api_key, resolved_model, is_shared_key = _resolve_ai_credentials(user, provider, model)

    text_parts: list[str] = []
    document_images: list[bytes] = []
    for filename, content in zip(filenames, contents):
        try:
            # Parsing a large pdf/docx/pptx is CPU-bound and can take a
            # while; off the event loop so it doesn't stall every other
            # request.
            file_text = await asyncio.to_thread(extract_text_from_file, filename, content)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"{filename}: {e}")
        except Exception:
            # pypdf/python-docx/python-pptx can raise all sorts of library-
            # specific errors on a corrupt or malformed file - all of that
            # is just "bad input", not a server error.
            raise HTTPException(status_code=400, detail=f"{filename}: could not be read, it may be corrupted")
        if file_text.strip():
            text_parts.append(f"--- {filename} ---\n{file_text}")
        document_images.extend(await asyncio.to_thread(extract_images_from_file, filename, content))

    text = "\n\n".join(text_parts)
    if len(text.strip()) < 50:
        raise HTTPException(status_code=400, detail="Could not extract enough text from the file(s)")

    try:
        raw_questions = await generate_questions(
            text,
            difficulty,
            question_count,
            question_type,
            has_document_images=bool(document_images),
            provider=resolved_provider,
            api_key=api_key,
            model=resolved_model,
            restrict_claude_model=is_shared_key,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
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
        description=_clean(
            f"Auto-generated from {', '.join(filenames)} ({difficulty} difficulty)"
        ),
        questions=[q.dict() for q in questions],
        user_id=user.id,
    )
    await quiz.save()
    return {"quiz_id": str(quiz.id), "question_count": len(questions)}
