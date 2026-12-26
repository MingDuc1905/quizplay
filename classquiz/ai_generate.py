#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Generate quiz questions of every supported type from an uploaded document, using
an AI provider the caller chooses (Gemini or Claude) with their own or the server's key."""
import asyncio
import io
import json
import re
import zipfile

import aiohttp
import anthropic
import google.generativeai as genai
import openpyxl
from docx import Document as DocxDocument
from pptx import Presentation
from pypdf import PdfReader

from classquiz.config import settings

settings = settings()

MAX_CHARS = 20000

ALL_QUESTION_TYPES = ("ABCD", "TEXT", "MATCH_PAIRS", "ANAGRAM", "WORDSEARCH", "FILL_BLANK")

DRIVE_FETCH_TIMEOUT = aiohttp.ClientTimeout(total=30)
_DRIVE_ID_RE = re.compile(r"/d/([a-zA-Z0-9_-]{10,})|[?&]id=([a-zA-Z0-9_-]{10,})")


class DriveLinkError(ValueError):
    """A Drive link couldn't be resolved to a usable file - not our server's
    fault, so routers/generate.py reports it as a 400, same as any other
    bad input."""


def _extract_drive_file_id(url: str) -> str:
    match = _DRIVE_ID_RE.search(url)
    if not match:
        raise DriveLinkError(
            "Couldn't find a file ID in that Google Drive/Docs link. "
            "Use the 'Share' link for the file, with link sharing turned on."
        )
    return match.group(1) or match.group(2)


async def _read_capped(content: aiohttp.StreamReader, max_bytes: int) -> bytes:
    """StreamReader.read(n) returns whatever is in the buffer right away, not n
    bytes - a single call routinely came back with only the first few KB of a
    document that is hundreds of KB long, producing a truncated/corrupt file.
    Loop until the stream ends or we've read past the cap."""
    chunks: list[bytes] = []
    total = 0
    while total <= max_bytes:
        chunk = await content.read(65536)
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
    return b"".join(chunks)


async def fetch_drive_file(url: str, max_bytes: int) -> tuple[bytes, str]:
    """Downloads a file shared from Google Drive/Docs/Slides, given its
    public share link ('Anyone with the link' must be enabled - this never
    signs in as the user, it just fetches what that link already serves
    publicly). Returns (content, a synthetic filename with the right
    extension) so the caller can feed it straight into
    extract_text_from_file/extract_images_from_file like any upload."""
    file_id = _extract_drive_file_id(url)
    if "docs.google.com/document" in url:
        fetch_url = f"https://docs.google.com/document/d/{file_id}/export?format=docx"
        extension = ".docx"
    elif "docs.google.com/presentation" in url:
        fetch_url = f"https://docs.google.com/presentation/d/{file_id}/export/pptx"
        extension = ".pptx"
    elif "docs.google.com/spreadsheets" in url:
        fetch_url = f"https://docs.google.com/spreadsheets/d/{file_id}/export?format=xlsx"
        extension = ".xlsx"
    else:
        # A regular file (pdf/docx/pptx/xlsx) uploaded to Drive and shared,
        # as opposed to a native Google Doc/Slides/Sheets file.
        fetch_url = f"https://drive.google.com/uc?export=download&id={file_id}"
        extension = None

    sharing_error = DriveLinkError(
        "Couldn't read that link - make sure it's shared as 'Anyone with the link', "
        "not just specific people"
    )

    async with aiohttp.ClientSession(timeout=DRIVE_FETCH_TIMEOUT) as session:
        async with session.get(fetch_url) as resp:
            if resp.status != 200:
                raise DriveLinkError(f"Google Drive returned {resp.status} for that link")
            content_type = resp.headers.get("content-type", "")
            data = await _read_capped(resp.content, max_bytes)
            if "text/html" in content_type:
                if extension is not None:
                    # A Docs/Slides export that isn't actually link-shared
                    # gets Google's own sign-in/request-access page here
                    # (still HTTP 200) instead of the exported file.
                    raise sharing_error
                # Files Drive can't virus-scan (mainly larger ones) serve
                # an HTML confirmation page instead of the file on the
                # first request; it embeds a token the real download needs.
                html = data.decode("utf-8", errors="ignore")
                confirm_match = re.search(r'confirm=([0-9A-Za-z_-]+)', html)
                if not confirm_match:
                    raise sharing_error
                confirm_url = (
                    f"https://drive.google.com/uc?export=download&confirm="
                    f"{confirm_match.group(1)}&id={file_id}"
                )
                async with session.get(confirm_url) as resp2:
                    if resp2.status != 200:
                        raise DriveLinkError(f"Google Drive returned {resp2.status} for that link")
                    data = await _read_capped(resp2.content, max_bytes)
    if len(data) > max_bytes:
        raise DriveLinkError("That Drive file is too large")
    if extension is None:
        # A plain uploaded file - infer its type from the actual bytes,
        # since Drive's download URL doesn't carry the original filename.
        extension = _guess_office_extension(data)
        if extension not in (".pdf", ".docx", ".pptx", ".xlsx"):
            raise DriveLinkError("That Drive file isn't a PDF, Word, PowerPoint or Excel document")
    return data, f"drive-{file_id}{extension}"


