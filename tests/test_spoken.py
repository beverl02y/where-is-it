"""Spoken answers (asked by voice): conversational, but never more certain than the written answer."""
from datetime import datetime, timedelta, timezone

from conftest import det

NOW = datetime(2026, 11, 26, 5, 45, tzinfo=timezone.utc)


def test_current_is_said_conversationally(engine, db):
    db.add_frame(NOW - timedelta(seconds=30), [det("glasses", 0.91, "bedside_table", "on the bedside table")])
    a = engine.ask("Where are my glasses?", now=NOW)
    assert a.status == "current"
    assert "on the bedside table" in a.spoken and "camera" in a.spoken
    assert "%" not in a.spoken and "—" not in a.spoken


def test_last_seen_uses_relative_time(engine, db):
    db.add_frame(NOW - timedelta(minutes=18), [det("earphones", 0.95, "table", "on the table")])
    db.add_frame(NOW - timedelta(seconds=10), [det("phone", 0.95)])
    a = engine.ask("Where are my earphones?", now=NOW)
    assert a.status == "last_seen"
    assert "about 18 minutes ago" in a.spoken and "on the table" in a.spoken
    assert "%" not in a.spoken


def test_stale_camera_is_still_said(engine, db):
    db.add_frame(NOW - timedelta(minutes=18), [det("earphones", 0.95, "table", "on the table")])
    a = engine.ask("Where are my earphones?", now=NOW)
    assert "can't check right now" in a.spoken and "on the table" in a.spoken


def test_possibility_stays_uncertain_when_spoken(engine, db):
    db.add_frame(NOW - timedelta(seconds=10), [det("wallet", 0.55, "bed", "on the bed")])
    a = engine.ask("Where is my wallet?", now=NOW)
    assert a.status == "possible"
    assert "not sure" in a.spoken and "might" in a.spoken and "couldn't confirm" in a.spoken
    ko = engine.ask("지갑 어디 있어?", now=NOW)
    assert "확실하지 않아요" in ko.spoken and "확인은 못 했어요" in ko.spoken


def test_not_found_spoken(engine, db):
    db.add_frame(NOW - timedelta(seconds=10), [det("phone", 0.95)])
    a = engine.ask("Where is my card?", now=NOW)
    assert a.status == "not_found" and "card" in a.spoken and "might" in a.spoken


def test_every_answer_has_a_spoken_version(engine, db):
    db.add_frame(NOW - timedelta(seconds=10), [det("phone", 0.95), det("glasses", 0.9)])
    for q in ("what's on the desk?", "where are my phone and wallet", "what's the weather", "안경 어디 있어?"):
        a = engine.ask(q, now=NOW)
        assert a.spoken and "%" not in a.spoken, q
