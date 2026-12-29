"""Local, visible Windows tray assistant. Only post-wake audio goes to Whisper."""

import asyncio
import ctypes
import io
import logging
import re
import threading
import time
import uuid
import wave
import webbrowser
import winsound
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pythoncom
import win32api

from assistant_tools import fold
from conversation import BLOCK, RATE, SpeechMonitor
from desktop import (
    CLICKS,
    DIALOG_KEYS,
    SHORTCUTS,
    WINDOWS,
    Desktop,
    english_action,
    foreground,
    unlocked,
)
from startup import startup

ROOT = Path(__file__).resolve().parent
ENABLED = ROOT / "data/wake.enabled"
TIMEOUT_FILE = ROOT / "data/conversation-timeout.txt"
TIMEOUTS = (30, 60, 120, 300, 0)
MODELS = ROOT / "models/wake"
URL = "http://127.0.0.1:8765/"
logger = logging.getLogger(__name__)
LABELS = {
    "starting": "Starting microphone",
    "idle": "Waiting for Hey Jarvis",
    "followup": "Ready for your next request",
    "listening": "Listening",
    "decode": "Transcribing",
    "working": "Working",
    "speaking": "Speaking",
    "paused": "Background microphone off",
    "locked": "Screen locked",
    "error": "Check microphone permissions",
    "web": "Browser audio in use",
}
SPEECH_FRAMES = 3
END_FRAMES = 9  # 720 ms of silence between sentences


def sounds_like_action(key):
    """Give the user a useful retry prompt for overlapping commands."""
    key = key.removeprefix("please ")
    return (
        any(key in commands for commands in (CLICKS, DIALOG_KEYS, SHORTCUTS, WINDOWS))
        or english_action(key) != key
        or re.match(
            r"^(?:open|launch|start|type|dictate|remind me|set a reminder|"
            r"take a note|save a note|remember|search|weather|keep listening)\b",
            key,
        )
    )


def words(text):
    return " ".join(re.findall(r"\w+", fold(text)))


def detector():
    from openwakeword.model import Model

    return Model(
        wakeword_models=[str(MODELS / "hey_jarvis_v0.1.onnx")],
        melspec_model_path=str(MODELS / "melspectrogram.onnx"),
        embedding_model_path=str(MODELS / "embedding_model.onnx"),
        inference_framework="onnx",
        ncpu=1,
    )


class Trigger:
    def __init__(self, model):
        self.model = model
        self.streak = 0

    def feed(self, block):
        score = max(self.model.predict(block).values())
        self.streak = self.streak + 1 if score >= 0.72 else 0
        return self.streak == 2


def cue():
    # Brief non-musical acknowledgement, played at the current system volume.
    with io.BytesIO() as buf:
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", ""))
            t = np.arange(1280) / RATE
            wav.writeframes(
                (np.hanning(1280) * 4500 * np.sin(2 * np.pi * 790 * t))
                .astype("<i2")
                .tobytes()
            )
        winsound.PlaySound(buf.getvalue(), winsound.SND_MEMORY)


def rms(block):
    return float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))


class AudioDevices:
    """Use the Windows default sound mappers for both sides of a conversation."""

    def __init__(self):
        import sounddevice as sd
        from pycaw.pycaw import AudioUtilities

        self.mic = AudioUtilities.CreateDevice(AudioUtilities.GetMicrophone())
        self.input = self.output = None
        for index, device in enumerate(sd.query_devices()):
            if device["name"].startswith("Microsoft Sound Mapper"):
                if device["max_input_channels"]:
                    self.input = index
                if device["max_output_channels"]:
                    self.output = index

    def changed(self):
        from pycaw.pycaw import AudioUtilities

        return AudioUtilities.GetMicrophone().GetId() != self.mic.id

    def open_mic(self):
        import sounddevice as sd

        return sd.RawInputStream(
            device=self.input,
            samplerate=RATE,
            channels=1,
            blocksize=BLOCK,
            dtype="int16",
        )


def reply_stream(audio, device):
    """Stream Piper's mono PCM at its original rate, with abortable playback."""
    import sounddevice as sd

    with wave.open(io.BytesIO(audio), "rb") as wav:
        if wav.getsampwidth() != 2 or wav.getnchannels() != 1:
            raise ValueError("Expected mono 16-bit speech")
        rate = wav.getframerate()
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    offset = 0

    def write(out, frames, _time, _status):
        nonlocal offset
        part = samples[offset : offset + frames]
        out[: len(part), 0] = part
        offset += len(part)
        if offset >= len(samples):
            out[len(part) :] = 0
            raise sd.CallbackStop

    return sd.OutputStream(
        device=device, samplerate=rate, channels=1, dtype="int16", callback=write
    )


