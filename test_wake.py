"""Offline speech fixture. SAPI sends audio to RAM, never to the speakers."""

import asyncio
import io
import os
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, Mock, PropertyMock, patch

import numpy as np
from win32com.client import Dispatch

import desktop
import voice


def synth(phrase, voice=0):
    engine = Dispatch("SAPI.SpVoice")
    engine.Voice = engine.GetVoices().Item(voice)
    stream = Dispatch("SAPI.SpMemoryStream")
    fmt = Dispatch("SAPI.SpAudioFormat")
    fmt.Type = 18  # 16 kHz, 16 bit, mono
    stream.Format = fmt
    engine.AllowAudioOutputFormatChangesOnNextSet = False
    engine.AudioOutputStream = stream
    engine.Speak(phrase)
    return np.frombuffer(bytes(stream.GetData()), dtype=np.int16)


def frames(samples):
    samples = np.pad(samples, (16000, 16000))
    for i in range(0, len(samples) - 1279, 1280):
        yield samples[i : i + 1280]


class VoiceTests(unittest.TestCase):
    def test_playback_callback(self):
        import sounddevice as sd

        buf = io.BytesIO()
        samples = np.arange(7, dtype="<i2")
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, 22050, 0, "NONE", ""))
            wav.writeframes(samples.tobytes())
        with patch("sounddevice.OutputStream") as output:
            voice.reply_stream(buf.getvalue(), 2)
        args = output.call_args.kwargs
        self.assertEqual((args["device"], args["samplerate"]), (2, 22050))
        actual = np.full((8, 1), -1, dtype="<i2")
        args["callback"](actual[:4], 4, None, None)
        with self.assertRaises(sd.CallbackStop):
            args["callback"](actual[4:], 4, None, None)
        np.testing.assert_array_equal(actual[:, 0], [0, 1, 2, 3, 4, 5, 6, 0])

    @unittest.skipUnless(os.getenv("JARVIS_VOICE"), "optional wake model")
    def test_trigger(self):
        model = voice.detector()
        for i in [0, 1]:
            for phrase, expected in [
                ("Hey Jarvis", True),
                ("Hello there", False),
                ("Hey John", False),
            ]:
                with self.subTest(voice=i, phrase=phrase):
                    model.reset()
                    gate = voice.Trigger(model)
                    self.assertEqual(
                        any(gate.feed(x) for x in frames(synth(phrase, i))), expected
                    )

    def test_capture(self):
        silent = np.zeros(1280, dtype=np.int16)
        rec = voice.Capture(50)
        for _ in range(87):
            self.assertFalse(rec.feed(silent))
        self.assertTrue(rec.feed(silent))
        self.assertIsNone(rec.audio())
        rec = voice.Capture(50)
        for chunk in (
            [silent] * 5 + [silent + 1000] * 10 + [silent] * (voice.END_FRAMES - 1)
        ):
            self.assertFalse(rec.feed(chunk))
        self.assertTrue(rec.feed(silent))
        self.assertEqual(rec.audio().dtype, np.float32)

    def test_grid(self):
        screens = [(-1920, 0, 0, 1080), (0, -40, 1920, 1040)]
        self.assertEqual(desktop.cell(1, screens), (-1824, 90))
        self.assertEqual(desktop.cell(61, screens), (96, 50))
        for bad in (0, 121):
            with self.assertRaises(ValueError):
                desktop.cell(bad, screens)

    @patch("desktop.unlocked", return_value=True)
    @patch("desktop.guard")
    @patch("desktop.keys")
    def test_windows(self, keys, guard, _):
        d = desktop.Desktop()
        d.execute("Hey Jarvis, mở tab mới.", 42, None)
        keys.assert_called_once_with(17, "T")
        guard.assert_called_once_with(42)
        with (
            patch("desktop.confirm", return_value=False),
            patch("desktop.gui.GetWindowText", return_value="Test"),
        ):
            d.execute("Đóng cửa sổ", 42, None)
            d.execute("Nhấn Enter", 42, None)
            with patch("desktop.subprocess.Popen") as system:
                d.execute("Tắt máy", 42, None)
                system.assert_not_called()
        keys.assert_called_once()
        with patch("desktop.volume") as volume:
            d.execute("Âm lượng bốn mươi phần trăm.", 42, None)
            volume.assert_called_once_with("am luong 40%")
        with (
            patch("desktop.win32api.GetCursorPos", return_value=(300, 300)),
            patch("desktop.move") as move,
        ):
            d.execute("Di chuột sang phải hai mươi", 42, None)
            move.assert_called_once_with(320, 300)

    def test_locked_and_focus(self):
        with (
            patch("desktop.unlocked", return_value=False),
            patch("desktop.keys") as key,
        ):
            desktop.Desktop().execute("Mở tab mới", 1, None)
            key.assert_not_called()
        with patch("desktop.foreground", return_value=2), self.assertRaises(ValueError):
            desktop.guard(1)

    @patch("desktop.unlocked", return_value=True)
    @patch("desktop.guard")
    @patch("desktop.keys")
    def test_english(self, keys, guard, _):
        d = desktop.Desktop()
        d.execute("Open a new tab.", 42, None)
        keys.assert_called_once_with(17, "T")
        guard.assert_called_once_with(42)
        with patch("desktop.volume") as vol:
            d.execute("Set the volume to forty percent.", 42, None)
            vol.assert_called_once_with("am luong 40")
        with (
            patch("desktop.move") as move,
            patch("desktop.win32api.GetCursorPos", return_value=(10, 20)),
        ):
            d.execute("Move the mouse right twenty pixels.", 42, None)
            move.assert_called_once_with(30, 20)
        with (
            patch("desktop.confirm", return_value=False) as confirm,
            patch("desktop.gui.GetWindowText", return_value="Test"),
            patch("desktop.subprocess.Popen") as spawn,
        ):
            d.execute("Shut down the computer", 42, None)
            d.execute("Press Enter", 42, None)
            self.assertEqual(confirm.call_count, 2)
            spawn.assert_not_called()
            keys.assert_called_once()

    def test_level(self):
        self.assertEqual(desktop.level("giam am luong", 5), ("down", 0))
        self.assertEqual(desktop.level("tang am luong len 40%", 5), ("set", 40))
        with self.assertRaises(ValueError):
            desktop.level("am luong 150", 15)

    @patch("desktop.unlocked", return_value=True)
    @patch("desktop.os.startfile")
    def test_no_shell(self, start, _):
        with patch("desktop.subprocess.Popen") as spawn:
            for text in [
                "Mở cmd.exe /c dir",
                "Mở https://example.com",
                "Mở C:\\test.exe",
                "Mở Chrome & calc",
            ]:
                desktop.Desktop().execute(text, None, None)
            start.assert_not_called()
            spawn.assert_not_called()


