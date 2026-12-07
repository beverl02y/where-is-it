"""SPEC 4.2 #9 / rag.yaml plain_unrecorded_name: false (AC-02, SPEC 6.3 response time):
a plain item name that this room never recorded is answered by the rules at once (no Gemini call),
unless a recorded item has a related name that might be the same object ('lip tube' / 'lipstick')."""
from datetime import datetime, timedelta, timezone

from whereisit.db import Database
from whereisit.rag import RagAnswerer, related_name
from whereisit.search import SearchEngine

NOW = datetime(2026, 12, 2, 10, 22, tzinfo=timezone.utc)


def setup(settings):
    db = Database(settings.db_path)
    dev, _, _ = db.create_device("t", "1234")
    rows = [{"object": o, "location": "ai", "location_label": loc, "confidence": 0.9, "box": None,
             "appearance": None, "name_ko": None, "location_ko": None, "appearance_ko": None}
            for o, loc in (("wallet", "on the table near the lipstick"), ("lipstick", "on the table next to the wallet"),
                           ("laptop", "on the table in front of the camera"))]
    db.add_frame(NOW - timedelta(hours=2), rows, camera_id=dev.id, device_id=dev.id, interval_s=900)
    prompts = []
    rag = RagAnswerer(settings, db, client=object())
    rag.call_model = lambda p: (prompts.append(p), '{"answer": "x", "status": "not_found", "record_ids": []}')[1]
    eng = SearchEngine(settings, db, rag=rag)
    return (lambda q: eng.ask(q, NOW, dev.id)), prompts


def test_plain_unrecorded_name_is_answered_by_the_rules(settings):
    ask, prompts = setup(settings)
    for q in ("bottle", "backpack", "where is my jacket?"):
        a = ask(q)
        assert a.status == "not_found" and a.source == "rules" and a.location is None, q
    assert not prompts                                     # no Gemini call: answered in milliseconds


def test_related_recorded_name_still_goes_to_the_fallback(settings):
    ask, prompts = setup(settings)
    ask("lip gloss")                                       # may be the recorded lipstick
    assert len(prompts) == 1


def test_related_name():
    assert related_name("lip tube", "lipstick") and related_name("bottle", "water bottle")
    assert related_name("glasses", "glass case")
    assert not related_name("bottle", "lipstick") and not related_name("backpack", "laptop")
