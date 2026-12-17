import json
import logging
from base64 import b64encode
from contextlib import nullcontext
from html import escape
from pathlib import Path

import streamlit as st

from core.access import require_access
from core.gemini import GEMINI_MODEL, gemini_api_key
from core.library import MeetingLibrary, ReviewConflict
from core.minutes_document import brief, minutes_docx, minutes_html, minutes_text
from core.review import SECTIONS, apply_review, claims, markdown_minutes, minutes_export
from core.segmenter import segment_transcript, time_label
from core.transcription import RECORDING_TYPES, transcribe_recording
from flows.meeting_flow import MeetingFlow


ROOT = Path(__file__).resolve().parent
MAX_TRANSCRIPT_CHARS = 200_000
REVIEW_CHOICES = {"pending": "Pending", "approve": "Approve", "reject": "Reject"}
LOGGER = logging.getLogger(__name__)
CLIPBOARD_SCRIPT = (ROOT / "ui" / "clipboard.js").read_text(encoding="utf-8")
RECORDINGS_DIR = ROOT / "meeting-recordings"


def open_meeting(meeting_id=None):
    st.session_state.meeting_id = meeting_id
    st.session_state.capture_revision = st.session_state.get("capture_revision", 0) + 1
    st.session_state.pop("review_snapshot", None)
    if meeting_id is None:
        st.session_state.show_intake_intro = False
        st.session_state.new_meeting_started = True
        reset_recording()


def reset_recording():
    st.session_state.pop("recording_transcript", None)
    st.session_state.pop("transcript_editor", None)


def load_sample(revision):
    st.session_state[f"meeting_title_{revision}"] = "Project planning sample"
    st.session_state[f"pasted_transcript_{revision}"] = (ROOT / "sample_meeting.txt").read_text(
        encoding="utf-8"
    )


