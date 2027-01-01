import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from processor import process


class StagesTest(unittest.TestCase):
    def test_video_only_then_generate_materials_manually(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, output = root / "part.flv", root / "output"
            source.write_bytes(b"raw")
            cfg = dict(transcribe=False, ai=True)
            stages = []
            def report(label, progress):
                stages.append(progress)
            rows = [dict(time=0, end=7, text="短片摘录")]
            with patch("processor.render", return_value=dict(duration=8, segments=[])), \
                    patch("processor.transcribe", return_value=rows) as transcribe:
                info = process([source], output, cfg, report)
                transcribe.assert_not_called()
                self.assertFalse(info["transcribed"] or info["summarized"])
                self.assertEqual(stages, [55, 100])
                with self.assertRaisesRegex(ValueError, "没有可用文稿"):
                    process([], output, cfg, report, mode="summary")
                info = process([], output, cfg, report, mode="subtitle")
                self.assertTrue(info["transcribed"])
                self.assertFalse(info["summarized"])
                info = process([], output, dict(ai=False), report, mode="summary")
                self.assertTrue(info["summarized"])
                transcribe.assert_called_once()

    def test_summary_retry_without_raw_video_or_reencoding(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, output = root / "part.flv", root / "output"
            source.write_bytes(b"raw")
            stages = []
            def render(tools, sources, target, settings):
                (target / "视频.mp4").write_bytes(b"validated")
                return dict(duration=8, segments=[])
            def report(label, progress):
                if progress in (55, 80):
                    stages.append(json.loads((output / "info.json").read_text())["segments"])
            rows = [dict(time=0, end=7, text="短片摘录")]
            with patch("processor.render", render), patch("processor.transcribe", return_value=rows), \
                    patch("processor.summarize", side_effect=RuntimeError("model failed")):
                with self.assertRaisesRegex(RuntimeError, "model failed"):
                    process([source], output, {}, report)
            self.assertEqual(stages, [[], rows])
            self.assertEqual(source.read_bytes(), b"raw")
            info = process([], output, {}, report, mode="summary")
            self.assertEqual((output / "视频.mp4").read_bytes(), b"validated")
            self.assertEqual(info["summary"], "短片摘录")
            self.assertEqual(json.loads((output / "info.json").read_text()), info)
