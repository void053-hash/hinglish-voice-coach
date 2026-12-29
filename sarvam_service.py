"""Sarvam AI service wrappers for the Hinglish Voice Revision Coach (v2).

Uses the official `sarvamai` Python SDK:
- Saaras v4 (`saaras:v4`, `mode="codemix"`) for Hinglish speech-to-text
- Sarvam 105B (`sarvam-105b`, `reasoning_effort=None`) for grounded evaluation,
  follow-up grading, and on-demand revision cards
- Bulbul v4 Flash (`bulbul:v4-flash`) for persona-matched Hinglish TTS playback
"""

from __future__ import annotations

import base64
import io
import json
import mimetypes
import os
import re
import wave
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pypdf import PdfReader
from sarvamai import SarvamAI

# Load .env from project root without overriding already-set env vars
load_dotenv(Path(__file__).resolve().parent / ".env")

STT_MODEL = "saaras:v4"
CHAT_MODEL = "sarvam-105b"
TTS_MODEL = "bulbul:v4-flash"

PERSONA_SPEAKERS: dict[str, str] = {
    "Friendly Senior": "shubh_enhi_companion",
    "Strict Viva Examiner": "sanchita_hi_interview",
}

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB safety cap
MIN_AUDIO_BYTES = 1000  # Avoid sending near-empty/corrupt clips
MAX_PDF_BYTES = 10 * 1024 * 1024  # 10 MB safety cap
MAX_NOTES_CHARS = 3000  # Cap reference material to conserve API tokens
MAX_CONTEXT_TURNS = 3  # Compact recap of earlier turns for Turn 2+ context

MIME_FALLBACKS: dict[str, str] = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".webm": "audio/webm",
    ".flac": "audio/flac",
}

EVALUATION_JSON_SCHEMA: dict[str, Any] = {
    "name": "revision_evaluation",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "score": {
                "type": "integer",
                "minimum": 0,
                "maximum": 10,
                "description": "Score out of 10 strictly for the student's latest answer.",
            },
            "what_you_nailed": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": 2,
                "description": "1-2 short bullet points highlighting correct ideas in the latest answer.",
            },
            "missing_or_wrong": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": 2,
                "description": "1-2 short bullet points highlighting gaps or errors in the latest answer only.",
            },
            "spoken_feedback": {
                "type": "string",
                "description": (
                    "Concise, natural Hinglish spoken coaching reply strictly under "
                    "400 characters, ending with ONE fresh sharp viva follow-up question."
                ),
            },
        },
        "required": [
            "score",
            "what_you_nailed",
            "missing_or_wrong",
            "spoken_feedback",
        ],
        "additionalProperties": False,
    },
}

REVISION_CARDS_JSON_SCHEMA: dict[str, Any] = {
    "name": "quick_revision_cards",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "cards": {
                "type": "array",
                "minItems": 3,
                "maxItems": 3,
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {
                            "type": "string",
                            "description": "Short 2-5 word concept heading.",
                        },
                        "front": {
                            "type": "string",
                            "description": "Bite-sized explanation in natural Roman Hinglish (1-2 short sentences).",
                        },
                        "back": {
                            "type": "string",
                            "description": "One punchy exam/viva takeaway or formula/rule to remember.",
                        },
                    },
                    "required": ["title", "front", "back"],
                    "additionalProperties": False,
                },
            },
            "opening_question": {
                "type": "string",
                "description": "One crisp opening viva question in natural Roman Hinglish.",
            },
        },
        "required": ["cards", "opening_question"],
        "additionalProperties": False,
    },
}


class SarvamServiceError(Exception):
    """User-friendly error raised when input validation or a Sarvam API call fails."""


def get_client() -> SarvamAI:
    """Create a SarvamAI client using SARVAM_API_KEY from the environment."""
    api_key = (os.getenv("SARVAM_API_KEY") or "").strip()
    if not api_key:
        raise SarvamServiceError(
            "SARVAM_API_KEY is missing. Add your key to .env and restart the app."
        )
    return SarvamAI(api_subscription_key=api_key)


def cap_reference_notes(text: str, max_chars: int = MAX_NOTES_CHARS) -> tuple[str, bool]:
    """Normalize whitespace and cap reference notes length to save API credits."""
    cleaned = re.sub(r"\n{3,}", "\n\n", (text or "").strip())
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    if len(cleaned) <= max_chars:
        return cleaned, False
    truncated = cleaned[:max_chars].rsplit(" ", 1)[0].strip()
    return truncated or cleaned[:max_chars].strip(), True


