from pathlib import Path
import subprocess
import tempfile
import unittest

from processor.media import render
from processor.tools import Tools, executable


BIN = Path(__file__).resolve().parents[2] / "vendor/bin"


@unittest.skipUnless(executable(BIN, "ffmpeg").exists() and executable(BIN, "ffprobe").exists(),
                     "需要本地 FFmpeg 和 ffprobe")
class VideoTest(unittest.TestCase):
    def test_split_silence_and_mixed_sizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = [root / "录制 1.flv", root / "录制 2.flv"]
            for idx, path in enumerate(files):
                subprocess.run([
                    executable(BIN, "ffmpeg"), "-v", "error", "-f", "lavfi", "-i",
                    f"color=red:s={320+idx*80}x240:r=30:d=9", "-f", "lavfi", "-i",
                    "sine=f=600:d=9", "-af",
                    f"volume=0:enable='{'lt(t,5)' if idx else 'gte(t,4)'}'",
                    "-c:v", "libx264", "-threads", "1", "-c:a", "aac", path], check=True)
            tools = Tools({}, lambda *args: None, root)
            info = render(tools, files, root, {})
            self.assertAlmostEqual(info["duration"], 10, delta=.2)
            self.assertTrue((root / info["thumbnails"][0]["src"]).is_file())
            self.assertTrue(all(f.is_file() for f in files))
            data = (root / "视频.mp4").read_bytes()
            self.assertLess(data.index(b"moov"), data.index(b"mdat"))