def _guess_office_extension(data: bytes) -> str | None:
    """puremagic's signature for .docx/.pptx/.xlsx (and plain .zip) is the
    exact same 4 zip-container bytes - its "first match" among those is
    just whichever one it happens to list first internally, not a real
    distinction, so every one of them needs a peek at which office app's
    own folder is actually inside to tell them apart."""
    import puremagic

    try:
        ext_guess = puremagic.magic_string(data)[0].extension
    except Exception:
        return None
    if ext_guess in (".docx", ".pptx", ".xlsx", ".zip"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = zf.namelist()
        except zipfile.BadZipFile:
            return ext_guess
        if any(n.startswith("word/") for n in names):
            return ".docx"
        if any(n.startswith("ppt/") for n in names):
            return ".pptx"
        if any(n.startswith("xl/") for n in names):
            return ".xlsx"
    return ext_guess

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash"
# Claude is only ever offered through the server's own shared key (see
# routers/generate.py and routers/admin.py's allowlist), never a user's own
# key, so the model choice is deliberately locked to these two cheap, fast
# models rather than left open like Gemini's.
ALLOWED_CLAUDE_MODELS = ("claude-haiku-5-5", "claude-sonnet-5-6")
DEFAULT_CLAUDE_MODEL = "claude-haiku-5-5"
AI_PROVIDERS = ("gemini", "claude")


def extract_text_from_file(filename: str, content: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(content))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    elif lower.endswith(".docx"):
        doc = DocxDocument(io.BytesIO(content))
        return "\n".join(p.text for p in doc.paragraphs)
    elif lower.endswith(".pptx"):
        prs = Presentation(io.BytesIO(content))
        texts = []
        for slide in prs.slides:
            for shape in slide.shapes:
                if shape.has_text_frame:
                    texts.append(shape.text_frame.text)
        return "\n".join(texts)
    elif lower.endswith(".xlsx"):
        wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
        sheets = []
        for ws in wb.worksheets:
            rows = []
            for row in ws.iter_rows(values_only=True):
                cells = [str(c) for c in row if c is not None]
                if cells:
                    rows.append(" | ".join(cells))
            if rows:
                sheets.append(f"Sheet: {ws.title}\n" + "\n".join(rows))
        return "\n\n".join(sheets)
    else:
        raise ValueError("Unsupported file type. Use .pdf, .docx, .pptx or .xlsx")


MIN_IMAGE_BYTES = 4000  # skip tiny icons/bullets, keep actual figures/photos


def extract_images_from_file(filename: str, content: bytes) -> list[bytes]:
    """Pull every embedded picture out of the document, largest-first isn't needed:
    callers just need *some* real figures to offer the AI, in document order."""
    lower = filename.lower()
    images: list[bytes] = []
    if lower.endswith(".docx"):
        doc = DocxDocument(io.BytesIO(content))
        for rel in doc.part.rels.values():
            if "image" in rel.reltype:
                data = rel.target_part.blob
                if len(data) >= MIN_IMAGE_BYTES:
                    images.append(data)
    elif lower.endswith(".pptx"):
        prs = Presentation(io.BytesIO(content))
        for slide in prs.slides:
            for shape in slide.shapes:
                if shape.shape_type == 13:  # MSO_SHAPE_TYPE.PICTURE
                    data = shape.image.blob
                    if len(data) >= MIN_IMAGE_BYTES:
                        images.append(data)
    elif lower.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(content))
        for page in reader.pages:
            for img in page.images:
                if len(img.data) >= MIN_IMAGE_BYTES:
                    images.append(img.data)
    return images[:12]  # a generous cap so the prompt stays small


