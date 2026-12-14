"""Companion server: run with `python server.py`, then open http://localhost:8000"""
import asyncio
import base64
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))

import numpy as np  # noqa: E402
import uvicorn  # noqa: E402
from fastapi import FastAPI, WebSocket, WebSocketDisconnect  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

import stt  # noqa: E402
import tone  # noqa: E402
import tts  # noqa: E402
from brain import Brain, system_prompt  # noqa: E402

HERE = Path(__file__).parent
MEMORY_FILE = HERE / "memory.json"
NAME = os.getenv("COMPANION_NAME", "Nova")
PROACTIVE_AFTER = float(os.getenv("PROACTIVE_AFTER", "600"))

app = FastAPI()
brain = Brain()


def load_memory() -> list[str]:
    try:
        return json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_memory(mem: list[str]):
    MEMORY_FILE.write_text(json.dumps(mem[-200:], indent=1, ensure_ascii=False), encoding="utf-8")


def face_cues(face: dict) -> list[str]:
    if not face or not face.get("present"):
        return []
    out = []
    if face.get("expression") and face["expression"] != "neutral":
        out.append(face["expression"])
    if face.get("looking_away"):
        out.append("looking away from the screen")
    return out


class Session:
    def __init__(self, ws: WebSocket):
        self.ws = ws
        self.history: list[dict] = []
        self.memory = load_memory()
        self.face: dict = {}
        self.baseline = tone.Baseline()
        self.last_activity = time.time()
        self.busy = asyncio.Lock()

    async def send(self, **msg):
        await self.ws.send_json(msg)

    async def respond(self, user_content: str):
        self.history.append({"role": "user", "content": user_content})
        await self.send(type="state", value="thinking")
        try:
            text, mood, new_mem = await brain.reply(system_prompt(NAME, self.memory), self.history)
        except Exception as e:
            print(f"[brain] error: {e}")
            text, mood, new_mem = "Sorry, my thoughts got tangled for a second. Could you say that again?", "concerned", []
        self.history.append({"role": "assistant", "content": f"[{mood}] {text}"})
        if new_mem:
            self.memory.extend(m for m in new_mem if m not in self.memory)
            save_memory(self.memory)
        audio = await asyncio.to_thread(tts.synthesize, text)
        await self.send(
            type="reply",
            text=text,
            mood=mood,
            audio=base64.b64encode(audio).decode() if audio else None,
        )
        self.last_activity = time.time()

    async def handle_utterance(self, b64: str):
        pcm = np.frombuffer(base64.b64decode(b64), dtype=np.int16).astype(np.float32) / 32768
        if len(pcm) < 16000 * 0.4:
            return
        async with self.busy:
            await self.send(type="state", value="thinking")
            text = await asyncio.to_thread(stt.transcribe, pcm)
            if not text or len(text) < 2:
                await self.send(type="state", value="idle")
                return
            p = tone.prosody(pcm, text)
            cues = self.baseline.update_and_describe(p)
            emo = await asyncio.to_thread(tone.neural_emotion, pcm)
            if emo:
                cues.append(f"voice sounds {emo}")
            cues += face_cues(self.face)
            await self.send(type="heard", text=text, cues=cues)
            content = text + (f"\n[cues] {'; '.join(cues)}" if cues else "")
            await self.respond(content)

    async def handle_text(self, text: str):
        async with self.busy:
            cues = face_cues(self.face)
            await self.respond(text + (f"\n[cues] {'; '.join(cues)}" if cues else ""))

    async def proactive_loop(self):
        if PROACTIVE_AFTER <= 0:
            return
        while True:
            await asyncio.sleep(15)
            quiet = time.time() - self.last_activity
            if quiet < PROACTIVE_AFTER or not self.face.get("present") or self.busy.locked():
                continue
            async with self.busy:
                cues = face_cues(self.face)
                await self.respond(
                    f"(No words from the user: they've been quiet for {int(quiet // 60)} minutes but are still "
                    f"at the screen{'; ' + '; '.join(cues) if cues else ''}. Gently check in or offer something "
                    "small and relevant. One short sentence. Don't mention being an AI or the timer.)"
                )


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    s = Session(ws)
    await s.send(type="info", name=NAME, tts=tts.backend())
    task = asyncio.create_task(s.proactive_loop())
    try:
        while True:
            msg = await ws.receive_json()
            kind = msg.get("type")
            if kind == "utterance":
                s.last_activity = time.time()
                asyncio.create_task(s.handle_utterance(msg["audio"]))
            elif kind == "text":
                s.last_activity = time.time()
                asyncio.create_task(s.handle_text(msg["text"]))
            elif kind == "face":
                s.face = msg.get("state") or {}
            elif kind == "forget":
                s.memory = []
                save_memory([])
    except WebSocketDisconnect:
        pass
    finally:
        task.cancel()


app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="static")

if __name__ == "__main__":
    print("Loading models (the first run downloads them, which can take a few minutes)...")
    stt.warm_up()
    tts.warm_up()
    print(f"\n  {NAME} is ready → open http://localhost:8000 in Chrome or Edge\n")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
