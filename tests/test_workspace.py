"""Deterministic checks for the local meeting workspace."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock, patch
import io

from google.genai import types

from core.library import MeetingLibrary, ReviewConflict
from core.review import apply_review, approved_export, markdown_minutes
from core.segmenter import segment_transcript
from core.transcription import transcribe_recording


TRANSCRIPT = "[00:03] Sam: We agreed to ship on Friday.\n[01:02] Priya: I will send the notes."
DRAFT = {
    "summary": "Release planning",
    "decisions": [{"description": "Ship Friday", "evidence_segment_ids": ["S1"]}],
    "action_items": [{
        "task": "Send notes", "owner": "Priya", "deadline": None,
        "evidence_segment_ids": ["S2"],
    }],
    "discussion_points": [],
    "unresolved_items": [],
    "verification": [
        {"claim_id": "D1", "status": "supported", "explanation": "Confirmed by Sam."},
        {"claim_id": "A1", "status": "supported", "explanation": "Priya committed."},
    ],
    "review_status": "pending",
}


class WorkspaceTests(TestCase):
    def test_transcript_formats(self):
        segments = segment_transcript(
            TRANSCRIPT + "\n\n[1:02:03] Alex: Yes.\nJordan: OK\nPlain text\nSpeaker:"
        )
        self.assertEqual([s.id for s in segments], ["S1", "S2", "S3", "S4", "S5"])
        self.assertEqual([s.start_seconds for s in segments], [3, 62, 3723, None, None])
        self.assertEqual(segments[-1].text, "Plain text")

    def test_pending_and_approved_exports(self):
        edits = {
            "D1": {"description": "Ship Friday", "human_review": "pending"},
            "A1": {"task": "Send notes", "owner": " Priya ", "deadline": "", "human_review": "reject"},
        }
        partial = apply_review(DRAFT, "Release planning", edits)
        with self.assertRaises(ValueError):
            approved_export("Example", TRANSCRIPT, DRAFT, partial)

        edits["D1"].update(description="Ship the release on Friday", human_review="approve")
        approved = approved_export(
            "Example", TRANSCRIPT, DRAFT, apply_review(DRAFT, "Final summary", edits)
        )
        self.assertEqual(approved["action_items"], [])
        self.assertEqual(approved["decisions"][0]["claim_id"], "D1")
        self.assertTrue(approved["decisions"][0]["edited_by_reviewer"])
        self.assertNotIn("draft_verification", approved["decisions"][0])
        self.assertEqual([s["id"] for s in approved["evidence"]], ["S1"])
        self.assertIn("Final summary", markdown_minutes(approved))
        self.assertNotIn("Send notes", markdown_minutes(approved))
        self.assertEqual(DRAFT["decisions"][0]["description"], "Ship Friday")

    def test_approved_content_is_required(self):
        with self.assertRaisesRegex(ValueError, "D1"):
            apply_review(
                DRAFT, "Example",
                {"D1": {"description": "  ", "human_review": "approve"}},
            )

    def test_review_snapshot_and_media_reopen(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "nested" / "library.db"
            db = MeetingLibrary(path)
            meeting_id = db.create(
                "Example", "meeting.mp4", TRANSCRIPT, DRAFT, ("video/mp4", b"test video")
            )
            db.save_review(meeting_id, {"review_status": "pending"}, revision=0)
            reopened = MeetingLibrary(path)
            self.assertEqual(reopened.list()[0]["title"], "Example")
            self.assertEqual(reopened.recording(meeting_id), ("video/mp4", b"test video"))
            stored = reopened.load(meeting_id)
            self.assertEqual(stored["draft"], DRAFT)
            self.assertEqual(stored["transcript"], TRANSCRIPT)
            self.assertEqual(stored["revision"], 1)
            self.assertEqual(stored["review"], {"review_status": "pending"})
            with self.assertRaises(ReviewConflict):
                db.save_review(meeting_id, {"review_status": "approved"}, revision=0)

    def test_recording_generation_and_file_cleanup(self):
        with (
            patch("core.transcription.gemini_api_key", return_value="test-key"),
            patch("core.transcription.genai.Client") as client,
            patch("core.transcription.sleep"),
        ):
            api = client.return_value.__enter__.return_value
            api.files.upload.return_value = types.File(name="files/example", state="PROCESSING")
            api.files.get.return_value = types.File(
                name="files/example", state="ACTIVE", uri="https://example.invalid/file"
            )
            api.models.generate_content.return_value = types.GenerateContentResponse(
                candidates=[types.Candidate(
                    finish_reason="STOP",
                    content=types.Content(parts=[types.Part(text=TRANSCRIPT)]),
                )]
            )
            self.assertEqual(transcribe_recording(io.BytesIO(b"audio"), "talk.MP3"), TRANSCRIPT)
            api.files.get.assert_called_once_with(name="files/example")
            api.files.delete.assert_called_once_with(name="files/example")

    def test_recording_incomplete_still_cleans_up(self):
        with (
            patch("core.transcription.gemini_api_key", return_value="test-key"),
            patch("core.transcription.genai.Client") as client,
        ):
            api = client.return_value.__enter__.return_value
            api.files.upload.return_value = types.File(
                name="files/example", state="ACTIVE", uri="https://example.invalid/file"
            )
            response = MagicMock()
            response.candidates = [types.Candidate(finish_reason="MAX_TOKENS")]
            api.models.generate_content.return_value = response
            with self.assertRaisesRegex(ValueError, "complete transcript"):
                transcribe_recording(io.BytesIO(b"video"), "talk.mp4")
            api.files.delete.assert_called_once_with(name="files/example")

    def test_unknown_recording_format(self):
        with self.assertRaisesRegex(ValueError, "supported"):
            transcribe_recording(io.BytesIO(b""), "talk.dat")
