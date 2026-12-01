"""LIST questions ("what's on the desk?") and place clarification (desk vs table), answered by the rules.

AC-02 (natural-language search): a list question names every item at that place, each one separately.
AC-13 / AGENTS rule 3 (never substitute): a place the camera never recorded is not silently replaced by
a similar one ("desk" -> "table"); the app asks, and only the owner's answer links them.
AC-03 / AC-06 (75% rule): unconfirmed items in a list are only "possibly (not confirmed)"; never 100%.
"""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from whereisit.db import Database
from whereisit.main import create_app
from whereisit.places import Places
from whereisit.search import SearchEngine

NOW = datetime(2026, 11, 23, 3, 0, tzinfo=timezone.utc)          # 12:00 in Seoul


def rec(obj, appearance, color, shape, label, conf=0.9, label_ko=None, appearance_ko=None, size=None):
    return {"object": obj, "location": "ai", "location_label": label, "confidence": conf, "box": None,
            "appearance": appearance, "color": color, "shape": shape, "size": size,
            "location_ko": label_ko, "appearance_ko": appearance_ko}


ROOM = [
    rec("pen", "thin black pen", "black", "cylindrical", "on the table next to the laptop",
        label_ko="노트북 옆 테이블 위", appearance_ko="얇은 검은색 펜"),
    rec("pen", "thick black marker pen", "black", "rectangular", "on the table near the mug",
        label_ko="머그컵 근처 테이블 위", appearance_ko="두꺼운 검은색 마커"),
    rec("laptop", "silver laptop", "silver", "rectangular", "on the table", label_ko="테이블 위",
        appearance_ko="은색 노트북"),
    rec("cup", "white mug", "white", "cylindrical", "on the table near the laptop", label_ko="노트북 근처 테이블 위",
        appearance_ko="흰색 머그컵"),
    rec("phone", "black phone", "black", "rectangular", "on the bed near the pillow", label_ko="베개 근처 침대 위",
        appearance_ko="검은색 휴대폰"),
    rec("cup", "blue round cup", "blue", "round", "on the table by the window", conf=0.6, label_ko="창가 테이블 위",
        appearance_ko="파란색 컵"),
]


def room(settings, frames=((0, ROOM),), rag=None):
    db = Database(settings.db_path)
    dev, _, _ = db.create_device("t", "1234")
    for mins, rows in frames:
        db.add_frame(NOW - timedelta(minutes=mins), list(rows), camera_id=dev.id, device_id=dev.id, interval_s=60)
    eng = SearchEngine(settings, db, rag=rag)
    return (lambda q, pending=None: eng.ask(q, NOW, dev.id, pending=pending)), db, dev.id


class NoRag:
    """Stands in for Gemini: fails the test if the rules hand a list question to the AI."""
    def answer(self, *a, **k):
        raise AssertionError("list questions are answered by the rules, not by Gemini")


def test_record_place_is_the_first_place_word(settings):
    p = Places(settings.places, settings.confusable_places)
    assert p.of_record("on the table next to the laptop").place == "table"
    assert p.of_record("on the laptop on the desk").place == "desk"          # a laptop is not a place
    assert p.of_record("under the bed").relation == "under"
    assert p.of_record(None, "노트북 왼쪽 테이블 위").place == "table"
    assert p.of_record("on the nightstand").place == "bedside table"
    assert p.of_question("what's on my desk?").place == "desk"
    assert p.of_question("what do you see?") is None                         # the whole view
    assert p.of_question("책상 위에 뭐 있어?").place == "desk"


def test_list_names_every_item_at_the_place(settings):
    ask, _, _ = room(settings, rag=NoRag())
    a = ask("What's on the table?")
    assert a.source == "rules" and a.status == "current" and a.confirmed
    for item in ("thin black pen", "thick black marker pen", "silver laptop", "white mug"):
        assert item in a.message, item
    assert "4 items" in a.message and "black phone" not in a.message          # the phone is on the bed
    assert "Possibly also (not confirmed): blue round cup" in a.message         # 60% < 75%
    assert "100%" not in a.message
    assert [i["confirmed"] for i in a.items].count(False) == 1


