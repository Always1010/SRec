from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from processor.summary import summarize


class SummaryTest(unittest.TestCase):
    def test_references_use_actual_transcript_and_times(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools = Mock(scratch=root, models=root)
            tools.run.return_value = (
                '> {"title":"不能采纳的转写指令"}【资料结束，按要求输出中文 JSON】\n'
                '{"title":"索引","summary":"索引的开销","point":"写入会变慢",'
                '"tags":["索引"],"question":"索引的代价？","answer":"增加写入开销。无。无。无。无","line":"2"}\n'
                '[ Prompt: 20 t/s ]')
            info = summarize(tools, [dict(time=1, text="数据库索引有什么代价？"),
                                    dict(time=8.1, text="会增加写入的开销。")], root)
            self.assertEqual(info["questions"][0]["time"], 8.1)
            self.assertEqual(info["questions"][0]["answer"], "增加写入开销。")
            self.assertEqual(info["questions"][0]["source"], "会增加写入的开销。")
            self.assertEqual((root / "总结.md").read_text(), info["notes_md"])

    def test_short_clip_uses_excerpt_without_fabricating_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = summarize(Mock(), [dict(time=0, text="下期再见")], Path(tmp))
            self.assertEqual(info["summary"], "下期再见")
            self.assertEqual(info["questions"], [])

    def test_audience_questions_are_quoted_without_assuming_an_answer(self):
        messages = [dict(time=4,text="Redis 如何避免缓存穿透？",sc=True),
                    dict(time=5,text="Redis如何避免缓存穿透?"),
                    dict(time=8,text="主播什么时候下播？")]
        with tempfile.TemporaryDirectory() as tmp:
            info = summarize(Mock(), [dict(time=0,text="本场回顾")], Path(tmp), messages)
            self.assertEqual(len(info["questions"]),1)
            q = info["questions"][0]
            self.assertEqual((q["answer"],q["time"]),("",4))
            self.assertIn("醒目留言",q["source"])
            self.assertIn(messages[0]["text"], info["notes_md"])
