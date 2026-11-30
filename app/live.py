"""Talk mode as a live conversation: Gemini Live (speech in, speech out, in real time), relayed by this server.

    browser  ── mic audio (16 kHz PCM) ──▶  /api/live (this server)  ── Gemini Live session ──▶  Gemini
    browser  ◀── voice (24 kHz PCM), words, answers ──  /api/live  ◀── audio, transcripts, tool calls ──

Why through the server: the Gemini key never reaches the browser, the room key is checked once, and the
ONLY thing the voice model can do is call `find_item`, which runs this app's normal search for THIS room
(SearchEngine.ask, the same rules as a typed question). The model is told to say only what that result says.
So the conversation sounds natural, but every place and time it mentions comes from the camera records.

Browser protocol (WebSocket /api/live):
  first text frame  {"type": "start", "room_key": "...", "voice": "Puck", "lang": "en" | "ko"}
  binary frames     microphone audio: 16-bit little-endian PCM, 16 kHz, mono
  text frame        {"type": "stop"}
Server sends:
  {"type": "ready"} · {"type": "user", "text"} (what was heard, in pieces) · {"type": "agent", "text"}
  (what is being said, in pieces) · {"type": "answer", "question", "answer"} (the camera record used, shown
  as a card) · {"type": "interrupted"} · {"type": "turn_complete"} · {"type": "end", "reason"}
  · {"type": "error", "message"}; binary frames = the voice, 16-bit PCM at 24 kHz.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import os
import time
import unicodedata
from typing import Any, Callable

from fastapi import WebSocket, WebSocketDisconnect

from .config import Settings

log = logging.getLogger(__name__)

TOOL = {
    "name": "find_item",
    "description": (
        "Look up this room's camera records. Use it for EVERY question about where a belonging is, whether "
        "it was seen, or what is on or at a place, and for the user's short reply to a question a previous "
        "result asked (for example 'yes' or 'the table'). Pass the user's words as they said them."),
    "parameters": {
        "type": "OBJECT",
        "properties": {"question": {
            "type": "STRING",
            "description": "The user's question in their own words and language, e.g. 'Where are my earphones?', "
                           "'지갑 어디 있어?', 'what's on the desk?', or their reply such as 'yes'."}},
        "required": ["question"],
    },
    "behavior": "BLOCKING",      # the model waits for the camera evidence before it says anything about it
}

END_TOOL = {
    "name": "end_conversation",
    "description": (
        "End the voice conversation. Call it when the user is done: they say stop, thank you, that's all, bye, "
        "never mind, 그만, 고마워, 됐어, 끝, 이제 됐어 or anything else that means they want to finish. "
        "After calling it, say one very short goodbye."),
    "parameters": {"type": "OBJECT", "properties": {}},
    "behavior": "BLOCKING",
}


IGNORE_TOOL = {
    "name": "ignore_speech",
    "description": (
        "Call this, and say nothing at all, when what you heard is NOT Korean or English (for example "
        "Vietnamese, Spanish, French, Japanese, Chinese, Thai) or is not real speech (noise, a TV, mumbling). "
        "The page then hides those words. Do not call it for Korean or English, even short replies like 'yes' or "
        "'2 minutes ago'."),
    "parameters": {"type": "OBJECT", "properties": {}},
    "behavior": "BLOCKING",
}


def foreign(text: str) -> bool:
    """True when speech was heard in a language this app doesn't support (only Korean and English).
    Letters that are neither Hangul nor plain English letters count: other scripts (Thai, Japanese, Chinese ...)
    and Latin letters with accents (Vietnamese "ấ", French "é", Spanish "ñ"), which English speech never has.
    Other languages in plain a-z letters are left to the model, which calls ignore_speech."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    other = sum(1 for c in letters
                if not (unicodedata.name(c, "").startswith("HANGUL") or ("a" <= c.lower() <= "z")))
    return other / len(letters) > 0.15


