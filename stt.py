"""Speech-to-text: faster-whisper, running locally on the CPU."""
import os

import numpy as np

_model = None


def _get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        name = os.getenv("WHISPER_MODEL", "base")
        print(f"[stt] loading whisper '{name}' (first run downloads it)...")
        _model = WhisperModel(name, device="cpu", compute_type="int8")
    return _model


def warm_up():
    _get_model()


def transcribe(pcm16k: np.ndarray) -> str:
    """pcm16k: float32 mono audio at 16 kHz in [-1, 1]."""
    segments, _ = _get_model().transcribe(
        pcm16k,
        language=os.getenv("WHISPER_LANGUAGE") or None,
        beam_size=1,
        vad_filter=True,
        condition_on_previous_text=False,
    )
    return " ".join(s.text.strip() for s in segments).strip()
