"""Voice: a natural human voice for answers (Gemini TTS) and speech -> text on the server.

  * speak(text, lang, voice) -> WAV bytes. Gemini TTS (gemini-3.8-flash-tts) reads the answer in a
    natural voice ("Kore", "Aoede", ...), English or Korean. Answers are cached, so the same answer
    is never paid for twice. If Gemini TTS is unavailable the page uses the browser's own voice.
  * transcribe(audio, mime) -> text, for browsers without speech recognition (e.g. Firefox).
    The text is then asked like a typed question, with every normal check.

We never store audio. Model calls stay in this module (AGENTS.md section 5).
"""
from __future__ import annotations

import io
import logging
import os
import re
import threading
import wave
from collections import OrderedDict

from .config import Settings

log = logging.getLogger(__name__)


class VoiceUnavailable(RuntimeError):
    """No API key, quota, network or an unusable answer: the page falls back to the browser voice."""


def for_speech(text: str, max_chars: int) -> str:
    """Make an answer easier to listen to, and cut a long one at a sentence end."""
    t = re.sub(r"\((?:I read )?(“[^”]*” → “[^”]*”(?:, )?)+\.?\)\s*", "", text or "")   # "(I read “x” → “y”.)"
    t = t.replace("→", " to ").replace("—", ", ").replace(" ; ", ", ").replace("; ", ", ")
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) <= max_chars:
        return t
    cut = t[:max_chars]
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "), cut.rfind("요. "), cut.rfind(", "))
    return (cut[: end + 1] if end > max_chars // 2 else cut).strip()


def pcm_to_wav(pcm: bytes, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def _rate(mime: str | None) -> int:
    m = re.search(r"rate=(\d+)", mime or "")
    return int(m.group(1)) if m else 24000


TRANSCRIBE_PROMPT = (
    "Transcribe this short spoken question word for word. The speaker is asking an app where their "
    "belongings are, in English or Korean (or a mix). Write only the words that were said, in the language "
    "they were said in, with normal punctuation. Do not answer the question, translate it or add notes. "
    "If nothing intelligible was said, return an empty string."
)


class Voice:
    def __init__(self, settings: Settings, client=None):
        self.s = settings
        self.api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        self._client = client
        self._cache: OrderedDict[tuple, bytes] = OrderedDict()
        self._lock = threading.Lock()
        self._new_style: bool | None = None          # which request shape this SDK/model accepts

    @property
    def tts_ready(self) -> bool:
        return self.s.tts_enabled and self.s.model_type != "none" and bool(self.api_key or self._client)

    @property
    def transcribe_ready(self) -> bool:
        return self.s.transcribe_enabled and self.s.model_type != "none" and bool(self.api_key or self._client)

    def _get_client(self):
        if self._client is None:
            from google import genai
            from google.genai import types
            # v1beta: speech output (speechConfig) is not in the stable v1 API, which newer SDKs call by default
            self._client = genai.Client(api_key=self.api_key,
                                        http_options=types.HttpOptions(api_version="v1beta",
                                                                       timeout=int(self.s.tts_timeout_s * 1000)))
        return self._client

    def voice_for(self, lang: str, voice: str | None) -> str:
        if voice and voice in self.s.tts_voices:
            return voice
        return self.s.tts_voice_ko if lang == "ko" else self.s.tts_voice_en

    # ---------- text -> natural speech ----------
    def speak(self, text: str, lang: str = "en", voice: str | None = None) -> bytes:
        if not self.tts_ready:
            raise VoiceUnavailable("natural voice is off or no Gemini key")
        text = for_speech(text, self.s.tts_max_chars)
        if not text:
            raise VoiceUnavailable("nothing to say")
        name = self.voice_for(lang, voice)
        key = (text, name, self.s.tts_model, self.s.tts_style)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        try:
            audio = self._synthesize(text, name)
        except VoiceUnavailable:
            raise
        except Exception as e:                       # network, quota, model name, SDK shape
            log.warning("TTS failed (%s: %s)", type(e).__name__, str(e)[:200])
            raise VoiceUnavailable(type(e).__name__) from e
        with self._lock:
            self._cache[key] = audio
            while len(self._cache) > 200:
                self._cache.popitem(last=False)
        return audio

    def _synthesize(self, text: str, voice: str) -> bytes:
        client = self._get_client()
        style = self.s.tts_style
        if self._new_style is not False:
            # Gemini 3.x TTS: the text is read verbatim; delivery goes in speech_metadata.style
            part = {"text": text, **({"speech_metadata": {"style": style}} if style else {})}
            try:
                resp = client.models.generate_content(
                    model=self.s.tts_model, contents=[{"role": "user", "parts": [part]}],
                    config={"response_modalities": ["AUDIO"], "speech_config": {"voice_config": {"voice": voice}}})
                self._new_style = True
                return self._audio(resp)
            except Exception as e:
                if self._new_style:                  # worked before: a real failure, not the request shape
                    raise
                log.info("TTS: new request shape not accepted (%s) — trying the 2.5-style request", type(e).__name__)
                self._new_style = False
        # Gemini 2.5-style TTS: the delivery is said in the prompt, the voice is a prebuilt voice name
        from google.genai import types
        prompt = f"Say this in a {style} voice: {text}" if style else text
        resp = client.models.generate_content(
            model=self.s.tts_model, contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)))))
        return self._audio(resp)

    @staticmethod
    def _audio(resp) -> bytes:
        try:
            part = resp.candidates[0].content.parts[0]
            data, mime = part.inline_data.data, part.inline_data.mime_type
        except (AttributeError, IndexError, TypeError) as e:
            raise VoiceUnavailable("no audio in the answer") from e
        if isinstance(data, str):                    # some SDK versions give base64 text
            import base64
            data = base64.b64decode(data)
        if not data:
            raise VoiceUnavailable("empty audio")
        return data if data[:4] == b"RIFF" else pcm_to_wav(data, _rate(mime))

    # ---------- speech -> text ----------
    def transcribe(self, audio: bytes, mime: str) -> str:
        if not self.transcribe_ready:
            raise VoiceUnavailable("transcription is off or no Gemini key")
        from google.genai import types
        model = self.s.transcribe_model or self.s.gemini_model
        contents = [TRANSCRIBE_PROMPT, types.Part.from_bytes(data=audio, mime_type=mime)]
        try:
            try:
                resp = self._get_client().models.generate_content(
                    model=model, contents=contents,
                    config=types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level="minimal"),
                                                       max_output_tokens=200))
            except Exception as e:
                if "think" not in str(e).lower():
                    raise
                resp = self._get_client().models.generate_content(
                    model=model, contents=contents, config=types.GenerateContentConfig(max_output_tokens=200))
        except Exception as e:
            log.warning("Transcription failed (%s)", type(e).__name__)
            raise VoiceUnavailable(type(e).__name__) from e
        text = (resp.text or "").strip().strip('"“”').strip()
        return re.sub(r"\s+", " ", text)[:300]
