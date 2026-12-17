"""Streamlit checks for validation, interrupted processing and input changes."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from tests.test_workspace import DRAFT, TRANSCRIPT


class IntakeTests(TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {
            "MEETMIND_DB_PATH": str(Path(root) / "meetings.sqlite3"),
            "GEMINI_API_KEY": "test",
        }))
        self.enterContext(patch("core.access.is_local", return_value=True))
        self.app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=20).run()
        self.assertFalse(self.app.exception)

    def test_invalid_text_is_rejected_before_agent_call(self):
        self.app.radio(key="source_type_0").set_value("Transcript").run()
        self.app.file_uploader[0].upload("broken.txt", b"\xff", "text/plain").run()
        self.assertTrue(self.app.button(key="analyze").disabled)
        self.assertIn("UTF-8", self.app.error[0].value)

    def test_oversized_transcript_is_rejected(self):
        self.app.radio(key="source_type_0").set_value("Transcript").run()
        self.app.text_area(key="pasted_transcript_0").set_value("a" * 200_001).run()
        with patch("flows.meeting_flow.MeetingFlow.kickoff") as kickoff:
            self.app.button(key="analyze").click().run()
        kickoff.assert_not_called()
        self.assertIn("200,000", self.app.error[0].value)

    def test_failed_analysis_can_retry(self):
        self.app.radio(key="source_type_0").set_value("Transcript").run()
        self.app.text_area(key="pasted_transcript_0").set_value(TRANSCRIPT).run()
        with patch("flows.meeting_flow.MeetingFlow.kickoff", side_effect=RuntimeError):
            self.app.button(key="analyze").click().run()
        self.assertIn("retry", self.app.error[0].value)
        self.assertNotIn("meeting_id", self.app.session_state)
        with patch("flows.meeting_flow.MeetingFlow.kickoff", return_value=DRAFT):
            self.app.button(key="analyze").click().run()
        self.assertTrue(self.app.session_state.meeting_id)
        self.assertFalse(self.app.exception)

    def test_replacing_recording_clears_old_transcript(self):
        self.app.file_uploader[0].upload("first.mp4", b"first", "video/mp4").run()
        with patch("core.transcription.transcribe_recording", return_value=TRANSCRIPT):
            self.app.button(key="transcribe").click().run()
        self.assertEqual(self.app.text_area(key="transcript_editor").value, TRANSCRIPT)
        self.assertFalse(self.app.button(key="analyze").disabled)
        self.app.file_uploader[0].clear().run()
        self.app.file_uploader[0].upload("second.mp4", b"second", "video/mp4").run()
        self.assertTrue(self.app.button(key="analyze").disabled)
        self.assertFalse(self.app.text_area)

    def test_unconfirmed_summary_sentence_is_shown(self):
        draft = {**DRAFT, "tldr": "Ship Friday.", "summary": "Sam Pak agreed.", "verification": [
            *DRAFT["verification"],
            {"claim_id": "T1", "status": "supported", "explanation": "Stated."},
            {"claim_id": "M1", "status": "unsupported", "explanation": "Only Sam is named."},
        ]}
        self.app.radio(key="source_type_0").set_value("Transcript").run()
        self.app.text_area(key="pasted_transcript_0").set_value(TRANSCRIPT).run()
        with patch("flows.meeting_flow.MeetingFlow.kickoff", return_value=draft):
            self.app.button(key="analyze").click().run()
        self.assertFalse(self.app.exception)
        self.assertIn("1 sentence", self.app.warning[0].value)
        shown = [element.value for element in self.app.text]
        self.assertIn("Sam Pak agreed.", shown)
        self.assertIn("Only Sam is named.", shown)

    def test_corrected_summary_is_not_called_supported(self):
        verdicts = [*DRAFT["verification"],
                    {"claim_id": "T1", "status": "supported", "explanation": "Stated."},
                    {"claim_id": "M1", "status": "unsupported", "explanation": "Only Sam is named."}]
        draft = {**DRAFT, "tldr": "Ship Friday.", "summary": "Sam Pak agreed.", "verification": verdicts}
        self.app.radio(key="source_type_0").set_value("Transcript").run()
        self.app.text_area(key="pasted_transcript_0").set_value(TRANSCRIPT).run()
        with patch("flows.meeting_flow.MeetingFlow.kickoff", return_value=draft):
            self.app.button(key="analyze").click().run()
        next(a for a in self.app.text_area if a.label == "Meeting summary").set_value("Sam agreed.")
        next(b for b in self.app.button if b.label == "Save review").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("sentences the AI questioned" in c.value for c in self.app.caption))

    def open_draft(self, draft=DRAFT):
        self.app.radio(key="source_type_0").set_value("Transcript").run()
        self.app.text_area(key="pasted_transcript_0").set_value(TRANSCRIPT).run()
        with patch("flows.meeting_flow.MeetingFlow.kickoff", return_value=draft):
            self.app.button(key="analyze").click().run()
        self.assertFalse(self.app.exception)

    def labels(self):
        return [expander.label for expander in self.app.expander]

    def decide(self, claim_id, choice):
        next(r for r in self.app.radio if r.label.endswith(claim_id)).set_value(choice).run()

    def save(self):
        next(b for b in self.app.button if b.label == "Save review").click().run()
        self.assertFalse(self.app.exception)

    def unsaved(self):
        return any("unsaved changes" in info.value for info in self.app.info)

    def test_review_decisions_can_be_saved_and_changed_later(self):
        self.open_draft()
        self.assertFalse(self.unsaved())
        self.assertIn(":orange-badge[Pending] Ship Friday", self.labels())

        self.decide("D1", "approve")
        self.assertIn(":green-badge[Approved] Ship Friday", self.labels())
        self.assertTrue(self.unsaved())
        self.decide("A1", "reject")
        self.save()
        self.assertFalse(self.unsaved())
        self.assertTrue(any("are approved" in s.value for s in self.app.success))

        self.decide("A1", "pending")
        self.save()
        self.assertFalse(any("are approved" in s.value for s in self.app.success))
        self.assertIn(":orange-badge[Pending] Send notes — Priya", self.labels())

    def test_review_labels_escape_meeting_text(self):
        self.open_draft({**DRAFT, "decisions": [
            {"description": "Use [this](http://x.test) *now*", "evidence_segment_ids": ["S1"]}]})
        self.assertTrue(any(r"\[this\]\(http\:\/\/x\.test\) \*now\*" in label for label in self.labels()))

    def test_both_download_menus_offer_every_format(self):
        self.open_draft()
        for key in ("minutes_format", "export_format"):
            for extension in ("docx", "pdf", "txt", "md", "json"):
                self.app.selectbox(key=key).set_value(extension).run()
                self.assertFalse(self.app.exception)
