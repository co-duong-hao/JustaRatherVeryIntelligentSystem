"""Local speech detection and playback rejection for hands-free conversations."""

import io
from collections import deque

import numpy as np

RATE = 16000
BLOCK = 1280  # 80 ms


def speech_present(blocks):
    """Run the bundled Silero detector over a short, independent speech window."""
    from faster_whisper.vad import get_vad_model

    samples = np.concatenate(blocks).astype(np.float32) / 32768
    # Silero expects multiples of 512 samples. The input copy is disposable.
    samples = np.pad(samples, (-len(samples) % 512, 0))
    probabilities = get_vad_model()(samples).reshape(-1)
    return np.count_nonzero(probabilities[-6:] >= 0.65) >= 3


class PlaybackFilter:
    """Match delayed microphone audio to the actual spoken waveform.

    Only a short range of plausible speaker/driver delays is searched. Matched
    frames are suppressed, never substituted with the assistant's own samples.
    """

    def __init__(self, audio):
        from faster_whisper.audio import decode_audio
        from scipy.signal import correlate

        self.correlate = correlate
        self.reference = decode_audio(io.BytesIO(audio), sampling_rate=RATE)
        power = np.cumsum(self.reference**2, dtype=np.float64)
        self.power = np.concatenate(([0.0], power))
        self.position = 0

    def clean(self, block):
        n = len(block)
        # Playback and microphone streams have independent clocks and buffering.
        start = max(0, self.position - 20 * BLOCK)
        end = min(len(self.reference), self.position + n + 2 * BLOCK)
        self.position += n
        if end - start < n:
            return block
        mic = block.astype(np.float32)
        energy = float(mic @ mic)
        if energy < n * 50**2:
            return block
        ref = self.reference[start:end]
        cross = self.correlate(ref, mic, mode="valid", method="fft")
        power = self.power[start + n : end + 1] - self.power[start : end + 1 - n]
        # A very quiet reference must not score highly just because it is quiet.
        similarity = np.abs(cross) / np.sqrt(energy * np.maximum(power, n * 1e-6))
        best = int(similarity.argmax())
        if similarity[best] >= 0.50:
            return np.zeros_like(block)
        if similarity[best] >= 0.29:
            # Retain a stronger second voice when the loudspeaker is also audible.
            gain = cross[best] / max(power[best], n * 1e-6)
            mic -= ref[best : best + n] * gain
            return np.clip(mic, -32768, 32767).astype(np.int16)
        return block


class SpeechMonitor:
    """Keep the first syllables while distinguishing speech from short noises."""

    def __init__(self, threshold, audio=None):
        self.threshold = threshold
        self.echo = PlaybackFilter(audio) if audio is not None else None
        self.recent = deque(maxlen=5)
        self.loud = deque(maxlen=4)

    def feed(self, block):
        if self.echo is not None:
            block = self.echo.clean(block)
        self.recent.append(block)
        self.loud.append(
            float(np.mean(block.astype(np.float32) ** 2)) > self.threshold**2
        )
        return sum(self.loud) >= 2 and speech_present(self.recent)
