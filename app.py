import json
import logging
import re
from base64 import b64encode
from contextlib import nullcontext
from html import escape
from pathlib import Path

import streamlit as st

from core.access import require_access
from core.gemini import GEMINI_MODEL, gemini_api_key
from core.library import MeetingLibrary, ReviewConflict
from core.minutes_document import (
    EXPORT_FORMATS, brief, minutes_html, minutes_text, pdf_missing_characters,
)
from core.review import SECTIONS, apply_review, claims, minutes_export
from core.segmenter import segment_transcript, time_label
from core.transcription import RECORDING_TYPES, transcribe_recording
from flows.meeting_flow import MeetingFlow


ROOT = Path(__file__).resolve().parent
MAX_TRANSCRIPT_CHARS = 200_000
REVIEW_CHOICES = {"pending": "Pending", "approve": "Approve", "reject": "Reject"}
REVIEW_BADGES = {
    "pending": ":orange-badge[Pending]",
    "approve": ":green-badge[Approved]",
    "reject": ":red-badge[Rejected]",
}
REVIEW_HELP = """
- **Pending**: not decided yet. The item stays in the minutes, and the minutes stay a draft.
- **Approve**: the item is correct, including any edits you made to it. It goes into the final minutes.
- **Reject**: the item is wrong or not needed. It is left out of the minutes and every download.

To fix an item, edit its text, owner, or deadline, then approve it. Nothing changes until you select
**Save review**. After that, the Minutes tab and every download use your version.

The minutes become **Approved** when no item is pending. You can come back and change any decision later.
Setting an item to Pending turns the minutes back into a draft. The AI's original draft is always kept.

Rejecting an item does not rewrite the TL;DR or summary, so edit those if they mention it.
Owner and deadline are text in the minutes. MeetMind does not notify anyone.
"""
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


def export_picker(report, key):
    """Offer the saved minutes in any format."""
    extension = st.selectbox(
        "File format", list(EXPORT_FORMATS), key=f"{key}_format",
        format_func=lambda ext: f"{EXPORT_FORMATS[ext].name} (.{ext})",
    )
    chosen = EXPORT_FORMATS[extension]
    st.caption(chosen.description)
    if extension == "pdf" and (missing := pdf_missing_characters(report)):
        st.warning(f"The PDF font cannot show: {' '.join(missing[:12])}. Use Word for these minutes.")
    st.download_button(
        f"Download {chosen.name}", chosen.render(report), f"meeting-minutes.{extension}", chosen.mime,
        key=f"{key}_download", type="primary", icon=":material/download:", width="stretch",
        on_click="ignore",
    )


def render_minutes(report):
    paper, tools = st.columns([2.6, 1], gap="large")
    with tools:
        with st.container(border=True, key="share_minutes"):
            st.subheader("Share minutes")
            export_picker(report, "minutes")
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


def item_label(status, text, flag=""):
    """Build an expander label, with the meeting text escaped so it cannot add Markdown."""
    text = " ".join(text.split())
    text = text if len(text) <= 90 else f"{text[:90].rstrip()}…"
    escaped = re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", text)
    return " ".join(filter(None, [status, flag, escaped]))


def render_evidence(item, segments, verdict):
    st.markdown("**Evidence from the transcript**")
    cited = [segments[sid] for sid in item["evidence_segment_ids"] if sid in segments]
    if not cited:
        st.caption("No transcript line was cited.")
    for segment in cited:
        time = f" · {time_label(segment.start_seconds)}" if segment.start_seconds is not None else ""
        speaker = f"{segment.speaker}: " if segment.speaker else ""
        st.text(f"{segment.id}{time}  {speaker}{segment.text}")
    if verdict:
        verdict_badge(verdict["status"])
        st.text(verdict["explanation"])


