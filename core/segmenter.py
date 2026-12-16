import re

from pydantic import BaseModel


TIMESTAMP = re.compile(r"^\[(?:(\d+):)?(\d{1,2}):([0-5]\d)\]\s*")


class TranscriptSegment(BaseModel):
    id: str
    speaker: str | None = None
    text: str
    start_seconds: int | None = None


def segment_transcript(
    transcript: str
) -> list[TranscriptSegment]:
    """
    Splits a meeting transcript into numbered segments.

    Assumes one speaker turn per non-empty line.
    """

    segments = []

    lines = transcript.splitlines()

    for line in lines:
        line = line.strip()

        if not line:
            continue

        start_seconds = None
        match = TIMESTAMP.match(line)
        if match and (match[1] is None or int(match[2]) < 60):
            start_seconds = int(match[1] or 0) * 3600 + int(match[2]) * 60 + int(match[3])
            line = line[match.end():]

        speaker = None
        text = line

        if ":" in line:
            possible_speaker, content = line.split(":", 1)

            # Avoid treating long sentences as speaker names.
            if len(possible_speaker.strip()) <= 40:
                speaker = possible_speaker.strip()
                text = content.strip()

        if not text:
            continue

        segment = TranscriptSegment(
            id=f"S{len(segments) + 1}",
            speaker=speaker,
            text=text,
            start_seconds=start_seconds
        )

        segments.append(segment)

    return segments
