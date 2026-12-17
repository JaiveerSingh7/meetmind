"""Paid check of the sample meeting with real Gemini calls. Run it only on purpose.

Test discovery skips this file. It makes about five small text requests and sends no audio.
"""
from pathlib import Path

from agents.crewai_minutes_agent import MinutesResult
from agents.crewai_verification_agent import verify_summary
from core.segmenter import segment_transcript
from flows.meeting_flow import MeetingFlow


def main():
    transcript = (Path(__file__).resolve().parents[1] / "sample_meeting.txt").read_text(encoding="utf-8")
    report = MeetingFlow(tracing=False).kickoff(inputs={"transcript": transcript})
    assert len(report["decisions"]) == 1 and "PostgreSQL" in report["decisions"][0]["description"]
    assert {a["owner"] for a in report["action_items"]} == {"Priya", "Rahul"}
    assert report["tldr"] and report["summary"] and report["verification"]

    planted = MinutesResult(tldr="The team chose PostgreSQL.", summary="Rahul Sharma will prepare the schema by Friday.")
    verdicts = {v.claim_id: v.status for v in verify_summary(segment_transcript(transcript), planted)}
    assert verdicts == {"T1": "supported", "M1": "unsupported"}, verdicts
    print("Passed: sample meeting and invented surname")


if __name__ == "__main__":
    main()
