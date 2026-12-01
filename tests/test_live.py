"""Talk mode as a live conversation (/api/live). A fake Gemini Live session plays the model, so the whole
relay is tested without a network: room check, audio both ways, transcripts, and above all that the voice
model can only answer through find_item, which searches THIS room's records with the normal rules."""
import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

from fastapi.testclient import TestClient

from whereisit.main import create_app
from conftest import det


def msg(**sc):
    fields = dict(input_transcription=None, output_transcription=None, model_turn=None,
                  interrupted=None, turn_complete=None)
    fields.update(sc)
    return NS(server_content=NS(**fields), tool_call=None, go_away=None)


def said(text):
    return NS(text=text)


class FakeGemini:
    """Greets, hears one question, calls find_item, then says what the result says."""

    def __init__(self):
        self.q: asyncio.Queue = asyncio.Queue()
        self.config = None
        self.audio_in = 0
        self.tool_responses = []
        self.question = "Where is my wallet?"

    def factory(self, config):
        self.config = config

        @asynccontextmanager
        async def cm():
            yield self
        return cm()

    async def send_client_content(self, turns=None, turn_complete=False):
        await self.q.put(msg(output_transcription=said("Hi! What are you looking for?"),
                             model_turn=NS(parts=[NS(inline_data=NS(data=b"\x01\x00" * 240))])))
        await self.q.put(msg(turn_complete=True))

    async def send_realtime_input(self, audio=None, **_):
        self.audio_in += 1
        if self.audio_in == 1:
            await self.q.put(msg(input_transcription=said(self.question)))
            await self.q.put(NS(server_content=None, go_away=None, tool_call=NS(function_calls=[
                NS(id="call-1", name="find_item", args={"question": self.question})])))

    async def send_tool_response(self, function_responses=None):
        self.tool_responses.extend(function_responses)
        await self.q.put(msg(output_transcription=said(function_responses[0]["response"]["say_this"])))
        await self.q.put(msg(turn_complete=True))

    async def receive(self):
        while True:
            m = await self.q.get()
            yield m
            if m.server_content and m.server_content.turn_complete:
                return


def app_with(settings, fake):
    settings.invite_code = "class-2026"
    app = create_app(settings, detector=None)
    app.state.live._connect = fake.factory
    return app


def room(c, name):
    j = c.post("/api/devices/register", json={"name": name, "invite_code": "class-2026"}).json()
    return j["room_key"], j["device"]["id"]


def until(ws, kind):
    """Read frames until one of `kind`; returns (that frame, everything before it)."""
    seen = []
    while True:
        m = ws.receive()
        if m.get("bytes") is not None:
            seen.append(("audio", m["bytes"]))
            continue
        data = json.loads(m["text"])
        if data["type"] == kind:
            return data, seen
        seen.append((data["type"], data))


def test_live_conversation_answers_from_this_room_only(settings):
    fake = FakeGemini()
    app = app_with(settings, fake)
    c = TestClient(app)
    key_a, dev_a = room(c, "Room A")
    key_b, dev_b = room(c, "Room B")
    now = datetime.now(timezone.utc)
    app.state.db.add_frame(now - timedelta(minutes=20), [det("wallet", 0.95, "desk", "on the desk")], device_id=dev_a)
    app.state.db.add_frame(now - timedelta(minutes=5), [det("wallet", 0.95, "bed", "on the bed")], device_id=dev_b)

    with c.websocket_connect("/api/live") as ws:
        ws.send_text(json.dumps({"type": "start", "room_key": key_a, "voice": "Puck", "lang": "en"}))
        until(ws, "ready")
        _, greeting = until(ws, "turn_complete")
        assert ("audio", b"\x01\x00" * 240) in greeting                       # the voice reaches the browser
        assert any(k == "agent" and "looking for" in d["text"] for k, d in greeting)

        ws.send_bytes(b"\x00\x00" * 320)                                         # the user speaks
        answer, before = until(ws, "answer")
        assert any(k == "user" and d["text"] == "Where is my wallet?" for k, d in before)
        assert answer["answer"]["status"] in ("current", "last_seen")
        assert "on the desk" in answer["answer"]["message"]                     # room A, not room B's bed
        _, after = until(ws, "turn_complete")
        spoken = " ".join(d["text"] for k, d in after if k == "agent")
        assert "on the desk" in spoken and "bed" not in spoken
        ws.send_text(json.dumps({"type": "stop"}))
        end, _ = until(ws, "end")
        assert end["reason"] == "stopped"

    resp = fake.tool_responses[0]["response"]
    assert resp["status"] == answer["answer"]["status"] and "%" not in resp["say_this"]
    assert fake.config["speech_config"]["voice_config"]["prebuilt_voice_config"]["voice_name"] == "Puck"
    assert [d["name"] for d in fake.config["tools"][0]["function_declarations"]] == ["find_item", "end_conversation", "ignore_speech"]
    assert app.state.live.active == 0


