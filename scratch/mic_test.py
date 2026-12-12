import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

from solana_ai import config
from solana_ai.voice import SAMPLE_RATE

model = WhisperModel(config.whisper_model(), device="cpu", compute_type="int8")

for attempt in range(1, 4):
    input(f"\nAttempt {attempt}: press Enter, then speak a sentence for 4 seconds... ")
    audio = sd.rec(int(4 * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="float32")
    sd.wait()
    audio = audio.flatten()

    # p99 ignores a few loud clicks; peak does not. Gain based on p99 is more reliable.
    p99 = float(np.percentile(abs(audio), 99))
    print(f"  peak={abs(audio).max():.3f}  p99={p99:.3f}  rms={np.sqrt((audio ** 2).mean()):.4f}")
    gain = min(0.3 / max(p99, 1e-6), 20.0)
    boosted = np.clip(audio * gain, -1.0, 1.0).astype("float32")

    for label, clip in (("raw", audio), ("boosted", boosted)):
        for vad in (True, False):
            segments, _ = model.transcribe(clip, language="en", beam_size=1, vad_filter=vad)
            # segments is lazy: the model only does its work while we loop over it here.
            text = " ".join(s.text.strip() for s in segments).strip()
            print(f"  {label}, vad_filter={vad}: {text!r}")