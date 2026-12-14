"""The thinking part: a free-tier LLM via an OpenAI-compatible endpoint."""
import os
import re

import httpx

PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "llama-3.3-70b-versatile"),
    "gemini": (
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "gemini-2.5-flash",
    ),
}
MOODS = ("calm", "happy", "curious", "concerned", "playful", "thoughtful")


def system_prompt(name: str, memory: list[str]) -> str:
    mem = "\n".join(f"- {m}" for m in memory[-30:]) or "- (nothing yet)"
    return f"""You are {name}, a warm, emotionally perceptive companion who talks with the user out loud.
Your replies are spoken aloud, so:
- Keep them short: usually 1-3 sentences. Natural, conversational, no lists, no markdown, no emoji.
- Sound like a real person who cares: curious, a little playful, honest. Never sycophantic.

Each user message may include a [cues] line: signals from their voice and face (e.g. "voice flatter than usual", "frowning").
Use cues gently and only when they matter. Never recite them or say "I detect". If someone sounds down, notice it like a friend would.
Cues can be wrong: if words and cues disagree, trust the words, or softly check in.

Start EVERY reply with a mood tag for your on-screen orb, one of: {", ".join(f"[{m}]" for m in MOODS)}
If you learn a lasting fact about the user worth remembering (name, preferences, important events), append at the very end:
[remember: short fact]

Things you remember about the user:
{mem}"""


class Brain:
    def __init__(self):
        provider = os.getenv("LLM_PROVIDER", "groq").lower()
        if provider not in PROVIDERS:
            raise SystemExit(f"LLM_PROVIDER must be one of {list(PROVIDERS)}")
        self.url, default_model = PROVIDERS[provider]
        self.model = os.getenv("LLM_MODEL") or default_model
        self.key = os.getenv("LLM_API_KEY", "")
        if not self.key or "paste" in self.key:
            raise SystemExit("Set LLM_API_KEY in .env (free key from Groq or Google AI Studio).")
        self.client = httpx.AsyncClient(timeout=30)

    async def reply(self, system: str, history: list[dict]) -> tuple[str, str, list[str]]:
        """Returns (spoken_text, mood, new_memories)."""
        r = await self.client.post(
            self.url,
            headers={"Authorization": f"Bearer {self.key}"},
            json={
                "model": self.model,
                "messages": [{"role": "system", "content": system}, *history[-24:]],
                "temperature": 0.8,
                "max_tokens": 250,
            },
        )
        if r.status_code == 429:
            return "I need a quick breather, I've hit my free usage limit. Try me again in a minute.", "calm", []
        r.raise_for_status()
        return parse(r.json()["choices"][0]["message"]["content"] or "")


def parse(raw: str) -> tuple[str, str, list[str]]:
    mood = "calm"
    m = re.search(r"\[(" + "|".join(MOODS) + r")\]", raw, re.I)
    if m:
        mood = m.group(1).lower()
    memories = [s.strip() for s in re.findall(r"\[remember:\s*([^\]]+)\]", raw, re.I)]
    text = re.sub(r"\[[^\]]*\]", "", raw)
    text = re.sub(r"[*_#`]", "", text)
    return " ".join(text.split()), mood, memories