def test_unconfirmed_stays_unconfirmed_for_the_voice_model(settings):
    fake = FakeGemini()
    app = app_with(settings, fake)
    c = TestClient(app)
    key, dev = room(c, "Room")
    app.state.db.add_frame(datetime.now(timezone.utc) - timedelta(seconds=10),
                           [det("wallet", 0.55, "bed", "on the bed")], device_id=dev)
    with c.websocket_connect("/api/live") as ws:
        ws.send_text(json.dumps({"type": "start", "room_key": key, "lang": "en"}))
        until(ws, "turn_complete")
        ws.send_bytes(b"\x00\x00" * 320)
        answer, _ = until(ws, "answer")
        ws.send_text(json.dumps({"type": "stop"}))
    resp = fake.tool_responses[0]["response"]
    assert answer["answer"]["status"] == "possible" and resp["confirmed"] is False
    assert "not sure" in resp["say_this"] and "might" in resp["say_this"]


def test_live_needs_a_valid_room_key(settings):
    fake = FakeGemini()
    c = TestClient(app_with(settings, fake))
    with c.websocket_connect("/api/live") as ws:
        ws.send_text(json.dumps({"type": "start", "room_key": "nope"}))
        err = json.loads(ws.receive_text())
    assert err["type"] == "error" and "room link" in err["message"]
    assert fake.config is None                                   # Gemini was never contacted


def test_live_off_tells_the_page_to_use_the_simple_loop(settings):
    settings.live_enabled = False
    c = TestClient(app_with(settings, FakeGemini()))
    key, _ = room(c, "Room")
    assert c.get("/api/room", headers={"X-Room-Key": key}).json()["voice"]["live"] is False
    with c.websocket_connect("/api/live") as ws:
        ws.send_text(json.dumps({"type": "start", "room_key": key}))
        err = json.loads(ws.receive_text())
    assert err["code"] == "unavailable"


def test_session_limit(settings):
    settings.live_max_sessions = 0
    c = TestClient(app_with(settings, FakeGemini()))
    key, _ = room(c, "Room")
    with c.websocket_connect("/api/live") as ws:
        ws.send_text(json.dumps({"type": "start", "room_key": key}))
        assert json.loads(ws.receive_text())["code"] == "busy"


class ThaiSpeaker(FakeGemini):
    """The user speaks Thai; the model (wrongly) starts answering. Nothing of that turn may reach the page."""

    async def send_realtime_input(self, audio=None, **_):
        self.audio_in += 1
        if self.audio_in == 1:
            await self.q.put(msg(input_transcription=said("อร่อย จัง อร่อย ดี")))
            await self.q.put(msg(output_transcription=said("ขอบคุณ"),
                                 model_turn=NS(parts=[NS(inline_data=NS(data=b"\x02\x00" * 100))])))
            await self.q.put(msg(turn_complete=True))


def test_other_languages_are_ignored(settings):
    fake = ThaiSpeaker()
    app = app_with(settings, fake)
    c = TestClient(app)
    key, _ = room(c, "Room")
    with c.websocket_connect("/api/live") as ws:
        ws.send_text(json.dumps({"type": "start", "room_key": key, "lang": "ko"}))
        until(ws, "turn_complete")                                  # greeting
        ws.send_bytes(b"\x00\x00" * 320)
        _, before = until(ws, "ignored")
        _, after = until(ws, "turn_complete")
        ws.send_text(json.dumps({"type": "stop"}))
    frames = before + after
    assert not any(k == "user" for k, _ in frames)                  # the Thai words are never shown
    assert not any(k in ("agent", "audio") for k, _ in frames)      # and nothing is said back


