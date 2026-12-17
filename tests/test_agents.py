"""Agent checks that use real CrewAI objects with a fake model response."""
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from google.genai import types

from agents.crewai_action_agent import ActionItem, ActionResult, run_crewai_action_agent
from agents.crewai_decision_agent import Decision, DecisionResult, run_crewai_decision_agent
from agents.crewai_minutes_agent import (
    DiscussionPoint, MinutesResult, UnresolvedItem, run_crewai_minutes_agent,
)
from agents.crewai_verification_agent import (
    VerificationOutput, VerificationResult, run_verification_agent,
)
from core.segmenter import segment_transcript
from tools.transcript_tools import TranscriptTools


SEGMENTS = segment_transcript("Sam: We agreed to ship on Friday.\nPriya: I will send the notes.")


@contextmanager
def crew_returns(*outputs):
    """Answer each crew run in order and record the prompts that were sent."""
    prompts, remaining = [], list(outputs)

    def kickoff(crew, *args, **kwargs):
        prompts.append(crew.tasks[0].description)
        return SimpleNamespace(pydantic=remaining.pop(0))

    with (patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}),
          patch("crewai.Crew.kickoff", autospec=True, side_effect=kickoff)):
        yield prompts


def verdict(claim_id, status="supported"):
    return VerificationResult(claim_id=claim_id, status=status, explanation="Checked.")


class ExtractionTests(TestCase):
    def test_decision_keeps_its_valid_evidence(self):
        output = DecisionResult(decisions=[
            Decision(description="Ship Friday", evidence_segment_ids=["[S1]", "S99", "S1"]),
            Decision(description="Unsourced", evidence_segment_ids=["S99"]),
        ])
        with crew_returns(output):
            result = run_crewai_decision_agent(SEGMENTS)
        self.assertEqual([d.evidence_segment_ids for d in result.decisions], [["S1"], []])

    def test_action_keeps_its_valid_evidence(self):
        output = ActionResult(action_items=[
            ActionItem(task="Send notes", evidence_segment_ids=["S2", "S99"]),
            ActionItem(task="Unsourced"),
        ])
        with crew_returns(output):
            result = run_crewai_action_agent(SEGMENTS)
        self.assertEqual([a.evidence_segment_ids for a in result.action_items], [["S2"], []])

    def test_minutes_keep_their_valid_evidence(self):
        output = MinutesResult(
            summary="Release planning.",
            discussion_points=[DiscussionPoint(topic="Release", summary="Date", evidence_segment_ids=["S1", "S99"])],
            unresolved_items=[UnresolvedItem(description="Who reviews?", evidence_segment_ids=["S99"])],
        )
        with crew_returns(output):
            result = run_crewai_minutes_agent(SEGMENTS)
        self.assertEqual(result.discussion_points[0].evidence_segment_ids, ["S1"])
        self.assertEqual(result.unresolved_items[0].evidence_segment_ids, [])


class RequestTests(TestCase):
    def test_each_extraction_sends_the_transcript_to_gemini_once(self):
        for run, reply in (
            (run_crewai_decision_agent, '{"decisions": []}'),
            (run_crewai_action_agent, '{"action_items": []}'),
            (run_crewai_minutes_agent, '{"summary": "Release planning."}'),
        ):
            response = types.GenerateContentResponse(candidates=[types.Candidate(
                finish_reason="STOP", content=types.Content(role="model", parts=[types.Part(text=reply)]),
            )])
            with (self.subTest(run.__name__), patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}),
                  patch("google.genai.models.Models.generate_content", return_value=response) as generate):
                run(SEGMENTS)
                self.assertEqual(generate.call_count, 1)
                self.assertFalse(generate.call_args.kwargs["config"].tools)


class VerificationTests(TestCase):
    def verify(self, minutes, *outputs, decisions=()):
        with crew_returns(*outputs) as prompts:
            result = run_verification_agent(
                SEGMENTS, DecisionResult(decisions=list(decisions)), ActionResult(), minutes,
            )
        return {v.claim_id: v.status for v in result.results}, prompts

    def test_summary_is_checked_even_without_items(self):
        minutes = MinutesResult(tldr="Ship Friday.", summary="Sam Pak agreed. Priya sends notes.")
        statuses, prompts = self.verify(minutes, VerificationOutput(results=[
            verdict("T1"), verdict("M1", "unsupported"), verdict("M2"),
        ]))
        self.assertEqual(statuses, {"T1": "supported", "M1": "unsupported", "M2": "supported"})
        self.assertIn("Sam Pak agreed.", prompts[0])
        self.assertIn("I will send the notes.", prompts[0])

    def test_missing_unknown_and_repeated_verdicts(self):
        minutes = MinutesResult(tldr="Ship Friday.", summary="Priya sends notes.")
        statuses, _ = self.verify(minutes, VerificationOutput(results=[
            verdict("T1"), verdict("T1", "unsupported"), verdict("M9"),
        ]))
        self.assertEqual(statuses, {"T1": "supported", "M1": "needs_review"})

    def test_item_without_evidence_is_unsupported(self):
        statuses, _ = self.verify(
            MinutesResult(summary=""), VerificationOutput(results=[verdict("D2")]),
            decisions=[Decision(description="Unsourced"),
                       Decision(description="Ship Friday", evidence_segment_ids=["S1"])],
        )
        self.assertEqual(statuses, {"D1": "unsupported", "D2": "supported"})


class TranscriptToolTests(TestCase):
    def test_context(self):
        tools = TranscriptTools(SEGMENTS)
        self.assertEqual([s["id"] for s in tools.get_context("S1", window=1)], ["S1", "S2"])
        self.assertEqual(tools.get_context("S99"), [])
