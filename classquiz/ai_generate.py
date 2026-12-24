#  This Source Code Form is subject to the terms of the Mozilla Public
#  License, v. 2.0. If a copy of the MPL was not distributed with this
#  file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Generate quiz questions of every supported type from an uploaded document, using Gemini."""
import asyncio
import io
import json
import re

import aiohttp
import google.generativeai as genai
from docx import Document as DocxDocument
from pptx import Presentation
from pypdf import PdfReader

from classquiz.config import settings

settings = settings()

MAX_CHARS = 20000

ALL_QUESTION_TYPES = ("ABCD", "TEXT", "MATCH_PAIRS", "ANAGRAM", "WORDSEARCH", "FILL_BLANK")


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
    else:
        raise ValueError("Unsupported file type. Use .pdf, .docx or .pptx")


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
    text: str, difficulty: str, question_count: int, question_type: str, has_document_images: bool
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

    return f"""You are creating exam questions for university-level students, based ONLY on the
study material given below. Difficulty: {difficulty} (university level: questions must require
real understanding of the material, not just memorizing a single sentence).

Create exactly {question_count} questions. {type_instructions}
Every question and every answer must be based on facts that literally appear in the material;
never invent facts that are not in the text.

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


async def generate_questions(
    text: str,
    difficulty: str,
    question_count: int,
    question_type: str = "MIX",
    has_document_images: bool = False,
) -> list[dict]:
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured on the server")
    if question_type != "MIX" and question_type not in ALL_QUESTION_TYPES:
        raise ValueError(f"Unknown question_type: {question_type}")
    genai.configure(api_key=settings.gemini_api_key)
    model = genai.GenerativeModel("gemini-3.5-flash")
    prompt = build_prompt(text, difficulty, question_count, question_type, has_document_images)
    # google.generativeai's client is sync and this call alone can take
    # 5-30s; on this app's single worker, calling it directly here would
    # freeze every other HTTP/Socket.IO request for that whole time.
    response = await asyncio.to_thread(model.generate_content, prompt)
    questions = _extract_json_array(response.text)
    for q in questions:
        q.setdefault("time", "20")
        q["time"] = str(q["time"])
    return questions


WIKIMEDIA_API = "https://commons.wikimedia.org/w/api.php"


async def find_wikimedia_image(query: str) -> bytes | None:
    """Look up a public-domain / CC-licensed image on Wikimedia Commons for the given
    search phrase, and return its raw bytes, or None if nothing suitable was found."""
    async with aiohttp.ClientSession() as session:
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
            return await img_resp.read()