def local_recording_picker(revision, *, disabled):
    catalog = RECORDINGS_DIR / "catalog.json"
    try:
        recordings = json.loads(catalog.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, ""
    entries = {}
    for entry in recordings:
        path = RECORDINGS_DIR / Path(entry["file"]).name
        if path.is_file():
            minutes, seconds = divmod(entry["seconds"], 60)
            entries[path] = (entry["title"], f"{minutes}:{seconds:02d}")
    if not entries:
        return None, ""
    with st.expander("Try a public meeting"):
        with st.container(height=270, border=False):
            chosen = st.radio(
                "Local example recording",
                [None, *entries],
                format_func=lambda path: "Use my own file" if path is None else
                " · ".join(entries[path]),
                key=f"recording_example_{revision}",
                disabled=disabled,
                on_change=reset_recording,
            )
    return (chosen, entries[chosen][0]) if chosen and not disabled else (None, "")


def render_intake(library):
    show_intro = st.session_state.get("show_intake_intro", True)
    if show_intro:
        st.html("""
            <div class="meeting-hero">
              <div class="hero-copy">
                <p class="hero-context">MEETMIND / MEETING STUDIO</p>
                <h1>Good meetings.<br>Better minutes.</h1>
                <p>Drop in a recording or transcript. Walk away with decisions, next steps, and minutes you can actually send.</p>
              </div>
              <div class="hero-art" aria-hidden="true">
                <div class="art-page"><i></i><i></i><i></i><i></i></div>
                <div class="art-accent">✓</div>
              </div>
            </div>
        """)
    if st.session_state.pop("new_meeting_started", False):
        st.toast("New meeting ready")
    intake, aside = st.columns([2.15, 1], gap="large")
    with aside:
        with st.container(border=True, key="guide"):
            st.subheader("How it works")
            st.markdown(
                "**Add** a recording or transcript.\n\n"
                "**Review** the minutes and check the evidence.\n\n"
                "**Share** a Word document or copy formatted minutes."
            )
            st.caption(f"Analysis by Gemini · {GEMINI_MODEL}")
    with intake:
        with st.container(border=True, key="intake"):
            st.subheader("Add a meeting" if show_intro else "New meeting")
            revision = st.session_state.get("capture_revision", 0)
            source = st.radio("Input type", ["Recording", "Transcript"], horizontal=True,
                              key=f"source_type_{revision}")
            recording = None
            example = None
            example_title = ""
            mime = None
            source_name = "Pasted transcript"
            title = st.text_input("Meeting title", placeholder="e.g. Product planning",
                                  key=f"meeting_title_{revision}", max_chars=120)
            if source == "Recording":
                recording = st.file_uploader(
                    "Upload audio or video", type=list(RECORDING_TYPES),
                    key=f"recording_{revision}", on_change=reset_recording,
                )
                example, example_title = local_recording_picker(
                    revision, disabled=recording is not None,
                )
                has_recording = recording is not None or example is not None
                st.caption("MeetMind transcribes the recording itself, without Gemini. You can edit the transcript before analysis.")
                if has_recording:
                    source_name = recording.name if recording is not None else example.name
                    mime = RECORDING_TYPES[source_name.rsplit(".", 1)[-1].lower()]
                if st.button("Transcribe recording", disabled=not has_recording, key="transcribe"):
                    reset_recording()
                    with st.spinner("Transcribing the recording…", show_time=True):
                        progress = st.empty()
                        try:
                            source_file = (nullcontext(recording) if recording is not None
                                           else example.open("rb"))
                            with source_file as audio_or_video:
                                st.session_state.recording_transcript = transcribe_recording(
                                    audio_or_video, source_name,
                                    lambda step, done: progress.progress(done, step),
                                )
                        except ValueError as exc:
                            st.error(str(exc))
                        except Exception as exc:
                            LOGGER.warning("Recording transcription failed (%s)", type(exc).__name__)
                            st.error("Transcription failed. The first run downloads the speech models, so check your connection, then retry.")
                        progress.empty()
                transcript = ""
                if has_recording and "recording_transcript" in st.session_state:
                    transcript = st.text_area(
                        "Check the generated transcript",
                        value=st.session_state.recording_transcript,
                        key="transcript_editor", height=260,
                    )
            else:
                uploaded = st.file_uploader("Upload a text file", type=["txt"],
                                            key=f"transcript_{revision}")
                st.button("Load sample transcript", on_click=load_sample, args=(revision,),
                          disabled=uploaded is not None)
                transcript = st.text_area("Meeting transcript", key=f"pasted_transcript_{revision}",
                                          height=220, disabled=uploaded is not None,
                                          placeholder="Sam: We agreed to ship the update on Friday.")
                if uploaded is not None:
                    source_name = uploaded.name
                    try:
                        st.text(uploaded.name)
                        transcript = uploaded.getvalue().decode("utf-8-sig")
                    except UnicodeDecodeError:
                        transcript = ""
                        st.error("Upload a UTF-8 text file.")

            st.caption("Gemini receives the transcript text, never the recording. MeetMind saves the meeting in its library.")
            if st.button("Generate draft", type="primary", key="analyze", disabled=not transcript.strip()):
                if len(transcript) > MAX_TRANSCRIPT_CHARS:
                    st.error(f"Use a transcript under {MAX_TRANSCRIPT_CHARS:,} characters. Split longer meetings into agenda sections.")
                    return
                if not segment_transcript(transcript):
                    st.error("Enter at least one line of meeting dialogue.")
                    return
                with st.spinner("Drafting minutes and checking each claim against the transcript…", show_time=True):
                    try:
                        gemini_api_key()
                        report = MeetingFlow(tracing=False).kickoff(inputs={"transcript": transcript})
                        fallback = example_title or Path(source_name).stem or "Untitled meeting"
                        capture = (mime, recording.getvalue()) if recording is not None else None
                        if example is not None:
                            capture = (mime, example.read_bytes())
                        meeting_id = library.create(
                            title.strip() or fallback, source_name, transcript, report, capture,
                        )
                    except Exception as exc:
                        LOGGER.warning("Meeting analysis failed (%s)", type(exc).__name__)
                        st.error("Could not create the draft. Check local storage and Gemini configuration or quota, then retry.")
                        return
                open_meeting(meeting_id)
                st.rerun()


def copy_control(label, plain, rich=""):
    # Only base64-encoded data and a fixed local script reach the executable HTML.
    plain_data = b64encode(plain.encode()).decode()
    rich_data = b64encode(rich.encode()).decode()
    st.html(
        f'<div class="copy-control" data-meetmind-copy data-plain="{plain_data}" '
        f'data-rich="{rich_data}"><button type="button">{escape(label)}</button>'
        '<span role="status" aria-live="polite"></span>'
        '<textarea hidden readonly aria-label="Copy text"></textarea></div>'
        f"<script>{CLIPBOARD_SCRIPT}</script>",
        unsafe_allow_javascript=True,
    )


def render_minutes(report):
    paper, tools = st.columns([2.6, 1], gap="large")
    with tools:
        with st.container(border=True, key="share_minutes"):
            st.subheader("Share minutes")
            st.download_button(
                "Download Word", minutes_docx(report), "meeting-minutes.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                type="primary", icon=":material/download:", width="stretch",
            )
            copy_control("Copy formatted minutes", minutes_text(report), minutes_html(report))
            st.caption("Paste into email, Docs, Word, or chat.")
            if report["review_status"] == "draft":
                st.caption("Draft exports are marked pending review.")
    with paper:
        if report["review_status"] == "draft" and (count := len(report["summary_checks"])):
            st.warning(f"{count} {'sentence' if count == 1 else 'sentences'} in the TL;DR or summary could not "
                       "be confirmed from the transcript. Check the Review tab.")
        st.html(f'<article class="minutes-paper">{minutes_html(report, include_title=False)}</article>')


def render_source(library, meeting, segments):
    st.subheader("Full transcript")
    st.caption(meeting["source"])
    download, copy = st.columns(2)
    download.download_button("Download transcript (.txt)", meeting["transcript"],
                             "meeting-transcript.txt", "text/plain", icon=":material/download:")
    with copy:
        copy_control("Copy transcript", meeting["transcript"])
    recording = library.recording(meeting["id"]) if meeting["has_recording"] else None
    timed = {segment.id: segment for segment in segments.values() if segment.start_seconds is not None}
    if recording:
        start = 0
        if timed:
            cue = st.selectbox(
                "Jump to transcript evidence", [None, *timed],
                key=f"cue_{meeting['id']}",
                format_func=lambda sid: "Start of recording" if sid is None else
                f"{sid} · {time_label(timed[sid].start_seconds)} · {timed[sid].text[:75]}",
            )
            if cue:
                start = timed[cue].start_seconds
                st.text(timed[cue].text)
            st.caption("Cue times are approximate.")
        mime, data = recording
        if mime.startswith("video/"):
            st.video(data, format=mime, start_time=start)
        else:
            st.audio(data, format=mime, start_time=start)
    st.text_area("Transcript text", meeting["transcript"], height=420, disabled=True,
                 key=f"read_{meeting['id']}")


def verdict_badge(status):
    color = {"supported": "green", "unsupported": "red", "needs_review": "orange"}[status]
    st.badge(f"AI draft verdict · {status.replace('_', ' ')}", color=color)


def render_summary_check(document, verdicts, field, prefix):
    if f"{prefix}1" not in verdicts:
        st.caption("This draft was made before the AI checked summaries. Compare it with the transcript.")
        return
    problems = [check for check in document["summary_checks"] if check["field"] == field]
    if not problems:
        if all(v["status"] == "supported" for sid, v in verdicts.items() if sid.startswith(prefix)):
            verdict_badge("supported")
        else:
            st.caption("You changed the sentences the AI questioned.")
    for problem in problems:
        with st.container(border=True):
            verdict_badge(problem["status"])
            st.text(problem["statement"])
            st.text(problem["explanation"])


def render_review(library, meeting):
    meeting_id = meeting["id"]
    draft = meeting["draft"]
    snapshot = st.session_state.get("review_snapshot")
    if snapshot is None:
        snapshot = (meeting["revision"], meeting["review"] or draft)
        st.session_state.review_snapshot = snapshot
    revision, current = snapshot
    segments = {s.id: s for s in segment_transcript(meeting["transcript"])}
    verdicts = {v["claim_id"]: v for v in draft["verification"]}
    items = list(claims(current))
    pending = sum(item.get("human_review", "pending") == "pending" for _, _, _, item in items)

    status = "Approved" if current["review_status"] == "approved" else "Pending review"
    document = minutes_export(meeting["title"], meeting["transcript"], draft, current)
    decisions = len(document["decisions"])
    actions = len(document["action_items"])
    decision_count = f"{decisions} {'decision' if decisions == 1 else 'decisions'}"
    action_count = f"{actions} {'action item' if actions == 1 else 'action items'}"
    st.html(
        f'<header class="minutes-heading"><div class="meeting-status">{status}</div>'
        f'<h1>{escape(meeting["title"])}</h1>'
        f'<p>{decision_count} · {action_count}'
        f' · {len(items) - pending}/{len(items)} items reviewed</p></header>'
    )

    if revision != meeting["revision"]:
        st.warning("A newer review exists. Reload it before saving your changes.")
        st.button("Reload saved review", on_click=open_meeting, args=(meeting_id,))

    minutes_tab, review_tab, source_tab, export_tab = st.tabs(
        ["Minutes", "Review", "Transcript", "Export"], key=f"tabs_{meeting_id}"
    )
    with minutes_tab:
        render_minutes(document)
    with source_tab:
        render_source(library, meeting, segments)
    with review_tab:
        st.caption("Edit, approve or reject each item. AI verdicts apply to the original draft.")
        form_key = f"{meeting_id}_{revision}_{st.session_state.get('capture_revision', 0)}"
        edits = {}
        with st.form(form_key):
            tldr = st.text_area("TL;DR", brief(document), height=95)
            render_summary_check(document, verdicts, "tldr", "T")
            summary = st.text_area("Meeting summary", current["summary"], height=220,
                                   help="Use blank lines between paragraphs.")
            render_summary_check(document, verdicts, "summary", "M")
            for section, (label, _, _) in SECTIONS.items():
                st.subheader(label)
                section_items = [entry for entry in items if entry[1] == section]
                if not section_items:
                    st.caption("No items in this section.")
                for claim_id, _, field, item in section_items:
                    with st.container(border=True):
                        edit = {}
                        edits[claim_id] = edit
                        st.caption(claim_id)
                        if section == "discussion_points":
                            st.text(item["topic"])
                        edit[field] = st.text_area(
                            f"{label} · {claim_id}", item[field], height=85,
                            key=f"{form_key}_{claim_id}_text", label_visibility="collapsed",
                        )
                        if section == "action_items":
                            left, right = st.columns(2)
                            edit["owner"] = left.text_input("Owner", item.get("owner") or "",
                                                            key=f"{form_key}_{claim_id}_owner")
                            edit["deadline"] = right.text_input("Deadline", item.get("deadline") or "",
                                                                key=f"{form_key}_{claim_id}_deadline")
                        verdict = verdicts.get(claim_id)
                        if verdict:
                            verdict_badge(verdict["status"])
                        with st.expander(f"Evidence · {claim_id}"):
                            for sid in item["evidence_segment_ids"]:
                                if sid in segments:
                                    segment = segments[sid]
                                    time = (f" · {time_label(segment.start_seconds)}"
                                            if segment.start_seconds is not None else "")
                                    speaker = f"{segment.speaker}: " if segment.speaker else ""
                                    st.text(f"{sid}{time}  {speaker}{segment.text}")
                            if verdict:
                                st.text(verdict["explanation"])
                        edit["human_review"] = st.radio(
                            "Review decision", list(REVIEW_CHOICES), horizontal=True,
                            format_func=REVIEW_CHOICES.get, label_visibility="collapsed",
                            index=list(REVIEW_CHOICES).index(item.get("human_review", "pending")),
                            key=f"{form_key}_{claim_id}_decision",
                        )
            saved = st.form_submit_button(
                "Save review", type="primary", disabled=revision != meeting["revision"]
            )
        if saved:
            try:
                reviewed = apply_review(draft, summary, edits, tldr=tldr)
                library.save_review(meeting_id, reviewed, revision)
            except (ValueError, ReviewConflict) as exc:
                st.error(str(exc))
            else:
                st.session_state.pop("review_snapshot", None)
                st.session_state.review_saved = True
                st.rerun()
        if st.session_state.pop("review_saved", False):
            st.success("Review saved.")
    with export_tab:
        st.subheader("More export formats")
        if document["review_status"] == "draft":
            st.info("These exports are labeled as drafts. Save a decision for every item to approve the minutes.")
        left, right = st.columns(2)
        left.download_button("Download Markdown", markdown_minutes(document),
                             "meetmind-minutes.md", "text/markdown", type="primary")
        right.download_button("Download JSON", json.dumps(document, indent=2, ensure_ascii=False),
                              "meetmind-minutes.json", "application/json")


def main():
    st.set_page_config(page_title="MeetMind", page_icon=":material/graphic_eq:", layout="wide")
    st.html(ROOT / "interface.css")
    require_access()
    library = MeetingLibrary()
    meeting_id = st.session_state.get("meeting_id")
    with st.sidebar:
        st.title("MeetMind")
        st.caption("Meeting intelligence")
        st.button("New meeting", on_click=open_meeting, width="stretch", type="primary",
                  icon=":material/add:")
        st.divider()
        st.subheader("Meeting library")
        if st.session_state.get("signed_in"):
            st.caption("This online copy can lose saved meetings when it restarts. Download what you want to keep.")
        meetings = library.list()
        if not meetings:
            st.caption("Saved meetings will appear here.")
        for row in meetings:
            st.button(
                row["title"], on_click=open_meeting, args=(row["id"],), key=f"open_{row['id']}",
                width="stretch", type="secondary" if row["id"] == meeting_id else "tertiary",
                help=f"Saved {row['created_at']} UTC",
            )
    if meeting_id:
        render_review(library, library.load(meeting_id))
    else:
        render_intake(library)


main()
