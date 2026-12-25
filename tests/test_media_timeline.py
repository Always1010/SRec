from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

from processor.timeline import ReviewRequired, Timeline, process_danmaku


class TimelineTest(unittest.TestCase):
    def test_cut_across_files_with_danmaku_and_sc(self):
        timeline = Timeline([10000, 11000], [(6000, 10000), (10000, 15000)], 8000, 1000)
        self.assertEqual(timeline.duration, 14000)
        self.assertEqual(list(map(timeline.map_ms, [6999, 7000, 13999, 14000, 21000])),
                         [6999, None, None, 7000, None])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first, second = root / "1.flv", root / "2.flv"
            first.with_suffix(".xml").write_text(
                '<i><d p="6.5,1,25,255,0,0,0,0" user="甲">A &amp; B</d>'
                '<d p="7,1,25,0">剪去</d></i>')
            second.with_suffix(".xml").write_text(
                '<i><sc ts="5.2" time="30" price="30" user="乙">问题</sc>'
                '<gift ts="4.1" giftname="礼物"/><d p="4,4,25,16777215">继续</d></i>')
            messages = process_danmaku([first, second], root, timeline)
            self.assertEqual([m["time"] for m in messages], [6.5, 7, 8.2])
            self.assertEqual(messages[0]["text"], "A & B")
            self.assertEqual(messages[0]["color"], "#0000ff")
            self.assertTrue(messages[2]["sc"])
            xml = ET.parse(root / "弹幕.xml")
            self.assertEqual(xml.find("sc").get("ts"), "8.200")
            self.assertEqual(xml.find("sc").get("time"), "30")
            self.assertEqual(xml.find("gift").get("ts"), "7.100")
            self.assertEqual((root / "原始弹幕/0001.xml").read_bytes(),
                             first.with_suffix(".xml").read_bytes())

    def test_dangerous_cut_requires_review(self):
        with self.assertRaises(ReviewRequired):
            Timeline([50000], [(2000, 45000)], 8000, 1000)
        with self.assertRaises(ReviewRequired):
            Timeline([6000], [(0, 6000)], 8000, 1000)