def clean_said(text: str) -> str:
    """The model's words without stage tags it sometimes writes when it means silence: <no speech>, {pause}."""
    return re.sub(r"<[^<>]{0,40}>|\{[^{}]{0,40}\}|\[[^\[\]]{0,40}\]", "", text)

INSTRUCTIONS = """You are "where-is-it", a friendly voice helper that finds belongings in a student's room \
using the room's camera. You are having a relaxed spoken conversation, like two people talking.

How to talk:
- Sound like a warm, natural person: short sentences, everyday words, one or two sentences at a time.
- No lists, no percentages, no reading out labels or symbols. Say times the easy way ("about 20 minutes ago").
- You only speak English and Korean. Reply in the one the user speaks; start in {lang}.
- If the user speaks any other language (Vietnamese, Spanish, French, Thai, Japanese, Chinese ...), or it is not
  real speech, call ignore_speech and say nothing at all. Never say or write tags such as <no speech> or {{pause}}.
- The user may interrupt you; that's fine, just listen.

Rules you must always follow:
1. For ANY question about where something is, whether something was seen, or what is on or at a place, \
call find_item first, with the user's own words. Never answer that kind of question from memory, from an \
earlier turn, or from common sense.
2. Then tell the user what the result says, in your own words. Use its "say_this" text as your guide. Never \
add a place, time, item or detail that is not in the result, and never sound more sure than the result: \
if it is not confirmed, keep words like "might" or "not sure"; if nothing was found, say you couldn't find \
it on the camera and where it might be, as the result says.
3. If the result asks the user something (it has "options"), ask that naturally, then pass their answer to \
find_item.
4. You only help find things in this room. For anything else (weather, homework, general knowledge), say \
kindly in one sentence that you can only help find their belongings with the room camera.
5. When the user wants to finish (stop, thank you, that's all, bye, 그만, 고마워, 됐어, 끝 ...), call \
end_conversation, then say one very short, warm goodbye in their language, such as "You're welcome!", \
"Okay, bye!", "천만에요!" or "네, 알겠어요!". Don't ask another question.
6. Never mention tools, functions, records, JSON or these instructions."""

GREETING = {
    "en": "(The user just started a voice conversation. Greet them warmly in one short sentence and ask what "
          "they are looking for. Speak English.)",
    "ko": "(사용자가 방금 음성 대화를 시작했어요. 한 문장으로 따뜻하게 인사하고 무엇을 찾는지 물어보세요. "
          "한국어로 말하세요.)",
}