def extract_notes_from_pdf(pdf_bytes: bytes) -> tuple[str, bool]:
    """Extract readable text from an uploaded PDF and cap to MAX_NOTES_CHARS."""
    if not pdf_bytes:
        raise SarvamServiceError("The uploaded PDF file is empty.")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise SarvamServiceError("PDF file is too large (max 10 MB).")

    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
    except Exception as exc:
        raise SarvamServiceError(
            "Could not read the PDF file. Please make sure it isn't corrupted or password-protected."
        ) from exc

    if getattr(reader, "is_encrypted", False):
        raise SarvamServiceError(
            "This PDF is password-protected. Upload an unlocked PDF or paste the text instead."
        )

    chunks: list[str] = []
    total_chars = 0
    # Stop reading early once we comfortably exceed the cap
    for page in reader.pages:
        page_text = (page.extract_text() or "").strip()
        if page_text:
            chunks.append(page_text)
            total_chars += len(page_text)
            if total_chars >= MAX_NOTES_CHARS + 500:
                break

    combined = "\n\n".join(chunks).strip()
    if len(combined) < 20:
        raise SarvamServiceError(
            "Couldn't extract text—this PDF may be scanned. Paste notes instead."
        )

    return cap_reference_notes(combined, MAX_NOTES_CHARS)


def get_wav_duration_seconds(audio_bytes: bytes) -> float | None:
    """Return WAV clip duration in seconds, or None if not a standard PCM WAV."""
    if not audio_bytes or len(audio_bytes) < 44 or audio_bytes[:4] != b"RIFF":
        return None
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wav_file:
            frames = wav_file.getnframes()
            rate = wav_file.getframerate()
            if rate <= 0:
                return None
            return frames / float(rate)
    except Exception:
        return None


def extract_last_question(spoken_feedback: str) -> str:
    """Pull the trailing follow-up question sentence from a coach reply."""
    text = re.sub(r"\s+", " ", (spoken_feedback or "").strip())
    if not text:
        return ""
    if "?" not in text:
        return text
    # Split right before the question sentence starts (after prior '.', '!', or '?')
    parts = re.split(r"(?<=[.!?])\s+", text)
    for part in reversed(parts):
        if "?" in part:
            return part.strip()
    return text


def _guess_mime_type(filename: str, provided_mime: str | None) -> str:
    if provided_mime and "/" in provided_mime:
        return provided_mime
    ext = Path(filename).suffix.lower()
    if ext in MIME_FALLBACKS:
        return MIME_FALLBACKS[ext]
    guessed, _ = mimetypes.guess_type(filename)
    return guessed or "audio/wav"


def _extract_error_detail(exc: Exception) -> tuple[int | None, str]:
    """Extract (status_code, readable_message) from Sarvam SDK ApiError or generic exceptions."""
    status_code = getattr(exc, "status_code", None)
    body = getattr(exc, "body", None)

    detail = ""
    if isinstance(body, dict):
        err_obj = body.get("error")
        if isinstance(err_obj, dict) and err_obj.get("message"):
            detail = str(err_obj["message"]).strip()
        elif body.get("message"):
            detail = str(body["message"]).strip()
        elif body.get("detail"):
            detail = str(body["detail"]).strip()
        else:
            detail = json.dumps(body, ensure_ascii=False)[:300]
    elif body is not None:
        detail = str(body).strip()[:300]

    if not detail:
        raw = str(exc).strip()
        detail = raw[:240] if raw else exc.__class__.__name__

    return status_code, detail


def _format_api_error(stage: str, exc: Exception) -> SarvamServiceError:
    """Extract a readable message without dumping raw headers or leaking secrets."""
    status_code, detail = _extract_error_detail(exc)
    lower = detail.lower()

    if "duration" in lower or ("30" in lower and "second" in lower):
        return SarvamServiceError(
            f"{stage} failed (HTTP {status_code or '?'}): audio exceeds Sarvam Saaras REST's "
            "30-second limit. Please keep recordings under 30 seconds and try again."
        )
    if status_code in (401, 403) or "unauthorized" in lower or "forbidden" in lower:
        return SarvamServiceError(
            f"{stage} failed (HTTP {status_code or '?'}): authentication error. "
            "Please verify SARVAM_API_KEY in .env."
        )
    if status_code == 429 or "rate" in lower:
        return SarvamServiceError(
            f"{stage} failed (HTTP 429): rate limit reached. Wait a few seconds and retry."
        )

    prefix = f"{stage} failed (HTTP {status_code})" if status_code else f"{stage} failed"
    return SarvamServiceError(f"{prefix}: {detail}")


