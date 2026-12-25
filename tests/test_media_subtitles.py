from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from processor.subtitles import CHUNK_MS, transcribe


class SubtitleTest(unittest.TestCase):
    def test_absolute_timestamps_and_end_clipping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools = Mock(scratch=root, models=root)
            result = root / "speech.json"
            tools.run.side_effect = lambda *a, **kw: result.write_text(
                '{"transcription":[{"offsets":{"from":120,"to":1100},"text":"中 文 API"}]}')
            segments = transcribe(tools, root / "视频.mp4", CHUNK_MS / 1000 + .75, root)
            self.assertEqual(segments[-1], dict(time=600.12, end=600.75, text="中文 API", raw="中 文 API"))
            self.assertIn("00:10:00,120 --> 00:10:00,750", (root / "视频.srt").read_text())
            self.assertIn("00:10:00", (root / "文稿.md").read_text())