class NativeFlowTests(unittest.IsolatedAsyncioTestCase):
    def service(self, transcribe, *, real_filter=False, realtime=False):
        self.enterContext(patch("voice.startup", return_value=False))
        self.enterContext(patch("voice.unlocked", return_value=True))
        self.focus = self.enterContext(
            patch("voice.foreground", side_effect=np.repeat([11, 22, 33, 44], 3))
        )
        self.enterContext(patch("voice.win32api.GetCursorPos", return_value=(0, 0)))
        self.play = self.enterContext(patch("voice.winsound.PlaySound"))
        if not real_filter:
            self.echo = self.enterContext(
                patch("conversation.PlaybackFilter")
            ).return_value
            self.echo.clean.side_effect = lambda block: block
            self.vad = self.enterContext(
                patch("conversation.speech_present", return_value=False)
            )
        self.output = self.enterContext(patch("voice.reply_stream"))
        self.speaker = self.output.return_value.__enter__.return_value
        self.speaker.active = False
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("voice.TIMEOUT_FILE", Path(temp) / "timeout.txt"))
        service = voice.NativeVoice(
            transcribe,
            AsyncMock(return_value="Of course."),
            Mock(return_value=b"wave"),
            Mock(),
        )
        service.enabled = True
        if not realtime:
            # Offline fixtures have no wall-clock gap between recorded turns.
            service.listen_while_thinking = Mock(return_value=None)
        service.desktop = Mock()
        service.desktop.execute.return_value = "Done."
        return service

    async def listen(self, service, blocks, model, *, overflow_at=None):
        with (
            patch("sounddevice.RawInputStream") as mic,
            patch("sounddevice.query_devices", return_value=[]),
            patch("pycaw.pycaw.AudioUtilities") as devices,
        ):
            devices.GetMicrophone.return_value.GetId.return_value = (
                devices.CreateDevice.return_value.id
            )
            source = iter(blocks)

            def read(size):
                block = next(source, None)
                if block is None:
                    raise AssertionError("Audio exhausted before conversation ended")
                return block.tobytes(), service.beats == overflow_at

            mic.return_value.__enter__.return_value.read.side_effect = read
            await asyncio.to_thread(service.listen, model, 0)

    async def test_immediate_speech_with_short_gap(self):
        quiet = np.zeros(1280, np.int16)
        loud = quiet + 1000
        # First block is pre-trigger. A brief gap in the first word must not
        # prompt a tone, erase that word, or change the target of the action.
        blocks = [quiet + 100, quiet, loud, loud, quiet, loud] + [
            quiet
        ] * voice.END_FRAMES
        service = self.service(Mock(side_effect=["Hey, Jarvis, new tab.", "Goodbye."]))
        self.focus.side_effect = [11, 22, 22, 33, 33, 33]
        model = Mock()
        model.predict.return_value = {"hey": 0.99}
        await self.listen(
            service, blocks + [quiet] * 3 + [loud] * 5 + [quiet] * 12, model
        )
        first = service.transcribe.call_args_list[0].args[0]
        np.testing.assert_array_equal(first, np.concatenate(blocks[1:]) / 32768)
        self.assertEqual(
            service.desktop.execute.call_args.args, ("new tab.", 11, (0, 0))
        )
        self.assertEqual(service.triggers, 1)
        self.output.assert_called_once_with(b"wave", None)
        self.play.assert_not_called()
        self.assertIsNone(service.session)

    async def test_audio_gap_discards_command(self):
        service = self.service(Mock())
        model = Mock()
        model.predict.return_value = {"hey": 0.99}
        loud = np.full(1280, 2000, np.int16)
        await self.listen(service, [loud] * 12, model, overflow_at=6)
        service.transcribe.assert_not_called()
        service.desktop.execute.assert_not_called()

    async def test_end_while_confirming(self):
        service = self.service(Mock(return_value="Press Enter."))
        service.desktop = desktop.Desktop()
        service.session = "active"

        def confirm_and_end(_):
            service.end_conversation()
            return True

        with (
            patch("desktop.unlocked", return_value=True),
            patch("desktop.guard"),
            patch("desktop.gui.GetWindowText", return_value="Test"),
            patch("desktop.confirm", side_effect=confirm_and_end) as dialog,
            patch("desktop.keys") as keys,
        ):
            service.handle(None, 0, 11, (0, 0))
            dialog.assert_called_once()
            keys.assert_not_called()
            self.play.assert_not_called()

    async def test_one_wake(self):
        service = self.service(
            Mock(
                side_effect=[
                    "Tell me about Mars",
                    "New tab",
                    "How big is it?",
                    "Go to sleep.",
                ]
            )
        )
        service.desktop.execute.side_effect = [None, "Done.", None]
        service.set_timeout(0)
        self.assertEqual(voice.NativeVoice(None, None, None, None).timeout, 0)
        model = Mock()
        model.predict.return_value = {"hey": 0.99}
        quiet = np.zeros(1280, np.int16)
        await self.listen(
            service,
            [quiet] * 2 + ([quiet] * 800 + [quiet + 1000] * 6 + [quiet] * 12) * 4,
            model,
        )
        self.assertEqual(model.predict.call_count, 2)
        self.assertEqual(service.triggers, 1)
        self.assertEqual(self.output.call_count, 3)
        self.play.assert_called_once()
        sessions = [c.args[1] for c in service.reply.await_args_list]
        self.assertEqual(len(sessions), 2)
        self.assertTrue(sessions[0])
        self.assertEqual(sessions[0], sessions[1])
        self.assertEqual(
            [c.args[1] for c in service.desktop.execute.call_args_list], [11, 22, 33]
        )
        self.assertTrue(service.enabled)
        self.assertIsNone(service.session)
        self.assertEqual(service.phase, "idle")

    async def test_interrupt_keeps_context_and_discards_echo(self):
        service = self.service(
            Mock(side_effect=["Tell me about Mars", "How big is it?", "Go to sleep"])
        )
        service.desktop.execute.return_value = None
        service.reply.return_value = "Mars is the fourth planet."
        self.vad.return_value = True
        self.speaker.active = True
        self.speaker.abort.side_effect = lambda: setattr(self.speaker, "active", False)
        model = Mock()
        model.predict.return_value = {"hey": 0.96}
        quiet = np.zeros(voice.BLOCK, np.int16)
        question = [quiet + 900] * 6 + [quiet] * 12
        # The second question starts over a loud echo, with no new wake word.
        overlap = [quiet + 6200] * 8
        self.echo.clean.side_effect = lambda block: quiet if block[0] == 6200 else block
        await self.listen(
            service,
            [quiet] * 2 + question + overlap + question + question,
            model,
        )
        self.speaker.abort.assert_called_once()
        self.assertEqual(model.predict.call_count, 2)
        self.assertEqual(service.triggers, 1)
        self.assertEqual(service.transcribe.call_count, 3)
        service.desktop.execute.assert_called_once()
        self.assertEqual(self.output.call_count, 2)
        self.play.assert_not_called()
        self.assertTrue(service.reply.await_args.kwargs["chat_only"])
        self.assertEqual(service.reply.await_args.args[0], "How big is it?")
        for call in service.transcribe.call_args_list:
            self.assertLessEqual(call.args[0].max(), 900 / 32768)
        sessions = [c.args[1] for c in service.reply.await_args_list]
        self.assertEqual(len(sessions), 2)
        self.assertTrue(sessions[0])
        self.assertEqual(*sessions)
        self.assertIsNone(service.session)

    async def test_overlap_never_dispatches_actions(self):
        service = self.service(
            Mock(side_effect=["Open Chrome", "Stop.", "I can open Chrome."])
        )
        service.session = "chat"
        self.assertEqual(service.handle(None, 0, None, None, overlap=True), b"wave")
        self.assertIn("repeat", service.synthesize.call_args.args[0])
        self.assertIsNone(service.handle(None, 0, None, None, overlap=True))
        service.last_spoken = "Certainly, I can open Chrome."
        self.assertIsNone(service.handle(None, 0, None, None, overlap=True))
        self.assertEqual(service.session, "chat")
        service.desktop.execute.assert_not_called()
        service.reply.assert_not_called()

    async def test_keep_listening_is_session_only(self):
        service = self.service(
            Mock(side_effect=["Keep listening.", "What day is it?", "Goodbye"])
        )
        quiet = np.zeros(voice.BLOCK, np.int16)
        question = [quiet + 900] * 6 + [quiet] * 12
        model = Mock()
        model.predict.return_value = {"hey": 0.99}
        with patch("voice.time") as clock:
            clock.monotonic.side_effect = iter(range(6000))
            await self.listen(
                service,
                [quiet] * 2 + question + [quiet] * 1000 + question + question,
                model,
            )
        self.assertEqual(service.triggers, 1)
        self.assertEqual(service.transcribe.call_count, 3)
        self.assertEqual(service.status()["timeout"], 60)
        self.assertFalse(service.status()["keepListening"])
        self.assertIsNone(service.session)

    async def test_external_stop_and_end_during_playback(self):
        service = self.service(Mock())
        devices = MagicMock()
        devices.changed.return_value = False
        self.speaker.active = True
        mic = devices.open_mic.return_value.__enter__.return_value
        for action, expected in [
            (service.interrupt, "active"),
            (service.end_conversation, None),
        ]:
            service.session = "active"
            service.phase = "speaking"
            service.skip_reply.clear()
            self.speaker.reset_mock()

            def read(_count, stop=action):
                stop()
                return bytes(voice.BLOCK * 2), False

            mic.read.side_effect = read
            service.play_reply(b"wave", 0, devices, 140)
            self.speaker.abort.assert_called_once()
            self.assertEqual(service.session, expected)
            service.transcribe.assert_not_called()
            service.desktop.execute.assert_not_called()

    async def test_speech_while_thinking(self):
        # Hold the first transcription until the monitor has captured a follow-up.
        got_more = threading.Event()
        count = 0

        def transcribe(samples):
            nonlocal count
            count += 1
            if count == 1:
                self.assertTrue(got_more.wait(3))
                return "Tell me about Mars"
            self.assertAlmostEqual(float(samples.max()), 900 / 32768)
            return "Just its diameter"

        service = self.service(transcribe, realtime=True)
        service.session = "active"
        service.desktop.execute.return_value = None
        service.reply.side_effect = ["The long answer", "The short answer"]
        self.vad.return_value = True
        devices = MagicMock()
        devices.changed.return_value = False
        stream = devices.open_mic.return_value.__enter__.return_value
        quiet = np.zeros(voice.BLOCK, np.int16)
        blocks = iter([quiet + 900] * 6 + [quiet] * voice.END_FRAMES)

        def read(_):
            block = next(blocks)
            got_more.set()
            return block.tobytes(), False

        stream.read.side_effect = read
        with patch.object(service, "play_reply", return_value=None) as play:
            await asyncio.to_thread(
                service.converse, quiet, 0, devices, 140, 11, (0, 0)
            )
        self.assertEqual(service.reply.await_count, 2)
        self.assertEqual(service.reply.await_args.args, ("Just its diameter", "active"))
        self.assertTrue(service.reply.await_args.kwargs["chat_only"])
        service.desktop.execute.assert_called_once()
        play.assert_called_once()
        self.assertEqual(service.last_spoken, "The short answer")

    async def test_no_quiet_gap_ends_session(self):
        service = self.service(Mock())
        service.session = "active"
        devices = MagicMock()
        mic = devices.open_mic.return_value.__enter__.return_value
        mic.read.return_value = (np.full(voice.BLOCK, 1200, np.int16).tobytes(), False)
        service.play_reply(b"wave", 0, devices, 140)
        self.assertIsNone(service.session)
        service.transcribe.assert_not_called()

    async def test_lock_stops_playback(self):
        service = self.service(Mock())
        service.session = "active"
        service.phase = "speaking"
        self.speaker.active = True
        devices = MagicMock()
        mic = devices.open_mic.return_value.__enter__.return_value
        mic.read.return_value = (bytes(voice.BLOCK * 2), False)
        with patch("voice.unlocked", side_effect=[True, True, True, False, False]):
            service.play_reply(b"wave", 0, devices, 140)
        self.speaker.abort.assert_called_once()
        mic.read.assert_called_once()
        self.play.assert_not_called()
        service.transcribe.assert_not_called()

    async def test_interrupt_is_scoped_to_current_reply(self):
        service = self.service(Mock())
        service.session = "active"
        service.phase = "followup"
        service.interrupt()
        self.assertFalse(service.skip_reply.is_set())
        service.phase = "speaking"
        service.interrupt()
        devices = MagicMock()
        service.play_reply(b"wave", 0, devices, 140)
        self.output.assert_not_called()
        devices.open_mic.assert_not_called()
        self.assertEqual(service.session, "active")

    @unittest.skipUnless(os.getenv("JARVIS_VOICE"), "optional voice overlap")
    async def test_live_playback_overlap(self):
        from faster_whisper.audio import decode_audio

        import jarvis

        service = self.service(Mock(), real_filter=True)
        service.session = "active"
        devices = MagicMock()
        devices.changed.return_value = False
        mic = devices.open_mic.return_value.__enter__.return_value
        audio = jarvis.speak(
            jarvis.Item(
                body="A new tab is open, sir. What else can I do for you today?"
            )
        ).body
        speech = decode_audio(io.BytesIO(audio))
        for interrupt in (False, True):
            with self.subTest(interrupt=interrupt):
                # Non-aligned speaker delay, a quieter reflection and ambient noise.
                echo = np.pad(speech * 0.12, (2137, 16000))
                echo[173:] += 0.45 * echo[:-173]
                echo += np.random.default_rng(4).normal(0, 0.0008, len(echo))
                if interrupt:
                    user = synth("How big is it?") / 32768
                    echo[9000 : 9000 + len(user)] += user
                samples = (np.clip(echo, -1, 1) * 32767).astype(np.int16)
                blocks = [
                    samples[i : i + voice.BLOCK]
                    for i in range(0, len(samples) - voice.BLOCK, voice.BLOCK)
                ]
                mic.read.side_effect = [(b.tobytes(), False) for b in blocks]
                self.speaker.reset_mock()
                # The final twelve frames are silence after speaker shutdown.
                active = [True] * (len(blocks) - 12) + [False]
                with patch.object(
                    type(self.speaker),
                    "active",
                    new_callable=PropertyMock,
                    create=True,
                    side_effect=active,
                ):
                    question = service.play_reply(audio, 0, devices, 140)
                if interrupt:
                    self.assertIsNotNone(question)
                    heard = jarvis.transcribe(question)
                    print("Overlapping question:", heard)
                    self.assertEqual(voice.words(heard), "how big is it")
                else:
                    self.assertIsNone(question)
                self.assertEqual(self.speaker.abort.called, interrupt)
                self.assertEqual(service.session, "active")
                service.transcribe.assert_not_called()
                service.desktop.execute.assert_not_called()

    async def test_idle_timeout(self):
        service = self.service(Mock())
        self.assertEqual(service.timeout, 60)
        model = Mock()
        model.predict.return_value = {"hey": 0.99}
        with patch("voice.time") as clock:
            clock.monotonic.side_effect = iter(range(300))
            await self.listen(service, [np.zeros(1280, np.int16)] * 100, model)
        self.assertEqual(service.triggers, 1)
        self.assertIsNone(service.session)
        service.transcribe.assert_not_called()

    @unittest.skipUnless(os.getenv("JARVIS_VOICE"), "optional voice chain")
    async def test_live_immediate_command(self):
        import jarvis

        service = self.service(jarvis.transcribe)
        audio = list(frames(synth("Hey Jarvis what time is it?")))
        audio.extend(frames(synth("Go to sleep.")))
        await self.listen(service, audio, voice.detector())
        self.assertEqual(service.triggers, 1)
        command = service.desktop.execute.call_args.args[0]
        self.assertEqual(command.lower().rstrip(".!?"), "what time is it")
        self.output.assert_called_once_with(b"wave", None)
        self.play.assert_not_called()
        self.assertIsNone(service.session)

    @unittest.skipUnless(os.getenv("JARVIS_VOICE"), "optional voice chain")
    async def test_live_chain(self):
        import jarvis

        service = self.service(jarvis.transcribe)
        audio = []
        for text in [
            "Hey Jarvis",
            "Open a new tab.",
            "Switch windows.",
            "Go to sleep.",
        ]:
            audio.extend(frames(synth(text)))
        await self.listen(service, audio, voice.detector())
        calls = [
            c.args[0].lower().rstrip(".!?,")
            for c in service.desktop.execute.call_args_list
        ]
        print("Voice chain:", calls)
        self.assertEqual(service.triggers, 1)
        self.assertEqual(self.output.call_count, 2)
        self.play.assert_called_once()
        self.assertEqual(calls, ["open a new tab", "switch windows"])
        self.assertIsNone(service.session)

    async def test_command(self):
        with (
            patch("voice.startup", return_value=False),
            patch("voice.unlocked", return_value=True),
        ):
            fake = voice.NativeVoice(
                lambda x: "Chuyển tab", Mock(), Mock(return_value=b"wave"), Mock()
            )
            fake.enabled = True
            with (
                patch("desktop.unlocked", return_value=True),
                patch("desktop.guard"),
                patch("desktop.keys") as keys,
            ):
                self.assertEqual(fake.handle(None, 0, 42, None), b"wave")
                keys.assert_called_once_with(17, 9)
                fake.reply.assert_not_called()
                fake.synthesize.assert_called_once()
                fake.enabled = False
                self.assertIsNone(fake.handle(None, 0, 42, None))
                keys.assert_called_once()


if __name__ == "__main__":
    unittest.main()
