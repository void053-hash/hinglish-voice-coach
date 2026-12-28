# Hinglish Voice Revision Coach (v2)

A mobile-friendly, voice-first viva revision coach built for the **Learn a New Skill** track using **Python**, **Streamlit**, and three **Sarvam AI** models:

1. **Saaras v4 (`saaras:v4`, `mode="codemix"`)** — transcribes code-mixed Hinglish voice explanations.
2. **Sarvam 105B (`sarvam-105b`, `reasoning_effort=None`, strict JSON schema)** — grades your explanation (strictly scoped per turn and optionally grounded in your pasted notes or uploaded PDF), asks one fresh viva follow-up question in Hinglish, and generates on-demand **Quick Revision Cards**.
3. **Bulbul v4 Flash (`bulbul:v4-flash`)** — speaks the coaching feedback back to you using persona-matched voices (`shubh_enhi_companion` for *Friendly Senior*, `sanchita_hi_interview` for *Strict Viva Examiner*).

## What's New in v2

- **Accurate Turn 2+ Grading:** Follow-up turns grade strictly against your latest answer to the previous follow-up question — earlier turns are passed only as background context so old mistakes are never re-penalized.
- **Notes / Assignment PDF Grounding:** Optional collapsible uploader supporting pasted text or `.pdf` extraction via `pypdf` (capped at 3,000 chars to conserve API credits).
- **Two Study Modes:** Either **Explain First** directly into the mic, or click **Quick Revision Cards** (on-demand only) to skim 3 flippable Hinglish cards and answer the opening viva question.
- **Main-Screen Mobile Controls:** Topic input, quick-topic pills, persona toggle, **Clear / Re-record**, **Retry Last Question**, and **Switch Topic / New Session** all live directly on the main screen.
- **Warm Light Card UI + Latency Strip:** Light cream theme locked via `.streamlit/config.toml` and compact `STT · LLM · TTS` timing pills under every evaluated turn.

## Project Structure

- `app.py` — Streamlit UI with custom warm card styling, main-screen controls, revision cards, mic recording (`st.audio_input`), `.wav`/`.mp3` fallback, audio playback, and latency strip.
- `sarvam_service.py` — Isolated Sarvam AI SDK wrappers, PDF text extraction, Turn 1 vs Turn 2+ prompt scoping, and error formatting.
- `.streamlit/config.toml` — Locked light theme (`#FAF8F5` cream / `#1E1E1E` charcoal / `#C25934` terracotta).
- `requirements.txt` — Python dependencies (`sarvamai`, `streamlit`, `python-dotenv`, `pypdf`).
- `.env` — Stores `SARVAM_API_KEY` (ignored by git).

## Setup & Run

```powershell
D:\worktime\python.exe -m pip install -r requirements.txt
D:\worktime\python.exe -m streamlit run app.py
```

## Notes

- Keep recordings to **15–30 seconds** per turn — Sarvam's synchronous Saaras REST API enforces a 30-second max duration per request.
- If TTS fails for any reason, your transcript, score, written feedback, and latency stats are still preserved.