def render_review_item(section, claim_id, field, item, segments, verdict, key):
    """Draw one collapsed item and return the reviewer's current values for it."""
    def current(name, default):
        # Read before the widgets are drawn, so the label shows unsaved choices.
        return st.session_state.get(f"{key}_{name}", default)

    saved_status = item.get("human_review", "pending")
    status = current("decision", saved_status)
    text = current("text", item[field])
    if section == "discussion_points":
        text = f"{item['topic']} — {text}"
    if section == "action_items":
        text += f" — {current('owner', item.get('owner')) or 'Unassigned'}"
    flag = ":violet-badge[AI: check this]" if verdict and verdict["status"] != "supported" else ""
    edit = {}
    with st.expander(item_label(REVIEW_BADGES[status], text, flag), key=f"{key}_item"):
        edit["human_review"] = st.radio(
            f"Your decision · {claim_id}", list(REVIEW_CHOICES), horizontal=True,
            format_func=REVIEW_CHOICES.get, index=list(REVIEW_CHOICES).index(saved_status),
            key=f"{key}_decision",
        )
        edit[field] = st.text_area(f"Text · {claim_id}", item[field], height=85, key=f"{key}_text")
        if section == "action_items":
            left, right = st.columns(2)
            edit["owner"] = left.text_input("Owner", item.get("owner") or "", key=f"{key}_owner")
            edit["deadline"] = right.text_input("Deadline", item.get("deadline") or "",
                                                key=f"{key}_deadline")
        render_evidence(item, segments, verdict)
    return edit


@st.fragment
def render_review_editor(library, meeting, current, revision, document, segments, verdicts):
    """Edit the review. As a fragment, it updates without redrawing the other tabs."""
    draft = meeting["draft"]
    form_key = f"{meeting['id']}_{revision}_{st.session_state.get('capture_revision', 0)}"
    with st.expander("What do Pending, Approve, and Reject do?", icon=":material/help:"):
        st.markdown(REVIEW_HELP)

    with st.container(border=True, key="review_section_summary"):
        st.header("Summary")
        saved_tldr = brief(document)
        fields = {}
        for name, label, saved, prefix, height in (
            ("tldr", "TL;DR", saved_tldr, "T", 95),
            ("summary", "Meeting summary", current["summary"], "M", 220),
        ):
            problems = sum(check["field"] == name for check in document["summary_checks"])
            flag = f":violet-badge[AI: {problems} to check]" if problems else ""
            value = st.session_state.get(f"{form_key}_{name}", saved)
            with st.expander(item_label(f"**{label}**", value, flag), key=f"{form_key}_{name}_item"):
                fields[name] = st.text_area(label, saved, height=height, key=f"{form_key}_{name}",
                                            help="Use blank lines between paragraphs."
                                            if name == "summary" else None)
                render_summary_check(document, verdicts, name, prefix)

    edits = {}
    items = list(claims(current))
    for section, (label, _, _) in SECTIONS.items():
        section_items = [entry for entry in items if entry[1] == section]
        with st.container(border=True, key=f"review_section_{section}"):
            st.header(label)
            if not section_items:
                st.caption("No items in this section.")
                continue
            statuses = [st.session_state.get(f"{form_key}_{claim_id}_decision",
                                             item.get("human_review", "pending"))
                        for claim_id, _, _, item in section_items]
            count = len(section_items)
            st.caption(" · ".join([f"{count} {'item' if count == 1 else 'items'}"] + [
                f"{statuses.count(status)} {word}"
                for status, word in (("pending", "pending"), ("approve", "approved"), ("reject", "rejected"))
                if status in statuses
            ]))
            for claim_id, _, field, item in section_items:
                edits[claim_id] = render_review_item(
                    section, claim_id, field, item, segments, verdicts.get(claim_id),
                    f"{form_key}_{claim_id}",
                )

    unsaved = fields != {"tldr": saved_tldr, "summary": current["summary"]} or any(
        value != (item.get(name) or ("pending" if name == "human_review" else ""))
        for claim_id, _, _, item in items for name, value in edits[claim_id].items()
    )
    if unsaved:
        st.info("You have unsaved changes. The minutes and downloads update after you save.")
    if st.button("Save review", type="primary", key=f"{form_key}_save",
                 disabled=revision != meeting["revision"]):
        try:
            reviewed = apply_review(draft, fields["summary"], edits, tldr=fields["tldr"])
            library.save_review(meeting["id"], reviewed, revision)
        except (ValueError, ReviewConflict) as exc:
            st.error(str(exc))
        else:
            st.session_state.pop("review_snapshot", None)
            st.session_state.review_saved = True
            st.rerun()
    if st.session_state.pop("review_saved", False):
        st.success("Review saved. The minutes and downloads are up to date.")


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
        render_review_editor(library, meeting, current, revision, document, segments, verdicts)
    with export_tab:
        st.header("Export minutes")
        if document["review_status"] == "draft":
            st.info("This download is marked as a draft. It includes pending items and leaves out rejected ones. "
                    "Approve or reject every item in Review to get the final minutes.")
        else:
            st.success("These minutes are approved. The download includes approved items only.")
        picker, _ = st.columns([1, 1.4])
        with picker:
            export_picker(document, "export")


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
