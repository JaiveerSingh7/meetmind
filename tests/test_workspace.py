"""Deterministic checks for the local meeting workspace."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from core.gemini import meeting_llm
from core.library import MeetingLibrary, ReviewConflict
from core.review import apply_review, approved_export, markdown_minutes, minutes_export, summary_statements
from core.segmenter import segment_transcript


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

    def test_colons_inside_times_and_links_are_not_speakers(self):
        for line in ("Let's meet at 3:30 tomorrow.", "See https://example.com/spec", "10:32 Sam: Ship it"):
            segment = segment_transcript(line)[0]
            self.assertIsNone(segment.speaker)
            self.assertEqual(segment.text, line)
        segment = segment_transcript("Sam: Meet at 3:30")[0]
        self.assertEqual((segment.speaker, segment.text), ("Sam", "Meet at 3:30"))

    def test_minute_timestamps_past_99_minutes(self):
        segment = segment_transcript("[100:05] Sam: Last item")[0]
        self.assertEqual((segment.speaker, segment.text, segment.start_seconds), ("Sam", "Last item", 6005))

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

    def test_summary_is_split_into_numbered_statements(self):
        report = {"tldr": "Dr. Ana Ruiz agreed. Work starts in the U.S. Friday.",
                  "summary": "First point. Second point!\n\nThird point"}
        self.assertEqual(list(summary_statements(report)), [
            ("T1", "tldr", "Dr. Ana Ruiz agreed."),
            ("T2", "tldr", "Work starts in the U.S. Friday."),
            ("M1", "summary", "First point."),
            ("M2", "summary", "Second point!"),
            ("M3", "summary", "Third point"),
        ])

    def test_export_lists_summary_problems_until_the_sentence_is_changed(self):
        draft = {**DRAFT, "tldr": "Ship Friday.", "summary": "Sam Pak agreed. Priya sends notes.",
                 "verification": [
                     *DRAFT["verification"],
                     {"claim_id": "T1", "status": "supported", "explanation": "Stated."},
                     {"claim_id": "M1", "status": "unsupported", "explanation": "Only Sam is named."},
                     {"claim_id": "M2", "status": "supported", "explanation": "Stated."},
                 ]}
        self.assertEqual(minutes_export("Example", TRANSCRIPT, draft, draft)["summary_checks"], [
            {"field": "summary", "statement": "Sam Pak agreed.", "status": "unsupported",
             "explanation": "Only Sam is named."},
        ])
        corrected = {**draft, "summary": "Sam agreed. Priya sends notes."}
        self.assertEqual(minutes_export("Example", TRANSCRIPT, draft, corrected)["summary_checks"], [])

    def test_markdown_item_without_evidence_has_no_empty_citation(self):
        draft = {**DRAFT, "decisions": [{"description": "Ship Friday", "evidence_segment_ids": []}]}
        markdown = markdown_minutes(minutes_export("Example", TRANSCRIPT, draft, draft))
        self.assertIn("- Ship Friday\n", markdown)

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

    def test_llm_requests_time_out(self):
        with patch("core.gemini.gemini_api_key", return_value="test-key"):
            llm = meeting_llm()
        self.assertEqual(llm._get_client_params()["http_options"].timeout, 90_000)
