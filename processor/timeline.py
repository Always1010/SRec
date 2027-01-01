"""One millisecond timeline for source clips, media cuts and BililiveRecorder XML."""

from bisect import bisect_right
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import shutil
from xml.etree import ElementTree as ET


class ReviewRequired(Exception):
    """An automatic edit would discard too much of the recording."""


@dataclass(frozen=True)
class Span:
    start_ms: int
    end_ms: int
    output_ms: int

    @property
    def duration(self):
        return self.end_ms - self.start_ms


class Timeline:
    def __init__(self, durations: list[int], silences: list[tuple[int, int]],
                 minimum: int, padding: int):
        if not durations or min(durations) <= 0 or padding < 0 or minimum <= 0:
            raise ValueError("录播时长或静音设置无效")
        self.durations = durations
        self.spans: list[Span] = []
        total = sum(durations)
        merged = []
        for start, end in sorted(silences):
            start, end = max(0, start), min(total, end)
            if end <= start:
                continue
            # An AAC packet straddling a recorder file boundary can round by ~20 ms.
            if merged and start <= merged[-1][1] + 25:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        cursor = out = 0
        for start, end in merged:
            if end - start < minimum or end - start <= 2 * padding:
                continue
            if start + padding > cursor:
                self.spans.append(Span(cursor, start + padding, out))
                out += start + padding - cursor
            cursor = end - padding
        if cursor < total:
            self.spans.append(Span(cursor, total, out))
            out += total - cursor
        if out < 0.30 * total or merged == [(0, total)]:
            raise ReviewRequired("检测到全程静音或预计剪掉超过 70%，请检查原片和静音阈值")
        self.duration = out
        self._starts = [s.start_ms for s in self.spans]

    def map_ms(self, value: int) -> int | None:
        index = bisect_right(self._starts, value) - 1
        if index < 0 or value >= self.spans[index].end_ms:
            return None
        span = self.spans[index]
        return span.output_ms + value - span.start_ms

    def save(self, sources: list[Path], target: Path):
        start = 0
        clips = []
        for source, duration in zip(sources, self.durations, strict=True):
            clips.append(dict(name=source.name, start_ms=start, duration_ms=duration))
            start += duration
        data = {"clips": clips, "kept": [asdict(s) for s in self.spans]}
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _events(path: Path, offset: int, length: int, timeline: Timeline):
    # The stylesheet nested in <i> is not part of the message stream.
    depth = 0
    for event, node in ET.iterparse(path, events=("start", "end")):
        if event == "start":
            depth += 1
            continue
        depth -= 1
        kind = node.tag
        if depth == 1 and kind in ("d", "sc", "guard", "gift"):
            attrs = {key: value for key, value in node.items() if key != "raw"}
            fields = attrs.get("p", "").split(",")
            try:
                local = round(float(fields[0] if kind == "d" else attrs["ts"]) * 1000)
                time = timeline.map_ms(offset + local)
                if time is not None and 0 <= local < length:
                    stamp = f"{time / 1000:.3f}"
                    message = None
                    if kind == "d":
                        fields[0] = stamp
                        attrs["p"] = ",".join(fields)
                        mode = int(fields[1])
                        color = f"#{int(fields[3]) & 0xffffff:06x}"
                    else:
                        # For SC, "time" is display duration. Only "ts" is a timestamp.
                        attrs["ts"] = stamp
                        mode, color = 5, "#ffca64"
                    if kind in ("d", "sc") and node.text:
                        message = dict(time=time / 1000, text=node.text,
                                       color=color, mode=mode if mode in (4, 5) else 1,
                                       user=attrs.get("user", ""))
                        if kind == "sc":
                            message["sc"] = True
                            message["price"] = attrs.get("price", "")
                    corrected = ET.Element(kind, attrs)
                    corrected.text = node.text
                    yield time, message, corrected
            except (IndexError, KeyError, ValueError, OverflowError):
                # Non-standard messages can still be recovered from the original XML.
                pass
        node.clear()


def process_danmaku(sources: list[Path], target: Path, timeline: Timeline,
                    xml_sources: list[Path | None] | None = None) -> list[dict]:
    if xml_sources is not None and len(xml_sources) != len(sources):
        raise ValueError('视频与弹幕分段数量不一致')
    events = []
    offset = 0
    for idx, (source, length) in enumerate(zip(sources, timeline.durations, strict=True), 1):
        xml = source.with_suffix(".xml") if xml_sources is None else xml_sources[idx - 1]
        if xml is not None and xml.is_file():
            original = target / "原始弹幕" / f"{idx:04d}.xml"
            original.parent.mkdir(exist_ok=True)
            shutil.copyfile(xml, original)
            try:
                events.extend(_events(original, offset, length, timeline))
            except ET.ParseError as exc:
                raise ReviewRequired(f"{xml.name} 格式不完整，请检查原始弹幕") from exc
        offset += length
    events.sort(key=lambda row: row[0])
    root = ET.Element("i")
    root.extend(row[2] for row in events)
    ET.ElementTree(root).write(target / "弹幕.xml", encoding="utf-8", xml_declaration=True)
    timeline.save(sources, target / "时间映射.json")
    return [row[1] for row in events if row[1] is not None]