def transcribe_audio(
    audio_bytes: bytes,
    filename: str = "recording.wav",
    mime_type: str | None = None,
    client: SarvamAI | None = None,
) -> str:
    """Transcribe Hinglish audio using Sarvam Saaras v4 in code-mixed mode."""
    if not audio_bytes or len(audio_bytes) < MIN_AUDIO_BYTES:
        raise SarvamServiceError(
            "Audio clip is empty or too short. Please record at least a few seconds."
        )
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise SarvamServiceError(
            "Audio file is too large (max 10 MB). Please upload a shorter clip."
        )

    sdk = client or get_client()
    resolved_mime = _guess_mime_type(filename, mime_type)

    try:
        response = sdk.speech_to_text.transcribe(
            file=(filename, audio_bytes, resolved_mime),
            model=STT_MODEL,
            mode="codemix",
            language_code="unknown",
        )
    except Exception as exc:
        raise _format_api_error("Speech-to-Text (Saaras)", exc) from exc

    transcript = (getattr(response, "transcript", "") or "").strip()
    if not transcript:
        raise SarvamServiceError(
            "Could not detect any speech in the recording. Please speak closer to the mic and retry."
        )
    return transcript


def _persona_instruction(strictness: str) -> str:
    if strictness == "Strict Viva Examiner":
        return (
            "You are a sharp, no-nonsense Strict Viva Examiner at a top Indian engineering college. "
            "Grade rigorously — don't hand out easy marks for vague hand-waving, and ask a probing "
            "follow-up question that tests true understanding."
        )
    return (
        "You are a warm, encouraging Friendly Senior helping a junior revise right before a viva. "
        "Celebrate what's right, gently point out the biggest gap, and ask one crisp follow-up "
        "question to lock in the concept."
    )


def _notes_block(reference_notes: str) -> str:
    notes, _ = cap_reference_notes(reference_notes, MAX_NOTES_CHARS)
    if not notes:
        return ""
    return (
        "\nREFERENCE MATERIAL (GRADE STRICTLY AGAINST THIS):\n"
        f'"""\n{notes}\n"""\n'
        "Use the terminology, facts, and definitions from the reference material above as the "
        "source of truth. Do not penalize the student for omitting details outside it.\n"
    )


def _context_block(subject: str = "", course_level: str = "") -> str:
    """Format optional Subject and Class/Course tailoring instructions when provided."""
    clean_subject = (subject or "").strip()
    clean_level = (course_level or "").strip()
    if not clean_subject and not clean_level:
        return ""
    lines = ["ACADEMIC CONTEXT (TAILOR DEPTH, TERMINOLOGY & CONVENTIONS):"]
    if clean_subject:
        lines.append(f"- Subject: {clean_subject}")
    if clean_level:
        lines.append(f"- Class / Course Level: {clean_level}")
    lines.append(
        "Follow the exact terminology, sign/notation conventions, and rigor expected for this "
        "subject and level (for example, Physics vs. Chemistry conventions when relevant). "
        "Calibrate the follow-up question difficulty accordingly."
    )
    return "\n" + "\n".join(lines) + "\n"


