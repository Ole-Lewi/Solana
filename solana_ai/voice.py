import re
import os

from solana_ai import config

#numpy and the audio libraries are imported inside the methods that need them, so the 
#rest of Solana still starts even if the voice packages are not installed.

SAMPLE_RATE = 16000 # Whisper expects 16 kHz mono audio
MAX_SECONDS = 60 # hard cap on one recording, so memory use stays bounded
MIN_SECONDS = 0.4
MIN_LOUDNESS = 0.01 #below this a clip is effectively silence

_URL = re.compile(r"https?://\S+")

def speakable(text: str, limit: int = 600) -> str:
    """Turn a chat reply into something pleasant to hear."""
    text = _URL.sub("a link", text)  #nobody wants a URL read out letter by letter
    text = re.sub(r"[*_'#>|]+", "", text) #markdown symbols the voice would pronounce
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + ". The rest is on screen."
    return text

def check_audio(audio) -> str | None:
    """Return a problem description if the clip is unstable, else None. Pure, so it is testable."""
    if audio is None or audio.size < MIN_SECONDS * SAMPLE_RATE:
        return "That was too short."
    if float(abs(audio).max()) < MIN_LOUDNESS:
        return "I heard only silence. Check your microphone."
    return None

class Voice:
    def __init__(self) -> None:
        self.speak_replies = False # off by default; toggled with /voice
        self._model = None   # the speech model loads on first use (it is slow)

    # ears
    def listen(self) -> str | None:
        try:
            import faster_whisper
            import numpy as np
            import sounddevice as sd
        except ImportError:
            print("Voice packages are missing. Run: pip install faster-whisper sounddevice pyttsx3")
            return None
        chunks: list = []
        stored = 0

        def on_audio(indata, frames, time_info, status):
            nonlocal stored
            if stored < MAX_SECONDS * SAMPLE_RATE:      #stop storing once the cap is reached
                chunks.append(indata.copy()) 
                stored += len(indata)

        #The microphone stream runs in its own thread, so the main thread can simply wait
        #for Enter. the audio lives only in this list: it is never written to disk.
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype= "float32", callback=on_audio):
            input("  Listening... press Enter when you have finished speaking. ")

        audio = np.concatenate(chunks).flatten() if chunks else None
        problem = check_audio(audio)
        if problem:
            print(f"  {problem}")
            return None

        peak = float(abs(audio).max())
        if os.getenv("SOLANA_DEBUG"):
            print(f"   (heard {audio.size / SAMPLE_RATE:.1f}s of audio, peak level {peak:.3f})")
        if peak < 0.5:
            #Quiet microphones confuse the speech detector, so raise the level (gain is capped).
            audio = audio * min(0.5 / peak, 20.0)

        text = self._transcribe(audio)
        if not text:
            #Never fail silently: an empty result looks exactly like "nothing happened".
            print("  I couldn't make out any speech. Try again a little closer to the microphone.")
            return None
        return text

    def _transcribe(self, audio) -> str:
        from faster_whisper import WhisperModel

        if self._model is None:
            print(" (loading the speech model; the first run downloads it, so you need internet once)")
            self._model = WhisperModel(config.whisper_mode(), device="cpu", compute_type="int8")
            # beam_size=1 is faster on a modest CPU. vad_filter skips silence; if it raises an
            # onnxruntime error on your machine, set it to False.
            segments, _info = self._model.transcribe(
                audio, language=config.voice_language(), beam_size=1, vad_filter=config.voice_vad()
            )
            #segments is a lazy generator: the real work happens while we loop over it.
            return " ".join(s.text.strip() for s in segments).strip()

    # Mouth
    def say(self, text: str) -> None:
        spoken = speakable(text)
        if not spoken:
            return
        try:
            import pyttsx3

            #A fresh engine per call: reusing one is a known cause of "speaks only once" on Windows.
            engine = pyttsx3.init()
            engine.say(spoken)
            engine.runAndWait()
            engine.stop()
        except Exception as err: # a broken speaker must never break the assistant
            print(f" (voice output unavailable: {type(err).__name__})")