from io import BytesIO
from unittest import TestCase

from docx import Document

from core.minutes_document import minutes_docx, minutes_html, minutes_text
from core.review import apply_review, minutes_export
from tests.test_workspace import DRAFT, TRANSCRIPT


class DocumentTests(TestCase):
    def test_word_copy_and_preview_share_readable_content(self):
        draft = {
            **DRAFT,
            "tldr": "Ship Friday and send the notes.",
            "summary": "The team settled the release date.\n\nPriya will send the notes.",
        }
        report = minutes_export("Release <planning>", TRANSCRIPT, draft, draft)
        doc = Document(BytesIO(minutes_docx(report)))
        self.assertEqual(doc.core_properties.title, report["title"])
        self.assertIn("Draft minutes · pending human review", [p.text for p in doc.paragraphs])
        self.assertIn("Priya will send the notes.", [p.text for p in doc.paragraphs])
        self.assertEqual([cell.text for cell in doc.tables[0].rows[1].cells],
                         ["Send notes", "Priya", "Unspecified"])
        self.assertIn("Release &lt;planning&gt;", minutes_html(report))
        self.assertIn("Owner: Priya", minutes_text(report))

    def test_approved_word_excludes_rejected_items(self):
        review = apply_review(
            DRAFT, "Reviewed release", {
                "D1": {"description": "Ship Friday", "human_review": "approve"},
                "A1": {"task": "Send notes", "owner": "Priya", "deadline": "", "human_review": "reject"},
            }, tldr="Ship Friday.",
        )
        report = minutes_export("Release", TRANSCRIPT, DRAFT, review)
        doc = Document(BytesIO(minutes_docx(report)))
        self.assertEqual(len(doc.tables), 0)
        self.assertEqual(doc.core_properties.subject, "Approved minutes")
        self.assertNotIn("Send notes", minutes_text(report))

    def test_word_drops_characters_xml_cannot_store(self):
        draft = {**DRAFT, "summary": "Release\x02 planning"}
        doc = Document(BytesIO(minutes_docx(minutes_export("Plan\x0b B", TRANSCRIPT, draft, draft))))
        self.assertEqual(doc.core_properties.title, "Plan B")
        self.assertIn("Release planning", [p.text for p in doc.paragraphs])
