# Hinglish Voice Revision Coach

**Live Demo:** [https://hinglish-voice-coach.streamlit.app/](https://hinglish-voice-coach.streamlit.app/)

A voice-first viva revision coach built in **Python + Streamlit** for the **Learn a New Skill** track. Students speak any topic out loud in natural Hinglish (or skim quick revision cards first), get subject- and level-aware turn-scoped grading, and hear a persona-matched spoken coaching reply ending with one fresh viva follow-up question.

## Architecture Flow

```text
Voice Clip (15–30s WAV/MP3) ─► Saaras v4 STT (codemix)
                                       │
                                       ▼
Topic + Subject/Level ───────► Sarvam 105B LLM (strict JSON schema, turn-scoped grading)
 + Notes/PDF (opt.) + Text             │
                                       ├──► Score (/10), What You Nailed, Gaps to Revise
                                       └──► Hinglish Coaching Reply + Fresh Viva Follow-up
                                                     │
                                                     ▼
                                            Bulbul v4 Flash TTS (MP3) ─► Audio Playback
```

*(In quiet environments or without a mic, the **Type Answer** fallback bypasses Saaras v4 cleanly and runs Sarvam 105B → Bulbul v4 Flash directly.)*

## Sarvam AI Models Used

| Stage | Model ID | Configuration & Role |
| :--- | :--- | :--- |
| **Speech-to-Text** | `saaras:v4` | `mode="codemix"`, `language_code="unknown"` — transcribes mixed Hindi + English technical terms accurately |
| **Reasoning & Grading** | `sarvam-105b` | `reasoning_effort=None`, strict `json_schema` — grades strictly on the latest answer, adapts to subject & course level, and generates on-demand revision cards |
| **Text-to-Speech** | `bulbul:v4-flash` | `language_code="hi-IN"`, `output_audio_codec="mp3"` — persona-matched voices: `shubh_enhi_companion` (*Friendly Senior*) and `sanchita_hi_interview` (*Strict Viva Examiner*) |

## Key Features (v2.2)

- **Subject & Class/Course-Aware Grading:** Optional **Subject** and **Class / Course** fields tailor terminology, rigor, and conventions (e.g., Physics vs. Chemistry sign conventions for Thermodynamics). Clicking a quick-topic pill auto-fills all three fields while leaving them freely editable.
- **Turn-Scoped Multi-Turn Grading:** Turn 1 grades the full explanation (or opening card question). Turn 2+ grades strictly against your latest answer to the previous follow-up question — earlier turns serve only as background context so old mistakes are never re-penalized.
- **Wide 2-Column Live Viva Workspace:** Left column houses one unified **Setup & Material** card (quick-topic presets, topic/subject/course inputs, persona toggle, notes/PDF grounding, cheat-sheet export); right column keeps the **Live Viva Desk** and latest evaluated turn visible above the fold.
- **Notes & Assignment PDF Grounding:** Collapsible uploader inside the setup card supports pasted text or `.pdf` extraction via `pypdf` (capped at `3,000` chars to save credits). Scanned/unreadable PDFs (`<20` extracted chars) fail gracefully with a clear warning.
- **Two Study Modes:** Choose **Explain First** straight into the mic, or click **Quick Revision Cards** (on-demand only) to flip through 3 bite-sized Hinglish concept cards and answer the opening viva question.
- **No-Mic & Worst-Case Fallbacks:** Built-in **Upload Audio** and **Type Answer** tabs, pre-flight empty-clip and `.wav` duration checks (`>30s` warning before calling Saaras REST), **Clear / Re-record**, and **Retry Last Question**.
- **Per-Turn Latency Strip & Zero-Credit Cheat Sheet:** Displays live `STT · LLM · TTS` timings (`STT: skipped` when typing) and lets you download a Markdown revision cheat sheet (topic, subject/level, scores, nailed points, and gaps) with zero extra API calls.
- **Clean Warm Light UI:** Locked light theme (`.streamlit/config.toml`), **Plus Jakarta Sans** typography, `#FAF8F5` cream canvas, `#FFFFFF` rounded cards, `#1E1E1E` charcoal text, and hidden Streamlit deploy/toolbar chrome for crisp recordings.

## Built Through Real User Testing

Feedback from a **noisy village mobile test**, **Discord peer review**, and real revision runs directly shaped v2.2:

- **Noisy village mobile test:** Testing on a phone with background noise highlighted how important clean fallbacks and mobile ergonomics are — driving main-screen controls (no hidden sidebar), thumb-friendly buttons, **Clear / Re-record**, **Retry Last Question**, **Upload Audio / Type Answer** fallbacks, empty-clip and 30s `.wav` duration guards, and graceful text-only playback if TTS fails.
- **Discord peer review:** Peers spotted two key UX wins — fixing Turn 2+ grading so `sarvam-105b` stopped re-penalizing Turn 1 gaps after a correct follow-up answer, and moving into a wide 2-column layout with a live `STT · LLM · TTS` latency strip, locked light contrast, and on-demand **Quick Revision Cards**.
- **Physics vs. Chemistry Thermodynamics insight:** Real testing showed that grading a topic like *Thermodynamics* without knowing the subject risks mixing up sign conventions and expected depth across Physics (Class 11/JEE) and Chemistry — inspiring the optional **Subject** and **Class / Course** fields with smart quick-topic auto-fill.

## Project Structure

```text
hing-voice-coach/
├── app.py                   # Wide 2-column Streamlit UI, CSS, presets, cards, fallbacks, latency strip
├── sarvam_service.py        # Official sarvamai SDK wrappers, PDF extraction, context & turn-scoped prompts
├── .streamlit/config.toml   # Locked warm light theme (#FAF8F5 / #1E1E1E / #C25934)
├── requirements.txt         # sarvamai, streamlit, python-dotenv, pypdf
├── .env                     # Local SARVAM_API_KEY (gitignored)
└── README.md
```

## Run Locally

1. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
2. **Add your Sarvam API key to `.env`:**
   ```env
   SARVAM_API_KEY=your_key_here
   ```
3. **Start the app:**
   ```powershell
   streamlit run app.py
   ```
   *(On this machine: `D:\worktime\python.exe -m streamlit run app.py`)*

> **Note:** Keep voice clips to **15–30 seconds** per turn — Sarvam's synchronous Saaras REST API enforces a 30-second max duration per request.
