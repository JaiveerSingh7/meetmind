"""Turn a recording into a speaker-labeled transcript, without an online service."""
import os
from threading import Lock
from typing import BinaryIO

import numpy as np

from core.segmenter import time_label


RECORDING_TYPES = {
    "mp4": "video/mp4",
    "mov": "video/quicktime",
    "webm": "video/webm",
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "m4a": "audio/mp4",
}
SAMPLE_RATE = 16_000
# Hosts often report more cores than they provide, so this can be set by hand.
THREADS = int(os.getenv("TRANSCRIBE_THREADS") or min(8, os.cpu_count() or 1))
# Each transcription needs 1 GB of memory or more.
BUSY = Lock()
# Lower values separate more voices, and higher values merge similar ones.
SPEAKER_THRESHOLD = 0.6
LINE_SECONDS = 30


def load_audio(recording: BinaryIO):
    from av.error import FFmpegError
    from faster_whisper.audio import decode_audio

    recording.seek(0)
    try:
        left, right = decode_audio(recording, SAMPLE_RATE, split_stereo=True)
    except (FFmpegError, IndexError, ValueError) as exc:
        raise ValueError("This file has no readable audio. Check that it plays.") from exc
    if not len(left):
        raise ValueError("This file has no readable audio. Check that it plays.")
    # Some recordings have one inverted channel, so adding the channels cancels the speech.
    total, difference = (left + right) / 2, (left - right) / 2
    return difference if np.mean(difference**2) > 10 * np.mean(total**2) else total


def recognize_words(audio, on_progress):
    from faster_whisper import WhisperModel

    model = WhisperModel(
        os.getenv("WHISPER_MODEL", "small"), device="cpu", compute_type="int8", cpu_threads=THREADS,
    )
    segments, info = model.transcribe(
        audio, vad_filter=True, word_timestamps=True, condition_on_previous_text=False,
    )
    words = []
    for segment in segments:
        words.extend(segment.words)
        on_progress("Recognizing speech", min(segment.end / info.duration, 1))
    return words


def find_speakers(audio, on_progress):
    import sherpa_onnx
    from huggingface_hub import hf_hub_download

    def progress(done, total):
        on_progress("Separating speakers", min(done / total, 1))
        return 0

    config = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=hf_hub_download(
                "csukuangfj/sherpa-onnx-pyannote-segmentation-3-0", "model.onnx",
                revision="9403a6902bb58e3d5ae8c7e77c3422de279db2e0",
            )),
            num_threads=THREADS,
        ),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(
            model=hf_hub_download(
                "csukuangfj/speaker-embedding-models", "wespeaker_en_voxceleb_resnet34_LM.onnx",
                revision="7829dca2f727a909e19d85983779c16db91a8f98",
            ),
            num_threads=THREADS,
        ),
        clustering=sherpa_onnx.FastClusteringConfig(num_clusters=-1, threshold=SPEAKER_THRESHOLD),
    )
    return sherpa_onnx.OfflineSpeakerDiarization(config).process(audio, progress).sort_by_start_time()


def transcript_lines(words, turns):
    """Join words and speaker turns into "[MM:SS] Speaker 1: text" lines."""
    numbers, lines = {}, []
    for word in words:
        middle = (word.start + word.end) / 2
        turn = min(turns, key=lambda t: max(t.start - middle, middle - t.end, 0), default=None)
        voice = turn.speaker if turn else None
        speaker = numbers.setdefault(voice, len(numbers) + 1)
        line = lines[-1] if lines else None
        if line is None or line[1] != speaker or (
            word.start - line[0] > LINE_SECONDS and line[2].rstrip().endswith((".", "?", "!"))
        ):
            lines.append([word.start, speaker, word.word])
        else:
            line[2] += word.word
    return [f"[{time_label(int(start))}] Speaker {speaker}: {text.strip()}" for start, speaker, text in lines]


def transcribe_recording(recording: BinaryIO, filename: str, on_progress=lambda step, done: None) -> str:
    if filename.rsplit(".", 1)[-1].lower() not in RECORDING_TYPES:
        raise ValueError("Choose a supported audio or video file.")
    if not BUSY.acquire(blocking=False):
        raise ValueError("Another recording is being transcribed. Try again when it finishes.")
    try:
        audio = load_audio(recording)
        words = recognize_words(audio, on_progress)
        if not words:
            raise ValueError("No intelligible speech was transcribed.")
        return "\n".join(transcript_lines(words, find_speakers(audio, on_progress)))
    finally:
        BUSY.release()
