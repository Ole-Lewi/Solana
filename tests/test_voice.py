import numpy as np

from solana_ai.voice import SAMPLE_RATE, check_audio, speakable

def test_urls_and_markdown_are_not_read_aloud():
    assert speakable("**Done.** See https://example.com/a?b=1 for 'details'") == "Done. See a link for details"

def test_long_replies_are_cut_with_a_pointer_to_the_screen():
    out = speakable("word " * 500, limit=100)
    assert out.endswith("The rest is on screen.") and len(out) < 140

def test_silence_and_short_clips_are_rejected():
    assert "silence" in check_audio(np.zeros(SAMPLE_RATE * 2, dtype="float32"))
    assert "short" in check_audio(np.ones(100, dtype="float32") * 0.5)
    assert check_audio(None)  is not None

def test_normal_speech_level_passes():
    clip = (np.sin(np.linspace(0, 2000, SAMPLE_RATE * 2)) * 0.3).astype("float32")
    assert check_audio(clip) is None