"""Hinglish Voice Revision Coach — Streamlit UI powered by Sarvam AI."""

from __future__ import annotations

import streamlit as st

from sarvam_service import (
    SarvamServiceError,
    evaluate_explanation,
    get_client,
    synthesize_speech,
    transcribe_audio,
)

PRESET_TOPICS = ["Gradient Descent", "Bayes Theorem", "CAP Theorem", "Backpropagation"]

st.set_page_config(
    page_title="Hinglish Voice Revision Coach",
    page_icon="🎙️",
    layout="centered",
)


def init_state() -> None:
    st.session_state.setdefault("history", [])
    st.session_state.setdefault("active_topic", "Gradient Descent")
    st.session_state.setdefault("topic_input", "Gradient Descent")
    st.session_state.setdefault("last_preset", None)
    st.session_state.setdefault("strictness", "Friendly Senior")
    st.session_state.setdefault("turn_counter", 0)


def reset_session() -> None:
    st.session_state.history = []
    st.session_state.turn_counter += 1


def score_color(score: int) -> str:
    if score >= 8:
        return "green"
    if score >= 5:
        return "orange"
    return "red"


def render_turn(turn: dict, index: int, is_latest: bool) -> None:
    evaluation = turn["evaluation"]
    score = evaluation["score"]
    badge_color = score_color(score)

    with st.container(border=True):
        header_col, score_col = st.columns([4, 1])
        with header_col:
            label = "Your Explanation" if index == 1 else f"Follow-up Reply #{index - 1}"
            st.markdown(f"**Turn {index} · {label}**")
        with score_col:
            st.markdown(f":{badge_color}[**{score}/10**]")

        with st.chat_message("user"):
            st.write(turn["transcript"])

        with st.chat_message("assistant"):
            nailed_col, gap_col = st.columns(2)
            with nailed_col:
                st.markdown("**What you nailed**")
                for item in evaluation["what_you_nailed"]:
                    st.markdown(f"- ✅ {item}")
            with gap_col:
                st.markdown("**Missing or wrong**")
                for item in evaluation["missing_or_wrong"]:
                    st.markdown(f"- ⚠️ {item}")

            st.markdown("**Coach & Follow-up**")
            st.info(evaluation["spoken_feedback"], icon="🗣️")

            audio_bytes = turn.get("audio_bytes")
            if audio_bytes:
                st.audio(
                    audio_bytes,
                    format="audio/mp3",
                    autoplay=is_latest,
                )
            elif turn.get("tts_warning"):
                st.caption(f"Voice playback unavailable: {turn['tts_warning']}")


def main() -> None:
    init_state()

    st.title("🎙️ Hinglish Voice Revision Coach")
    st.caption(
        "Speak your revision in Hinglish and get instant viva-style coaching powered by "
        "**Saaras v4** · **Sarvam 105B** · **Bulbul v4 Flash**"
    )

    with st.sidebar:
        st.header("Session Settings")

        preset = st.pills(
            "Quick topics",
            PRESET_TOPICS,
            selection_mode="single",
            default=None,
        )
        if preset != st.session_state.last_preset:
            st.session_state.last_preset = preset
            if preset:
                st.session_state.topic_input = preset
                st.session_state.active_topic = preset
                if st.session_state.history:
                    reset_session()

        topic = st.text_input(
            "Topic you're revising",
            key="topic_input",
            placeholder="e.g., Gradient Descent, Bayes Theorem",
        ).strip()
        st.session_state.active_topic = topic

        strictness = st.radio(
            "Coach persona",
            ["Friendly Senior", "Strict Viva Examiner"],
            index=0 if st.session_state.strictness == "Friendly Senior" else 1,
        )
        st.session_state.strictness = strictness

        st.divider()
        st.button(
            "🔄 New Session / Clear History",
            use_container_width=True,
            on_click=reset_session,
        )
        st.caption(
            "Tip: Keep each recording to **15–30 seconds** "
            "(Saaras REST API max is 30s per request)."
        )

    history: list[dict] = st.session_state.history
    if history:
        st.subheader(f"Revision Session: {st.session_state.active_topic}")
        for idx, turn in enumerate(history, start=1):
            render_turn(turn, idx, is_latest=(idx == len(history)))
    else:
        st.info(
            f"Explain **{st.session_state.active_topic or 'your topic'}** out loud in Hinglish "
            "like you're in a viva. I'll grade it, spot gaps, and hit you with a follow-up question.",
            icon="💡",
        )

    st.divider()

    turn_key = st.session_state.turn_counter
    if history:
        st.subheader("Answer the follow-up question")
        prompt_text = "Record your Hinglish reply (15–30s)"
    else:
        st.subheader(f"Explain: {st.session_state.active_topic or 'Your Topic'}")
        prompt_text = "Record your Hinglish explanation (15–30s)"

    recorded_audio = st.audio_input(prompt_text, key=f"mic_{turn_key}")

    with st.expander("Or upload a pre-recorded audio clip (.wav / .mp3)"):
        uploaded_audio = st.file_uploader(
            "Upload audio",
            type=["wav", "mp3", "m4a", "ogg", "webm"],
            label_visibility="collapsed",
            key=f"upload_{turn_key}",
        )

    active_audio = recorded_audio or uploaded_audio
    submit_clicked = st.button(
        "Evaluate My Answer",
        type="primary",
        use_container_width=True,
        disabled=(active_audio is None or not st.session_state.active_topic),
    )

    if submit_clicked:
        if not st.session_state.active_topic:
            st.error("Please enter a topic in the sidebar first.")
            return
        if active_audio is None:
            st.error("Please record or upload an audio explanation first.")
            return

        audio_bytes = active_audio.getvalue()
        filename = getattr(active_audio, "name", None) or "recording.wav"
        mime_type = getattr(active_audio, "type", None)

        if not audio_bytes:
            st.error("The recorded audio is empty. Please try recording again.")
            return

        with st.status("Coaching in progress...", expanded=True) as status:
            try:
                client = get_client()

                st.write("1/3 Transcribing your Hinglish audio with **Saaras v4**…")
                transcript = transcribe_audio(
                    audio_bytes=audio_bytes,
                    filename=filename,
                    mime_type=mime_type,
                    client=client,
                )

                st.write("2/3 Grading & preparing follow-up with **Sarvam 105B**…")
                evaluation = evaluate_explanation(
                    topic=st.session_state.active_topic,
                    transcript=transcript,
                    strictness=st.session_state.strictness,
                    history=history,
                    client=client,
                )

                audio_reply: bytes | None = None
                tts_warning: str | None = None
                st.write("3/3 Synthesizing Hinglish voice reply with **Bulbul v4 Flash**…")
                try:
                    audio_reply = synthesize_speech(
                        text=evaluation["spoken_feedback"],
                        strictness=st.session_state.strictness,
                        client=client,
                    )
                except SarvamServiceError as tts_err:
                    tts_warning = str(tts_err)

                history.append(
                    {
                        "transcript": transcript,
                        "evaluation": evaluation,
                        "audio_bytes": audio_reply,
                        "tts_warning": tts_warning,
                    }
                )
                st.session_state.turn_counter += 1
                status.update(label="Done! Listen to your coach above.", state="complete")
                st.rerun()

            except SarvamServiceError as err:
                status.update(label="Something went wrong", state="error")
                st.error(str(err))
            except Exception as exc:
                status.update(label="Unexpected error", state="error")
                st.error(f"Unexpected error: {exc}")


if __name__ == "__main__":
    main()