QUESTION_TYPE_SHAPES = {
    "ABCD": """"ABCD" (multiple choice, 4 options, exactly one correct):
{"question": "...", "time": "20", "type": "ABCD",
 "answers": [{"answer": "...", "right": true}, {"answer": "...", "right": false},
             {"answer": "...", "right": false}, {"answer": "...", "right": false}]}""",
    "TEXT": """"TEXT" (short written answer):
{"question": "...", "time": "20", "type": "TEXT",
 "answers": [{"answer": "the correct answer", "case_sensitive": false}]}""",
    "MATCH_PAIRS": """"MATCH_PAIRS" (match related concepts, 3-5 pairs):
{"question": "...", "time": "40", "type": "MATCH_PAIRS",
 "answers": [{"left": "term", "right": "its definition"}, ...]}""",
    "ANAGRAM": """"ANAGRAM" (a single important keyword from the material, to unscramble):
{"question": "...", "time": "30", "type": "ANAGRAM",
 "answers": [{"answer": "KEYWORD", "case_sensitive": false}]}""",
    "WORDSEARCH": """"WORDSEARCH" (3-6 short keywords from the material, each max 12 letters, letters only):
{"question": "...", "time": "60", "type": "WORDSEARCH",
 "answers": [{"word": "KEYWORD"}, ...]}""",
    "FILL_BLANK": """"FILL_BLANK" (a sentence from the material with 1-3 blanks marked as "___"):
{"question": "Sentence with ___ blanks.", "time": "30", "type": "FILL_BLANK",
 "answers": [{"answer": "missing word", "case_sensitive": false}, ...]}""",
}

IMAGE_FIELD_PROMPT = """
Every question object may also carry an "image_query" field: a short (2-5 word) English search
phrase for a real photo or diagram that would help illustrate that specific question (e.g.
"chloroplast diagram" or "eiffel tower"). Only add it when a picture would genuinely help the
question; omit the field (or use null) otherwise. Never invent an image, only describe what to
look for.
"""


