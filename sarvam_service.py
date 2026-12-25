"""Sarvam AI service wrappers for the Hinglish Voice Revision Coach.

Uses the official `sarvamai` Python SDK:
- Saaras v4 (`saaras:v4`) for code-mixed Hinglish speech-to-text
- Sarvam 105B (`sarvam-105b`) for structured evaluation and viva follow-up
- Bulbul v4 Flash (`bulbul:v4-flash`) for Hinglish text-to-speech playback
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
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
MAX_HISTORY_TURNS = 3  # Keep prompt compact to save API credits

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
                "description": "Score out of 10 based on accuracy and completeness.",
            },
            "what_you_nailed": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": 2,
                "description": "1-2 short bullet points highlighting correct ideas.",
            },
            "missing_or_wrong": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": 2,
                "description": "1-2 short bullet points highlighting key gaps or errors.",
            },
            "spoken_feedback": {
                "type": "string",
                "description": (
                    "Concise, natural Hinglish spoken coaching reply strictly under "
                    "400 characters, ending with ONE sharp viva follow-up question."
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


def _build_system_prompt(topic: str, strictness: str) -> str:
    if strictness == "Strict Viva Examiner":
        persona = (
            "You are a sharp, no-nonsense Strict Viva Examiner at a top Indian engineering college. "
            "Grade rigorously — don't hand out easy marks for vague hand-waving, and ask a probing "
            "follow-up question that tests true understanding."
        )
    else:
        persona = (
            "You are a warm, encouraging Friendly Senior helping a junior revise right before a viva. "
            "Celebrate what's right, gently point out the biggest gap, and ask one crisp follow-up "
            "question to lock in the concept."
        )

    return (
        f"{persona}\n"
        f"Topic being revised: {topic}\n\n"
        "The student answered in Hinglish (Hindi + English technical terms). "
        "Return ONLY valid JSON matching the schema:\n"
        "- score: integer 0-10\n"
        "- what_you_nailed: 1-2 short, specific bullet points (English/Hinglish)\n"
        "- missing_or_wrong: 1-2 short, specific gaps or misconceptions (English/Hinglish)\n"
        "- spoken_feedback: natural conversational Hinglish coaching reply (Roman script + "
        "standard English technical terms, easy to speak aloud, NO markdown/bullets/emojis) "
        "strictly under 400 characters total, ending with ONE sharp viva follow-up question."
    )


def _parse_json_content(content: str) -> dict[str, Any]:
    cleaned = content.strip()
    # Handle rare fenced JSON output gracefully
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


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
    # Soft safety cap so Bulbul stays concise even if the model drifts slightly
    if len(spoken) > 460:
        spoken = spoken[:457].rsplit(" ", 1)[0].rstrip(" ,;:") + "?"

    return {
        "score": score,
        "what_you_nailed": _clean_bullets(
            data.get("what_you_nailed"), "Clear attempt at explaining the core idea."
        ),
        "missing_or_wrong": _clean_bullets(
            data.get("missing_or_wrong"), "Could go deeper on the underlying mechanism or trade-offs."
        ),
        "spoken_feedback": spoken,
    }


def evaluate_explanation(
    topic: str,
    transcript: str,
    strictness: str = "Friendly Senior",
    history: list[dict[str, Any]] | None = None,
    client: SarvamAI | None = None,
) -> dict[str, Any]:
    """Grade a student's Hinglish transcript and generate a viva follow-up via Sarvam 105B."""
    clean_topic = topic.strip()
    clean_transcript = transcript.strip()
    if not clean_topic:
        raise SarvamServiceError("Please enter a revision topic first.")
    if not clean_transcript:
        raise SarvamServiceError("Transcript is empty. Please record your explanation again.")

    sdk = client or get_client()

    messages: list[dict[str, str]] = [
        {"role": "system", "content": _build_system_prompt(clean_topic, strictness)}
    ]

    # Include compact recent turns so follow-up evaluation has conversation context
    for turn in (history or [])[-MAX_HISTORY_TURNS:]:
        prev_transcript = (turn.get("transcript") or "").strip()
        prev_feedback = (turn.get("evaluation", {}).get("spoken_feedback") or "").strip()
        if prev_transcript:
            messages.append({"role": "user", "content": prev_transcript})
        if prev_feedback:
            messages.append({"role": "assistant", "content": prev_feedback})

    user_prompt = (
        f"Latest spoken explanation on '{clean_topic}':\n{clean_transcript}"
        if not history
        else f"Student's voice reply to your follow-up question on '{clean_topic}':\n{clean_transcript}"
    )
    messages.append({"role": "user", "content": user_prompt})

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
