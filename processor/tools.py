"""Run one offline subprocess at a time and propagate worker cancellation."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import time


def executable(directory, name):
    return directory / (name + ".exe" if os.name == "nt" else name)


class Tools:
    def __init__(self, settings, report, scratch: Path):
        base = Path(__file__).resolve().parents[2]
        self.bin = Path(settings.get("bin_dir", base / "vendor/bin"))
        self.models = Path(settings.get("models_dir", base / "models"))
        self.scratch = scratch
        self.report = report
        self.stage = "检查文件"
        self.progress = 0

    def update(self, stage, progress):
        self.stage, self.progress = stage, int(progress)
        self.report(self.stage, self.progress)

    def run(self, name, *args, timeout=43200, stderr=False):
        command = [executable(self.bin, name), *map(str, args)]
        if os.name == "nt" and name == "whisper-cli":
            # whisper.cpp v1.9.6 decodes argv using the Windows code page.
            # Its response file accepts the Chinese prompt as UTF-8.
            response = self.scratch / "whisper.args"
            response.write_text("\n".join(command[1:]), encoding="utf-8")
            command = [command[0], "@" + response.name]
        deadline = time.monotonic() + timeout
        with tempfile.TemporaryFile(dir=self.scratch) as out, tempfile.TemporaryFile(dir=self.scratch) as err:
            with subprocess.Popen(command, cwd=self.scratch, stdout=out, stderr=err,
                                  stdin=subprocess.DEVNULL) as proc:
                try:
                    while proc.poll() is None:
                        try:
                            proc.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            self.report(self.stage, self.progress)
                            if time.monotonic() >= deadline:
                                raise TimeoutError(f"{name} 处理超时")
                except BaseException:
                    proc.kill()
                    raise
                if proc.returncode:
                    err.seek(max(0, err.tell() - 1600))
                    raise RuntimeError(f"{name} 退出码 {proc.returncode}，"
                                       + err.read().decode(errors="replace").strip())
            result = err if stderr else out
            result.seek(0)
            return result.read().decode(errors="replace")

    def ffmpeg(self, *args, scan=False):
        return self.run("ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-y",
                        "-loglevel", "info" if scan else "error", "-xerror",
                        "-filter_threads", 1, "-filter_complex_threads", 1,
                        "-protocol_whitelist", "file", "-threads", 1, *args, stderr=scan)

    def probe(self, path):
        data = self.run("ffprobe", "-v", "error", "-protocol_whitelist", "file",
                        "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,duration"
                        ":stream_side_data=rotation",
                        "-of", "json", path, timeout=120)
        meta = json.loads(data)
        streams = meta["streams"]
        try:
            duration = round(float(meta["format"]["duration"]) * 1000)
            video = next(s for s in streams if s["codec_type"] == "video")
            audio = next(s for s in streams if s["codec_type"] == "audio")
        except (StopIteration, KeyError, ValueError, OverflowError) as exc:
            raise RuntimeError(f"{path.name} 需要完整的音视频轨道和有效时长") from exc
        return duration, video, audio
