
from core.segmenter import TranscriptSegment


class TranscriptTools:
    def __init__(
        self,
        segments: list[TranscriptSegment]
    ):
        self.segments = segments

        self.segment_map = {
            segment.id: segment
            for segment in segments
        }

    def get_segment(self, segment_id: str):
        """
        Retrieve one segment by ID.
        """
        segment = self.segment_map.get(segment_id)

        if segment is None:
            return None

        return segment.model_dump()

    def known_ids(self, ids: list[str]) -> list[str]:
        """
        Keep the IDs that exist, once each. Models also write them as "[S3]".
        """
        cleaned = (segment_id.strip("[] ") for segment_id in ids)
        return list(dict.fromkeys(i for i in cleaned if i in self.segment_map))

    def get_context(
        self,
        segment_id: str,
        window: int = 2
    ):
        """
        Retrieve surrounding segments.
        """
        if segment_id not in self.segment_map:
            return []

        index = self.segments.index(
            self.segment_map[segment_id]
        )

        start = max(0, index - window)
        end = min(
            len(self.segments),
            index + window + 1
        )

        return [
            segment.model_dump()
            for segment in self.segments[start:end]
        ]
