"""Local transcription checks. Real audio decoding, fake speech models, no network."""
import io
import shutil
import subprocess
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

import numpy as np

from core.transcription import load_audio, transcribe_recording, transcript_lines


def tone(seconds=2, *, invert=False):
    wave_form = (np.sin(np.arange(seconds * 16_000) * 0.17) * 12_000).astype(np.int16)
    right = -wave_form if invert else wave_form
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(16_000)
        out.writeframes(np.column_stack([wave_form, right]).tobytes())
    file.seek(0)
    return file


def words(*items):
    return [SimpleNamespace(start=start, end=end, word=word) for start, end, word in items]


def turns(*items):
    return [SimpleNamespace(start=start, end=end, speaker=speaker) for start, end, speaker in items]


class LineTests(TestCase):
    def test_words_are_grouped_by_speaker_in_order_of_appearance(self):
        lines = transcript_lines(
            words((0, 1, " Ship"), (1, 2, " Friday?"), (3, 4, " Agreed."), (5, 6, " Good.")),
            turns((0, 2.5, 7), (2.8, 4.2, 3), (4.9, 6, 7)),
        )
        self.assertEqual(lines, ["[00:00] Speaker 1: Ship Friday?", "[00:03] Speaker 2: Agreed.",
                                 "[00:05] Speaker 1: Good."])

    def test_word_outside_every_turn_goes_to_the_nearest_speaker(self):
        self.assertEqual(
            transcript_lines(words((0, 1, " Yes"), (6, 7, " no")), turns((0, 1, 0), (8, 9, 1))),
            ["[00:00] Speaker 1: Yes", "[00:06] Speaker 2: no"],
        )

    def test_long_turn_is_split_after_a_sentence(self):
        self.assertEqual(
            transcript_lines(words((0, 1, " One"), (31, 32, " two."), (33, 34, " Three")), turns((0, 40, 0))),
            ["[00:00] Speaker 1: One two.", "[00:33] Speaker 1: Three"],
        )

    def test_words_without_speaker_turns_are_kept(self):
        self.assertEqual(transcript_lines(words((3700, 3701, " Hi")), []), ["[1:01:40] Speaker 1: Hi"])


class RecordingTests(TestCase):
    def test_whole_recording_runs_on_this_computer(self):
        progress = []
        with (patch("core.transcription.recognize_words", return_value=words((0, 1, " Hello."))),
              patch("core.transcription.find_speakers", return_value=turns((0, 2, 0))),
              patch("google.genai.Client", side_effect=AssertionError("Audio must not be sent to Gemini"))):
            text = transcribe_recording(tone(), "talk.WAV", lambda *step: progress.append(step))
        self.assertEqual(text, "[00:00] Speaker 1: Hello.")

    def test_only_one_recording_at_a_time(self):
        def second_request(audio, on_progress):
            with self.assertRaisesRegex(ValueError, "Another recording"):
                transcribe_recording(tone(), "second.wav")
            return []

        with patch("core.transcription.recognize_words", side_effect=second_request):
            for _ in range(2):  # The lock is free again after a failure.
                with self.assertRaisesRegex(ValueError, "No intelligible speech"):
                    transcribe_recording(tone(), "first.wav")

    def test_no_speech(self):
        with patch("core.transcription.recognize_words", return_value=[]):
            with self.assertRaisesRegex(ValueError, "No intelligible speech"):
                transcribe_recording(tone(), "talk.wav")

    def test_unreadable_and_unknown_files(self):
        with self.assertRaisesRegex(ValueError, "no readable audio"):
            transcribe_recording(io.BytesIO(b"not audio"), "talk.wav")
        with self.assertRaisesRegex(ValueError, "supported"):
            transcribe_recording(io.BytesIO(b""), "talk.dat")

    def test_inverted_channels_do_not_cancel_the_speech(self):
        normal, inverted = (np.abs(load_audio(tone(invert=flag))).mean() for flag in (False, True))
        self.assertGreater(normal, 0.1)
        self.assertAlmostEqual(normal, inverted, places=3)

    @skipUnless(shutil.which("ffmpeg"), "FFmpeg creates the test files")
    def test_supported_formats(self):
        with TemporaryDirectory() as root:
            source = Path(root) / "source.wav"
            source.write_bytes(tone().read())
            for extension in ("mp3", "wav", "m4a", "webm", "mov", "mp4"):
                with self.subTest(extension):
                    path = Path(root) / f"talk.{extension}"
                    subprocess.run(["ffmpeg", "-v", "error", "-i", str(source), str(path)], check=True)
                    self.assertAlmostEqual(len(load_audio(io.BytesIO(path.read_bytes()))) / 16_000, 2, delta=0.2)

    @skipUnless(shutil.which("ffmpeg"), "FFmpeg creates the test file")
    def test_video_without_sound(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "silent.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=1", str(path)], check=True)
            with self.assertRaisesRegex(ValueError, "no readable audio"):
                transcribe_recording(io.BytesIO(path.read_bytes()), "silent.mp4")
