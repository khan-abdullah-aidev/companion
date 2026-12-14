"""Voice output. Backends: kokoro (CPU, default) | browser | csm (NVIDIA GPU).

synthesize() returns WAV bytes, or None to let the browser speak the text itself.
"""
import io
import os

import numpy as np

BACKEND = os.getenv("TTS_BACKEND", "kokoro").lower()
_engine = None


def _wav(audio: np.ndarray, sr: int) -> bytes:
    import soundfile as sf

    buf = io.BytesIO()
    sf.write(buf, audio.astype(np.float32), sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def _load():
    global _engine, BACKEND
    if _engine is not None or BACKEND == "browser":
        return
    try:
        if BACKEND == "kokoro":
            from kokoro import KPipeline

            print("[tts] loading Kokoro (first run downloads ~330 MB)...")
            _engine = KPipeline(lang_code=os.getenv("KOKORO_LANG", "a"))
        elif BACKEND == "csm":
            import torch
            from transformers import AutoProcessor, CsmForConditionalGeneration

            if not torch.cuda.is_available():
                raise RuntimeError("CSM needs an NVIDIA GPU (CUDA not available)")
            print("[tts] loading Sesame CSM-1B...")
            proc = AutoProcessor.from_pretrained("sesame/csm-1b")
            model = CsmForConditionalGeneration.from_pretrained("sesame/csm-1b", device_map="cuda")
            _engine = (proc, model)
        else:
            raise RuntimeError(f"unknown TTS_BACKEND '{BACKEND}'")
    except Exception as e:
        print(f"[tts] {BACKEND} unavailable ({e}); falling back to the browser voice.")
        BACKEND = "browser"


def warm_up():
    _load()
    if BACKEND != "browser":
        synthesize("Hi.")


def synthesize(text: str) -> bytes | None:
    _load()
    if BACKEND == "browser" or not text:
        return None
    if BACKEND == "kokoro":
        voice = os.getenv("KOKORO_VOICE", "af_heart")
        chunks = [a for _, _, a in _engine(text, voice=voice, speed=1.0)]
        return _wav(np.concatenate([np.asarray(c) for c in chunks]), 24000)
    proc, model = _engine  # csm
    inputs = proc(f"[0]{text}", add_special_tokens=True).to("cuda")
    audio = model.generate(**inputs, output_audio=True)[0]
    return _wav(audio.float().cpu().numpy(), 24000)


def backend() -> str:
    return BACKEND