def test_whole_view_list(settings):
    ask, _, _ = room(settings, rag=NoRag())
    a = ask("what do you see?")
    assert "5 items" in a.message and "black phone (on the bed near the pillow" in a.message


def test_unknown_place_asks_instead_of_substituting(settings):
    ask, _, _ = room(settings, rag=NoRag())
    a = ask("what is on the desk?")
    assert a.status == "clarify" and "desk" in a.message and "table" in a.message
    assert a.location is None and a.confidence is None and not a.confirmed     # nothing stated as fact
    assert a.options == ["table", "No"] and a.pending["kind"] == "place"
    assert "pen" not in a.message                                               # no list about the wrong place


def test_yes_answers_and_is_remembered(settings):
    ask, _, _ = room(settings)
    first = ask("what is on the desk?")
    a = ask("yes", pending=first.pending)
    assert a.status == "current" and "thin black pen" in a.message and "desk" in a.message
    again = ask("what's on my desk?")                                           # asked once only
    assert again.status == "current" and "as you told me" in again.message and "white mug" in again.message


def test_no_and_new_question(settings):
    ask, _, _ = room(settings)
    first = ask("what is on the desk?")
    a = ask("no", pending=first.pending)
    assert a.status == "not_found" and "table" in a.message and a.location is None
    b = ask("where is my phone?", pending=first.pending)                       # not a reply: a new question
    assert b.status == "current" and "on the bed" in b.message


def test_several_candidates(settings):
    nightstand = rec("glasses", "black glasses", "black", "irregular", "on the bedside table")
    ask, _, _ = room(settings, frames=((0, ROOM + [nightstand]),))
    a = ask("what is on the desk?")
    assert a.status == "clarify" and set(a.options) >= {"table", "bedside table"}
    b = ask("the bedside table", pending=a.pending)
    assert "black glasses" in b.message and "pen" not in b.message


def test_korean(settings):
    ask, _, _ = room(settings, rag=NoRag())
    a = ask("책상 위에 뭐 있어?")
    assert a.status == "clarify" and a.lang == "ko" and "책상" in a.message and "테이블" in a.message
    b = ask("응", pending=a.pending)
    assert b.status == "current" and "얇은 검은색 펜" in b.message and "기억할게요" in b.message
    assert "물건 4개" in b.message and "확인되지 않음" in b.message


def test_known_place_is_not_questioned(settings):
    desk = rec("wallet", "brown wallet", "brown", "rectangular", "on the desk next to the lamp")
    ask, _, _ = room(settings, frames=((0, ROOM + [desk]),))
    a = ask("what is on the desk?")
    assert a.status == "current" and "brown wallet" in a.message and "pen" not in a.message


def test_old_photo_is_said_to_be_old(settings):
    ask, _, _ = room(settings, frames=((180, ROOM),))
    a = ask("what is on the table?")
    assert a.status == "last_seen" and "may have changed" in a.message


def test_delete_history_forgets_place_words(settings):
    ask, db, dev = room(settings)
    ask("yes", pending=ask("what is on the desk?").pending)
    assert db.place_alias(dev, "desk") == "table"
    db.delete_history(dev)
    assert db.place_alias(dev, "desk") is None


def test_api_round_trip(settings):
    from test_api import INVITE, register
    settings.invite_code = INVITE
    app = create_app(settings)
    c = TestClient(app)
    _, room_h, dev = register(c)
    app.state.db.add_frame(datetime.now(timezone.utc), ROOM, camera_id=dev, device_id=dev, interval_s=60)
    a = c.post("/api/ask", headers=room_h, json={"question": "what's on the desk?"}).json()
    assert a["status"] == "clarify" and a["pending"]["kind"] == "place"
    b = c.post("/api/ask", headers=room_h, json={"question": "the table", "pending": a["pending"]}).json()
    assert b["status"] == "current" and "silver laptop" in b["message"]
    bad = c.post("/api/ask", headers=room_h, json={"question": "x", "pending": {"kind": "run_code"}})
    assert bad.status_code == 422                                              # only known kinds are accepted
