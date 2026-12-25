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