def build_prompt(
    text: str,
    difficulty: str,
    question_count: int,
    question_type: str,
    has_document_images: bool,
    avoid_questions: list[str] | None = None,
) -> str:
    if question_type == "MIX":
        type_instructions = (
            "Use a mix of ALL 6 question types described below, spread roughly evenly across them."
        )
        shapes = "\n\n".join(f"{i + 1}. {QUESTION_TYPE_SHAPES[t]}" for i, t in enumerate(ALL_QUESTION_TYPES))
    else:
        type_instructions = f'Every single question must be of type "{question_type}" below.'
        shapes = QUESTION_TYPE_SHAPES[question_type]

    image_instructions = IMAGE_FIELD_PROMPT if not has_document_images else (
        IMAGE_FIELD_PROMPT
        + "\nThe document itself also contains some figures; your image_query still helps pick"
        " the most fitting one or a fallback."
    )

    avoid_block = ""
    if avoid_questions:
        listed = "\n".join(f"- {q}" for q in avoid_questions)
        avoid_block = f"""
This same material was already used to generate a quiz before. Do NOT repeat any of the
questions below (word-for-word or asking the same thing in different words) - cover other
facts, angles or sections of the material instead:
{listed}
"""

    return f"""You are creating exam questions for university-level students, based ONLY on the
study material given below. Difficulty: {difficulty} (university level: questions must require
real understanding of the material, not just memorizing a single sentence).

Create exactly {question_count} questions. {type_instructions}
Every question and every answer must be based on facts that literally appear in the material;
never invent facts that are not in the text.

Write every question and answer the way a real teacher would write it on a plain exam sheet, not
the way a chatbot writes. Specifically:
- No markdown or formatting marks (no **bold**, no bullet dashes, no headers) inside a question
  or answer - they render as plain quiz text, not a rendered document.
- No filler openers or padding ("Note that...", "It is important to note...", "According to the
  text..." unless that phrase is itself part of what's being tested).
- No inflated or dramatic language about the material ("a pivotal moment", "highlights the
  importance of", "underscores"). State the fact plainly.
- Keep each question and answer as short and direct as the fact itself allows - a real exam
  question, not a paragraph.
{avoid_block}

{shapes}
{image_instructions}

Respond with ONLY a JSON array of question objects (no markdown, no commentary), matching the
shape(s) above exactly.

STUDY MATERIAL:
\"\"\"
{text[:MAX_CHARS]}
\"\"\"
"""


def _extract_json_array(raw: str) -> list[dict]:
    raw = raw.strip()
    raw = re.sub(r"^```(json)?", "", raw).strip()
    raw = re.sub(r"```$", "", raw).strip()
    start = raw.find("[")
    end = raw.rfind("]")
    if start == -1 or end == -1:
        raise ValueError("Gemini did not return a JSON array")
    return json.loads(raw[start : end + 1])


async def _generate_with_gemini(prompt: str, api_key: str, model_name: str) -> str:
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(model_name)
    # google.generativeai's client is sync and this call alone can take
    # 5-30s; on this app's single worker, calling it directly here would
    # freeze every other HTTP/Socket.IO request for that whole time.
    response = await asyncio.to_thread(model.generate_content, prompt)
    return response.text