class SaysThanks(FakeGemini):
    """The user says thank you; the model calls end_conversation, says goodbye, and the conversation ends."""

    async def send_realtime_input(self, audio=None, **_):
        self.audio_in += 1
        if self.audio_in == 1:
            await self.q.put(msg(input_transcription=said("Thank you!")))
            await self.q.put(NS(server_content=None, go_away=None, tool_call=NS(function_calls=[
                NS(id="bye-1", name="end_conversation", args={})])))

    async def send_tool_response(self, function_responses=None):
        self.tool_responses.extend(function_responses)
        await self.q.put(msg(output_transcription=said("You're welcome!"),
                             model_turn=NS(parts=[NS(inline_data=NS(data=b"\x03\x00" * 100))])))
        await self.q.put(msg(turn_complete=True))


def test_goodbye_ends_the_conversation(settings):
    fake = SaysThanks()
    app = app_with(settings, fake)
    c = TestClient(app)
    key, _ = room(c, "Room")
    with c.websocket_connect("/api/live") as ws:
        ws.send_text(json.dumps({"type": "start", "room_key": key}))
        until(ws, "turn_complete")
        ws.send_bytes(b"\x00\x00" * 320)
        end, before = until(ws, "end")                              # no "stop" from the page needed
    assert end["reason"] == "goodbye"
    assert any(k == "agent" and "welcome" in d["text"] for k, d in before)
    assert ("audio", b"\x03\x00" * 100) in before                  # the goodbye is still played
    assert fake.tool_responses[0]["name"] == "end_conversation"
    assert [d["name"] for d in fake.config["tools"][0]["function_declarations"]] == ["find_item", "end_conversation", "ignore_speech"]


class VietnameseSpeaker(ThaiSpeaker):
    async def send_realtime_input(self, audio=None, **_):
        self.audio_in += 1
        if self.audio_in == 1:
            await self.q.put(msg(input_transcription=said("tôi đã ấy xong rồi.")))
            await self.q.put(msg(output_transcription=said("Vâng"),
                                 model_turn=NS(parts=[NS(inline_data=NS(data=b"\x02\x00" * 100))])))
            await self.q.put(msg(turn_complete=True))


class SpanishSpeaker(FakeGemini):
    """Plain a-z letters ('mudo'): only the model can tell it isn't English. It calls ignore_speech, then
    (wrongly) still writes a stage tag. Nothing of that turn may reach the page after 'ignored'."""

    async def send_realtime_input(self, audio=None, **_):
        self.audio_in += 1
        if self.audio_in == 1:
            await self.q.put(msg(input_transcription=said("mudo")))
            await self.q.put(NS(server_content=None, go_away=None, tool_call=NS(function_calls=[
                NS(id="ig-1", name="ignore_speech", args={})])))

    async def send_tool_response(self, function_responses=None):
        self.tool_responses.extend(function_responses)
        await self.q.put(msg(output_transcription=said("<no speech>{pause}"),
                             model_turn=NS(parts=[NS(inline_data=NS(data=b"\x04\x00" * 50))])))
        await self.q.put(msg(turn_complete=True))


class TagWriter(FakeGemini):
    """The model writes only a stage tag as its reply: no 'agent' text may be sent."""

    async def send_realtime_input(self, audio=None, **_):
        self.audio_in += 1
        if self.audio_in == 1:
            await self.q.put(msg(output_transcription=said("<no speech>{pause}")))
            await self.q.put(msg(turn_complete=True))


def _one_turn(settings, fake, until_kind="turn_complete"):
    app = app_with(settings, fake)
    c = TestClient(app)
    key, _ = room(c, "Room")
    with c.websocket_connect("/api/live") as ws:
        ws.send_text(json.dumps({"type": "start", "room_key": key}))
        until(ws, "turn_complete")                                  # greeting
        ws.send_bytes(b"\x00\x00" * 320)
        _, frames = until(ws, until_kind)
        if until_kind != "turn_complete":
            _, more = until(ws, "turn_complete")
            frames += more
        ws.send_text(json.dumps({"type": "stop"}))
    return frames


def test_accented_languages_are_ignored(settings):
    frames = _one_turn(settings, VietnameseSpeaker(), "ignored")
    assert not any(k in ("user", "agent", "audio") for k, _ in frames)


def test_model_can_ignore_other_languages(settings):
    fake = SpanishSpeaker()
    frames = _one_turn(settings, fake, "ignored")
    after = frames[[k for k, _ in frames].index("user") + 1:] if any(k == "user" for k, _ in frames) else frames
    assert not any(k in ("agent", "audio") for k, _ in after)       # the page also takes back "mudo"
    assert fake.tool_responses[0]["name"] == "ignore_speech"


def test_stage_tags_never_reach_the_page(settings):
    frames = _one_turn(settings, TagWriter())
    assert not any(k == "agent" for k, _ in frames)