class Capture:
    """Keep only a short pre-roll while waiting, then up to 22 seconds of speech."""

    def __init__(self, floor, *, wait=7):
        self.threshold = min(1200, max(140, floor * 2.6))
        self.wait = wait
        self.elapsed = 0
        self.recent = deque(maxlen=7)
        self.blocks = []
        self.quiet = 0

    def feed(self, block):
        self.elapsed += 1
        loud = rms(block) > self.threshold
        self.quiet = 0 if loud else self.quiet + 1
        if not self.blocks:
            self.recent.append((block, loud))
            if sum(active for _, active in self.recent) < SPEECH_FRAMES:
                return bool(self.wait and self.elapsed * BLOCK >= self.wait * RATE)
            self.blocks = [x for x, _ in self.recent]
        else:
            self.blocks.append(block)
        return len(self.blocks) >= 275 or self.quiet >= END_FRAMES

    def audio(self):
        if not self.blocks:
            return None
        return np.concatenate(self.blocks).astype(np.float32) / 32768


class NativeVoice:
    def __init__(self, transcribe, reply, synthesize, quit_app):
        self.transcribe = transcribe
        self.reply = reply
        self.synthesize = synthesize
        self.quit_app = quit_app
        self.desktop = Desktop()
        self.enabled = ENABLED.exists()
        self.autostart = startup()
        self.phase = "starting" if self.enabled else "paused"
        self.icon = None
        self.closed = threading.Event()
        self.skip_reply = threading.Event()
        self.revision = 0
        self.web_until = 0
        self.session = None
        self.keep_listening = False
        self.last_spoken = ""
        try:
            seconds = int(TIMEOUT_FILE.read_text())
        except (OSError, ValueError):
            seconds = 60
        self.timeout = seconds if seconds in TIMEOUTS else 60
        self.beats = 0
        self.triggers = 0
        self.mic = ""
        self.loop = asyncio.get_running_loop()

    def status(self):
        return {
            "enabled": self.enabled,
            "phase": self.phase,
            "label": LABELS[self.phase],
            "startup": self.autostart,
            "mic": self.mic,
            "blocks": self.beats,
            "activations": self.triggers,
            "conversation": self.session is not None,
            "keepListening": self.keep_listening,
            "timeout": self.timeout,
        }

    def set_timeout(self, seconds):
        if seconds not in TIMEOUTS:
            raise ValueError("Invalid conversation timeout")
        TIMEOUT_FILE.write_text(str(seconds))
        self.timeout = seconds
        self.keep_listening = False

    def end_conversation(self):
        if self.session is not None:
            self.session = None
            self.keep_listening = False
            self.last_spoken = ""
            self.revision += 1
            self.desktop.hide()
            self.change("idle" if self.enabled else "paused")

    def interrupt(self):
        if self.session is not None and self.phase == "speaking":
            self.skip_reply.set()

    def change(self, phase):
        if phase == self.phase:
            return
        self.phase = phase
        if self.icon:
            try:
                self.icon.title = "J.A.R.V.I.S. • " + LABELS[phase]
                self.icon.icon = badge(phase)
                self.icon.update_menu()
            except Exception:
                logger.exception("Tray refresh")

    def toggle(self, value):
        if value:
            ENABLED.touch()
        else:
            ENABLED.unlink(missing_ok=True)
        self.enabled = value
        self.session = None
        self.keep_listening = False
        self.last_spoken = ""
        self.revision += 1
        self.change("starting" if value else "paused")
        if not value:
            self.desktop.hide()

    def reserve_web(self):
        self.end_conversation()
        self.web_until = time.monotonic() + 4

    def start(self):
        threading.Thread(target=self.tray, daemon=True, name="jarvis-tray").start()
        threading.Thread(target=self.run, daemon=True, name="hey-jarvis").start()

    def stop(self):
        self.closed.set()
        self.desktop.hide()
        if self.icon:
            self.icon.stop()

    def tray(self):
        import pystray

        def switch_boot():
            try:
                self.autostart = startup(not self.autostart)
            except OSError:
                logger.exception("Startup shortcut")

        def exit_app():
            self.closed.set()
            self.loop.call_soon_threadsafe(self.quit_app)

        open_web = lambda: webbrowser.open(URL)
        item = pystray.MenuItem
        menu = pystray.Menu(
            item("Open J.A.R.V.I.S.", open_web, default=True),
            item(lambda _: LABELS[self.phase], None, enabled=False),
            item(
                "Stop speaking",
                self.interrupt,
                enabled=lambda _: self.phase == "speaking",
            ),
            item(
                "End conversation",
                lambda: self.end_conversation(),
                enabled=lambda _: self.session is not None,
            ),
            item(
                "Listen for Hey Jarvis",
                lambda: self.toggle(not self.enabled),
                checked=lambda _: self.enabled,
            ),
            item("Start at sign-in", switch_boot, checked=lambda _: self.autostart),
            item("Quit J.A.R.V.I.S.", exit_app),
        )
        self.icon = pystray.Icon(
            "JarvisVoice",
            badge(self.phase),
            "J.A.R.V.I.S. • " + LABELS[self.phase],
            menu,
        )
        self.icon.run()

    def available(self, rev):
        return (
            self.enabled
            and rev == self.revision
            and not self.closed.is_set()
            and unlocked()
            and time.monotonic() >= self.web_until
        )

    def run(self):
        pythoncom.CoInitialize()
        dpi = ctypes.windll.user32.SetThreadDpiAwarenessContext
        dpi.argtypes = [ctypes.c_void_p]
        dpi.restype = ctypes.c_void_p
        dpi(-4)
        model = None
        try:
            while not self.closed.is_set():
                rev = self.revision
                if not self.available(rev):
                    self.change(
                        "paused"
                        if not self.enabled
                        else "locked"
                        if not unlocked()
                        else "web"
                    )
                    self.closed.wait(0.4)
                    continue
                try:
                    if model is None:
                        model = detector()
                    else:
                        model.reset()
                    try:
                        self.listen(model, rev)
                    finally:
                        self.end_conversation()
                except Exception as exc:  # noqa: BLE001 - recover from driver and inference errors
                    # Do not include recorded audio, dictated text or transcripts in logs.
                    logger.warning("Voice loop failed: %s", type(exc).__name__)
                    self.change("error")
                    self.closed.wait(5)
        finally:
            pythoncom.CoUninitialize()

    def finish_interruption(self, stream, monitor, rev, devices):
        """Continue the same microphone stream without losing the user's first words."""
        self.change("listening")
        blocks = list(monitor.recent)
        quiet = 0
        while self.available(rev) and len(blocks) < 275:
            data, overflow = stream.read(BLOCK)
            self.beats += 1
            if overflow or (self.beats % 65 == 0 and devices.changed()):
                self.end_conversation()
                return None
            block = np.frombuffer(bytes(data), dtype="<i2")
            if monitor.echo is not None:
                block = monitor.echo.clean(block)
            blocks.append(block)
            quiet = quiet + 1 if rms(block) <= monitor.threshold else 0
            if quiet >= END_FRAMES:
                break
        if self.available(rev) and not devices.changed():
            return np.concatenate(blocks).astype(np.float32) / 32768
        return None

    def listen_while_thinking(self, done, rev, devices, threshold):
        """Allow an extra sentence during recognition, generation or synthesis."""
        # Fast local responses need no additional microphone stream.
        if done.wait(0.10) or not self.available(rev):
            return None
        pythoncom.CoInitialize()
        try:
            monitor = SpeechMonitor(threshold)
            with devices.open_mic() as stream:
                # Finish a started syllable even when the reply becomes ready.
                grace = 4
                while self.available(rev):
                    if done.is_set():
                        if not grace or not any(monitor.loud):
                            break
                        grace -= 1
                    data, overflow = stream.read(BLOCK)
                    self.beats += 1
                    if overflow or (self.beats % 65 == 0 and devices.changed()):
                        self.end_conversation()
                        return None
                    if monitor.feed(np.frombuffer(bytes(data), dtype="<i2")):
                        if self.available(rev):
                            return self.finish_interruption(
                                stream, monitor, rev, devices
                            )
                        return None
        finally:
            pythoncom.CoUninitialize()
        return None

    def converse(self, samples, rev, devices, threshold, hwnd, pos):
        # Keep desktop actions on the original COM thread. Only the microphone
        # monitor runs concurrently, and it can never dispatch a command.
        overlapping = False
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="follow-up") as pool:
            while self.available(rev):
                done = threading.Event()
                pending = pool.submit(
                    self.listen_while_thinking, done, rev, devices, threshold
                )
                try:
                    audio = self.handle(samples, rev, hwnd, pos, overlap=overlapping)
                finally:
                    done.set()
                question = pending.result()
                if not self.available(rev):
                    return False
                if question is None:
                    if not audio:
                        return overlapping
                    self.skip_reply.clear()
                    self.change("speaking")
                    question = self.play_reply(audio, rev, devices, threshold)
                    if question is None:
                        return True
                else:
                    # This answer was never played. It is not a potential echo.
                    self.last_spoken = ""
                samples, overlapping = question, True
        return False

    def play_reply(self, audio, rev, devices, threshold):
        """Listen for an ordinary spoken interruption and return only the new turn."""
        if self.skip_reply.is_set() or not self.available(rev):
            return None
        monitor = SpeechMonitor(threshold, audio)
        with devices.open_mic() as stream:
            if self.skip_reply.is_set() or not self.available(rev):
                return None
            with reply_stream(audio, devices.output) as speaker:
                while speaker.active:
                    if not self.available(rev) or self.skip_reply.is_set():
                        speaker.abort()
                        break
                    data, overflow = stream.read(BLOCK)
                    self.beats += 1
                    if overflow or (self.beats % 65 == 0 and devices.changed()):
                        speaker.abort()
                        self.end_conversation()
                        return None
                    if monitor.feed(np.frombuffer(bytes(data), dtype="<i2")):
                        speaker.abort()
                        if not self.skip_reply.is_set() and self.available(rev):
                            return self.finish_interruption(
                                stream, monitor, rev, devices
                            )
                        return None

            # Continue detecting speech across the speaker's last frame. This
            # avoids swallowing a fast follow-up during the room echo tail.
            quiet = 0
            for _ in range(25):
                if not self.available(rev):
                    return None
                data, overflow = stream.read(BLOCK)
                self.beats += 1
                if overflow:
                    self.end_conversation()
                    return None
                block = np.frombuffer(bytes(data), dtype="<i2")
                if monitor.feed(block) and not self.skip_reply.is_set():
                    return self.finish_interruption(stream, monitor, rev, devices)
                quiet = quiet + 1 if rms(block) <= threshold else 0
                if quiet >= 3:
                    break
            else:
                self.end_conversation()
                return
            if devices.changed():
                self.end_conversation()

    def listen(self, model, rev):
        gate = Trigger(model)
        noise = deque([50.0], maxlen=40)
        devices = AudioDevices()
        waiting_since = None
        while self.available(rev):
            with devices.open_mic() as stream:
                self.mic = devices.mic.FriendlyName
                capture = None
                cue_pending = False
                targets = deque(maxlen=SPEECH_FRAMES)
                if self.session is not None:
                    capture = Capture(float(np.percentile(noise, 25)), wait=0)
                    if waiting_since is None:
                        waiting_since = time.monotonic()
                    self.change("followup")
                else:
                    self.change("idle")
                while self.available(rev):
                    data, overflow = stream.read(BLOCK)
                    if overflow:
                        # Never run an incomplete command after a gap in the input.
                        logger.warning(
                            "Microphone input overflow. Resetting wake detector."
                        )
                        return
                    self.beats += 1
                    if self.beats % 65 == 0 and devices.changed():
                        return
                    block = np.frombuffer(bytes(data), dtype="<i2")
                    if capture is None:
                        if not gate.feed(block):
                            noise.append(rms(block))
                            continue
                        if not self.available(rev):
                            return
                        self.triggers += 1
                        self.session = uuid.uuid4().hex
                        capture = Capture(float(np.percentile(noise, 25)), wait=0)
                        self.change("listening")
                        cue_pending = True
                        waiting_since = time.monotonic()
                        # The frame that crossed the threshold may already contain
                        # the start of the next word. Never replay earlier audio.
                    if (
                        not capture.blocks
                        and self.timeout
                        and not self.keep_listening
                        and time.monotonic() - waiting_since >= self.timeout
                    ):
                        self.end_conversation()
                        return
                    talking = bool(capture.blocks)
                    if capture.feed(block):
                        break
                    if not talking and capture.quiet == 0:
                        targets.append((foreground(), win32api.GetCursorPos()))
                    if not talking and capture.blocks:
                        cue_pending = False
                        # Guard against focus changes made during the first syllable.
                        hwnd, pos = targets[0]
                        self.change("listening")
                    elif cue_pending and capture.elapsed >= 4 and capture.quiet >= 3:
                        # A pause after the name gets the usual acknowledgement.
                        # A single quiet syllable must not erase the start of a command.
                        cue_pending = False
                        if self.available(rev):
                            capture.recent.clear()
                            cue()
                            waiting_since = time.monotonic()
                else:
                    return
            if not self.available(rev):
                return
            if self.converse(
                capture.audio(), rev, devices, capture.threshold, hwnd, pos
            ):
                waiting_since = None

    def handle(self, samples, rev, hwnd, pos, *, overlap=False):
        session = self.session
        self.change("decode")
        phrase = self.transcribe(samples)
        phrase = re.sub(
            r"^(?:(?:hey|này)[ ,.!]+)?jarvis\b(?: ơi)?[ ,.!]*",
            "",
            phrase,
            flags=re.IGNORECASE,
        ).strip()
        if not phrase or not self.available(rev):
            return None
        self.change("working")
        key = fold(phrase).strip(".!?, ")
        if overlap:
            # A distorted playback leak can survive waveform rejection.
            said = words(phrase)
            if not said or f" {said} " in f" {words(self.last_spoken)} ":
                return None
            if key in (
                "stop",
                "stop talking",
                "wait",
                "hold on",
                "pause",
                "cancel",
                "never mind",
            ):
                return None
        if key in (
            "end conversation",
            "end the conversation",
            "go to sleep",
            "stand down",
            "goodbye",
            "good bye",
            "stop listening",
            "that's all",
            "that’s all",
            "go back to sleep",
            "ket thuc tro chuyen",
            "ket thuc cuoc tro chuyen",
            "dung tro chuyen",
            "ket thuc hoi thoai",
            "tam biet",
            "nghi di",
            "ve che do cho",
            "xong roi",
        ):
            self.end_conversation()
            return None
        if key in (
            "turn off the microphone",
            "turn off microphone",
            "disable microphone",
            "disable the microphone",
            "turn off the mic",
            "tat mic",
            "tam dung lang nghe",
            "ngung lang nghe",
            "dung nghe",
        ):
            self.toggle(False)
            return None
        if overlap:
            # Never dispatch mixed speech to Windows, web tools or storage actions.
            message = (
                "Please repeat that command now, sir."
                if sounds_like_action(key)
                else None
            )
        elif key in ("keep listening", "keep listening please", "stay with me"):
            self.keep_listening = True
            message = "I'll keep listening until you say goodbye."
        else:
            try:
                message = self.desktop.execute(
                    phrase, hwnd, pos, active=lambda: self.available(rev)
                )
            except ValueError as e:
                message = str(e)
            except Exception as exc:  # noqa: BLE001 - never fall through to chat after an action failure
                logger.warning("Desktop request failed: %s", type(exc).__name__)
                message = (
                    "I could not perform that action. Please check the active window."
                )
        if message is None and self.available(rev):
            future = asyncio.run_coroutine_threadsafe(
                self.reply(phrase, session, chat_only=overlap), self.loop
            )
            try:
                message = future.result(timeout=100)
            except Exception:  # noqa: BLE001 - contain failures from the server event loop
                future.cancel()
                message = "I could not get a response, sir."
        if message and self.available(rev):
            self.last_spoken = message[:520]
            return self.synthesize(self.last_spoken)
        return None


def badge(phase):
    from PIL import Image, ImageDraw

    color = {
        "paused": "#8294a6",
        "locked": "#8294a6",
        "error": "#ff764e",
        "idle": "#44e8ff",
    }.get(phase, "#66ffac")
    image = Image.new("RGBA", (64, 64))
    d = ImageDraw.Draw(image)
    d.ellipse((3, 3, 61, 61), fill="#091d2a", outline=color, width=5)
    d.line([(23, 18), (43, 18), (43, 35)], fill=color, width=6)
    d.arc((18, 23, 45, 48), 0, 175, fill=color, width=6)
    return image
