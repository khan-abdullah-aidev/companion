"""How something was said, not what was said.

Always on: cheap prosody (loudness, pitch movement, speaking rate), compared
against the user's own running baseline so it adapts to their normal voice.
Optional (VOICE_EMOTION=1): emotion2vec neural emotion classifier via funasr.
"""
import os

import numpy as np

SR = 16000


def _frame_pitch(frame: np.ndarray) -> float | None:
    """Autocorrelation pitch estimate in Hz for one frame; None if unvoiced."""
    frame = frame - frame.mean()
    if np.sqrt(np.mean(frame**2)) < 0.01:
        return None
    corr = np.correlate(frame, frame, mode="full")[len(frame) - 1 :]
    lo, hi = SR // 400, SR // 70  # search 70-400 Hz
    if hi >= len(corr):
        return None
    lag = lo + int(np.argmax(corr[lo:hi]))
    if corr[0] <= 0 or corr[lag] / corr[0] < 0.3:
        return None
    return SR / lag


def prosody(pcm: np.ndarray, transcript: str) -> dict:
    dur = len(pcm) / SR
    rms = float(np.sqrt(np.mean(pcm**2)) + 1e-9)
    win, hop = 640, 320  # 40 ms windows, 20 ms hop
    pitches = [
        p
        for i in range(0, len(pcm) - win, hop)
        if (p := _frame_pitch(pcm[i : i + win])) is not None
    ]
    words = len(transcript.split())
    return {
        "loudness_db": round(float(20 * np.log10(rms)), 1),
        "pitch_hz": round(float(np.median(pitches)), 1) if pitches else None,
        "pitch_var": round(float(np.std(pitches) / np.mean(pitches)), 3) if len(pitches) > 5 else None,
        "words_per_sec": round(words / dur, 2) if dur > 0.5 else None,
        "duration_s": round(dur, 1),
    }


class Baseline:
    """Running average of the user's normal voice, to judge deviations."""

    def __init__(self):
        self.n = 0
        self.avg: dict[str, float] = {}

    def update_and_describe(self, p: dict) -> list[str]:
        cues = []
        keys = ("loudness_db", "pitch_var", "words_per_sec")
        if self.n >= 3:
            a = self.avg
            if p["loudness_db"] < a["loudness_db"] - 5:
                cues.append("speaking more quietly than usual")
            elif p["loudness_db"] > a["loudness_db"] + 5:
                cues.append("speaking louder than usual")
            if p["pitch_var"] is not None and "pitch_var" in a:
                if p["pitch_var"] < a["pitch_var"] * 0.6:
                    cues.append("voice sounds flatter / more monotone than usual")
                elif p["pitch_var"] > a["pitch_var"] * 1.5:
                    cues.append("voice sounds more animated than usual")
            if p["words_per_sec"] is not None and "words_per_sec" in a:
                if p["words_per_sec"] > a["words_per_sec"] * 1.35:
                    cues.append("talking faster than usual")
                elif p["words_per_sec"] < a["words_per_sec"] * 0.65:
                    cues.append("talking slower than usual")
        self.n += 1
        for k in keys:
            if p.get(k) is None:
                continue
            old = self.avg.get(k, p[k])
            self.avg[k] = old + (p[k] - old) / min(self.n, 20)
        return cues


_emo = None


def neural_emotion(pcm: np.ndarray) -> str | None:
    if os.getenv("VOICE_EMOTION", "0") != "1":
        return None
    global _emo
    try:
        if _emo is None:
            from funasr import AutoModel

            _emo = AutoModel(model="iic/emotion2vec_plus_base", disable_update=True)
        res = _emo.generate(pcm, granularity="utterance", extract_embedding=False)[0]
        i = int(np.argmax(res["scores"]))
        label = res["labels"][i].split("/")[-1]
        return label if res["scores"][i] > 0.5 and label not in ("<unk>", "neutral") else None
    except Exception as e:  # optional feature: never break the conversation
        print(f"[tone] emotion model unavailable: {e}")
        os.environ["VOICE_EMOTION"] = "0"
        return None
