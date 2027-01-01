"""Bounded-memory video normalization and validation for one recording."""

import math
from pathlib import Path
import re

from .timeline import Timeline, process_danmaku
from .tools import Tools


def _silences(tools: Tools, path, length, db, minimum):
    # Detect short gaps too. A long pause may span two recording files.
    log = tools.ffmpeg("-i", path, "-vn", "-af",
                       f"aresample=48000:async=1:first_pts=0,silencedetect=n={db}dB:d={min(.5, minimum)}",
                       "-f", "null", "-", scan=True)
    start = None
    for what, stamp in re.findall(r"silence_(start|end):\s*([-+\d.eE]+)", log):
        value = round(float(stamp) * 1000)
        if what == "start":
            start = max(0, value)
        elif start is not None:
            yield start, length if abs(length - value) < 100 else value
            start = None
    if start is not None:
        yield start, length


def _frames(timeline: Timeline, offset: int, length: int):
    # 25 fps video and 1920-sample audio packets share a 40 ms grid. Carry
    # rounding across cuts and file boundaries to avoid accumulating drift.
    for span in timeline.spans:
        start = max(offset, span.start_ms)
        end = min(offset + length, span.end_ms)
        if start >= end:
            continue
        out = start - span.start_ms + span.output_ms
        count = round((out + end - start) / 40) - round(out / 40)
        if count:
            frame = round((start - offset) / 40)
            yield frame, frame + count - 1


def _size(video, quality):
    width, height = video["width"], video["height"]
    # Match FFmpeg's automatic display rotation before applying the short-edge cap.
    if any(side.get("rotation", 0) % 180 == 90 for side in video.get("side_data_list", [])):
        width, height = height, width
    short = min(width, height)
    if short < 2:
        raise ValueError("视频分辨率无效")
    limit = {"360p": 360, "480p": 480, "720p": 720, "1080p": 1080, "source": short}[quality]
    ratio = min(1, limit / short)
    # H.264 4:2:0 needs even dimensions.
    return tuple(min(n // 2, round(n * ratio / 2)) * 2 for n in (width, height))


def _encode(tools, source, index, ranges, size):
    # Avoid decoding all clips concurrently. Lossless intermediate audio lets the
    # final concat create just one AAC track with a single encoder delay.
    select = "+".join(f"between(n,{a},{b})" for a, b in ranges)
    width, height = size
    vf = ("fps=25:start_time=0,tpad=stop_mode=clone:stop_duration=0.12,"
          f"select='{select}',setpts=N/(25*TB),"
          f"scale='min(iw,{width})':'min(ih,{height})':force_original_aspect_ratio=decrease:force_divisible_by=2,"
          f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p")
    af = ("aresample=48000:async=1:first_pts=0,apad=pad_dur=0.12,asetnsamples=n=1920,"
          f"aselect='{select}',asetpts=N/SR/TB")
    name = f"clip{index}.mkv"
    tools.ffmpeg("-i", source, "-map", "0:v:0", "-map", "0:a:0",
                 "-vf", vf, "-af", af, "-c:v", "libx264", "-preset", "veryfast",
                 "-threads:v", 2, "-crf", 23, "-g", 75, "-c:a", "flac", "-ac", 2,
                 "-threads:a", 1, "-sample_fmt", "s16", name)
    duration, _, _ = tools.probe(tools.scratch / name)
    expected = 40 * sum(b - a + 1 for a, b in ranges)
    if abs(duration - expected) > 100:
        raise RuntimeError(f"{source.name} 片段时长与剪辑计划不符，请检查源文件")
    return name


def _verify(tools, video, expected, size):
    duration, v, a = tools.probe(video)
    if (v["codec_name"] != "h264" or (v["width"], v["height"]) != size or a["codec_name"] != "aac"
            or duration <= 0 or abs(duration - expected) > 200
            or any(abs(float(s["duration"]) * 1000 - expected) > 200 for s in (v, a))):
        raise RuntimeError("成品编码、分辨率或音视频时长校验失败")
    tools.ffmpeg("-i", video, "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-")
    return duration / 1000


def _images(tools, target: Path, duration):
    video = target / "视频.mp4"
    tools.ffmpeg("-ss", min(30, duration * .15), "-i", video, "-frames:v", 1,
                 "-q:v", 3, "-threads", 1, target / "封面.jpg")
    step = max(15, math.ceil(duration / 240))
    thumbs = target / "thumbs"
    thumbs.mkdir()
    tools.ffmpeg("-i", video, "-an", "-vf", f"select='not(mod(n,{25*step}))',scale=240:-2",
                 "-fps_mode", "vfr", "-q:v", 5, "-threads", 1, thumbs / "%04d.jpg")
    images = sorted(thumbs.glob("*.jpg"))
    if not images or not (target / "封面.jpg").stat().st_size:
        raise RuntimeError("生成封面或缩略图失败")
    return [{"time": idx * step, "src": f"thumbs/{img.name}"} for idx, img in enumerate(images)]


def render(tools: Tools, sources: list[Path], target: Path, settings: dict,
           xml_sources: list[Path | None] | None = None) -> dict:
    if not sources:
        raise ValueError("没有录播文件")
    db = float(settings.get("silence_db", -40))
    minimum = float(settings.get("silence_seconds", 8))
    padding = float(settings.get("padding", 1))
    if not -120 <= db <= 0 or not minimum > 0 or not padding >= 0:
        raise ValueError("无效的静音检测参数")
    cut = settings.get("cut_silence", True)
    durations, silences, sizes = [], [], []
    offset = 0
    for idx, source in enumerate(sources):
        tools.update("检测静音" if cut else "读取视频信息", 1 + 13 * idx / len(sources))
        length, video, _ = tools.probe(source)
        sizes.append(_size(video, settings.get("quality", "360p")))
        durations.append(length)
        if cut:
            silences.extend((a + offset, b + offset)
                            for a, b in _silences(tools, source, length, db, minimum))
        offset += length
    # Concatenation requires a common canvas. Pad smaller segments without upscaling.
    size = max(sizes, key=math.prod)
    timeline = Timeline(durations, silences, round(minimum * 1000), round(padding * 1000))
    tools.update("校正弹幕", 15)
    messages = process_danmaku(sources, target, timeline, xml_sources=xml_sources)
    clips = []
    offset = 0
    for idx, (source, length) in enumerate(zip(sources, durations, strict=True)):
        tools.update(f"转码第 {idx+1}/{len(sources)} 段", 16 + 26 * idx / len(sources))
        ranges = list(_frames(timeline, offset, length))
        if ranges:
            clips.append(_encode(tools, source, idx, ranges, size))
        offset += length
    tools.update("合并视频", 43)
    playlist = tools.scratch / "clips.txt"
    playlist.write_text("".join(f"file {name}\n" for name in clips), encoding="ascii")
    video = target / "视频.mp4"
    tools.ffmpeg("-f", "concat", "-safe", 1, "-i", playlist, "-c:v", "copy",
                 "-c:a", "aac", "-b:a", "96k", "-threads:a", 1, "-movflags", "+faststart", video)
    tools.update("校验视频", 48)
    duration = _verify(tools, video, timeline.duration, size)
    tools.update("生成封面和缩略图", 52)
    thumbnails = _images(tools, target, duration)
    return dict(duration=duration, width=size[0], height=size[1], danmaku=messages, thumbnails=thumbnails,
                segments=[], summary="", tags=[], chapters=[], points=[], questions=[], notes_md="")
