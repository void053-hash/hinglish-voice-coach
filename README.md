# Hinglish Voice Revision Coach

A voice-first viva revision coach built for the **Learn a New Skill** track using **Python**, **Streamlit**, and three **Sarvam AI** models:

1. **Saaras v4 (`saaras:v4`, `mode="codemix"`)** — transcribes code-mixed Hinglish voice explanations.
2. **Sarvam 105B (`sarvam-105b`, `reasoning_effort=None`, strict JSON schema)** — grades your explanation out of 10, calls out what you nailed and key gaps, and asks one sharp viva follow-up question in natural Hinglish.
3. **Bulbul v4 Flash (`bulbul:v4-flash`)** — speaks the coaching feedback back to you using persona-matched Hinglish/interview voices (`shubh_enhi_companion` for *Friendly Senior*, `sanchita_hi_interview` for *Strict Viva Examiner*).

## Project Structure

- `app.py` — Streamlit UI with mic recording (`st.audio_input`), `.wav`/`.mp3` upload fallback, persona/topic controls, audio playback, and multi-turn session history.
- `sarvam_service.py` — Isolated Sarvam AI SDK wrappers (`transcribe_audio`, `evaluate_explanation`, `synthesize_speech`) and error handling.
- `requirements.txt` — Python dependencies (`sarvamai`, `streamlit`, `python-dotenv`).
- `.env` — Stores `SARVAM_API_KEY` (ignored by git).

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Make sure `.env` contains your key:
   ```env
   SARVAM_API_KEY=your_key_here
   ```
3. Run the app:
   ```bash
   streamlit run app.py
   ```

## Notes

- Keep recordings to **15–30 seconds** per turn — Sarvam's synchronous Saaras REST API enforces a 30-second max duration per request.
- If TTS fails for any reason, your transcript, score, and written coaching feedback are still preserved.

## Live Demo
Try the deployed app here: [Hinglish Voice Revision Coach](https://hinglish-voice-coach.streamlit.app)

## Progress Log
- **Day 1 (Dec 25):** Built and tested the core 3-model Hinglish voice loop (`Saaras v4` → `Sarvam 105B` → `Bulbul v4 Flash`) locally.
- **Day 2 (Dec 26):** Deployed live on Streamlit Community Cloud and submitted Checkpoint 2 working demo.

## Upcoming v2 Upgrades
- **Strict turn-by-turn grading:** Scope follow-up evaluations to the latest answer so earlier mistakes aren't repeated.
- **Reference notes & PDF grounding:** Upload topic notes/PDFs so the coach grades strictly against your syllabus.
- **Re-record & retry flow:** Quick reset to re-attempt any viva question.
- **Pipeline latency telemetry:** Live per-stage timing (`STT · LLM · TTS`) for every turn.