async def _generate_with_claude(prompt: str, api_key: str, model_name: str, question_count: int = 10) -> str:
    client = anthropic.Anthropic(api_key=api_key)
    # A fixed 4096 silently truncated the JSON response once question_count
    # got much past ~15-20 questions (each one runs well over 100 tokens of
    # JSON) - scale the budget with how many questions were actually asked
    # for, capped at the model's real ceiling.
    max_tokens = min(8192, 400 * question_count + 1024)
    response = await asyncio.to_thread(
        client.messages.create,
        model=model_name,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(block.text for block in response.content if block.type == "text")


# The gateway's own fallback budget is 90s (FALLBACK_TIME_BUDGET_MS, set on
# its container) - ours must be a little longer so a real answer right at
# that mark isn't cut off here first. Both stay under Render's own ~100s
# hard request ceiling, which neither side can raise.
FREELLMAPI_TIMEOUT = aiohttp.ClientTimeout(total=95)


async def _generate_with_freellmapi(prompt: str, model_name: str = "auto") -> str:
    """Routes through the shared FreeLLMApi gateway (an internal, owner-run
    proxy that rotates across many free-tier provider keys) instead of a
    single Gemini/Claude key - only ever used for the handful of accounts an
    admin has opted into this (see _resolve_ai_credentials), never exposed as
    a provider choice a regular user can pick."""
    base_url = settings.freellmapi_base_url
    if not base_url or not settings.freellmapi_client_key:
        raise RuntimeError("FreeLLMApi is not configured on this server")
    headers = {"Authorization": f"Bearer {settings.freellmapi_client_key}"}
    if settings.freellmapi_nginx_key:
        headers["X-Quizplay-Key"] = settings.freellmapi_nginx_key
    payload = {"model": model_name, "messages": [{"role": "user", "content": prompt}]}
    async with aiohttp.ClientSession(timeout=FREELLMAPI_TIMEOUT) as session:
        async with session.post(f"{base_url.rstrip('/')}/v1/chat/completions", json=payload, headers=headers) as resp:
            raw = await resp.text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                # Every provider in the gateway's rotation failed/timed out
                # at once (rare, but it then falls back to a plain error
                # page instead of JSON) - worth retrying shortly.
                raise RuntimeError(f"FreeLLMApi returned a non-JSON response ({resp.status}); try again shortly")
            if resp.status != 200:
                message = (data.get("error") or {}).get("message") or str(data)
                raise RuntimeError(f"FreeLLMApi error ({resp.status}): {message}")
            return data["choices"][0]["message"]["content"]


async def generate_questions(
    text: str,
    difficulty: str,
    question_count: int,
    question_type: str = "MIX",
    has_document_images: bool = False,
    provider: str = "gemini",
    api_key: str | None = None,
    model: str | None = None,
    restrict_claude_model: bool = True,
    avoid_questions: list[str] | None = None,
    use_freellmapi: bool = False,
) -> list[dict]:
    if question_type != "MIX" and question_type not in ALL_QUESTION_TYPES:
        raise ValueError(f"Unknown question_type: {question_type}")
    if not use_freellmapi:
        if provider not in AI_PROVIDERS:
            raise ValueError(f"Unknown AI provider: {provider}")
        if not api_key:
            raise RuntimeError(f"No {provider} API key available for this request")

    prompt = build_prompt(
        text, difficulty, question_count, question_type, has_document_images, avoid_questions
    )
    if use_freellmapi:
        raw_text = await _generate_with_freellmapi(prompt, model or "auto")
    elif provider == "gemini":
        raw_text = await _generate_with_gemini(prompt, api_key, model or DEFAULT_GEMINI_MODEL)
    else:
        model_name = model or DEFAULT_CLAUDE_MODEL
        # The model cap only matters when spending the server's own shared
        # key (restrict_claude_model=True, the caller's default) - someone
        # using their own Claude key is free to pick any model, it's their
        # own cost to carry.
        if restrict_claude_model and model_name not in ALLOWED_CLAUDE_MODELS:
            raise ValueError(f"Unsupported Claude model: {model_name}")
        raw_text = await _generate_with_claude(prompt, api_key, model_name, question_count)

    questions = _extract_json_array(raw_text)
    for q in questions:
        q.setdefault("time", "20")
        q["time"] = str(q["time"])
    return questions


WIKIMEDIA_API = "https://commons.wikimedia.org/w/api.php"


WIKIMEDIA_TIMEOUT = aiohttp.ClientTimeout(total=10)
WIKIMEDIA_MAX_IMAGE_BYTES = 10_000_000


async def find_wikimedia_image(query: str) -> bytes | None:
    """Look up a public-domain / CC-licensed image on Wikimedia Commons for the given
    search phrase, and return its raw bytes, or None if nothing suitable was found."""
    async with aiohttp.ClientSession(timeout=WIKIMEDIA_TIMEOUT) as session:
        search_params = {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": f"{query} filetype:bitmap",
            "gsrnamespace": "6",
            "gsrlimit": "1",
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": "800",
        }
        async with session.get(WIKIMEDIA_API, params=search_params) as resp:
            if resp.status != 200:
                return None
            data = await resp.json()
        pages = data.get("query", {}).get("pages", {})
        if not pages:
            return None
        page = next(iter(pages.values()))
        info = page.get("imageinfo", [{}])[0]
        image_url = info.get("thumburl") or info.get("url")
        if not image_url:
            return None
        async with session.get(image_url) as img_resp:
            if img_resp.status != 200:
                return None
            data = await img_resp.content.read(WIKIMEDIA_MAX_IMAGE_BYTES + 1)
            if len(data) > WIKIMEDIA_MAX_IMAGE_BYTES:
                return None
            return data
