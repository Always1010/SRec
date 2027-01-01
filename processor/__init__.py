"""Offline recording processor. Source recordings are always read-only."""

from collections.abc import Callable
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .media import render
from .subtitles import transcribe
from .summary import summarize
from .timeline import ReviewRequired
from .tools import Tools

__all__ = ["process", "ReviewRequired"]


def _publish(target: Path, output: Path, info: dict):
    """Only publish complete stage results. info.json is the commit marker."""
    metadata = target / "info.json"
    with metadata.open("w", encoding="utf-8") as fd:
        json.dump(info, fd, ensure_ascii=False, allow_nan=False)
    for path in target.rglob("*"):
        if path != metadata and path.is_file():
            dest = output / path.relative_to(target)
            dest.parent.mkdir(exist_ok=True, parents=True)
            path.replace(dest)
    metadata.replace(output / "info.json")


def process(sources: list[Path], output: Path, settings: dict,
            report: Callable[[str, int], None], mode: str = "all",
            xml_sources: list[Path | None] | None = None) -> dict:
    """Run media, transcription and optional summary in a private work directory."""
    if mode not in ("all", "subtitle", "summary"):
        raise ValueError("未知的处理阶段")
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".media-", dir=output.parent) as work:
        scratch = Path(work)
        target = scratch / "deliverables"
        target.mkdir()
        tools = Tools(settings, report, scratch)
        if mode == "all":
            paths = [Path(p).resolve(strict=True) for p in sources]
            if any(p.is_relative_to(output) for p in paths):
                raise ValueError("原片和成品工作目录需要分开")
            info = (render(tools, paths, target, settings) if xml_sources is None else
                    render(tools, paths, target, settings, xml_sources=xml_sources))
            info.update(transcribed=False, summarized=False)
            _publish(target, output, info)
            tools.update("视频已就绪", 55)
        else:
            info = json.loads((output / "info.json").read_text(encoding="utf-8"))
            info.setdefault("transcribed", bool(info.get("segments")))
            info.setdefault("summarized", bool(info.get("summary")))
        auto_transcribe = mode == "all" and settings.get("transcribe", True)
        if mode == "subtitle" or auto_transcribe:
            info["segments"] = transcribe(tools, output / "视频.mp4", info["duration"], target)
            info["transcribed"] = True
            _publish(target, output, info)
            tools.update("字幕已就绪", 80)
        if mode == "summary" or (auto_transcribe and settings.get("ai", True)):
            info.update(summarize(tools, info["segments"], target, info.get("danmaku", [])))
            info["summarized"] = True
            _publish(target, output, info)
        tools.update("处理完成", 100)
        return info
