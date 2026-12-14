# Companion

A voice companion that lives in a glowing orb. It listens, notices how you sound and look, remembers what matters, and checks in when you've been quiet for a while.

## What runs where
| Part | How | Where |
|---|---|---|
| Hearing your words | faster-whisper | your computer |
| Tone of voice | pitch / loudness / pace vs. *your* normal | your computer |
| Facial expression | MediaPipe face landmarks | your browser, on-device |
| Thinking | Groq or Gemini (free tier) | cloud: **only the text of what you said, plus short cue words like "frowning"** |
| Voice | Kokoro (CPU) | your computer |

No audio and no camera images ever leave the machine.

## Setup (Windows)
1. Install **Python 3.12** from python.org (tick "Add python.exe to PATH"). Kokoro doesn't support 3.13 yet.
2. Get a free API key: **Groq** at console.groq.com/keys (fastest), or **Gemini** at aistudio.google.com/apikey.
3. Double-click `start.bat`. The first run installs everything, then opens `.env`: paste the key into `LLM_API_KEY` and save. (For Gemini, also set `LLM_PROVIDER=gemini`.)
4. Double-click `start.bat` again. The first launch downloads speech models (~500 MB) once. Then click **Wake** in the browser (Chrome or Edge).

Optional: if Kokoro mispronounces unusual words, install **eSpeak NG** (github.com/espeak-ng/espeak-ng/releases), which it uses as a fallback.

## Using it
- Just talk. It replies when you pause. Talk over it to interrupt.
- `M` mic on/off · `C` camera on/off · `T` type instead
- Orb colors: blue calm · gold happy · mint curious · violet concerned · pink playful
- Memory lives in `memory.json`; delete the file to make it forget everything.

## Tuning (`.env`)
- `COMPANION_NAME`: what it calls itself.
- `PROACTIVE_AFTER=600`: seconds of quiet (while you're at the screen) before it checks in. `0` turns this off.
- `WHISPER_MODEL`: `base` is a good balance on a laptop; `small` is more accurate but slower.
- `KOKORO_VOICE`: e.g. `af_heart`, `af_bella`, `am_michael`, `bf_emma`.
- `TTS_BACKEND=browser`: instant, no download, more robotic. Use it if Kokoro won't install.
- `VOICE_EMOTION=1`: adds a neural voice-emotion model (`pip install funasr modelscope`; heavier).

## Expected speed on an Iris Xe laptop
About 1.5–3 s from when you stop talking to when it starts answering. Most of that is transcription and voice generation on the CPU.