def _build_evaluation_messages(
    topic: str,
    transcript: str,
    strictness: str,
    history: list[dict[str, Any]] | None = None,
    reference_notes: str = "",
    opening_question: str = "",
    subject: str = "",
    course_level: str = "",
) -> list[dict[str, str]]:
    """Build cleanly scoped prompts for Turn 1 vs Turn 2+ to prevent re-grading old mistakes."""
    persona = _persona_instruction(strictness)
    context_section = _context_block(subject, course_level)
    notes_section = _notes_block(reference_notes)
    prior_turns = history or []

    json_rules = (
        "The student answered in Hinglish (Hindi + English technical terms). "
        "Return ONLY valid JSON matching the schema:\n"
        "- score: integer 0-10\n"
        "- what_you_nailed: 1-2 short, specific bullet points (English/Hinglish)\n"
        "- missing_or_wrong: 1-2 short, specific gaps or misconceptions (English/Hinglish)\n"
        "- spoken_feedback: natural conversational Hinglish coaching reply (Roman script + "
        "standard English technical terms, easy to speak aloud, NO markdown/bullets/emojis) "
        "strictly under 400 characters total, ending with ONE fresh sharp viva follow-up question."
    )

    if not prior_turns:
        if opening_question.strip():
            scope_rules = (
                f"TURN 1 — Grading scope: The student revised cards and is now answering your "
                f"opening viva question.\n"
                f"Opening question asked: \"{opening_question.strip()}\"\n"
                "Grade ONLY how accurately and completely their answer addresses this opening question."
            )
            user_prompt = (
                f"Topic: {topic}\n"
                f"Opening viva question: {opening_question.strip()}\n"
                f"Student's voice answer:\n{transcript}"
            )
        else:
            scope_rules = (
                "TURN 1 — Grading scope: Grade the student's full spoken explanation of the topic."
            )
            user_prompt = (
                f"Topic: {topic}\n"
                f"Student's full voice explanation:\n{transcript}"
            )
        system_prompt = (
            f"{persona}\nTopic: {topic}\n{context_section}{notes_section}\n"
            f"{scope_rules}\n\n{json_rules}"
        )
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    # Turn 2+: grade STRICTLY on the latest answer to the previous follow-up question.
    # Provide earlier turns only as brief background context — NOT as gradable messages.
    last_turn = prior_turns[-1]
    prev_feedback = (last_turn.get("evaluation", {}).get("spoken_feedback") or "").strip()
    prev_question = (
        (last_turn.get("follow_up_question") or "").strip()
        or extract_last_question(prev_feedback)
    )

    asked_questions: list[str] = []
    recap_lines: list[str] = []
    for idx, turn in enumerate(prior_turns[-MAX_CONTEXT_TURNS:], start=max(1, len(prior_turns) - MAX_CONTEXT_TURNS + 1)):
        q_text = (
            (turn.get("follow_up_question") or "").strip()
            or extract_last_question(turn.get("evaluation", {}).get("spoken_feedback", ""))
        )
        t_score = turn.get("evaluation", {}).get("score", "?")
        t_ans = re.sub(r"\s+", " ", (turn.get("transcript") or "").strip())[:160]
        if q_text:
            asked_questions.append(q_text)
        recap_lines.append(f"- Turn {idx} (already graded {t_score}/10): student said \"{t_ans}\"; asked \"{q_text}\"")

    recap_block = "\n".join(recap_lines)
    avoid_block = "\n".join(f"- {q}" for q in asked_questions) if asked_questions else "- (none)"

    scope_rules = (
        f"TURN {len(prior_turns) + 1} — STRICT GRADING SCOPE:\n"
        "You MUST grade ONLY the student's latest answer to the CURRENT FOLLOW-UP QUESTION below.\n"
        "CRITICAL RULES:\n"
        "1. Earlier turns are ALREADY graded. Do NOT repeat, carry over, or re-penalize mistakes/gaps from earlier turns.\n"
        "2. If the student answered the current follow-up question correctly, give them high marks (8-10/10) and praise them clearly!\n"
        "3. In `missing_or_wrong`, mention ONLY a gap/error in THIS latest answer (if it's solid, mention one small nuance to push them further instead of dredging up old turns).\n"
        "4. End `spoken_feedback` with ONE brand-new follow-up question — never repeat a question already asked below."
    )

    system_prompt = (
        f"{persona}\n"
        f"Topic: {topic}\n"
        f"{context_section}"
        f"{notes_section}\n"
        f"{scope_rules}\n\n"
        f"Previously asked questions (do NOT repeat):\n{avoid_block}\n\n"
        f"{json_rules}"
    )

    user_prompt = (
        f"Brief background (DO NOT RE-GRADE):\n{recap_block}\n\n"
        f"CURRENT FOLLOW-UP QUESTION TO GRADE AGAINST:\n\"{prev_question}\"\n\n"
        f"STUDENT'S LATEST VOICE ANSWER (GRADE ONLY THIS):\n{transcript}"
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def _parse_json_content(content: str) -> dict[str, Any]:
    """Parse JSON resiliently across markdown fences and extra text around braces."""
    cleaned = (content or "").strip()
    # Strip fenced code blocks anywhere in the string
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        return json.loads(cleaned[start : end + 1])

    raise json.JSONDecodeError("No JSON object found in model response.", cleaned, 0)


def _normalize_evaluation(data: dict[str, Any]) -> dict[str, Any]:
    raw_score = data.get("score", 0)
    try:
        score = max(0, min(10, int(round(float(raw_score)))))
    except (TypeError, ValueError):
        score = 0

    def _clean_bullets(value: Any, fallback: str) -> list[str]:
        if isinstance(value, str):
            items = [value.strip()]
        elif isinstance(value, list):
            items = [str(item).strip() for item in value if str(item).strip()]
        else:
            items = []
        return items[:2] if items else [fallback]

    spoken = re.sub(r"\s+", " ", str(data.get("spoken_feedback", "")).strip())
    if not spoken:
        spoken = "Achha attempt tha! Ek aur detail batao — iska main edge case kya hota hai?"
    if len(spoken) > 460:
        spoken = spoken[:457].rsplit(" ", 1)[0].rstrip(" ,;:") + "?"

    return {
        "score": score,
        "what_you_nailed": _clean_bullets(
            data.get("what_you_nailed"), "Clear attempt at answering the core idea."
        ),
        "missing_or_wrong": _clean_bullets(
            data.get("missing_or_wrong"),
            "Could go one level deeper on a real-world edge case.",
        ),
        "spoken_feedback": spoken,
    }


def _normalize_revision_cards(data: dict[str, Any], topic: str) -> dict[str, Any]:
    raw_cards = data.get("cards") if isinstance(data.get("cards"), list) else []
    cards: list[dict[str, str]] = []
    for idx, item in enumerate(raw_cards[:3], start=1):
        if not isinstance(item, dict):
            continue
        title = (
            re.sub(
                r"\s+",
                " ",
                str(item.get("title") or item.get("heading") or "").strip(),
            )
            or f"Key Idea {idx}"
        )
        front = re.sub(
            r"\s+",
            " ",
            str(
                item.get("front")
                or item.get("concept_hinglish")
                or item.get("concept")
                or item.get("question")
                or ""
            ).strip(),
        )
        back = re.sub(
            r"\s+",
            " ",
            str(
                item.get("back")
                or item.get("key_takeaway")
                or item.get("takeaway")
                or item.get("answer")
                or ""
            ).strip(),
        )
        if front or back:
            cards.append(
                {
                    "title": title,
                    "front": front or f"{topic} ka ye core concept zaroor yaad rakho.",
                    "back": back or "Explain it with one concrete example in the viva.",
                }
            )

    if not cards:
        raise SarvamServiceError("Could not generate revision cards. Please try again.")

    opening_q = re.sub(
        r"\s+",
        " ",
        str(
            data.get("opening_question")
            or data.get("opening_viva_question")
            or data.get("question")
            or ""
        ).strip(),
    )
    if not opening_q:
        opening_q = f"{topic} ka core idea 2 lines mein apne shabdon mein samjhao?"

    return {
        "cards": cards,
        "opening_question": opening_q,
    }


def evaluate_explanation(
    topic: str,
    transcript: str,
    strictness: str = "Friendly Senior",
    history: list[dict[str, Any]] | None = None,
    reference_notes: str = "",
    opening_question: str = "",
    subject: str = "",
    course_level: str = "",
    client: SarvamAI | None = None,
) -> dict[str, Any]:
    """Grade a student's Hinglish transcript and generate a fresh follow-up via Sarvam 105B."""
    clean_topic = topic.strip()
    clean_transcript = transcript.strip()
    if not clean_topic:
        raise SarvamServiceError("Please enter a revision topic first.")
    if not clean_transcript:
        raise SarvamServiceError("Transcript is empty. Please record your explanation again.")

    sdk = client or get_client()
    messages = _build_evaluation_messages(
        topic=clean_topic,
        transcript=clean_transcript,
        strictness=strictness,
        history=history,
        reference_notes=reference_notes,
        opening_question=opening_question,
        subject=subject,
        course_level=course_level,
    )

    try:
        response = sdk.chat.completions(
            model=CHAT_MODEL,
            messages=messages,
            reasoning_effort=None,
            response_format={
                "type": "json_schema",
                "json_schema": EVALUATION_JSON_SCHEMA,
            },
            temperature=0.4,
            max_tokens=450,
        )
    except Exception as exc:
        raise _format_api_error("Evaluation (Sarvam 105B)", exc) from exc

    choices = getattr(response, "choices", None) or []
    content = (getattr(choices[0].message, "content", "") if choices else "") or ""
    if not content.strip():
        raise SarvamServiceError(
            "Sarvam 105B returned an empty response. Please try again."
        )

    try:
        parsed = _parse_json_content(content)
    except json.JSONDecodeError as exc:
        raise SarvamServiceError(
            "Could not parse structured feedback from Sarvam 105B. Please retry."
        ) from exc

    return _normalize_evaluation(parsed)


def generate_revision_cards(
    topic: str,
    reference_notes: str = "",
    strictness: str = "Friendly Senior",
    subject: str = "",
    course_level: str = "",
    client: SarvamAI | None = None,
) -> dict[str, Any]:
    """Generate 3 bite-sized Hinglish revision cards + 1 opening viva question on demand."""
    clean_topic = topic.strip()
    if not clean_topic:
        raise SarvamServiceError("Please enter a revision topic before generating cards.")

    sdk = client or get_client()
    persona = _persona_instruction(strictness)
    context_section = _context_block(subject, course_level)
    notes_section = _notes_block(reference_notes)

    system_prompt = (
        f"{persona}\n"
        f"Topic: {clean_topic}\n"
        f"{context_section}"
        f"{notes_section}\n"
        "Create EXACTLY 3 concise quick-revision flashcards in natural Roman Hinglish "
        "(easy for Indian students to skim before a viva) plus 1 sharp opening viva question.\n"
        'Return ONLY valid JSON with this exact shape:\n'
        '{"cards": [{"title": "...", "front": "...", "back": "..."}], "opening_question": "..."}'
    )
    user_prompt = (
        f"Generate 3 concise Hinglish revision cards and 1 opening viva question for: {clean_topic}"
    )

    try:
        response = sdk.chat.completions(
            model=CHAT_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            reasoning_effort=None,
            response_format={
                "type": "json_schema",
                "json_schema": REVISION_CARDS_JSON_SCHEMA,
            },
            temperature=0.4,
            max_tokens=1200,
        )
    except Exception as exc:
        raise _format_api_error("Quick Revision Cards (Sarvam 105B)", exc) from exc

    choices = getattr(response, "choices", None) or []
    content = (getattr(choices[0].message, "content", "") if choices else "") or ""
    if not content.strip():
        raise SarvamServiceError(
            "Sarvam 105B returned empty revision cards. Please try again."
        )

    try:
        parsed = _parse_json_content(content)
    except json.JSONDecodeError as exc:
        raise SarvamServiceError(
            "Could not parse revision cards from Sarvam 105B. Please retry."
        ) from exc

    return _normalize_revision_cards(parsed, clean_topic)


def synthesize_speech(
    text: str,
    strictness: str = "Friendly Senior",
    client: SarvamAI | None = None,
) -> bytes:
    """Convert Hinglish spoken feedback to MP3 audio bytes using Sarvam Bulbul v4 Flash."""
    clean_text = (text or "").strip()
    if not clean_text:
        raise SarvamServiceError("No feedback text available for Text-to-Speech.")

    sdk = client or get_client()
    speaker = PERSONA_SPEAKERS.get(strictness, PERSONA_SPEAKERS["Friendly Senior"])

    try:
        response = sdk.text_to_speech.convert(
            text=clean_text,
            language_code="hi-IN",
            model=TTS_MODEL,
            speaker=speaker,
            output_audio_codec="mp3",
            pace=1.0,
        )
    except Exception as exc:
        raise _format_api_error("Text-to-Speech (Bulbul)", exc) from exc

    audios = getattr(response, "audios", None) or []
    if not audios or not audios[0]:
        raise SarvamServiceError("Bulbul returned no audio. Please try again.")

    try:
        return base64.b64decode(audios[0])
    except Exception as exc:
        raise SarvamServiceError("Could not decode audio returned by Bulbul.") from exc
