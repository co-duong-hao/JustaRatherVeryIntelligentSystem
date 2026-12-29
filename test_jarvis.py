import os
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

import assistant_tools as tools
import jarvis as j


class CommandTests(unittest.TestCase):
    def test_reminders(self):
        now = datetime(2026, 12, 26, 11, 20)
        for phrase, due in [
            ("họp sau 5 phút", "26 11:25"),
            ("sau hai mươi phút họp", "26 11:40"),
            ("họp lúc 15:30", "26 15:30"),
            ("họp lúc hai giờ rưỡi chiều", "26 14:30"),
            ("họp lúc 8 giờ sáng mai", "27 08:00"),
            ("họp 5 phút nữa", "26 11:25"),
            ("họp lúc 7h", "27 07:00"),
            ("họp lúc 8 giờ 30 phút", "27 08:30"),
        ]:
            with self.subTest(phrase=phrase):
                body, when = tools.parse_reminder(phrase, now)
                self.assertEqual((body, when.strftime("%d %H:%M")), ("họp", due))
        for phrase in [
            "họp",
            "họp sau 0 phút",
            "lúc 13:30",
            "họp lúc 29:00",
            "họp lúc 9h hôm nay",
        ]:
            self.assertIsNone(tools.parse_reminder(phrase, now))

    @patch("assistant_tools.subprocess.Popen")
    @patch("assistant_tools.webbrowser.open")
    def test_allowlist(self, browser, spawn):
        def run(s):
            return tools.command(s, None, None)

        run("Mở Notepad & calc.exe")
        run("Mở https://example.org")
        spawn.assert_not_called()
        browser.assert_not_called()
        run("Jarvis, mở YouTube.")
        browser.assert_called_once_with("https://www.youtube.com/")
        run("Mở Notepad")
        self.assertTrue(spawn.call_args.args[0][0].endswith("notepad.exe"))

    def test_parse_voice(self):
        self.assertIn(
            "It is",
            tools.command("Này Jarvis, bây giờ là mấy giờ rồi?", None, None),
        )
        data = []
        tools.command(
            "Jarvis ơi, ghi chú Mua cà phê.", lambda s, d: data.append((s, d)), None
        )
        self.assertEqual(data, [("Mua cà phê.", None)])
        self.assertIsNone(tools.command("Giải thích dữ liệu", None, None))
        for prefix in ["Nhất tôi", "Nhấp tôi", "Nhắc tôi"]:
            tools.command(
                prefix + " uống nước sau 20 phút",
                lambda s, d: data.append((s, d)),
                None,
            )
            self.assertEqual(data[-1][0], "uống nước")
            self.assertAlmostEqual(data[-1][1], time.time() + 1200, delta=3)


class ApiTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(j, "DB", Path(temp.name) / "test.db"))
        self.notify = self.enterContext(patch.object(j, "notify"))
        self.client = self.enterContext(
            TestClient(
                j.app, base_url="http://127.0.0.1:8765", headers={"X-Jarvis": "1"}
            )
        )

    def chat(self, text, session="A"):
        r = self.client.post("/api/chat", json={"session": session, "text": text})
        self.assertEqual(r.status_code, 200)
        return r.text

    def test_english(self):
        self.assertIn("It is", self.chat("Hey Jarvis, what time is it?"))
        self.assertIn("Note saved", self.chat("Take a note, buy tea"))
        self.assertIn("buy tea", self.chat("Read my notes"))
        self.assertIn(
            "I will remind you",
            self.chat("Remind me in five minutes to read chapter two."),
        )
        self.assertEqual(j.items()[1]["body"], "read chapter two")
        self.assertAlmostEqual(j.items()[1]["due"], time.time() + 300, delta=3)
        now = datetime(2026, 12, 26, 14)
        for phrase, expected in [
            ("to call mum tomorrow at 9 AM", datetime(2026, 12, 27, 9)),
            ("at 3 p.m. to call mum", datetime(2026, 12, 26, 15)),
            ("to call mum in twenty-five minutes", datetime(2026, 12, 26, 14, 25)),
        ]:
            self.assertEqual(
                tools.english_reminder(phrase, now), ("call mum", expected)
            )
        for invalid in (
            "call mum at 13 pm",
            "call mum at 9:65",
            "call mum in zero seconds",
            "at 4 PM",
        ):
            self.assertIsNone(tools.english_reminder(invalid, now))

    def test_origin(self):
        self.assertEqual(
            self.client.get(
                "/api/items", headers={"origin": "https://example.org"}
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/api/items", headers={"host": "example.org"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/api/items", headers={"X-Jarvis": "0"}).status_code, 403
        )
        self.assertEqual(self.client.get("/data/jarvis.sqlite").status_code, 404)

    def test_interrupt(self):
        path = "/api/voice/interrupt"
        self.assertEqual(self.client.post(path).status_code, 503)
        native = Mock()
        native.status.return_value = {"conversation": True, "phase": "speaking"}
        with patch.object(j, "native", native):
            blocked = self.client.post(path, headers={"origin": "https://example.org"})
            self.assertEqual(blocked.status_code, 403)
            native.interrupt.assert_not_called()
            response = self.client.post(path, json={})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json()["conversation"])
            native.interrupt.assert_called_once_with()
            native.end_conversation.assert_not_called()

    def test_history(self):
        self.assertIn("Note saved", self.chat("Ghi chú: Sách tiếng Việt"))
        self.assertIn("Sách tiếng Việt", self.chat("Xem ghi chú"))
        self.chat("Mấy giờ rồi?", "B")
        self.assertEqual(len(self.client.get("/api/history").json()), 2)
        self.assertEqual(len(self.client.get("/api/history/A").json()), 2)
        self.assertEqual(self.client.delete("/api/history/A").json()[0]["session"], "B")
        self.assertEqual(len(j.items()), 1)
        self.assertEqual(self.client.delete("/api/items/1").json(), [])

    def test_reminder(self):
        self.assertIn(
            "I will remind you", self.chat("Nhắc tôi uống nước sau hai mươi phút")
        )
        self.assertAlmostEqual(j.items()[0]["due"], time.time() + 1200, delta=3)
        j.save("đến hạn", int(time.time()) - 1)
        time.sleep(2.3)
        self.notify.assert_called_once_with("đến hạn")
        self.assertEqual(j.items()[0]["notified"], 1)

    def test_invalid(self):
        self.assertEqual(
            self.client.post("/api/items", json={"body": "abc", "due": 1}).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/chat", json={"session": "A", "text": " "}
            ).status_code,
            400,
        )

    def test_context(self):
        async def answer(messages, **kw):
            self.assertIn("trà sen", messages[0].content)
            self.assertEqual(messages[-1].content, "Tôi thích gì?")
            yield "Trà "
            yield "sen."

        with patch.object(j.engine, "stream", answer):
            self.chat("Ghi nhớ tôi thích trà sen")
            self.assertEqual(self.chat("Tôi thích gì?", "B"), "Trà sen.")
            self.assertEqual(j.turns("B")[0]["answer"], "Trà sen.")

    def test_spoken_overlap_uses_history_without_tools(self):
        async def answer(messages, **_kwargs):
            self.assertIn("live conversation", messages[0].content)
            self.assertEqual(messages[-2].content, "Mars is the fourth planet.")
            self.assertEqual(messages[-1].content, "How big is it?")
            yield "Its diameter is about 6,780 kilometres."

        j.query(
            "INSERT INTO turns(session,question,answer,created,kind) VALUES(?,?,?,?,?)",
            ("mars", "Tell me about Mars.", "Mars is the fourth planet.", 1, "chat"),
        )
        with (
            patch.object(j, "command") as command,
            patch.object(j.engine, "stream", answer),
        ):
            r = self.client.post(
                "/api/chat?spoken=true&chat_only=true",
                json={"session": "mars", "text": "How big is it?"},
            )
            self.assertIn("6,780", r.text)
            command.assert_not_called()
            self.assertEqual(len(j.turns("mars")), 2)

    @unittest.skipUnless(os.getenv("JARVIS_LIVE"), "optional local models")
    def test_real_model(self):
        self.assertEqual(self.client.get("/api/status").json()["mode"], "ready")
        result = self.chat("What is 21 plus 21? Reply with digits.")
        print("Qwen:", result)
        self.assertIn("42", result)

    @unittest.skipUnless(os.getenv("JARVIS_VOICE"), "optional local speech")
    def test_voice(self):
        raw = self.client.post(
            "/api/speak", json={"body": "Remind me to drink water in twenty minutes."}
        ).content
        self.assertTrue(raw.startswith(b"RIFF"))
        heard = self.client.post("/api/listen", content=raw).json()["text"]
        print("Whisper:", heard)
        self.assertIn("drink water", heard.lower())
        self.assertIn("I will remind you", self.chat(heard))
        self.assertEqual(j.turns("A")[0]["kind"], "command")
        self.assertEqual(len(j.items()), 1)
        self.assertIn("drink water", j.items()[0]["body"].lower())
        self.assertAlmostEqual(j.items()[0]["due"], time.time() + 1200, delta=3)


if __name__ == "__main__":
    unittest.main()
