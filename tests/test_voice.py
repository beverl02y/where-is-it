"""Voice: natural speech (Gemini TTS) and server transcription, with fake model clients (no real calls)."""
from types import SimpleNamespace

from fastapi.testclient import TestClient

from whereisit.main import create_app
from whereisit.voice import Voice, VoiceUnavailable, for_speech


def audio_response(data: bytes, mime: str = "audio/L16;codec=pcm;rate=24000"):
    part = SimpleNamespace(inline_data=SimpleNamespace(data=data, mime_type=mime))
    return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))], text="")


class FakeModels:
    def __init__(self, reply=None, fail_new=False):
        self.calls, self.reply, self.fail_new = [], reply, fail_new

    def generate_content(self, model, contents, config):
        self.calls.append((model, contents, config))
        if self.fail_new and isinstance(config, dict):
            raise ValueError("unknown field speech_metadata")
        return self.reply or audio_response(b"\x00\x01" * 2400)


def voice(settings, **kw):
    settings.model_type = "gemini"
    models = FakeModels(**kw)
    return Voice(settings, client=SimpleNamespace(models=models)), models


def test_speech_text_is_cleaned_and_cut():
    assert for_speech("(I read “scurnchie” → “scrunchie”.) Your scrunchie is on the bed.", 700) == \
        "Your scrunchie is on the bed."
    long = "Sentence one is here. " * 60
    out = for_speech(long, 100)
    assert len(out) <= 100 and out.endswith(".")


def test_natural_voice_wav_and_cache(settings):
    v, models = voice(settings)
    wav = v.speak("Your wallet is on the desk.", "en", "Puck")
    assert wav[:4] == b"RIFF" and b"WAVE" in wav[:12]
    assert models.calls[0][2]["speech_config"]["voice_config"]["voice"] == "Puck"
    v.speak("Your wallet is on the desk.", "en", "Puck")
    assert len(models.calls) == 1                                  # same answer: not paid for twice


def test_unknown_voice_uses_default_and_korean(settings):
    v, models = voice(settings)
    v.speak("지갑은 책상 위에 있어요.", "ko", "NotAVoice")
    assert models.calls[0][2]["speech_config"]["voice_config"]["voice"] == settings.tts_voice_ko


def test_older_request_shape_fallback(settings):
    v, models = voice(settings, fail_new=True)
    assert v.speak("Hello", "en")[:4] == b"RIFF"
    assert len(models.calls) == 2 and not isinstance(models.calls[1][2], dict)


def test_voice_off_without_gemini(settings):
    v = Voice(settings)                                             # model_type none in tests
    assert not v.tts_ready
    try:
        v.speak("hi")
        raise AssertionError("should not speak")
    except VoiceUnavailable:
        pass


def test_api_speech_and_transcribe(settings):
    from test_api import INVITE, register
    settings.invite_code = INVITE
    app = create_app(settings)
    c = TestClient(app)
    _, room, _ = register(c)
    assert c.post("/api/speech", json={"text": "hi"}).status_code == 401          # needs the room key
    assert c.post("/api/speech", headers=room, json={"text": "hi"}).status_code == 503   # no Gemini: browser voice
    info = c.get("/api/room", headers=room).json()["voice"]
    assert info == {"natural": False, "transcribe": False, "live": False, "voices": []}

    settings.model_type = "gemini"
    models = FakeModels(reply=SimpleNamespace(text=" where is my wallet? ", candidates=[]))
    app.state.voice._client = SimpleNamespace(models=models)
    r = c.post("/api/transcribe", headers=room, files={"file": ("q.wav", b"RIFF....WAVE", "audio/wav")})
    assert r.status_code == 200 and r.json() == {"text": "where is my wallet?"}
    assert c.post("/api/transcribe", headers=room,
                  files={"file": ("q.exe", b"MZ", "application/octet-stream")}).status_code == 415

    models.reply = audio_response(b"\x00\x00" * 100)
    r = c.post("/api/speech", headers=room, json={"text": "Your wallet is on the desk.", "lang": "en"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content[:4] == b"RIFF"


def test_girl_icon_is_kore_and_boy_icon_is_puck(settings):
    # the page's girl / boy icons send the voice listed for Female / Male; that exact voice must speak
    assert dict(settings.tts_voice_labels) == {"Female": "Kore", "Male": "Puck"}
    v, models = voice(settings)
    for lang in ("en", "ko"):
        for name in ("Kore", "Puck"):
            v.speak(f"Your keys are on the shelf ({lang} {name}).", lang, name)
            assert models.calls[-1][2]["speech_config"]["voice_config"]["voice"] == name
