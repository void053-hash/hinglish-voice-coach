"""Hinglish Voice Revision Coach (v2.1) — Wide 2-column Streamlit UI powered by Sarvam AI."""

from __future__ import annotations

import html
import re
import time

import streamlit as st

from sarvam_service import (
    MAX_NOTES_CHARS,
    SarvamServiceError,
    cap_reference_notes,
    evaluate_explanation,
    extract_last_question,
    extract_notes_from_pdf,
    generate_revision_cards,
    get_client,
    get_wav_duration_seconds,
    synthesize_speech,
    transcribe_audio,
)

PRESET_TOPICS = ["Gradient Descent", "Bayes Theorem", "CAP Theorem", "Backpropagation"]
MAX_AUDIO_SECONDS = 30.0

st.set_page_config(
    page_title="Hinglish Voice Revision Coach",
    page_icon="🎙️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    /* Warm cream canvas + high-contrast dark charcoal text */
    html, body, [class*="css"], .stApp {
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        background-color: #FAF8F5;
        color: #1E1E1E;
    }

    /* Keep Streamlit's collapsed sidebar completely out of the way */
    [data-testid="stSidebarCollapsedControl"],
    section[data-testid="stSidebar"] {
        display: none;
    }

    /* Wide, centered container with compact above-the-fold spacing */
    .block-container {
        max-width: 1280px;
        padding-top: 1.05rem;
        padding-bottom: 2.25rem;
        padding-left: 1.5rem;
        padding-right: 1.5rem;
    }

    /* Boxed white header banner */
    .hero-banner {
        background-color: #FFFFFF;
        border: 1px solid #EAE3D8;
        border-radius: 16px;
        padding: 1rem 1.35rem;
        margin-bottom: 0.9rem;
        box-shadow: 0 2px 12px rgba(30, 30, 30, 0.04);
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 1rem;
        flex-wrap: wrap;
    }
    .hero-left {
        min-width: 240px;
        flex: 1 1 auto;
    }
    .hero-title {
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 1.55rem;
        font-weight: 800;
        color: #1E1E1E;
        letter-spacing: -0.025em;
        margin: 0 0 0.2rem 0;
        line-height: 1.15;
    }
    .hero-sub {
        font-size: 0.9rem;
        color: #57524B;
        margin: 0;
        line-height: 1.4;
    }

    /* Crisp white rounded cards */
    [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #FFFFFF;
        border: 1px solid #EAE3D8 !important;
        border-radius: 16px !important;
        padding: 0.95rem 1.1rem !important;
        box-shadow: 0 2px 10px rgba(30, 30, 30, 0.035);
    }

    /* Soft pill badges */
    .pill-row {
        display: flex;
        flex-wrap: wrap;
        gap: 0.4rem;
        align-items: center;
    }
    .pill {
        display: inline-block;
        padding: 0.2rem 0.62rem;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
        line-height: 1.3;
        border: 1px solid #E6DED2;
        background-color: #F4EFE7;
        color: #46413A;
        white-space: nowrap;
    }
    .pill-accent {
        background-color: #FCECE6;
        border-color: #F2CFC2;
        color: #A2411F;
    }
    .pill-green {
        background-color: #E8F5EC;
        border-color: #C3E6CE;
        color: #1E6B3A;
    }
    .pill-amber {
        background-color: #FDF3DF;
        border-color: #F0DAA9;
        color: #8A5A00;
    }
    .pill-red {
        background-color: #FBEAEA;
        border-color: #F0C4C4;
        color: #962A2A;
    }
    .pill-score {
        font-size: 0.85rem;
        font-weight: 700;
        padding: 0.25rem 0.72rem;
    }
    .pill-latest {
        background-color: #C25934;
        border-color: #C25934;
        color: #FFFFFF;
    }

    /* Section eyebrows */
    .card-eyebrow {
        font-size: 0.7rem;
        font-weight: 700;
        letter-spacing: 0.07em;
        text-transform: uppercase;
        color: #8A7F72;
        margin-bottom: 0.3rem;
    }

    /* Active prompt banner inside Viva Desk */
    .prompt-banner {
        background-color: #FDF7F3;
        border: 1px solid #F0D9CE;
        border-radius: 12px;
        padding: 0.65rem 0.9rem;
        margin: 0.25rem 0 0.6rem 0;
        color: #1E1E1E;
        font-size: 0.93rem;
        line-height: 1.45;
    }

    /* Turn cards */
    .latest-accent {
        border-left: 4px solid #C25934;
        padding-left: 0.75rem;
        margin-bottom: 0.25rem;
    }
    .user-transcript {
        background-color: #F4F1EB;
        border-radius: 10px;
        padding: 0.6rem 0.85rem;
        color: #1E1E1E;
        font-size: 0.91rem;
        line-height: 1.45;
        margin: 0.35rem 0 0.55rem 0;
    }
    .feedback-box {
        background-color: #FAF8F5;
        border: 1px solid #ECE6DC;
        border-radius: 11px;
        padding: 0.62rem 0.82rem;
        margin-bottom: 0.45rem;
        height: 100%;
    }
    .feedback-box-title {
        font-size: 0.78rem;
        font-weight: 700;
        color: #3D3832;
        margin-bottom: 0.25rem;
    }
    .feedback-box ul {
        margin: 0;
        padding-left: 1.1rem;
        color: #1E1E1E;
        font-size: 0.88rem;
        line-height: 1.42;
    }
    .feedback-box li {
        margin-bottom: 0.15rem;
    }
    .spoken-reply {
        background-color: #FDF5F0;
        border-left: 4px solid #C25934;
        border-radius: 10px;
        padding: 0.65rem 0.88rem;
        color: #1E1E1E;
        font-size: 0.91rem;
        line-height: 1.45;
        margin: 0.35rem 0 0.55rem 0;
    }

    /* Quick revision cards */
    .rev-card {
        background-color: #FAF8F5;
        border: 1px solid #E7DFD3;
        border-radius: 12px;
        padding: 0.7rem 0.85rem;
        margin-bottom: 0.4rem;
    }
    .rev-card-flipped {
        background-color: #F3F8F4;
        border-color: #C9E2CF;
    }
    .rev-card-title {
        font-size: 0.92rem;
        font-weight: 700;
        color: #1E1E1E;
        margin-bottom: 0.22rem;
    }
    .rev-card-body {
        font-size: 0.86rem;
        color: #36322D;
        line-height: 1.4;
    }

    /* Compact latency strip */
    .latency-strip {
        margin-top: 0.5rem;
        padding-top: 0.45rem;
        border-top: 1px dashed #EAE3D8;
        display: flex;
        flex-wrap: wrap;
        gap: 0.32rem;
        align-items: center;
    }
    .latency-pill {
        font-size: 0.72rem;
        font-weight: 600;
        color: #5E574E;
        background-color: #F5F2EC;
        border: 1px solid #E8E1D6;
        border-radius: 999px;
        padding: 0.14rem 0.52rem;
    }

    /* Thumb-friendly button heights */
    .stButton > button,
    .stDownloadButton > button {
        min-height: 42px;
        border-radius: 10px !important;
        font-weight: 600 !important;
        font-family: 'Plus Jakarta Sans', sans-serif !important;
    }
    .stButton > button[kind="primary"] {
        background-color: #C25934 !important;
        border-color: #C25934 !important;
        color: #FFFFFF !important;
    }
    .stButton > button[kind="primary"]:hover {
        background-color: #A94B2A !important;
        border-color: #A94B2A !important;
    }
    .stButton > button[kind="secondary"],
    .stDownloadButton > button {
        background-color: #FFFFFF !important;
        border: 1px solid #DDD4C6 !important;
        color: #1E1E1E !important;
    }
    .stButton > button[kind="secondary"]:hover,
    .stDownloadButton > button:hover {
        background-color: #F6F1E9 !important;
        border-color: #C9BFAE !important;
    }

    /* Tighter vertical gaps inside Streamlit stacks */
    div[data-testid="stVerticalBlock"] {
        gap: 0.65rem;
    }

    /* Subtle styling for expanders */
    [data-testid="stExpander"] {
        background-color: #FFFFFF;
        border: 1px solid #EAE3D8;
        border-radius: 12px;
    }

    [data-testid="stAudioInput"] {
        padding: 0.15rem 0;
    }

    @media (max-width: 768px) {
        .block-container {
            padding-left: 0.8rem;
            padding-right: 0.8rem;
            padding-top: 0.75rem;
        }
        .hero-banner {
            padding: 0.85rem 1rem;
        }
        .hero-title {
            font-size: 1.35rem;
        }
        [data-testid="stVerticalBlockBorderWrapper"] {
            padding: 0.8rem 0.85rem !important;
        }
    }
</style>
"""


def inject_styles() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def init_state() -> None:
    st.session_state.setdefault("history", [])
    st.session_state.setdefault("active_topic", "Gradient Descent")
    st.session_state.setdefault("topic_input", "Gradient Descent")
    st.session_state.setdefault("last_preset", None)
    st.session_state.setdefault("strictness", "Friendly Senior")
    st.session_state.setdefault("turn_counter", 0)
    st.session_state.setdefault("notes_text", "")
    st.session_state.setdefault("notes_pdf_bytes", None)
    st.session_state.setdefault("notes_pdf_name", "")
    st.session_state.setdefault("notes_pdf_text", "")
    st.session_state.setdefault("notes_pdf_truncated", False)
    st.session_state.setdefault("notes_pdf_error", "")
    st.session_state.setdefault("revision_deck", None)
    st.session_state.setdefault("card_flips", {})
    st.session_state.setdefault("status_notice", "")


def reset_session(clear_cards: bool = True) -> None:
    st.session_state.history = []
    st.session_state.turn_counter += 1
    st.session_state.status_notice = ""
    if clear_cards:
        st.session_state.revision_deck = None
        st.session_state.card_flips = {}


def clear_current_input() -> None:
    st.session_state.turn_counter += 1
    st.session_state.status_notice = "Input cleared. Ready for a fresh attempt!"


def retry_last_question() -> None:
    if st.session_state.history:
        st.session_state.history.pop()
    st.session_state.turn_counter += 1
    st.session_state.status_notice = "Last turn removed — re-record or re-type your answer."


def get_active_reference_notes() -> tuple[str, str, bool]:
    """Return (combined_notes_capped, source_label, was_truncated)."""
    parts: list[str] = []
    sources: list[str] = []
    pdf_text = (st.session_state.notes_pdf_text or "").strip()
    pasted = (st.session_state.notes_text or "").strip()

    if pdf_text:
        parts.append(pdf_text)
        sources.append(st.session_state.notes_pdf_name or "PDF")
    if pasted:
        parts.append(pasted)
        sources.append("pasted notes")

    if not parts:
        return "", "", False

    capped, truncated = cap_reference_notes("\n\n".join(parts), MAX_NOTES_CHARS)
    truncated = truncated or bool(st.session_state.notes_pdf_truncated)
    return capped, " + ".join(sources), truncated


def build_cheat_sheet_markdown(topic: str, strictness: str, history: list[dict]) -> str:
    """Build a clean, zero-credit Markdown revision cheat sheet from session history."""
    scores = [turn["evaluation"]["score"] for turn in history]
    avg_score = sum(scores) / len(scores) if scores else 0.0
    lines = [
        f"# Revision Cheat Sheet: {topic}",
        "",
        f"- **Coach Persona:** {strictness}",
        f"- **Turns Completed:** {len(history)}",
        f"- **Average Score:** {avg_score:.1f}/10",
        "",
    ]
    for idx, turn in enumerate(history, start=1):
        ev = turn["evaluation"]
        lines.append(f"## Turn {idx} — Score: {ev['score']}/10")
        if turn.get("answered_question"):
            lines.append(f"- **Question:** {turn['answered_question']}")
        lines.append(f"- **Your Answer:** {turn['transcript']}")
        lines.append("- **What You Nailed:**")
        for item in ev["what_you_nailed"]:
            lines.append(f"  - {item}")
        lines.append("- **Gaps to Revise:**")
        for item in ev["missing_or_wrong"]:
            lines.append(f"  - {item}")
        lines.append(f"- **Coach Note:** {ev['spoken_feedback']}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def safe_filename_slug(topic: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", (topic or "topic").strip().lower()).strip("-")
    return slug[:40] or "topic"


def score_pill_class(score: int) -> str:
    if score >= 8:
        return "pill-green"
    if score >= 5:
        return "pill-amber"
    return "pill-red"


def format_latency_strip(latency: dict[str, float | str | None] | None) -> str:
    if not latency:
        return ""

    def _fmt(val: float | str | None) -> str:
        if isinstance(val, str):
            return html.escape(val)
        if isinstance(val, (int, float)):
            return f"{val:.1f}s"
        return "—"

    return (
        '<div class="latency-strip">'
        '<span class="latency-pill">Latency</span>'
        f'<span class="latency-pill">STT: {_fmt(latency.get("stt"))}</span>'
        f'<span class="latency-pill">LLM: {_fmt(latency.get("llm"))}</span>'
        f'<span class="latency-pill">TTS: {_fmt(latency.get("tts"))}</span>'
        "</div>"
    )


def render_hero_banner() -> None:
    st.markdown(
        """
        <div class="hero-banner">
            <div class="hero-left">
                <h1 class="hero-title">🎙️ Hinglish Voice Revision Coach</h1>
                <p class="hero-sub">Speak your topic in Hinglish or revise quick cards — get instant viva grading, gaps, and a voice follow-up.</p>
            </div>
            <div class="pill-row">
                <span class="pill pill-accent">Saaras v4 STT</span>
                <span class="pill pill-accent">Sarvam 105B</span>
                <span class="pill pill-accent">Bulbul v4 Flash</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_setup_column(history: list[dict]) -> str:
    """Render left-column Setup & Material panel and return capped reference notes."""
    with st.container(border=True):
        st.markdown('<div class="card-eyebrow">Setup &amp; Material</div>', unsafe_allow_html=True)

        preset = st.pills(
            "Quick topics",
            PRESET_TOPICS,
            selection_mode="single",
            default=None,
            label_visibility="collapsed",
        )
        if preset != st.session_state.last_preset:
            st.session_state.last_preset = preset
            if preset:
                st.session_state.topic_input = preset
                st.session_state.active_topic = preset
                reset_session(clear_cards=True)

        topic = st.text_input(
            "Topic you're revising",
            key="topic_input",
            placeholder="e.g., Gradient Descent, Bayes Theorem",
        ).strip()
        st.session_state.active_topic = topic

        persona_choice = st.segmented_control(
            "Coach persona",
            ["Friendly Senior", "Strict Viva Examiner"],
            default=st.session_state.strictness,
            selection_mode="single",
        )
        if persona_choice:
            st.session_state.strictness = persona_choice

        notes_text, notes_source, notes_truncated = get_active_reference_notes()
        if notes_text:
            cap_note = " (capped)" if notes_truncated else ""
            st.markdown(
                f'<div class="pill-row">'
                f'<span class="pill pill-green">Grounded: {html.escape(notes_source)}{cap_note}</span>'
                f"</div>",
                unsafe_allow_html=True,
            )

        gen_cards_clicked = st.button(
            "🗂️ Quick Revision Cards",
            use_container_width=True,
            disabled=not st.session_state.active_topic,
            help="On-demand: generates 3 bite-sized Hinglish cards + 1 opening viva question.",
        )

        if st.button(
            "🔄 Switch Topic / New Session",
            use_container_width=True,
        ):
            reset_session(clear_cards=True)
            st.rerun()

        if history:
            cheat_sheet_md = build_cheat_sheet_markdown(
                topic=st.session_state.active_topic or "Revision Topic",
                strictness=st.session_state.strictness,
                history=history,
            )
            st.download_button(
                "📄 Download Revision Cheat Sheet",
                data=cheat_sheet_md.encode("utf-8"),
                file_name=f"revision-cheat-sheet-{safe_filename_slug(st.session_state.active_topic)}.md",
                mime="text/markdown",
                use_container_width=True,
                help="Zero API calls — exports your scores, nailed points, and gaps.",
            )

    if gen_cards_clicked:
        with st.spinner("Generating 3 Hinglish revision cards…"):
            try:
                deck = generate_revision_cards(
                    topic=st.session_state.active_topic,
                    reference_notes=notes_text,
                    strictness=st.session_state.strictness,
                )
                st.session_state.revision_deck = {
                    "topic": st.session_state.active_topic,
                    "deck": deck,
                }
                st.session_state.card_flips = {i: False for i in range(len(deck["cards"]))}
                st.session_state.status_notice = (
                    "Revision cards ready! Flip them on the right, then answer the viva question."
                )
                st.rerun()
            except SarvamServiceError as err:
                st.error(str(err))

    # Optional Reference Notes / PDF grounding
    expander_label = (
        f"📎 Attach Topic Notes / PDF ({len(notes_text)} chars)"
        if notes_text
        else "📎 Attach Topic Notes / PDF (Optional)"
    )
    with st.expander(expander_label, expanded=False):
        st.caption(
            f"Paste notes or upload a PDF — grading follows your material strictly "
            f"(capped at {MAX_NOTES_CHARS:,} chars)."
        )
        st.text_area(
            "Paste key notes or assignment rubric",
            key="notes_text",
            height=100,
            placeholder="Paste formulas, lecture bullets, or rubric here...",
        )
        uploaded_pdf = st.file_uploader(
            "Or upload a .pdf file",
            type=["pdf"],
            key="notes_pdf_uploader",
        )
        if uploaded_pdf is not None:
            pdf_bytes = uploaded_pdf.getvalue()
            if pdf_bytes != st.session_state.notes_pdf_bytes:
                st.session_state.notes_pdf_bytes = pdf_bytes
                st.session_state.notes_pdf_name = uploaded_pdf.name
                try:
                    extracted, was_truncated = extract_notes_from_pdf(pdf_bytes)
                    st.session_state.notes_pdf_text = extracted
                    st.session_state.notes_pdf_truncated = was_truncated
                    st.session_state.notes_pdf_error = ""
                except SarvamServiceError as err:
                    st.session_state.notes_pdf_text = ""
                    st.session_state.notes_pdf_truncated = False
                    st.session_state.notes_pdf_error = str(err)
        elif st.session_state.notes_pdf_bytes is not None:
            st.session_state.notes_pdf_bytes = None
            st.session_state.notes_pdf_name = ""
            st.session_state.notes_pdf_text = ""
            st.session_state.notes_pdf_truncated = False
            st.session_state.notes_pdf_error = ""

        if st.session_state.notes_pdf_error:
            st.warning(st.session_state.notes_pdf_error)
        elif st.session_state.notes_pdf_text:
            trim_msg = (
                f" (trimmed to {MAX_NOTES_CHARS:,} chars)"
                if st.session_state.notes_pdf_truncated
                else ""
            )
            st.success(
                f"Extracted {len(st.session_state.notes_pdf_text):,} chars from "
                f"{st.session_state.notes_pdf_name}{trim_msg}."
            )

    notes_text, _, _ = get_active_reference_notes()
    return notes_text


def render_revision_cards() -> str:
    """Display on-demand Hinglish revision cards and return opening viva question if active."""
    bundle = st.session_state.revision_deck
    if not bundle:
        return ""

    deck = bundle["deck"]
    deck_topic = bundle["topic"]
    opening_q = deck["opening_viva_question"]

    with st.container(border=True):
        header_l, header_r = st.columns([4, 1])
        with header_l:
            st.markdown(
                f'<div class="card-eyebrow">Quick Revision Cards · {html.escape(deck_topic)}</div>',
                unsafe_allow_html=True,
            )
        with header_r:
            if st.button("Hide", key="hide_cards", use_container_width=True):
                st.session_state.revision_deck = None
                st.session_state.card_flips = {}
                st.rerun()

        cols = st.columns(3)
        for idx, card in enumerate(deck["cards"]):
            is_flipped = bool(st.session_state.card_flips.get(idx, False))
            with cols[idx]:
                title_esc = html.escape(card["title"])
                if is_flipped:
                    body_esc = html.escape(card["key_takeaway"])
                    st.markdown(
                        f"""
                        <div class="rev-card rev-card-flipped">
                            <div class="card-eyebrow">Key Takeaway · {idx + 1}/3</div>
                            <div class="rev-card-title">{title_esc}</div>
                            <div class="rev-card-body">{body_esc}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    btn_label = "Show Concept"
                else:
                    body_esc = html.escape(card["concept_hinglish"])
                    st.markdown(
                        f"""
                        <div class="rev-card">
                            <div class="card-eyebrow">Concept · {idx + 1}/3</div>
                            <div class="rev-card-title">{title_esc}</div>
                            <div class="rev-card-body">{body_esc}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    btn_label = "Flip / Takeaway"

                if st.button(btn_label, key=f"flip_card_{idx}", use_container_width=True):
                    st.session_state.card_flips[idx] = not is_flipped
                    st.rerun()

        st.markdown(
            f"""
            <div class="prompt-banner" style="margin-top:0.5rem;margin-bottom:0;">
                <div class="card-eyebrow" style="color:#A2411F;">Opening Viva Question</div>
                {html.escape(opening_q)}
            </div>
            """,
            unsafe_allow_html=True,
        )

    return opening_q


def render_turn(turn: dict, index: int, is_latest: bool) -> None:
    evaluation = turn["evaluation"]
    score = evaluation["score"]
    score_cls = score_pill_class(score)
    label = (
        "Your Answer"
        if index == 1 and turn.get("answered_question")
        else ("Initial Explanation" if index == 1 else f"Follow-up Answer #{index - 1}")
    )

    nailed_html = "".join(f"<li>{html.escape(item)}</li>" for item in evaluation["what_you_nailed"])
    gap_html = "".join(f"<li>{html.escape(item)}</li>" for item in evaluation["missing_or_wrong"])
    transcript_esc = html.escape(turn["transcript"])
    spoken_esc = html.escape(evaluation["spoken_feedback"])

    latest_badge = '<span class="pill pill-latest">Latest</span>' if is_latest else ""
    mode_badge = (
        '<span class="pill">Typed</span>' if turn.get("input_mode") == "typed" else ""
    )
    wrapper_cls = "latest-accent" if is_latest else ""

    with st.container(border=True):
        st.markdown(
            f"""
            <div class="{wrapper_cls}">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:0.45rem;flex-wrap:wrap;">
                    <div style="display:flex;align-items:center;gap:0.4rem;flex-wrap:wrap;">
                        <span style="font-weight:700;font-size:0.98rem;color:#1E1E1E;">Turn {index} · {label}</span>
                        {latest_badge}
                        {mode_badge}
                    </div>
                    <span class="pill pill-score {score_cls}">{score}/10</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if turn.get("answered_question"):
            st.markdown(
                f'<div style="font-size:0.79rem;color:#6E665C;">'
                f'<strong>Answering:</strong> {html.escape(turn["answered_question"])}</div>',
                unsafe_allow_html=True,
            )

        st.markdown(
            f'<div class="user-transcript"><strong>You said:</strong> {transcript_esc}</div>',
            unsafe_allow_html=True,
        )

        nailed_col, gap_col = st.columns(2)
        with nailed_col:
            st.markdown(
                f"""
                <div class="feedback-box">
                    <div class="feedback-box-title">✅ What you nailed</div>
                    <ul>{nailed_html}</ul>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with gap_col:
            st.markdown(
                f"""
                <div class="feedback-box">
                    <div class="feedback-box-title">⚠️ Missing or focus next</div>
                    <ul>{gap_html}</ul>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown(
            f'<div class="spoken-reply"><strong>🗣️ Coach &amp; Next Question:</strong> {spoken_esc}</div>',
            unsafe_allow_html=True,
        )

        audio_bytes = turn.get("audio_bytes")
        if audio_bytes:
            st.audio(
                audio_bytes,
                format="audio/mp3",
                autoplay=is_latest,
            )
        elif turn.get("tts_warning"):
            st.caption(f"Voice playback unavailable: {turn['tts_warning']}")

        latency_html = format_latency_strip(turn.get("latency"))
        if latency_html:
            st.markdown(latency_html, unsafe_allow_html=True)


def render_viva_desk(history: list[dict], notes_text: str, opening_q: str) -> None:
    """Render right-column Live Viva Desk: mic recorder, upload/type fallback, and action buttons."""
    active_topic = st.session_state.active_topic
    turn_key = st.session_state.turn_counter

    if history:
        current_question = (
            (history[-1].get("follow_up_question") or "").strip()
            or extract_last_question(history[-1]["evaluation"]["spoken_feedback"])
        )
        eyebrow = f"Live Viva Desk · Turn {len(history) + 1} Follow-up"
        prompt_html = f'<strong>Question to answer:</strong> {html.escape(current_question)}'
        mic_label = "Tap mic & answer this follow-up in Hinglish (15–30s)"
        active_opening_q = ""
    elif opening_q:
        current_question = opening_q
        eyebrow = "Live Viva Desk · Turn 1 (From Revision Cards)"
        prompt_html = f'<strong>Opening viva question:</strong> {html.escape(opening_q)}'
        mic_label = "Tap mic & answer the viva question in Hinglish (15–30s)"
        active_opening_q = opening_q
    else:
        current_question = ""
        eyebrow = "Live Viva Desk · Turn 1"
        topic_disp = html.escape(active_topic or "your topic")
        prompt_html = (
            f'Explain <strong>{topic_disp}</strong> out loud in Hinglish like a viva. '
            "I'll grade it, spot gaps, and ask one sharp follow-up."
        )
        mic_label = "Tap mic & record your Hinglish explanation (15–30s)"
        active_opening_q = ""

    with st.container(border=True):
        st.markdown(f'<div class="card-eyebrow">{eyebrow}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="prompt-banner">{prompt_html}</div>', unsafe_allow_html=True)

        recorded_audio = st.audio_input(mic_label, key=f"mic_{turn_key}")

        with st.expander("Upload audio or type answer instead (no-mic fallback)", expanded=False):
            tab_upload, tab_type = st.tabs(["📁 Upload Audio", "⌨️ Type Answer"])
            with tab_upload:
                uploaded_audio = st.file_uploader(
                    "Upload a clip (.wav, .mp3, .m4a, .ogg, .webm)",
                    type=["wav", "mp3", "m4a", "ogg", "webm"],
                    key=f"upload_{turn_key}",
                )
            with tab_type:
                typed_answer = st.text_area(
                    "Type a short Hinglish answer (bypasses Saaras STT)",
                    key=f"typed_{turn_key}",
                    height=85,
                    placeholder="e.g., Gradient descent loss function ko minimize karne ke liye slope ke opposite move karta hai...",
                ).strip()

        active_audio = recorded_audio or uploaded_audio
        has_any_input = (active_audio is not None) or bool(typed_answer)

        submit_clicked = st.button(
            "🚀 Evaluate My Answer",
            type="primary",
            use_container_width=True,
            disabled=(not has_any_input or not active_topic),
        )

        # Render Retry Last Question ONLY once at least 1 turn exists
        if history:
            sec_col1, sec_col2 = st.columns(2)
            with sec_col1:
                st.button(
                    "🗑️ Clear / Re-record",
                    use_container_width=True,
                    on_click=clear_current_input,
                    disabled=not has_any_input,
                )
            with sec_col2:
                st.button(
                    "↩️ Retry Last Question",
                    use_container_width=True,
                    on_click=retry_last_question,
                    help="Removes only your last turn so you can re-attempt it.",
                )
        else:
            st.button(
                "🗑️ Clear / Re-record",
                use_container_width=True,
                on_click=clear_current_input,
                disabled=not has_any_input,
            )

        st.caption("Keep voice clips to **15–30 seconds** (Saaras REST limit is 30s per request).")

    if not submit_clicked:
        return

    if not active_topic:
        st.error("Please enter a topic in Setup & Material first.")
        return

    use_typed = active_audio is None and bool(typed_answer)
    audio_bytes: bytes | None = None
    filename = "recording.wav"
    mime_type: str | None = None

    if not use_typed:
        if active_audio is None:
            st.error("Please record audio, upload a clip, or type an answer first.")
            return
        audio_bytes = active_audio.getvalue()
        filename = getattr(active_audio, "name", None) or "recording.wav"
        mime_type = getattr(active_audio, "type", None)

        if not audio_bytes or len(audio_bytes) < 1000:
            st.warning("This recording looks empty or too short. Please record a few seconds and try again.")
            return

        wav_duration = get_wav_duration_seconds(audio_bytes)
        if wav_duration is not None and wav_duration > MAX_AUDIO_SECONDS:
            st.warning(
                f"This recording is {wav_duration:.1f}s long. Please keep clips under 30 seconds "
                "for Sarvam Saaras REST and try again."
            )
            return

    st.session_state.status_notice = ""
    with st.status("Coaching in progress...", expanded=True) as status:
        try:
            client = get_client()

            if use_typed:
                st.write("1/3 Using typed answer (Saaras STT skipped)…")
                transcript = typed_answer
                stt_latency: float | str = "skipped"
                input_mode = "typed"
            else:
                st.write("1/3 Transcribing Hinglish audio with **Saaras v4**…")
                t0 = time.perf_counter()
                transcript = transcribe_audio(
                    audio_bytes=audio_bytes or b"",
                    filename=filename,
                    mime_type=mime_type,
                    client=client,
                )
                stt_latency = round(time.perf_counter() - t0, 2)
                input_mode = "voice"

            st.write("2/3 Grading & crafting follow-up with **Sarvam 105B**…")
            t1 = time.perf_counter()
            evaluation = evaluate_explanation(
                topic=active_topic,
                transcript=transcript,
                strictness=st.session_state.strictness,
                history=history,
                reference_notes=notes_text,
                opening_question=active_opening_q,
                client=client,
            )
            llm_latency = round(time.perf_counter() - t1, 2)

            audio_reply: bytes | None = None
            tts_warning: str | None = None
            tts_latency: float | None = None
            st.write("3/3 Synthesizing voice reply with **Bulbul v4 Flash**…")
            try:
                t2 = time.perf_counter()
                audio_reply = synthesize_speech(
                    text=evaluation["spoken_feedback"],
                    strictness=st.session_state.strictness,
                    client=client,
                )
                tts_latency = round(time.perf_counter() - t2, 2)
            except SarvamServiceError as tts_err:
                tts_warning = str(tts_err)

            follow_up_q = extract_last_question(evaluation["spoken_feedback"])
            history.append(
                {
                    "transcript": transcript,
                    "evaluation": evaluation,
                    "follow_up_question": follow_up_q,
                    "answered_question": current_question,
                    "strictness": st.session_state.strictness,
                    "input_mode": input_mode,
                    "audio_bytes": audio_reply,
                    "tts_warning": tts_warning,
                    "latency": {
                        "stt": stt_latency,
                        "llm": llm_latency,
                        "tts": tts_latency,
                    },
                }
            )
            st.session_state.turn_counter += 1
            status.update(label="Done! Listen to your coach below.", state="complete")
            st.rerun()

        except SarvamServiceError as err:
            status.update(label="Something went wrong", state="error")
            st.error(str(err))
        except Exception as exc:
            status.update(label="Unexpected error", state="error")
            st.error(f"Unexpected error: {exc}")


def main() -> None:
    inject_styles()
    init_state()
    render_hero_banner()

    history: list[dict] = st.session_state.history

    left_col, right_col = st.columns([1.05, 1.85], gap="medium")

    with left_col:
        notes_text = render_setup_column(history)

    with right_col:
        if st.session_state.status_notice:
            st.success(st.session_state.status_notice)
            st.session_state.status_notice = ""

        opening_q = render_revision_cards()
        render_viva_desk(history, notes_text, opening_q)

        if history:
            st.markdown(
                f'<div class="card-eyebrow" style="margin:0.55rem 0 0.15rem 0;">'
                f'Evaluated Turns · {html.escape(st.session_state.active_topic)} '
                f'({len(history)} {"turn" if len(history) == 1 else "turns"})</div>',
                unsafe_allow_html=True,
            )
            # Show newest turn first right below the desk with clear Latest highlight
            for idx in range(len(history), 0, -1):
                render_turn(
                    history[idx - 1],
                    index=idx,
                    is_latest=(idx == len(history)),
                )


if __name__ == "__main__":
    main()
