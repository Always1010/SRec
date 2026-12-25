"""Whisper transcription on the final timeline, one bounded WAV at a time."""

import json
from pathlib import Path
import re

from .tools import Tools


CHUNK_MS = 600_000


def timestamp(seconds: float, *, srt=False) -> str:
    seconds, ms = divmod(round(seconds * 1000), 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    stamp = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{stamp},{ms:03d}" if srt else stamp


def _segments(rows, offset, limit):
    previous = offset
    for row in rows:
        raw = row["text"].strip()
        text = re.sub(r"\s+", " ", raw)
        text = re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])", "", text)
        start = max(previous, offset + row["offsets"]["from"])
        end = min(limit, offset + row["offsets"]["to"])
        if not text or end <= start or re.fullmatch(r"[（(\[][^）)\]]*[）)\]]", text):
            continue
        yield dict(time=start / 1000, end=end / 1000, text=text, raw=raw)
        previous = end


def transcribe(tools: Tools, video: Path, duration: float, target: Path) -> list[dict]:
    segments = []
    total = round(duration * 1000)
    wav = tools.scratch / "audio.wav"
    result = tools.scratch / "speech.json"
    for start in range(0, total, CHUNK_MS):
        tools.update(f"识别中文字幕 {timestamp(start / 1000)}", 56 + 22 * start / total)
        tools.ffmpeg("-ss", start / 1000, "-i", video, "-t", CHUNK_MS / 1000,
                     "-vn", "-ac", 1, "-ar", 16000, "-c:a", "pcm_s16le", wav)
        result.unlink(missing_ok=True)
        tools.run("whisper-cli", "-m", tools.models / "ggml-base.bin", "-l", "zh",
                  "-t", 2, "-bs", 1, "-bo", 1, "-oj", "-ng", "-np", "-ml", 45,
                  "--prompt", "以下是普通话的简体中文字幕。", "-f", wav,
                  "-of", tools.scratch / "speech", timeout=7200)
        rows = json.loads(result.read_text(encoding="utf-8"))["transcription"]
        segments.extend(_segments(rows, start, min(start + CHUNK_MS, total)))
    if not segments:
        raise RuntimeError("未识别到有效语音，视频已保留，可单独重试字幕")
    with (target / "视频.srt").open("w", encoding="utf-8") as srt, \
         (target / "文稿.md").open("w", encoding="utf-8") as md:
        md.write("# 录播文稿\n\n")
        for index, row in enumerate(segments, 1):
            start, end, text = row["time"], row["end"], row["text"]
            srt.write(f"{index}\n{timestamp(start, srt=True)} --> {timestamp(end, srt=True)}\n{text}\n\n")
            md.write(f"**{timestamp(start)}**  {text}\n\n")
    return segments
