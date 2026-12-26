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

    def test_nontechnical_answers_require_a_matching_transcript_excerpt(self):
        segments = [dict(time=1, text="水彩画里怎样避免颜色混在一起？"),
                    dict(time=8, text="等底色干透，"), dict(time=10, text="再画下一层。")]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools = Mock(scratch=root, models=root)
            response = ('{"title":"水彩叠色","summary":"分层上色","point":"等底色干透",'
                        '"tags":["水彩"],"question":"如何避免混色？","answer":"%s","line":"2"}')
            tools.run.return_value = response % "等底色干透，再画下一层。"
            info = summarize(tools, segments, root)
            self.assertEqual(info["questions"], [
                dict(time=8, question="如何避免混色？", answer="等底色干透，再画下一层。",
                     source="等底色干透， 再画下一层。")])
            self.assertIn("## 问答", info["notes_md"])
            tools.run.return_value = response % "先用吹风机吹干。"
            info = summarize(tools, segments, root)
            self.assertEqual(info["questions"], [])
            self.assertNotIn("吹风机", info["notes_md"])

    def test_short_clip_uses_excerpt_without_fabricating_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = summarize(Mock(), [dict(time=0, text="下期再见")], Path(tmp))
            self.assertEqual(info["summary"], "下期再见")
            self.assertEqual(info["questions"], [])

    def test_audience_questions_are_quoted_without_assuming_an_answer(self):
        messages = [dict(time=4, text="Redis 如何避免缓存穿透？", sc=True),
                    dict(time=5, text="Redis如何避免缓存穿透?"),
                    dict(time=6, text="面团要醒多久"),
                    dict(time=7, text="面试时怎么介绍自己？"),
                    dict(time=8, text="主播什么时候下播？"),
                    dict(time=9, text="大家能听到声音吗？"),
                    dict(time=10, text="哈哈哈哈哈哈？"),
                    dict(time=11, text="今天的面包真好吃")]
        with tempfile.TemporaryDirectory() as tmp:
            info = summarize(Mock(), [dict(time=0, text="本场回顾")], Path(tmp), messages)
            self.assertEqual([(q["time"], q["question"], q["answer"]) for q in info["questions"]],
                             [(4, messages[0]["text"], ""), (6, "面团要醒多久", ""),
                              (7, "面试时怎么介绍自己？", "")])
            self.assertIn("醒目留言", info["questions"][0]["source"])
            self.assertIn("弹幕", info["questions"][1]["source"])
            self.assertIn(messages[0]["text"], info["notes_md"])
            self.assertIn("醒目留言", info["notes_md"])