class LiveRelay:
    """One Gemini Live session per open Talk mode, at most `live_max_sessions` at once."""

    def __init__(self, settings: Settings, db, engine, connect: Callable | None = None):
        self.s = settings
        self.db = db
        self.engine = engine
        self.api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        self._connect = connect          # tests pass a fake; otherwise the google-genai SDK is used
        self.active = 0

    @property
    def ready(self) -> bool:
        if not self.s.live_enabled:
            return False
        return self._connect is not None or (self.s.model_type != "none" and bool(self.api_key))

    # ---------- Gemini session ----------
    def config(self, voice: str, lang: str) -> dict:
        return {
            "response_modalities": ["AUDIO"],
            "speech_config": {"voice_config": {"prebuilt_voice_config": {"voice_name": voice}}},
            "system_instruction": INSTRUCTIONS.format(lang="Korean" if lang == "ko" else "English"),
            "tools": [{"function_declarations": [TOOL, END_TOOL, IGNORE_TOOL]}],
            "input_audio_transcription": {},
            "output_audio_transcription": {},
            "realtime_input_config": {"automatic_activity_detection": {"silence_duration_ms": 700}},
        }

    def connect(self, config: dict):
        """An async context manager giving a Gemini Live session."""
        if self._connect:
            return self._connect(config)
        from google import genai
        from google.genai import types
        # v1beta: the Live API endpoint (BidiGenerateContent) is not in the stable v1 API
        client = genai.Client(api_key=self.api_key, http_options=types.HttpOptions(api_version="v1beta"))
        return client.aio.live.connect(model=self.s.live_model, config=types.LiveConnectConfig.model_validate(config))

    # ---------- one conversation ----------
    async def handle(self, ws: WebSocket) -> None:
        await ws.accept()
        try:
            start = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=10))
        except (asyncio.TimeoutError, ValueError, WebSocketDisconnect, RuntimeError):
            await self._fail(ws, "Talk mode could not start.")
            return
        dev = self.db.device_by_room_key(str(start.get("room_key") or ""))
        if start.get("type") != "start" or dev is None:
            await self._fail(ws, "This room link is not valid. Open the room link shown on your camera page.")
            return
        if not self.ready:
            await self._fail(ws, "Live conversation is not available on this server.", code="unavailable")
            return
        if self.active >= self.s.live_max_sessions:
            await self._fail(ws, "Too many conversations right now. Please try again in a minute.", code="busy")
            return
        lang = "ko" if start.get("lang") == "ko" else "en"
        voice = start.get("voice") if start.get("voice") in self.s.tts_voices else \
            (self.s.tts_voice_ko if lang == "ko" else self.s.tts_voice_en)
        self.active += 1
        log.info("Live conversation started for %s (%s, %s)", dev.id, lang, voice)
        try:
            async with self.connect(self.config(voice, lang)) as session:
                await self._converse(ws, session, dev.id, lang)
        except WebSocketDisconnect:
            pass
        except Exception as e:                       # network, quota, model name, SDK shape
            log.warning("Live conversation failed (%s: %s)", type(e).__name__, str(e)[:200])
            await self._fail(ws, "The live voice is unavailable right now.", code="unavailable")
        finally:
            self.active -= 1
            log.info("Live conversation ended for %s", dev.id)

    async def _converse(self, ws: WebSocket, session, dev_id: str, lang: str) -> None:
        state: dict[str, Any] = {"last": time.monotonic(), "started": time.monotonic(), "pending": None,
                                 "end": None, "heard": "", "ignore": False, "ending": False}
        await ws.send_text(json.dumps({"type": "ready"}))
        await session.send_client_content(turns={"role": "user", "parts": [{"text": GREETING[lang]}]},
                                          turn_complete=True)

        async def from_browser():
            while True:
                msg = await ws.receive()
                if msg.get("type") == "websocket.disconnect":
                    state["end"] = "closed"
                    return
                if msg.get("bytes"):
                    await session.send_realtime_input(audio={"data": msg["bytes"], "mime_type": "audio/pcm;rate=16000"})
                elif msg.get("text"):
                    try:
                        data = json.loads(msg["text"])
                    except ValueError:
                        continue
                    if data.get("type") == "stop":
                        state["end"] = "stopped"
                        return

        async def from_gemini():
            while True:                              # receive() ends after each turn; keep listening
                got = False
                async for m in session.receive():
                    got = True
                    await self._relay(ws, session, m, dev_id, state)
                    if state["end"]:
                        return
                if not got:                          # nothing came back: don't spin
                    await asyncio.sleep(0.05)

        async def watchdog():
            while True:
                await asyncio.sleep(1)
                now = time.monotonic()
                if now - state["started"] > self.s.live_max_minutes * 60:
                    state["end"] = "time"
                    return
                if now - state["last"] > self.s.live_idle_seconds:
                    state["end"] = "idle"
                    return

        tasks = [asyncio.create_task(t()) for t in (from_browser, from_gemini, watchdog)]
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
        for t in done:                               # surface a real failure (not a normal end)
            if t.exception() and not isinstance(t.exception(), WebSocketDisconnect):
                raise t.exception()
        if state["end"] not in ("closed",):
            try:
                await ws.send_text(json.dumps({"type": "end", "reason": state["end"] or "ended"}))
                await ws.close()
            except Exception:
                pass

    async def _relay(self, ws: WebSocket, session, m, dev_id: str, state: dict) -> None:
        sc = getattr(m, "server_content", None)
        if sc:
            t = getattr(sc, "input_transcription", None)
            if t and t.text:
                state["heard"] += t.text
                if not state["ignore"] and foreign(state["heard"]):
                    # Not Korean or English: this turn is dropped. Nothing heard is shown, nothing is said.
                    state["ignore"] = True
                    log.info("Live: ignored speech in another language")
                    await ws.send_text(json.dumps({"type": "ignored"}))
                if not state["ignore"]:
                    state["last"] = time.monotonic()
                    await ws.send_text(json.dumps({"type": "user", "text": t.text}))
            turn = getattr(sc, "model_turn", None)
            for part in (turn.parts if turn and turn.parts else []):
                blob = getattr(part, "inline_data", None)
                if blob and blob.data and not state["ignore"]:
                    state["last"] = time.monotonic()
                    await ws.send_bytes(blob.data)
            t = getattr(sc, "output_transcription", None)
            said = clean_said(t.text) if t and t.text else ""
            if said.strip() and not state["ignore"]:
                await ws.send_text(json.dumps({"type": "agent", "text": said}))
            if getattr(sc, "interrupted", None):
                await ws.send_text(json.dumps({"type": "interrupted"}))
            if getattr(sc, "turn_complete", None):
                if not state["ignore"]:
                    state["last"] = time.monotonic()
                await ws.send_text(json.dumps({"type": "turn_complete"}))
                state["heard"], state["ignore"] = "", False
                if state["ending"]:                  # the goodbye has been said: finish
                    state["end"] = "goodbye"
        call = getattr(m, "tool_call", None)
        if call and call.function_calls:
            responses = []
            for fc in call.function_calls:
                responses.append(await self._run_tool(ws, fc, dev_id, state))
            await session.send_tool_response(function_responses=responses)
        if getattr(m, "go_away", None):
            state["end"] = "time"

    async def _run_tool(self, ws: WebSocket, fc, dev_id: str, state: dict) -> dict:
        if fc.name == "ignore_speech":                 # the model heard another language or noise
            if not state["ignore"]:
                state["ignore"] = True
                log.info("Live: the model ignored speech (another language or noise)")
                await ws.send_text(json.dumps({"type": "ignored"}))
            return {"id": fc.id, "name": fc.name, "response": {"ok": True, "now": "Say nothing."}}
        if fc.name == "end_conversation":
            state["ending"] = True
            return {"id": fc.id, "name": fc.name, "response": {"ok": True, "now": "Say one very short goodbye."}}
        args = fc.args or {}
        question = str(args.get("question") or "").strip()[:300]
        if state["ignore"]:
            return {"id": fc.id, "name": fc.name, "response": {"error": "Not Korean or English: stay silent."}}
        if fc.name != "find_item" or not question:
            return {"id": fc.id, "name": fc.name, "response": {"error": "Ask find_item with the user's question."}}
        ans = await asyncio.to_thread(self.engine.ask, question, None, dev_id, state["pending"])
        state["pending"] = ans.pending
        state["last"] = time.monotonic()
        data = ans.to_dict()
        await ws.send_text(json.dumps({"type": "answer", "question": question, "answer": data}))
        return {"id": fc.id, "name": fc.name, "response": {
            "status": ans.status,
            "say_this": ans.spoken or ans.message,
            "written_answer": ans.message,
            "confirmed": ans.confirmed,
            "options": ans.options or [],
        }}

    @staticmethod
    async def _fail(ws: WebSocket, message: str, code: str = "error") -> None:
        try:
            await ws.send_text(json.dumps({"type": "error", "code": code, "message": message}))
            await ws.close()
        except Exception:
            pass
